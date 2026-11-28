"""BSETD 2.1 – rapporto indipendente: audit del benchmark casuale + forward test H3 (criteri fissati in CRITERI.md)."""
import os, sys, json, html, datetime as dt
import numpy as np, pandas as pd
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(D)
F = os.path.join(D, "forward")
COSTO, MIN_GIORNI = 0.01, 90
SCADENZA = {7: pd.Timestamp("2027-03-05"), 30: pd.Timestamp("2027-03-28")}
STRAT = ["H3_top5", "H3_top10", "momentum30_top5", "casuale_top5"]


def esiti(h):
    seg = pd.read_csv(os.path.join(F, "segnali.csv"), parse_dates=["data_segnale"])
    uni = pd.read_csv(os.path.join(F, "universo.csv"), parse_dates=["data_segnale"])
    live = pd.read_csv(os.path.join(F, "prezzi_live.csv"), parse_dates=["data"])
    fut = live.rename(columns={"data": "data_esito", "prezzo_live": "prezzo_esito", "reg": "reg_esito"})[["data_esito", "netuid", "prezzo_esito", "reg_esito"]]
    def calcola(df):
        df = df.copy(); df["data_esito"] = df["data_segnale"] + pd.Timedelta(days=h)
        df = df.merge(fut, on=["data_esito", "netuid"], how="left")
        oggi = pd.Timestamp(dt.date.today())
        df["stato"] = np.where(df["data_esito"] > oggi, "in_attesa",
                       np.where(df["reg_esito"].isna(), "prezzo_mancante",
                       np.where(df["reg_esito"] != df["registrazione"], "cancellata", "maturo")))
        df["r"] = np.where(df["stato"] == "maturo", df["prezzo_esito"] / df["prezzo_esecuzione"] - 1, np.nan)
        return df
    return calcola(seg), calcola(uni)


def usd(seg, h):
    live = pd.read_csv(os.path.join(F, "prezzi_live.csv"), parse_dates=["data"])
    px = live.groupby("data")["tao_usd"].first()
    a = seg["data_segnale"].map(px); b = (seg["data_segnale"] + pd.Timedelta(days=h)).map(px)
    return (1 + seg["r"]) * (b / a) - 1


def slippage(seg, capitale_eur):
    live = pd.read_csv(os.path.join(F, "prezzi_live.csv"), parse_dates=["data"])
    eur = live.groupby("data")["tao_eur"].first() if "tao_eur" in live else pd.Series(dtype=float)
    tao_eur = seg["data_segnale"].map(eur).fillna(seg["data_segnale"].map(live.groupby("data")["tao_usd"].first()))
    tao_pos = capitale_eur / tao_eur / 5
    return 2 * tao_pos / seg["pool"] + 0.002     # andata e ritorno: impatto x/riserva per lato + 0,1% commissioni per lato


def neff(x, h):
    x = pd.Series(x).dropna().values
    T = len(x)
    if T < 10: return np.nan, np.nan
    x = x - x.mean()
    ac = [np.dot(x[:-k], x[k:]) / np.dot(x, x) for k in range(1, min(h, T - 1) + 1)]
    n_eff = T / max(1, 1 + 2 * sum(ac))
    g0 = np.dot(x, x) / T
    nw = g0 + 2 * sum((1 - k / (h + 1)) * np.dot(x[:-k], x[k:]) / T for k in range(1, min(h, T - 1) + 1))
    return float(n_eff), float(np.sqrt(max(nw, 0) / T))


def caratteristiche(seg, strat):
    d = seg[seg["strategia"] == strat]
    freq = d.groupby("netuid").size(); quote = freq / freq.sum()
    sets = d.groupby("data_segnale")["netuid"].apply(set); g = sorted(sets.index)
    ingressi = np.mean([len(sets[b] - sets[a]) for a, b in zip(g[:-1], g[1:])]) if len(g) > 1 else np.nan
    return {"HHI_frequenza": float((quote ** 2).sum()), "subnet_distinte": int(freq.size), "ingressi_al_giorno": ingressi,
            "pool_mediano": float(d["pool"].median())}


def bootstrap(x, h, B=2000, seed=0):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) < max(2 * h, 10): return (np.nan, np.nan)
    rng = np.random.default_rng(seed); nb = int(np.ceil(len(x) / h)); st = np.arange(0, len(x) - h + 1)
    m = [np.concatenate([x[i:i + h] for i in rng.choice(st, nb)])[:len(x)].mean() for _ in range(B)]
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def valuta(h):
    seg, uni = esiti(h)
    um = uni[uni["stato"] == "maturo"].groupby("data_segnale")["r"].mean()
    out, gior = {}, {}
    for s in STRAT:
        d = seg[(seg["strategia"] == s) & (seg["stato"] == "maturo")]
        g = d.groupby("data_segnale")["r"].mean()
        ex = (g - um.reindex(g.index)).dropna()
        gior[s] = g
        lo, hi = bootstrap(ex.values, h)
        nonover = g.iloc[::h] - COSTO
        eq = (1 + nonover.fillna(0)).cumprod()
        dd = seg[(seg["strategia"] == s) & (seg["stato"] == "maturo")].copy()
        g_usd = usd(dd, h).groupby(dd["data_segnale"]).mean()
        ne, se_nw = neff(ex.values, h)
        slip = {c: (g - slippage(dd, c).groupby(dd["data_segnale"]).mean() - um.reindex(g.index)).mean() for c in (500, 2000, 5000)}
        out[s] = {"giorni_maturi": len(g), "rend_medio": g.mean(), "rend_medio_USD": g_usd.mean(),
                  "N_eff": ne, "errore_std_NeweyWest": se_nw,
                  "extra_dopo_slippage_500EUR": slip[500], "extra_dopo_slippage_2000EUR": slip[2000], "extra_dopo_slippage_5000EUR": slip[5000], "extra_vs_universo": ex.mean(), "IC95_basso": lo, "IC95_alto": hi,
                  "extra_netto_costi": ex.mean() - COSTO if len(ex) else np.nan, "falsi_segnali": (d["r"] < 0).mean(),
                  "crolli_20": (d["r"] < -0.2).mean(), "drawdown_max": float((eq / eq.cummax() - 1).min()) if len(eq) else np.nan,
                  "p10_rend": d["r"].quantile(0.1), "mediana_rend": d["r"].median(), "p90_rend": d["r"].quantile(0.9),
                  "cancellate": int((seg[seg["strategia"] == s]["stato"] == "cancellata").sum())}
    return out, seg, uni, gior, um


def criteri(h3, seg, uni, gior, um, h, mc):
    if pd.Timestamp(dt.date.today()) < SCADENZA[h] or h3["giorni_maturi"] < MIN_GIORNI:
        return {k: f"valutazione il {SCADENZA[h].date()} ({h3['giorni_maturi']}/{MIN_GIORNI} giorni maturi)" for k in range(1, 8)}
    c = {}
    ex = (gior["H3_top5"] - um.reindex(gior["H3_top5"].index)).dropna()
    c[1] = "OK" if mc is not None and ex.mean() > mc else "NO"
    diff = (gior["H3_top5"] - gior["momentum30_top5"]).dropna()
    rng = np.random.default_rng(1); nb = int(np.ceil(len(diff) / h)); st = np.arange(0, max(1, len(diff) - h + 1))
    m = [np.concatenate([diff.values[i:i + h] for i in rng.choice(st, nb)])[:len(diff)].mean() for _ in range(2000)]
    c[2] = "OK" if np.percentile(m, 5) > 0 else "NO"
    c[3] = "OK" if ex.mean() - COSTO > 0 else "NO"
    d = seg[(seg["strategia"] == "H3_top5") & (seg["stato"] == "maturo")].copy()
    d["ex"] = d["r"] - d["data_segnale"].map(um)
    top = d.groupby("netuid")["ex"].sum().idxmax()
    c[4] = "OK" if d[d["netuid"] != top].groupby("data_segnale")["ex"].mean().mean() > 0 else "NO"
    rg = d.groupby("regime_tao")["ex"].agg(["mean", lambda x: x.index.size])
    c[5] = "OK" if not ((rg["mean"] < -0.02) & (d.groupby("regime_tao")["data_segnale"].nunique() >= 20)).any() else "NO"
    c[6] = "OK" if ex.mean() > 0 else "NO"
    lo, hi = bootstrap(ex.values, h)
    c[7] = ("OK" if lo > 0 else "NO") if h == 30 else "solo per 30 giorni"
    return c


def mc_soglia(seg, uni, h, S=5000, p_tieni=0.71):
    """95° percentile dell'extra di portafogli casuali con la rotazione di H3, sugli stessi giorni prospettici maturi."""
    u = uni[uni["stato"] == "maturo"]
    giorni = sorted(u["data_segnale"].unique())
    if len(giorni) < MIN_GIORNI: return None
    sys.path.insert(0, D); from audit_persistente import mc_markov
    x = u.rename(columns={"data_segnale": "giorno"}).assign(asset=lambda d: d["netuid"].astype(str) + "_" + d["registrazione"].astype(str))
    return float(np.percentile(mc_markov(x, p_tieni, S=S), 95))


def mc_abbinato(seg, uni, h, S=2000, p_tieni=0.71, seed=11):
    """Casuale che sostituisce ogni scelta di H3 con una subnet della stessa fascia (terzili di pool e di anzianità del giorno)."""
    u = uni[uni["stato"] == "maturo"].copy()
    d3 = seg[(seg["strategia"] == "H3_top5") & (seg["stato"] == "maturo")]
    giorni = sorted(set(u["data_segnale"]) & set(d3["data_segnale"]))
    if len(giorni) < MIN_GIORNI: return None
    reg0 = pd.read_csv(os.path.join(F, "prezzi_live.csv")).groupby("netuid")["reg"].first()
    rng = np.random.default_rng(seed); ex = np.zeros((S, len(giorni))); prec = None
    for j, gg in enumerate(giorni):
        x = u[u["data_segnale"] == gg].copy()
        x["fp"] = pd.qcut(x["pool"].rank(method="first"), 3, labels=False)
        x["fa"] = pd.qcut(x["registrazione"].rank(method="first"), 3, labels=False)
        st = x.groupby(["fp", "fa"]).indices
        scelte = d3[d3["data_segnale"] == gg].merge(x[["netuid", "fp", "fa"]], on="netuid", how="left").dropna(subset=["fp"])
        r = x["r"].values; tot = np.zeros(S); n = 0
        for _, c in scelte.iterrows():
            pool_idx = st.get((c["fp"], c["fa"]))
            if pool_idx is None or len(pool_idx) == 0: continue
            tot += r[pool_idx[rng.integers(0, len(pool_idx), S)]]; n += 1
        ex[:, j] = tot / max(n, 1) - r.mean()
    return float(np.percentile(ex.mean(axis=1), 95))


def tab(df, titolo, nota=""):
    c = list(df.columns)
    r = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>" for row in df.itertuples(index=False))
    return f"<h2>{titolo}</h2>{f'<p>{nota}</p>' if nota else ''}<table><tr>{''.join(f'<th>{x}</th>' for x in c)}</tr>{r}</table>"


def main():
    H = ["<html><head><meta charset='utf-8'><title>BSETD 2.1</title><style>body{font-family:sans-serif;margin:16px;background:#111;color:#ddd}"
         "table{border-collapse:collapse;font-size:13px;margin-bottom:18px}td,th{border:1px solid #444;padding:3px 6px}th{background:#222}"
         ".v{background:#402;padding:10px;border-radius:6px}</style></head><body><h1>BSETD 2.1 – audit del casuale e forward test H3</h1>"
         "<p class='v'>Date di verdetto fissate: 7 giorni il 5-3-2027, 30 giorni il 28-3-2027. Prima di allora i dati sono solo osservati, "
         "nessun criterio viene valutato e H3 non viene modificato. 90 giorni di segnali NON sono 90 osservazioni indipendenti: vedi N_eff.</p>"]
    a = json.load(open(os.path.join(D, "audit_casuale.json")))
    m = json.load(open(os.path.join(D, "audit_markov.json")))
    p = json.load(open(os.path.join(D, "audit_persistente.json")))
    righe = []
    for h in ("7", "30"):
        righe.append({"orizzonte": h, "MC 10.000 casuali (scelta nuova ogni giorno): media extra": f"{a[h]['MC_extra_media']*100:+.3f}%",
                      "IC95": f"{a[h]['MC_IC95'][0]*100:+.2f}% / {a[h]['MC_IC95'][1]*100:+.2f}%",
                      "casuale 2.0 (seme 42)": f"{a[h]['casuale_2.0_seme42_extra']*100:+.2f}% (percentile {a[h]['percentile_seme42_nella_distribuzione']*100:.1f})",
                      "copertura bootstrap (p<0,05 su 1000 casuali)": f"{a[h]['6_copertura_bootstrap_quota_p<0.05_su_1000_casuali']*100:.1f}%",
                      "H3 storico": f"{a[h]['H3_extra']*100:+.2f}%",
                      "H3 vs casuale giornaliero": f"percentile {a[h]['percentile_H3']*100:.1f}",
                      "H3 vs casuale con rotazione di H3": f"percentile {m[h]['percentile_H3']*100:.1f} (p {m[h]['prob_casuale>=H3']:.3f}; ×15 test {m[h]['prob_corretta_15_test']:.2f})"})
    H.append("<div class='v'><b>Parte A – verdetto sul benchmark casuale</b><ul>"
             "<li>Stesso universo, stessi giorni, stessi pesi, stesso trattamento dei rendimenti mancanti: verificato (identici). Ricalcolo indipendente dell'extra: identico. Nessun errore di costruzione.</li>"
             "<li>10.000 portafogli casuali: extra medio ≈ 0 (+0,000% a 7g e 30g): il benchmark è coerente con l'universo.</li>"
             "<li>Il +1,9% del casuale 2.0 a 30 giorni era un'estrazione fortunata (99° percentile), dovuta a poche subnet con rendimenti enormi (distribuzione con asimmetria 6).</li>"
             "<li>Il bootstrap a blocchi produce il 4,3% (7g) e il 6,5% (30g) di falsi positivi al 5%: corretto a 7g, leggermente ottimista a 30g.</li>"
             f"<li>Attenzione: H3 tiene il 71% delle stesse subnet da un giorno all'altro. Contro un casuale che cambia ogni giorno sembra eccezionale (percentile 99–100), ma è un confronto sbagliato. Contro un casuale con la stessa rotazione: percentile {m['7']['percentile_H3']*100:.0f} a 7g e {m['30']['percentile_H3']*100:.0f} a 30g; dopo la correzione per 15 test non significativo, coerente con il 2.0.</li></ul></div>")
    H.append(tab(pd.DataFrame(righe), "Parte A – Monte Carlo"))
    for h in (7, 30):
        try:
            out, seg, uni, gior, um = valuta(h)
        except FileNotFoundError:
            H.append("<p>Forward test non ancora avviato.</p>"); continue
        t = pd.DataFrame(out).T
        for col in t.columns:
            if col not in ("giorni_maturi", "cancellate", "N_eff"):
                t[col] = pd.to_numeric(t[col], errors="coerce").map(lambda v: "" if pd.isna(v) else f"{v*100:+.2f}%")
        H.append(tab(t.reset_index().rename(columns={"index": "strategia"}), f"Forward test – rendimenti a {h} giorni dal prezzo di esecuzione",
                     f"Segnali registrati dal {seg['data_segnale'].min().date()}; giorni con rendimento maturo: {out['H3_top5']['giorni_maturi']}. "
                     "Benchmark TAO = 0 (rendimenti in TAO)."))
        mc = mc_soglia(seg, uni, h)
        car = pd.DataFrame({k: caratteristiche(seg, k) for k in STRAT}).T.round(3)
        H.append(tab(car.reset_index().rename(columns={"index": "strategia"}), "Caratteristiche delle selezioni (per il confronto con i casuali)"))
        mca = mc_abbinato(seg, uni, h)
        if mca is not None:
            H.append(f"<p>Casuale abbinato (stessa fascia di liquidità e anzianità, stessa rotazione): 95° percentile = {mca*100:+.2f}%.</p>")
        c = criteri(out["H3_top5"], seg, uni, gior, um, h, mc)
        nomi = {1: "supera il casuale (stessa rotazione)", 2: "supera il momentum 30g", 3: "extra netto dei costi > 0", 4: "non dipende da una subnet",
                5: "nessun regime sotto −2%", 6: "segno uguale allo storico", 7: "IC95 sopra lo zero"}
        H.append(tab(pd.DataFrame({"criterio": [nomi[k] for k in nomi], "esito": [c[k] for k in nomi]}), f"Criteri di successo – {h} giorni"))
        ult = seg.sort_values(["data_segnale", "strategia", "rango"]).tail(40)[["data_segnale", "strategia", "rango", "netuid", "prezzo_esecuzione", "cusum_pos", "flusso_30", "pool", "stato", "r"]].copy()
        ult["data_segnale"] = ult["data_segnale"].dt.date; ult["r"] = ult["r"].map(lambda v: "" if pd.isna(v) else f"{v*100:+.1f}%")
        for col in ("prezzo_esecuzione", "cusum_pos", "flusso_30", "pool"): ult[col] = ult[col].round(4)
        H.append(tab(ult, f"Ultimi segnali registrati ({h}g)"))
    try:
        st = pd.read_csv(os.path.join(R, "v2", "risultati_30.csv"), index_col=0).loc["H3_cusum_flussi"]
        st7 = pd.read_csv(os.path.join(R, "v2", "risultati_7.csv"), index_col=0).loc["H3_cusum_flussi"]
        H.append(tab(pd.DataFrame({"orizzonte": ["7g", "30g"], "extra storico (2.0, in campione)": [f"{float(st7['extra_vs_universo'])*100:+.2f}%", f"{float(st['extra_vs_universo'])*100:+.2f}%"],
                                   "extra prospettico": ["vedi tabelle sopra", "vedi tabelle sopra"]}), "Storico vs prospettico",
                     "Il risultato storico NON conta per il verdetto: H3 può essere dichiarato interessante solo dai dati prospettici."))
    except Exception:
        pass
    H.append("</body></html>")
    open(os.path.join(D, "rapporto21.html"), "w").write("".join(H))
    print("rapporto scritto")


if __name__ == "__main__":
    main()
