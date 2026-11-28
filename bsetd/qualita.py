"""Verifica indipendente: qualità dei dati e robustezza statistica, prima di presentare qualunque previsione."""
import json, numpy as np, pandas as pd, requests
import features as F, modello as M


def dati(s):
    r = {}
    r["giorni"] = s["giorno"].nunique(); r["dal"] = str(s["giorno"].min().date()); r["al"] = str(s["giorno"].max().date())
    r["asset"] = s["asset"].nunique()
    r["asset_cancellati_o_riusati"] = int(s.groupby("netuid")["reg"].nunique().sub(1).sum())
    attese = s["giorno"].nunique()
    r["giorni_mancanti_nel_calendario"] = int((s["giorno"].max() - s["giorno"].min()).days + 1 - attese)
    sp = s.groupby("asset")["prezzo"].transform(lambda x: x / x.shift(1))
    r["salti_prezzo_oltre_x5_in_un_giorno"] = int(((sp > 5) | (sp < 0.2)).sum())
    r["righe_attive_senza_prezzo"] = int((s["attiva"] & s["prezzo"].isna()).sum())
    r["etichette_7g_perse_per_cancellazione"] = int((s["attiva"] & s["fwd_7"].isna() & (s["giorno"] < s["giorno"].max() - pd.Timedelta(days=7))).sum())
    # confronto indipendente con Taosis (stessa catena, pipeline diversa)
    try:
        t = requests.get("https://taosis.com/api/backend/markets/subnets", params={"spark": "false"}, timeout=30).json()
        t = {int(x["netuid"]): float(x["price_tao"] or 0) for x in (t.get("data", t) if isinstance(t, dict) else t)}
        ult = s[s["giorno"] == s["giorno"].max()].set_index("netuid")["prezzo"].dropna()
        diff = pd.Series({n: ult[n] / t[n] - 1 for n in ult.index if t.get(n)})
        r["confronto_taosis_mediana_scarto"] = float(diff.abs().median()); r["confronto_taosis_oltre_10pct"] = int((diff.abs() > 0.10).sum())
    except Exception as e:
        r["confronto_taosis"] = f"non disponibile: {e!r}"[:100]
    return r


def robustezza(s, h, n_boot=1000):
    oos, tab = M.valuta(s, h)
    if oos is None:
        return {"esito": "dati insufficienti"}
    r = {"giorni_test": int(oos["giorno"].nunique())}
    # AUC per finestra di test: stabilità nel tempo
    from sklearn.metrics import roc_auc_score
    oos["finestra"] = ((oos["giorno"] - oos["giorno"].min()).dt.days // M.PASSO)
    auc = oos.groupby("finestra").apply(lambda g: roc_auc_score(g[f"y_{h}"], g["p_ensemble"]) if g[f"y_{h}"].nunique() == 2 else np.nan).dropna()
    r["AUC_finestre_media"], r["AUC_finestre_min"], r["AUC_finestre_sopra_0.5"] = float(auc.mean()), float(auc.min()), f"{(auc > 0.5).sum()}/{len(auc)}"
    # differenza top5 ensemble vs media dell'universo, con intervallo bootstrap sui giorni (blocchi da h giorni)
    top = oos.sort_values("p_ensemble", ascending=False).groupby("giorno").head(5).groupby("giorno")[f"fwd_{h}"].mean()
    uni = oos.groupby("giorno")[f"fwd_{h}"].mean()
    d = (top - uni).dropna()
    blocchi = [d.iloc[i:i + h] for i in range(0, len(d), h)]
    rng = np.random.default_rng(0)
    boot = [pd.concat([blocchi[j] for j in rng.integers(0, len(blocchi), len(blocchi))]).mean() for _ in range(n_boot)]
    r["extra_rend_top5_vs_universo"] = float(d.mean()); r["IC95"] = [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]
    # test di permutazione: etichette mescolate dentro ogni giorno -> l'AUC deve tornare ~0.5 (controllo di leakage)
    s2 = s.copy()
    s2[f"y_{h}"] = s2.groupby("giorno")[f"y_{h}"].transform(lambda x: x.sample(frac=1, random_state=1).values)
    o2, _ = M.valuta(s2, h)
    r["AUC_con_etichette_mescolate"] = float(roc_auc_score(o2[f"y_{h}"], o2["p_ensemble"])) if o2 is not None else None
    r["tabella"] = tab
    return r


if __name__ == "__main__":
    s = F.pannello()
    q = {"dati": dati(s)}
    for h in (7, 30, 90):
        r = robustezza(s, h)
        tab = r.pop("tabella", None)
        q[f"robustezza_{h}"] = r
        if tab is not None:
            tab.to_csv(f"data/validazione_{h}.csv")
    json.dump(q, open("data/qualita.json", "w"), indent=1, default=str)
    print(json.dumps(q, indent=1, default=str))
