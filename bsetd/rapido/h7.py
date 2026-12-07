"""Avviso giornaliero H7 – 'regola del trader' dell'utente (fissata il 7-12-2026, nessun parametro ottimizzato dopo).
Condizioni (tutte): volumi 7g > +30% della media 30g; prezzo sopra EMA7 ed EMA30; MACD istogramma > 0; RSI14 tra 50 e 70;
flussi netti 7g > 0; partecipanti (SubnetworkN) 30g non in calo. Universo: pool >= 300 TAO, >= 14 giorni dal lancio.
Backtest (anno 2025-26, entrata il giorno dopo, costi 1%): +0,7% medio per operazione con stop -25% / metà a +50% / stop mobile -30% /
uscita a 30 giorni, contro -1,1% del casuale; il 63% delle operazioni chiude in perdita. NON è un vantaggio dimostrato: è un esperimento.
Solo lettura. Registro solo in aggiunta: rapido/registro_h7.csv."""
import os, sys, datetime as dt
import numpy as np, pandas as pd, requests
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(D)
sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, "v2"))
os.chdir(R)
import segnali as G

REG = os.path.join(D, "registro_h7.csv")
MAX_SEGNALI = 3


def main():
    oggi = dt.date.today().isoformat()
    try:
        reg = pd.read_csv(REG, parse_dates=["data"])
    except Exception:
        reg = pd.DataFrame(columns=["data", "netuid", "registrazione"])
    if (reg["data"].astype(str).str[:10] == oggi).any():
        print("già fatto oggi"); return
    s, _ = G.pannello2()
    ultimo = s["giorno"].max()
    if ultimo.date().isoformat() != oggi:
        print(f"fotografia di oggi assente (ultima {ultimo.date()})"); return
    u = s[(s["giorno"] == ultimo) & s["attiva"] & (s["pool"] >= 300) & (s["giorni_da_lancio"] >= 14)].copy()
    c = (u["vol_trend"] > 0.3) & (u["p_ema_7"] > 0) & (u["p_ema_30"] > 0) & u["rsi_14"].between(50, 70) \
        & (u["flusso_7"] > 0) & (u["neuroni_30"] >= 0) & (u["macd_hist_n"] > 0)
    cand = u[c].copy()
    # niente segnali ripetuti sulla stessa subnet entro 30 giorni
    if len(reg):
        recenti = reg[reg["data"] > pd.Timestamp(oggi) - pd.Timedelta(days=30)]
        chiavi = set(zip(recenti["netuid"].astype(int), recenti["registrazione"].astype(int)))
        cand = cand[[(int(n), int(r)) not in chiavi for n, r in zip(cand["netuid"], cand["reg"])]]
    cand = cand.sort_values("flusso_7", ascending=False).head(MAX_SEGNALI)
    import json
    ids = {}
    try:
        ids = {int(k): v for k, v in json.load(open("data/identita.json")).items()}
    except Exception:
        pass
    righe = []
    for r in cand.itertuples():
        p = r.prezzo
        righe.append({"data": oggi, "netuid": int(r.netuid), "registrazione": int(r.reg), "nome": ids.get(int(r.netuid), {}).get("nome", ""),
                      "prezzo_riferimento": p, "stop": p * 0.75, "meta_a": p * 1.5, "pool": r.pool, "flusso_7": r.flusso_7,
                      "rsi_14": r.rsi_14, "vol_trend": r.vol_trend, "ret_30": r.ret_30})
    if righe:
        pd.DataFrame(righe).to_csv(REG, mode="a", header=not os.path.exists(REG), index=False)
    else:
        pd.DataFrame(columns=["data", "netuid", "registrazione"]).to_csv(REG, mode="a", header=not os.path.exists(REG), index=False) if not os.path.exists(REG) else None
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    print(f"H7 {oggi}: {len(righe)} segnali", [(x['netuid'], x['nome']) for x in righe])
    if topic and righe:
        testo = "; ".join(f"SN{x['netuid']} {x['nome'][:12]} a {x['prezzo_riferimento']:.5f}: 0,05-0,10 TAO, stop {x['stop']:.5f}, metà a {x['meta_a']:.5f}, esci entro 30g"
                          for x in righe)
        requests.post(f"https://ntfy.sh/{topic}", data=f"H7 (sperimentale, non dimostrato): {testo}".encode(),
                      headers={"Title": f"H7 segnali {oggi}", "Priority": "default", "Tags": "chart_with_upwards_trend"}, timeout=30)


if __name__ == "__main__":
    main()
