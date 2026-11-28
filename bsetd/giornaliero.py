"""Aggiornamento quotidiano: nuovi giorni on-chain, prezzo TAO/USD, GitHub (una volta a settimana), classifica, rapporto, notifica."""
import os, json, datetime as dt, subprocess, requests
import pandas as pd
import raccolta, classifica

raccolta.main(int(os.environ.get("GIORNI", "400")))
r = requests.get("https://api.coingecko.com/api/v3/coins/bittensor/market_chart",
                 params={"vs_currency": "usd", "days": 400, "interval": "daily"}, timeout=60)
if r.ok and r.json().get("prices"):
    open("data/tao_usd.json", "w").write(r.text)
if dt.date.today().weekday() == 0 or not os.path.exists("data/commit.csv"):
    subprocess.run(["python", "github.py"], check=False)
out = classifica.esegui()
classifica.rapporto(*out)
s, oggi, att, valid, an, ids = out
att.to_csv("data/classifica.csv", index=False)
topic = os.environ.get("NTFY_TOPIC", "").strip()
if topic:
    top = att.sort_values("prob_30", ascending=False).head(5)
    righe = "; ".join(f"SN{int(r.netuid)} {r.nome[:12]} {r.prob_30*100:.0f}%" for r in top.itertuples())
    link = os.environ.get("LINK_RAPPORTO", "")
    requests.post(f"https://ntfy.sh/{topic}", data=f"BSETD {oggi.date()} – top 30g: {righe}. {len(an)} anomalie.".encode(),
                  headers={"Title": "BSETD classifica", "Priority": "low", **({"Click": link} if link else {})}, timeout=30)
