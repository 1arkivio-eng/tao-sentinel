"""BSETD 2.0 – classifiche descrittive del giorno (NON segnali di acquisto) e rapporto di confronto 1.0 vs 2.0."""
import os, sys, json, html
import numpy as np, pandas as pd
_D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, _D); sys.path.insert(0, os.path.dirname(_D))
import segnali as G

os.chdir(os.path.dirname(_D))


def tab(df, titolo, nota=""):
    c = list(df.columns)
    r = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>" for row in df.itertuples(index=False))
    return f"<h2>{titolo}</h2>{f'<p>{nota}</p>' if nota else ''}<table><tr>{''.join(f'<th>{x}</th>' for x in c)}</tr>{r}</table>"


def f(x, p=1):
    return "" if pd.isna(x) else f"{x*100:+.{p}f}%"


def main():
    s, reg = G.pannello2()
    P = G.punteggi(s)
    s = s.join(P)
    oggi = s["giorno"].max()
    ids = {int(k): v for k, v in json.load(open("data/identita.json")).items()}
    u = s[(s["giorno"] == oggi) & s["attiva"] & (s["pool"] >= G.POOL_MIN) & (s["giorni_da_lancio"] >= 14)].copy()
    u["nome"] = u["netuid"].map(lambda n: ids.get(int(n), {}).get("nome", ""))
    base = lambda d: pd.DataFrame({"netuid": d["netuid"].astype(int), "nome": d["nome"], "prezzo": d["prezzo"].map(lambda x: f"{x:.5f}"),
                                   "pool": d["pool"].round(0).astype(int), "ret7": d["ret_7"].map(f), "ret30": d["ret_30"].map(f)})
    top_rs = u.sort_values("H1_forza_relativa", ascending=False).head(10)
    t1 = base(top_rs).assign(rs7=top_rs["rs_7"].map(f), rs30=top_rs["rs_30"].map(f), persistenza=top_rs["persistenza_rs"].map(lambda x: "" if pd.isna(x) else f"{x*100:.0f}%"),
                             resistenza=top_rs["resistenza_30"].map(lambda x: f(x, 2)), recupero=top_rs["recupero_30"].map(lambda x: f(x, 2)))
    top_c = u.sort_values("H2_compressione", ascending=False).head(10)
    t2 = base(top_c).assign(vol14_su_vol90=top_c["vol_rapporto"].round(2), bollinger_percentile=top_c["bollinger_pct"].round(2),
                            rs30=top_c["rs_30"].map(f), flussi30=top_c["flusso_30"].map(f))
    cand = u[((u["cusum_allarme_14"] > 0) | (u["bocpd_salto_14"] > 0.3)) & (u["shift_flussi"] > 0) & (u["flusso_30"] > 0)]
    top_cp = cand.sort_values("H3_cusum_flussi", ascending=False).head(10)
    t3 = base(top_cp).assign(cusum=top_cp["cusum_pos"].round(1), bocpd=top_cp["bocpd_salto_14"].round(2), shift_flussi=top_cp["shift_flussi"].round(2),
                             flussi30=top_cp["flusso_30"].map(f))
    R = {h: pd.read_csv(f"v2/risultati_{h}.csv", index_col=0) for h in (7, 30, 90) if os.path.exists(f"v2/risultati_{h}.csv")}
    M = pd.read_csv("v2/test_multipli.csv", index_col=0) if os.path.exists("v2/test_multipli.csv") else None
    H = ["<html><head><meta charset='utf-8'><title>BSETD 2.0</title><style>body{font-family:sans-serif;margin:16px;background:#111;color:#ddd}"
         "table{border-collapse:collapse;font-size:13px;margin-bottom:18px}td,th{border:1px solid #444;padding:3px 6px}th{background:#222}"
         ".v{background:#402;padding:10px;border-radius:6px}</style></head><body>",
         f"<h1>BSETD 2.0 – ricerca di un vantaggio predittivo</h1><p>Dati al {oggi.date()}. Le classifiche sono DESCRITTIVE: nessuna ipotesi ha superato la correzione per test multipli, quindi non sono segnali di acquisto.</p>"]
    H.append("<div class='v'><b>Verdetto</b><ul>"
             "<li>Nessun modello 2.0 supera la media delle subnet e il momentum a 30 giorni dopo la correzione di Holm per 15 test (p corretti ≥ 0,53).</li>"
             "<li>Candidato più coerente: H3 (cambiamento strutturale dei flussi, CUSUM): extra +1,0% a 7 giorni e +3,7% a 30 giorni, positivo in tutti i regimi TAO, 4 trimestri su 5, regge senza la subnet più favorevole, con esecuzione il giorno dopo e con l'ipotesi di −50% per le subnet cancellate. Ma p non corretto ≈ 0,04, corretto ≈ 0,53; calibrazione peggiore della frequenza di base. Da verificare in prospettiva (forward test), non da usare.</li>"
             "<li>Regimi: nessun regime mostra una prevedibilità chiaramente maggiore; i risultati in 'alta volatilità' poggiano su 19 giorni e non sono affidabili.</li>"
             "<li>90 giorni: circa 3-4 periodi indipendenti nell'anno: campione insufficiente, nessuna conclusione.</li></ul></div>")
    cc = ["giorni", "IC_medio", "top5_netto_vs_TAO", "extra_vs_universo", "IC95_basso", "IC95_alto", "p_valore", "vs_momentum30", "falsi_segnali",
          "crolli_oltre_20pct", "brier_skill", "trimestri_positivi", "lag1_extra_vs_universo", "dereg50_extra_vs_universo"]
    for h, t in R.items():
        t = t[[c for c in cc if c in t]].copy()
        for c in t.columns:
            if c not in ("giorni", "trimestri_positivi"):
                t[c] = pd.to_numeric(t[c], errors="coerce").round(3)
        H.append(tab(t.reset_index().rename(columns={"index": "modello"}).fillna(""), f"Confronto 1.0 (V1_ensemble) vs 2.0 – orizzonte {h} giorni"))
        rg = R[h][[c for c in R[h].columns if c.startswith("regime")]].apply(pd.to_numeric, errors="coerce").round(3)
        H.append(tab(rg.reset_index().rename(columns={"index": "modello"}).fillna(""), f"Extra rendimento vs media delle subnet per regime – {h} giorni"))
    if M is not None:
        H.append(tab(M.round(3).reset_index().rename(columns={"index": "ipotesi"}), "Test multipli – p unilaterali da bootstrap a blocchi e correzione di Holm"))
    H.append(tab(t1, "TOP 10 per forza relativa (H1)"))
    H.append(tab(t2, "TOP 10 in compressione di volatilità con filtro direzionale (H2)", "La compressione indica un possibile movimento, non la sua direzione."))
    H.append(tab(t3, "TOP 10 con cambiamento strutturale positivo dei flussi (H3/H4)", "Allarme CUSUM negli ultimi 14 giorni o probabilità BOCPD > 0,3."))
    H.append("</body></html>")
    open("v2/rapporto2.html", "w").write("".join(H))
    for nome, t in (("forza_relativa", t1), ("compressione", t2), ("cambiamento_strutturale", t3)):
        t.to_csv(f"v2/top10_{nome}.csv", index=False)
    print(t1.to_string(index=False)); print(t2.to_string(index=False)); print(t3.to_string(index=False))


if __name__ == "__main__":
    main()
