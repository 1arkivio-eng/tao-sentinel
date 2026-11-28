"""Database storico: una fotografia on-chain al giorno per ogni netuid (blocco più vicino alle 00:00 UTC).
Fonte unica: nodo archivio Bittensor. Nessun dato inventato: le voci mancanti restano vuote."""
import sys, json, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
from chain import testa, hash_blocco, leggi, rpc

VOCI = {"tao": "SubnetTAO", "alpha_in": "SubnetAlphaIn", "alpha_out": "SubnetAlphaOut", "volume": "SubnetVolume",
        "tao_em": "SubnetTaoInEmission", "alpha_in_em": "SubnetAlphaInEmission", "reg": "NetworkRegisteredAt",
        "n": "SubnetworkN", "first_em": "FirstEmissionBlockNumber", "subtoken": "SubtokenEnabled"}
GIORNO = 7200
NETUIDS = list(range(1, 129))
OUT = "data/storico.csv"


def ts_blocco(h):
    # Timestamp.Now (u64, millisecondi) allo stato del blocco
    from chain import tx128, le
    return le(rpc("state_getStorage", ["0x" + tx128("Timestamp") + tx128("Now"), h])) / 1000


def una(giorno, b):
    h = hash_blocco(b)
    d = leggi(VOCI, NETUIDS, h)
    righe = []
    for n, v in d.items():
        if v.get("reg") is None:
            continue
        righe.append({"giorno": giorno, "blocco": b, "netuid": n, **v})
    return righe


def main(giorni=365):
    b0, h0 = testa()
    t0 = ts_blocco(h0)
    oggi = dt.datetime.fromtimestamp(t0, dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    piano = []
    for i in range(giorni):
        g = oggi - dt.timedelta(days=i)
        b = b0 - int((t0 - g.timestamp()) / 12)
        piano.append((g.date().isoformat(), b))
    try:
        gia = set(pd.read_csv(OUT)["giorno"])
    except Exception:
        gia = set()
    piano = [p for p in piano if p[0] not in gia]
    print(f"blocco attuale {b0}, giorni da scaricare {len(piano)}", flush=True)
    with ThreadPoolExecutor(2) as ex:
        fatti = 0
        for righe in ex.map(lambda p: una(*p), piano):
            if righe:
                pd.DataFrame(righe).to_csv(OUT, mode="a", header=not gia and fatti == 0, index=False)
            fatti += 1
            if fatti % 20 == 0:
                print(f"{fatti}/{len(piano)}", flush=True)
    print("fatto", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 365)
