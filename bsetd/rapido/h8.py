"""H8 – premio delle subnet piccole (ipotesi esterna: 'Common Risk Factors in Decentralized AI Subnets', 2026).
Fissata il 7-12-2026 PRIMA di qualsiasi dato prospettico. Universo: pool >= 300 TAO, >= 14 giorni dal lancio (stesso di H3).
Ogni giorno registra: le 5 subnet con capitalizzazione più bassa (H8_top5) e tutto il quintile più piccolo (H8_quintile),
con prezzo di riferimento (fotografia 00:00 UTC) e prezzo on-chain al momento dell'esecuzione. Solo lettura, registro solo in aggiunta.
Valutazione: stessi criteri e stesse date del forward test H3 (orizzonte principale 30 giorni, verdetto 28-3-2027)."""
import os, sys, datetime as dt
import pandas as pd
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(D)
sys.path.insert(0, R); sys.path.insert(0, os.path.join(R, "v21"))
os.chdir(R)
import features as F
from forward import prezzi_live

REG = os.path.join(D, "registro_h8.csv")


def main():
    oggi = dt.date.today().isoformat()
    if os.path.exists(REG) and (pd.read_csv(REG)["data"] == oggi).any():
        print("già fatto oggi"); return
    s = F.pannello()
    ultimo = s["giorno"].max()
    if ultimo.date().isoformat() != oggi:
        print(f"fotografia di oggi assente (ultima {ultimo.date()})"); return
    u = s[(s["giorno"] == ultimo) & s["attiva"] & (s["pool"] >= 300) & (s["giorni_da_lancio"] >= 14)].copy()
    u["rango_mcap"] = u["mcap"].rank(pct=True)
    blocco, live = prezzi_live()
    u = u.merge(live, on="netuid", how="left")
    u = u[u["reg_y"] == u["reg_x"]]
    ora = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    righe = []
    for strat, d in (("H8_top5", u.nsmallest(5, "mcap")), ("H8_quintile", u[u["rango_mcap"] <= 0.2]), ("universo", u)):
        for r in d.itertuples():
            righe.append({"data": oggi, "timestamp_utc": ora, "blocco_esecuzione": blocco, "strategia": strat, "netuid": r.netuid,
                          "registrazione": r.reg_x, "mcap": r.mcap, "pool": r.pool, "prezzo_riferimento": r.prezzo, "prezzo_esecuzione": r.prezzo_live})
    pd.DataFrame(righe).to_csv(REG, mode="a", header=not os.path.exists(REG), index=False)
    print(f"H8 {oggi}: top5 {list(u.nsmallest(5, 'mcap')['netuid'])}, quintile {int((u['rango_mcap'] <= 0.2).sum())} subnet")


if __name__ == "__main__":
    main()
