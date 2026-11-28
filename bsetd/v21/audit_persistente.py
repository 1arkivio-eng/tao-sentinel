"""Parte A, controllo aggiuntivo: un portafoglio casuale che cambia ogni giorno è un termine di paragone troppo 'facile'
per una strategia che tiene le stesse subnet per molti giorni (i suoi rendimenti giornalieri sono correlati).
Qui le scelte casuali restano fisse per blocchi di h giorni, con la stessa rotazione di H3."""
import os, sys, json, numpy as np, pandas as pd
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "v2")); sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, "v21"))
import segnali as G, valuta as V
from audit_casuale import prepara, S_MC, K


def turnover(u, col):
    top = u.sort_values(col, ascending=False).groupby("giorno").head(K)
    sets = top.groupby("giorno")["asset"].apply(set)
    g = sorted(sets.index)
    return float(np.mean([len(sets[a] & sets[b]) / K for a, b in zip(g[:-1], g[1:])]))


def mc_persistente(u, blocco, seed=3):
    rng = np.random.default_rng(seed)
    assets = {a: i for i, a in enumerate(u["asset"].unique())}
    giorni = sorted(u["giorno"].unique())
    extra = np.zeros((S_MC, len(giorni)))
    punteggi = None
    for j, g in enumerate(giorni):
        if j % blocco == 0:
            punteggi = rng.random((S_MC, len(assets)))   # nuovo sorteggio ogni 'blocco' giorni, poi le scelte restano
        x = u[u["giorno"] == g]
        col = x["asset"].map(assets).values
        sc = punteggi[:, col]
        idx = np.argpartition(-sc, K, axis=1)[:, :K]
        r = x["r"].values
        extra[:, j] = r[idx].mean(axis=1) - r.mean()
    return extra.mean(axis=1)


def main():
    s, _ = G.pannello2(); P = G.punteggi(s)
    out = {}
    for h in (7, 30):
        u = prepara(s, P, h)
        d, _ = V.serie_giornaliera(u, "H3_cusum_flussi")
        e3 = d["extra_vs_universo"].mean()
        tv = turnover(u, "H3_cusum_flussi")
        r = {"H3_extra": e3, "H3_quota_subnet_uguali_al_giorno_dopo": tv}
        for blocco in (h, 2 * h):
            e = mc_persistente(u, blocco)
            r[f"blocchi_{blocco}g"] = {"media": float(e.mean()), "dev_std": float(e.std()),
                                       "IC95": [float(np.percentile(e, 2.5)), float(np.percentile(e, 97.5))],
                                       "percentile_H3": float((e < e3).mean()), "prob_casuale>=H3": float((e >= e3).mean()),
                                       "prob_corretta_15_test": float(min(1, 15 * (e >= e3).mean()))}
        out[h] = r
        print(json.dumps({h: r}, indent=1))
    json.dump(out, open(os.path.join(R, "v21", "audit_persistente.json"), "w"), indent=1)


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


def mc_markov(u, p_tieni, S=5000, seed=5):
    """Casuale con la STESSA rotazione di H3: ogni giorno ogni subnet scelta resta con probabilità p_tieni (se ancora nell'universo)."""
    rng = np.random.default_rng(seed)
    assets = {a: i for i, a in enumerate(u["asset"].unique())}
    giorni = sorted(u["giorno"].unique())
    sel = None
    extra = np.zeros((S, len(giorni)))
    for j, g in enumerate(giorni):
        x = u[u["giorno"] == g]
        ids = x["asset"].map(assets).values
        pos = np.full(len(assets), -1); pos[ids] = np.arange(len(ids))
        if sel is None:
            sel = ids[np.argpartition(rng.random((S, len(ids))), K, axis=1)[:, :K]]
        else:
            tieni = (rng.random(sel.shape) < p_tieni) & (pos[sel] >= 0)
            nuovi = ids[rng.integers(0, len(ids), sel.shape)]
            sel = np.where(tieni, sel, nuovi)
        r = x["r"].values
        extra[:, j] = r[pos[sel]].mean(axis=1) - r.mean()
    return extra.mean(axis=1)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "markov":
    s, _ = G.pannello2(); P = G.punteggi(s)
    res = {}
    for h in (7, 30):
        u = prepara(s, P, h)
        d, _ = V.serie_giornaliera(u, "H3_cusum_flussi"); e3 = d["extra_vs_universo"].mean()
        tv = turnover(u, "H3_cusum_flussi")
        e = mc_markov(u, tv)
        res[h] = {"H3_extra": e3, "rotazione_H3_quota_tenuta": tv, "media": float(e.mean()), "dev_std": float(e.std()),
                  "IC95": [float(np.percentile(e, 2.5)), float(np.percentile(e, 97.5))], "percentile_H3": float((e < e3).mean()),
                  "prob_casuale>=H3": float((e >= e3).mean()), "prob_corretta_15_test": float(min(1, 15 * (e >= e3).mean()))}
        print(json.dumps({h: res[h]}, indent=1))
    json.dump(res, open(os.path.join(R, "v21", "audit_markov.json"), "w"), indent=1)
