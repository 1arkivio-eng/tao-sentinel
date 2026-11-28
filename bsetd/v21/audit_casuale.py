"""BSETD 2.1 – Parte A: audit del benchmark casuale. Non modifica 1.0 né 2.0 (li importa in sola lettura)."""
import os, sys, json, numpy as np, pandas as pd
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "v2")); sys.path.insert(0, R)
import segnali as G, valuta as V

S_MC, K = 10000, 5


def prepara(s, P, h, col="H3_cusum_flussi"):
    u = V.universo(s, h).join(P)
    # universo ESATTO di H3: righe con punteggio H3 disponibile, giorni con >= 20 subnet (stesse regole di serie_giornaliera)
    u = u[u[col].notna()]
    u = u[u.groupby("giorno")["r"].transform("size") >= 20]
    return u


def controlli(s, P, h):
    c = {}
    uh = prepara(s, P, h, "H3_cusum_flussi")
    ur = V.universo(s, h).join(P); ur = ur[ur["B_casuale"].notna()]; ur = ur[ur.groupby("giorno")["r"].transform("size") >= 20]
    c["1_stesso_universo"] = {"righe_H3": len(uh), "righe_casuale_2.0": len(ur), "identico": len(uh) == len(ur)}
    c["2_stessi_giorni"] = {"giorni_H3": uh["giorno"].nunique(), "giorni_casuale": ur["giorno"].nunique(),
                            "identici": set(uh["giorno"]) == set(ur["giorno"])}
    c["3_pesi"] = "uguali (media semplice delle 5) in entrambi"
    c["4_cancellate"] = "in entrambi le righe con rendimento futuro mancante sono escluse prima della selezione (stessa funzione universo)"
    d, top = V.serie_giornaliera(ur, "B_casuale")
    c["5_media_casuale_vs_universo_2.0"] = {"extra_medio": d["extra_vs_universo"].mean(),
                                            "differenza_universi_H3_vs_casuale": (uh.groupby("giorno")["r"].mean() - ur.groupby("giorno")["r"].mean()).mean()}
    # 7: ricostruzione indipendente dell'extra del casuale 2.0 (seme 42) senza usare serie_giornaliera
    alt = []
    for g, x in ur.groupby("giorno"):
        alt.append(x.nlargest(K, "B_casuale")["r"].mean() - x["r"].mean())
    c["7_extra_ricalcolato_indipendente"] = float(np.mean(alt))
    top5 = top.groupby("netuid")["r"].apply(lambda r: (r - 0).sum())
    c["7_peso_dei_maggiori_contributi_casuale42"] = top.assign(ex=top["r"]).groupby("netuid")["ex"].sum().sort_values(ascending=False).head(3).round(2).to_dict()
    return c, uh


def monte_carlo(u, h, seed=0):
    rng = np.random.default_rng(seed)
    giorni = sorted(u["giorno"].unique())
    somma = np.zeros(S_MC); n = 0
    uni_tot = 0.0
    giornaliere = np.zeros((S_MC, len(giorni)))
    for j, g in enumerate(giorni):
        r = u.loc[u["giorno"] == g, "r"].values
        idx = np.argpartition(rng.random((S_MC, len(r))), K, axis=1)[:, :K]   # 5 subnet distinte, estratte a caso
        m = r[idx].mean(axis=1)
        giornaliere[:, j] = m - r.mean()
    extra = giornaliere.mean(axis=1)
    return extra, giornaliere


def copertura_bootstrap(giornaliere, h, n=1000, B=300, seed=1):
    """Quanti portafogli casuali risultano 'significativi' (p<0,05) con il bootstrap a blocchi del 2.0? Deve essere ~5%."""
    rng = np.random.default_rng(seed)
    V.B = B
    ps = [V.bootstrap(pd.Series(giornaliere[i]), h, rng)[2] for i in range(n)]
    return float(np.mean(np.array(ps) < 0.05))


def main():
    s, _ = G.pannello2()
    P = G.punteggi(s)
    out = {}
    for h in (7, 30):
        c, u = controlli(s, P, h)
        d_h3, _ = V.serie_giornaliera(u, "H3_cusum_flussi")
        extra_h3 = d_h3["extra_vs_universo"].mean()
        extra, gior = monte_carlo(u, h)
        r = {"controlli": c, "MC_simulazioni": S_MC, "MC_extra_media": float(extra.mean()), "MC_extra_mediana": float(np.median(extra)),
             "MC_extra_dev_std": float(extra.std()), "MC_IC95": [float(np.percentile(extra, 2.5)), float(np.percentile(extra, 97.5))],
             "MC_rend_medio_portafoglio": float(gior.mean() + u.groupby("giorno")["r"].mean().mean()),
             "casuale_2.0_seme42_extra": c["5_media_casuale_vs_universo_2.0"]["extra_medio"],
             "percentile_seme42_nella_distribuzione": float((extra < c["5_media_casuale_vs_universo_2.0"]["extra_medio"]).mean()),
             "H3_extra": float(extra_h3), "percentile_H3": float((extra < extra_h3).mean()),
             "prob_casuale_maggiore_uguale_H3": float((extra >= extra_h3).mean()),
             "6_copertura_bootstrap_quota_p<0.05_su_1000_casuali": copertura_bootstrap(gior, h)}
        out[h] = r
        print(json.dumps({h: r}, indent=1, default=str))
    json.dump(out, open(os.path.join(R, "v21", "audit_casuale.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
