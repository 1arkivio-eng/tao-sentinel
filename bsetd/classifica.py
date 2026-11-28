"""Classifica giornaliera, anomalie e rapporto HTML. Usa i modelli addestrati su TUTTO lo storico etichettato
e la validazione walk-forward per dichiarare l'affidabilità di ogni orizzonte."""
import json, html, datetime as dt
import numpy as np, pandas as pd
import features as F
import modello as M

ORIZZONTI = (7, 30, 90)


def addestra_finale(s, h):
    u = M.universo(s)
    tr = u[u[f"y_{h}"].notna()]
    if len(tr) < 500 or tr[f"y_{h}"].nunique() < 2:
        return None
    y = tr[f"y_{h}"]
    mod = {n: M.Calibrato("lgb", c, h).fit(tr, y) for n, c in F.GRUPPI.items()}
    return mod


def rendimento_atteso(oos, h):
    """Rendimento medio osservato fuori campione per fascia di probabilità (ensemble): mappa probabilità -> rendimento."""
    if oos is None or oos.empty:
        return None
    b = pd.qcut(oos["p_ensemble"].rank(method="first"), 5, labels=False)
    t = oos.groupby(b).agg(p=("p_ensemble", "mean"), r=(f"fwd_{h}", "mean"))
    return t.sort_values("p")


def anomalie(s, oggi):
    """z-score dell'ultimo giorno rispetto agli ultimi 30 giorni della stessa subnet."""
    righe = []
    for a, g in s[s["giorno"] > oggi - pd.Timedelta(days=45)].groupby("asset"):
        g = g.sort_values("giorno")
        if g["giorno"].iloc[-1] != oggi or len(g) < 20:
            continue
        ult, st = g.iloc[-1], g.iloc[-31:-1]
        def z(c):
            sd = st[c].std()
            return (ult[c] - st[c].mean()) / sd if sd and sd == sd else np.nan
        zf, zv, zn = z("flusso_g"), z("volume_g"), z("n") if st["n"].std() else 0
        r1 = ult["ret_1"]
        tipo = []
        if zf > 3: tipo.append("acquisti netti anomali")
        if zv > 3 and abs(r1) < 0.03:
            tipo.append("volume anomalo a prezzo fermo" + (" (flusso netto ~0: possibile wash trading)" if abs(zf) < 1 else " (accumulazione?)"))
        if zf < -3: tipo.append("uscite nette anomale")
        if zv > 3 and abs(r1) >= 0.15: tipo.append("volume anomalo con prezzo esploso (rischio pump)")
        if ult.get("quota_em_7", 0) and ult["quota_em_7"] > 1: tipo.append("quota emissioni raddoppiata in 7g")
        if tipo:
            righe.append({"netuid": int(ult["netuid"]), "tipo": "; ".join(tipo), "z_flusso": zf, "z_volume": zv,
                          "ret_1": r1, "pool": ult["pool"]})
    return pd.DataFrame(righe)


def esegui():
    s = F.pannello()
    oggi = s["giorno"].max()
    ids = {int(k): v for k, v in json.load(open("data/identita.json")).items()}
    att = M.universo(s)
    att = att[att["giorno"] == oggi].copy()
    qualita, valid = {}, {}
    for h in ORIZZONTI:
        oos, tab = M.valuta(s, h)
        valid[h] = (oos, tab)
        mod = addestra_finale(s, h)
        if mod is None:
            att[f"prob_{h}"] = np.nan
            continue
        for n, m in mod.items():
            att[f"{n}_{h}"] = m.proba(att)
        att[f"prob_{h}"] = att[[f"{n}_{h}" for n in F.GRUPPI]].mean(axis=1)
        mappa = rendimento_atteso(oos, h)
        if mappa is not None:
            att[f"rend_atteso_{h}"] = np.interp(att[f"prob_{h}"], mappa["p"], mappa["r"])
    att["nome"] = att["netuid"].map(lambda n: ids.get(int(n), {}).get("nome", ""))
    att["github"] = att["netuid"].map(lambda n: ids.get(int(n), {}).get("github", ""))
    att["rischio"] = att["vol_30"] * np.sqrt(30)
    att["giorni_storia"] = s[s["giorno"] <= oggi].groupby("asset")["giorno"].transform("count").reindex(att.index)
    att["affidabilita_dati"] = np.select([att["giorni_storia"] >= 90, att["giorni_storia"] >= 45], ["alta", "media"], "bassa")
    an = anomalie(s, oggi)
    return s, oggi, att, valid, an, ids


def tabella(df, col, titolo):
    righe = "".join("<tr>" + "".join(f"<td>{html.escape(str(r[c]))}</td>" for c in col) + "</tr>" for _, r in df.iterrows())
    return f"<h2>{titolo}</h2><table><tr>{''.join(f'<th>{c}</th>' for c in col)}</tr>{righe}</table>"


def pct(x):
    return "" if pd.isna(x) else f"{x*100:+.1f}%"


def rapporto(s, oggi, att, valid, an, ids):
    v = att.copy()
    for h in ORIZZONTI:
        v[f"P{h}"] = v.get(f"prob_{h}", pd.Series(np.nan, index=v.index)).map(lambda x: "" if pd.isna(x) else f"{x*100:.0f}%")
        v[f"R{h}"] = v.get(f"rend_atteso_{h}", pd.Series(np.nan, index=v.index)).map(pct)
    v["A"] = v.get("A_accumulazione_30", np.nan).map(lambda x: "" if pd.isna(x) else f"{x*100:.0f}")
    v["B"] = v.get("B_fondamentali_30", np.nan).map(lambda x: "" if pd.isna(x) else f"{x*100:.0f}")
    v["C"] = v.get("C_breakout_7", np.nan).map(lambda x: "" if pd.isna(x) else f"{x*100:.0f}")
    v["prezzo"] = v["prezzo"].map(lambda x: f"{x:.5f}")
    v["mcap"] = v["mcap"].map(lambda x: f"{x:,.0f}")
    v["pool"] = v["pool"].map(lambda x: f"{x:,.0f}")
    v["rischio30"] = v["rischio"].map(pct)
    v["ret30"] = att["ret_30"].map(pct)
    cols = ["netuid", "nome", "prezzo", "mcap", "pool", "A", "B", "C", "P7", "P30", "P90", "R7", "R30", "R90", "rischio30", "ret30", "affidabilita_dati"]
    h = ["<html><head><meta charset='utf-8'><title>BSETD</title><style>body{font-family:sans-serif;margin:16px;background:#111;color:#ddd}"
         "table{border-collapse:collapse;font-size:13px;margin-bottom:20px}td,th{border:1px solid #444;padding:3px 6px}th{background:#222}"
         ".avviso{background:#402;padding:10px;border-radius:6px}</style></head><body>",
         f"<h1>BSETD – Bittensor Subnet Early Trend Detection</h1><p>Dati on-chain al {oggi.date()} | subnet nell'universo investibile (pool ≥ {M.POOL_MIN} TAO, ≥14 giorni dal lancio): {len(att)}</p>"]
    try:
        q = json.load(open("data/qualita.json"))
        r7, r30 = q.get("robustezza_7", {}), q.get("robustezza_30", {})
        h.append("<div class='avviso'><b>VERDETTO DELLA VALIDAZIONE (leggere prima delle classifiche)</b><ul>"
                 f"<li>7 giorni: il modello ordina le subnet meglio del caso (AUC giornaliera ~0,61) ma il rendimento delle prime 5 non batte la media "
                 f"(extra {r7.get('extra_rend_top5_vs_universo', 0)*100:+.1f}%, IC95 {[round(x*100,1) for x in r7.get('IC95', [0, 0])]}%). "
                 "Analisi per quintili: le subnet con probabilità alta hanno PIÙ rialzi forti ma anche PIÙ crolli (dal 2% al 9%): il modello riconosce la volatilità, non la direzione.</li>"
                 f"<li>30 giorni: extra delle prime 5 {r30.get('extra_rend_top5_vs_universo', 0)*100:+.1f}% con IC95 {[round(x*100,1) for x in r30.get('IC95', [0, 0])]}% (include lo zero), instabile tra trimestri; non migliore del momentum a 30 giorni.</li>"
                 "<li>90 giorni: storia insufficiente per una validazione (3 finestre di test).</li>"
                 "<li>Calibrazione: Brier pari o peggiore della frequenza di base: le probabilità NON sono affidabili come previsioni di direzione.</li>"
                 "<li>Conclusione: con i dati on-chain pubblici disponibili non c'è un vantaggio dimostrato nel prevedere i rialzi. Usare le classifiche come indicatori di volatilità/attenzione, non come segnali di acquisto.</li></ul></div>")
    except Exception:
        pass
    # validazione
    h.append("<h2>Validazione fuori campione (walk-forward, costi 1% inclusi)</h2>")
    for hh, (oos, tab) in valid.items():
        if tab is None:
            h.append(f"<p>Orizzonte {hh} giorni: dati insufficienti per una validazione.</p>"); continue
        t = tab.copy()
        h.append(f"<h3>{hh} giorni – {oos['giorno'].nunique()} giorni di test</h3>")
        cc = ["AUC", "Brier", "Brier_base", "Precision@5", "Precision@10", "rend_top5_TAO", "rend_top10_TAO", "rend_top5_USD", "falsi_segnali_top5", "strat_rend_totale", "strat_max_drawdown", "strat_sharpe"]
        t = t[[c for c in cc if c in t]].astype(float).round(3).reset_index().rename(columns={"index": "modello"}).fillna("")
        h.append(tabella(t, list(t.columns), ""))
    for hh in ORIZZONTI:
        if f"prob_{hh}" in att:
            top = v.loc[att[f"prob_{hh}"].sort_values(ascending=False).index].head(10)
            h.append(tabella(top, cols, f"TOP 10 – probabilità di sovraperformare TAO a {hh} giorni"))
    if "A_accumulazione_30" in att:
        h.append(tabella(v.loc[att["A_accumulazione_30"].sort_values(ascending=False).index].head(5), cols, "TOP 5 – accumulazione anticipata (modello A, 30g)"))
    if "B_fondamentali_30" in att:
        dep = att[att["ret_30"] < 0]
        h.append(tabella(v.loc[dep["B_fondamentali_30"].sort_values(ascending=False).index].head(5), cols, "TOP 5 – fondamentali in accelerazione con prezzo depresso (B, ret30<0)"))
    if "rend_atteso_30" in att:
        rr = att["rend_atteso_30"] / att["rischio"].replace(0, np.nan)
        h.append(tabella(v.loc[rr.sort_values(ascending=False).index].head(5), cols, "TOP 5 – rapporto rendimento atteso / rischio (30g)"))
    if len(an):
        a = an.copy(); a["nome"] = a["netuid"].map(lambda n: ids.get(int(n), {}).get("nome", ""))
        for c in ("z_flusso", "z_volume"): a[c] = a[c].round(1)
        a["ret_1"] = a["ret_1"].map(pct); a["pool"] = a["pool"].round(0)
        h.append(tabella(a[["netuid", "nome", "tipo", "z_flusso", "z_volume", "ret_1", "pool"]], ["netuid", "nome", "tipo", "z_flusso", "z_volume", "ret_1", "pool"], "Anomalie di oggi"))
    h.append(tabella(v.sort_values("netuid"), cols, "Classifica completa"))
    h.append("</body></html>")
    open("rapporto.html", "w").write("".join(h))


if __name__ == "__main__":
    out = esegui()
    rapporto(*out)
    s, oggi, att, valid, an, ids = out
    att.to_csv("data/classifica.csv", index=False)
    print("ok", oggi.date(), len(att))
