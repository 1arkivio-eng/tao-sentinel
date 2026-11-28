"""BSETD 2.1 – registrazione quotidiana del forward test H3 (algoritmo congelato). File solo in aggiunta + catena di hash."""
import os, sys, json, hashlib, datetime as dt
import numpy as np, pandas as pd, requests
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(D)
sys.path.insert(0, os.path.join(D, "congelato")); sys.path.insert(0, R)
os.chdir(R)
F = os.path.join(D, "forward")
K5, K10 = 5, 10


def verifica_congelamento():
    for riga in open(os.path.join(D, "congelato", "HASH.txt")):
        h, nome = riga.split()
        if hashlib.sha256(open(os.path.join(D, "congelato", nome), "rb").read()).hexdigest() != h:
            sys.exit(f"STOP: {nome} è stato modificato dopo il congelamento. Forward test non eseguito.")


def prezzi_live():
    """Prezzo on-chain (SubnetTAO/SubnetAlphaIn) di tutte le subnet in questo momento, dal nodo pubblico (testa della catena)."""
    from chain import rpc, chiave, le
    url = "https://entrypoint-finney.opentensor.ai"
    h = rpc("chain_getFinalizedHead", [], url=url)
    num = int(rpc("chain_getHeader", [h], url=url)["number"], 16)
    ch = [(n, k, chiave(v, n)) for n in range(1, 129) for k, v in (("tao", "SubnetTAO"), ("alpha", "SubnetAlphaIn"), ("reg", "NetworkRegisteredAt"))]
    val = {}
    for i in range(0, len(ch), 200):
        val.update(dict(rpc("state_queryStorageAt", [[c for *_, c in ch[i:i + 200]], h], url=url)[0]["changes"]))
    out = []
    for n in range(1, 129):
        s = n.to_bytes(2, "little").hex()
        t, a, r = (le(val.get(chiave(v, n))) for v in ("SubnetTAO", "SubnetAlphaIn", "NetworkRegisteredAt"))
        if r is not None:
            out.append({"netuid": n, "reg": r, "prezzo_live": t / a if t and a else np.nan, "pool_live": (t or 0) / 1e9})
    return num, pd.DataFrame(out)


def aggiungi(nome, df):
    p = os.path.join(F, nome)
    df.to_csv(p, mode="a", header=not os.path.exists(p), index=False)


def main():
    verifica_congelamento()
    import segnali_c as G
    ora = dt.datetime.now(dt.timezone.utc)
    oggi = ora.date().isoformat()
    try:
        fatti = set(pd.read_csv(os.path.join(F, "segnali.csv"))["data_segnale"])
    except Exception:
        fatti = set()
    if oggi in fatti:
        print("già registrato oggi"); return
    s, reg = G.pannello2()
    P = G.punteggi(s)
    ultimo = s["giorno"].max()
    if ultimo.date().isoformat() != oggi:
        print(f"fotografia di oggi non disponibile (ultima {ultimo.date()}): nessun segnale registrato"); return
    x = s.join(P)
    u = x[(x["giorno"] == ultimo) & x["attiva"] & (x["pool"] >= G.POOL_MIN) & (x["giorni_da_lancio"] >= 14) & x["H3_cusum_flussi"].notna()].copy()
    blocco, live = prezzi_live()
    u = u.merge(live, on="netuid", how="left")
    u = u[u["reg_y"] == u["reg_x"]] if "reg_y" in u else u
    tao_usd = tao_eur = None
    try:
        q = requests.get("https://api.coingecko.com/api/v3/simple/price", params={"ids": "bittensor", "vs_currencies": "usd,eur"}, timeout=30).json()["bittensor"]
        tao_usd, tao_eur = q.get("usd"), q.get("eur")
    except Exception:
        pass
    rng = np.random.default_rng(int(hashlib.sha256(oggi.encode()).hexdigest()[:8], 16))
    u["casuale"] = rng.random(len(u))
    sel = {"H3_top5": u.nlargest(K5, "H3_cusum_flussi"), "H3_top10": u.nlargest(K10, "H3_cusum_flussi"),
           "momentum30_top5": u.nlargest(K5, "B_momentum30"), "casuale_top5": u.nlargest(K5, "casuale")}
    righe = []
    for strat, d in sel.items():
        for i, r in enumerate(d.itertuples(), 1):
            righe.append({"data_segnale": oggi, "timestamp_utc": ora.isoformat(timespec="seconds"), "blocco_esecuzione": blocco,
                          "strategia": strat, "rango": i, "netuid": r.netuid, "registrazione": r.reg_x,
                          "prezzo_riferimento": r.prezzo, "prezzo_esecuzione": r.prezzo_live, "punteggio_H3": r.H3_cusum_flussi,
                          "cusum_pos": r.cusum_pos, "cusum_allarme_14": r.cusum_allarme_14, "shift_flussi": r.shift_flussi,
                          "flusso_30": r.flusso_30, "pool": r.pool, "ret_30": r.ret_30, "regime_tao": r.regime_tao})
    seg = pd.DataFrame(righe)
    uni = pd.DataFrame({"data_segnale": oggi, "netuid": u["netuid"], "registrazione": u["reg_x"], "prezzo_riferimento": u["prezzo"],
                        "prezzo_esecuzione": u["prezzo_live"], "pool": u["pool"], "regime_tao": u["regime_tao"]})
    live2 = live.assign(data=oggi, timestamp_utc=ora.isoformat(timespec="seconds"), blocco=blocco, tao_usd=tao_usd, tao_eur=tao_eur)
    aggiungi("segnali.csv", seg); aggiungi("universo.csv", uni); aggiungi("prezzi_live.csv", live2)
    # catena di hash: ogni riga sigilla i dati del giorno e la riga precedente (qualunque modifica successiva diventa visibile)
    prec = "0" * 64
    p = os.path.join(F, "registro_hash.txt")
    if os.path.exists(p):
        prec = open(p).read().strip().splitlines()[-1].split()[-1]
    impronta = hashlib.sha256((prec + seg.to_csv(index=False) + uni.to_csv(index=False) + live2.to_csv(index=False)).encode()).hexdigest()
    open(p, "a").write(f"{oggi} {len(seg)} {len(uni)} {impronta}\n")
    print(f"registrato {oggi}: {len(seg)} segnali, universo {len(uni)}, blocco {blocco}")


if __name__ == "__main__":
    main()
