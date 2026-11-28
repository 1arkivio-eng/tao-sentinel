"""BSETD 2.0 – valutazione con audit: universo investibile, costi, campioni non sovrapposti, bootstrap a blocchi,
correzione di Holm per test multipli, regimi, stabilità per trimestre, dipendenza da singola subnet, calibrazione walk-forward."""
import sys, json, numpy as np, pandas as pd
from sklearn.isotonic import IsotonicRegression
import os; _D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, _D); sys.path.insert(0, os.path.dirname(_D))
import segnali as G

COSTO, K, B = 0.01, 5, 2000
SOGLIE = {7: 0.05, 30: 0.15, 90: 0.30}
IPOTESI = ["H1_forza_relativa", "H2_compressione", "H3_cusum_flussi", "H4_bocpd_flussi", "H5_combinato"]
BENCH = ["B_momentum7", "B_momentum30", "B_casuale"]


def universo(s, h, fwd="fwd", dereg=None):
    u = s[s["attiva"] & (s["pool"] >= G.POOL_MIN) & (s["giorni_da_lancio"] >= 14)].copy()
    u["r"] = u[f"{fwd}_{h}"]
    if dereg is not None:   # sensibilità: subnet sparite prima dell'orizzonte -> rendimento ipotetico 'dereg'
        sparita = u["r"].isna() & (u["giorno"] <= s["giorno"].max() - pd.Timedelta(days=h + 1))
        u.loc[sparita, "r"] = dereg
    return u[u["r"].notna()]


def serie_giornaliera(u, col):
    u = u[u[col].notna()]
    conta = u.groupby("giorno")["r"].transform("size")
    u = u[conta >= 20]
    top = u.sort_values(col, ascending=False).groupby("giorno").head(K)
    d = pd.DataFrame({"top": top.groupby("giorno")["r"].mean(), "uni": u.groupby("giorno")["r"].mean(),
                      "ic": u.groupby("giorno").apply(lambda g: g[col].rank().corr(g["r"].rank())),
                      "falsi": top.groupby("giorno")["r"].apply(lambda x: (x < 0).mean()),
                      "crolli": top.groupby("giorno")["r"].apply(lambda x: (x < -0.2).mean())})
    d["netto_vs_TAO"] = d["top"] - COSTO          # benchmark TAO buy & hold = 0 (rendimenti già in TAO)
    d["extra_vs_universo"] = d["top"] - d["uni"]   # stesso costo per entrambi: confronto lordo
    return d, top


def bootstrap(x, h, rng):
    x = x.dropna().values
    if len(x) < 2 * h:
        return np.nan, np.nan, np.nan
    nb = int(np.ceil(len(x) / h))
    inizi = np.arange(0, len(x) - h + 1)
    medie = np.array([np.concatenate([x[i:i + h] for i in rng.choice(inizi, nb)])[:len(x)].mean() for _ in range(B)])
    return np.percentile(medie, 2.5), np.percentile(medie, 97.5), (medie <= 0).mean()   # p unilaterale (H0: media <= 0)


def calibrazione(u, col, h):
    """Mappa isotonica rango->probabilità stimata SOLO su dati con etichetta nota (giorno <= t-h), rifatta ogni 14 giorni."""
    u = u[u[col].notna()].copy()
    u["y"] = (u["r"] > SOGLIE[h]).astype(float)
    u["rk"] = u.groupby("giorno")[col].rank(pct=True)
    giorni = np.sort(u["giorno"].unique())
    out = []
    for t in giorni[90::14]:
        tr = u[u["giorno"] <= t - np.timedelta64(h, "D")]
        te = u[(u["giorno"] >= t) & (u["giorno"] < t + np.timedelta64(14, "D"))]
        if len(tr) < 500 or te.empty:
            continue
        iso = IsotonicRegression(out_of_bounds="clip").fit(tr["rk"], tr["y"])
        out.append(pd.DataFrame({"p": iso.predict(te["rk"]), "base": tr["y"].mean(), "y": te["y"]}))
    if not out:
        return np.nan, np.nan
    o = pd.concat(out)
    brier, brier_base = ((o["p"] - o["y"]) ** 2).mean(), ((o["base"] - o["y"]) ** 2).mean()
    return brier, 1 - brier / brier_base   # Brier skill score: >0 meglio della frequenza di base


def contributo_singolo(top, u, col):
    """Togliendo la subnet che contribuisce di più, il vantaggio resta?"""
    uni = u.groupby("giorno")["r"].mean()
    t = top.copy(); t["extra"] = t["r"] - t["giorno"].map(uni)
    peggiore = t.groupby("netuid")["extra"].sum().idxmax()
    t2 = t[t["netuid"] != peggiore]
    return int(peggiore), t2.groupby("giorno")["extra"].mean().mean()


def valuta(s, P, h, rng, fwd="fwd", dereg=None, dettagli=True):
    u = universo(s, h, fwd, dereg).join(P)
    righe, serie = {}, {}
    for col in IPOTESI + BENCH + (["V1_ensemble"] if "V1_ensemble" in u else []):
        d, top = serie_giornaliera(u, col)
        serie[col] = d
        lo, hi, p = bootstrap(d["extra_vs_universo"], h, rng)
        r = {"giorni": len(d), "IC_medio": d["ic"].mean(), "top5_netto_vs_TAO": d["netto_vs_TAO"].mean(),
             "extra_vs_universo": d["extra_vs_universo"].mean(), "IC95_basso": lo, "IC95_alto": hi, "p_valore": p,
             "falsi_segnali": d["falsi"].mean(), "crolli_oltre_20pct": d["crolli"].mean()}
        if dettagli:
            r["brier"], r["brier_skill"] = calibrazione(u, col, h)
            q = d["extra_vs_universo"].groupby(d.index.to_period("Q")).mean()
            r["trimestri_positivi"] = f"{(q > 0).sum()}/{len(q)}"
            r["subnet_decisiva"], r["extra_senza_subnet_decisiva"] = contributo_singolo(top, u, col)
            for reg in ("regime_tao", "regime_subnet"):
                m = u.groupby("giorno")[reg].first()
                for k, v in d["extra_vs_universo"].groupby(m.reindex(d.index)).mean().items():
                    r[f"{reg}:{k}"] = v
        righe[col] = r
    tab = pd.DataFrame(righe).T
    # confronto con momentum 30 (differenza giornaliera, bootstrap)
    for col in IPOTESI:
        diff = (serie[col]["top"] - serie["B_momentum30"]["top"]).dropna()
        lo, hi, p = bootstrap(diff, h, rng)
        tab.loc[col, "vs_momentum30"], tab.loc[col, "vs_mom30_p"] = diff.mean(), p
    return tab


def holm(p):
    p = pd.Series(p).dropna().sort_values()
    m, adj, prev = len(p), {}, 0
    for i, (k, v) in enumerate(p.items()):
        prev = max(prev, min(1, (m - i) * v)); adj[k] = prev
    return pd.Series(adj)


def main():
    rng = np.random.default_rng(7)
    s, reg = G.pannello2()
    P = G.punteggi(s)
    for h in (7, 30):   # BSETD 1.0 sugli stessi giorni, dalle previsioni fuori campione salvate
        try:
            o = pd.read_csv(f"data/oos_{h}.csv", parse_dates=["giorno"])[["giorno", "asset", "p_ensemble"]]
            m = s[["giorno", "asset"]].reset_index().merge(o, on=["giorno", "asset"], how="left").set_index("index")
            P[f"V1_{h}"] = m["p_ensemble"]
        except Exception:
            pass
    ris = {}
    for h in (7, 30, 90):
        PP = P.drop(columns=[c for c in P if c.startswith("V1_")]).copy()
        if f"V1_{h}" in P:
            PP["V1_ensemble"] = P[f"V1_{h}"]
        base = valuta(s, PP, h, rng)
        lag = valuta(s, PP, h, rng, fwd="fwd_lag", dettagli=False)[["extra_vs_universo", "p_valore"]].add_prefix("lag1_")
        der = valuta(s, PP, h, rng, dereg=-0.5, dettagli=False)[["extra_vs_universo", "p_valore"]].add_prefix("dereg50_")
        tab = base.join(lag).join(der)
        ris[h] = tab
        tab.to_csv(f"v2/risultati_{h}.csv")
        print(f"\n===== ORIZZONTE {h} giorni =====")
        print(tab[["giorni", "IC_medio", "top5_netto_vs_TAO", "extra_vs_universo", "IC95_basso", "IC95_alto", "p_valore",
                   "vs_momentum30", "falsi_segnali", "brier_skill", "trimestri_positivi", "lag1_extra_vs_universo", "dereg50_extra_vs_universo"]].round(3).to_string())
    pv = {f"{h}:{c}": ris[h].loc[c, "p_valore"] for h in (7, 30, 90) for c in IPOTESI if c in ris[h].index}
    pvm = {f"{h}:{c}": ris[h].loc[c, "vs_mom30_p"] for h in (7, 30, 90) for c in IPOTESI if c in ris[h].index}
    corr = pd.DataFrame({"p_vs_universo": pd.Series(pv), "p_holm_vs_universo": holm(pv), "p_vs_mom30": pd.Series(pvm), "p_holm_vs_mom30": holm(pvm)})
    corr.to_csv("v2/test_multipli.csv")
    print("\n===== TEST MULTIPLI (15 ipotesi, correzione di Holm) =====\n", corr.round(3).to_string())
    s[["giorno", "netuid", "asset", "prezzo", "pool", "rs_7", "rs_30", "ret_14", "persistenza_rs", "resistenza_30", "recupero_30",
       "vol_rapporto", "bollinger_pct", "atr_rel", "cusum_pos", "cusum_allarme_14", "bocpd_salto_14", "shift_flussi", "flusso_30",
       "regime_tao", "regime_subnet", "giorni_da_lancio", "attiva"]].join(P.drop(columns=[c for c in P if c.startswith("V1_")])).to_csv("v2/pannello2.csv.gz", index=False)
    reg.to_csv("v2/regimi.csv", index=False)


if __name__ == "__main__":
    main()
