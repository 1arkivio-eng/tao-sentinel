"""Lettura on-chain di Bittensor via JSON-RPC (solo lettura). Nodo archivio pubblico Opentensor."""
import json, time, random, requests, xxhash

ARCHIVIO = "https://archive.chain.opentensor.ai"
NODI_STORICI = ["https://bittensor-finney.api.onfinality.io/public", ARCHIVIO]
_s = requests.Session()


def rpc(metodo, params, url=ARCHIVIO, tentativi=8):
    for i in range(tentativi):
        try:
            r = _s.post(url, json={"id": 1, "jsonrpc": "2.0", "method": metodo, "params": params}, timeout=90)
            j = r.json()
            if "error" in j:
                raise RuntimeError(j["error"])
            return j["result"]
        except Exception as e:
            if i == tentativi - 1:
                raise
            time.sleep(min(30, 2 ** i) + random.random())


def tx128(s):
    b = s.encode()
    return xxhash.xxh64(b, seed=0).intdigest().to_bytes(8, "little").hex() + xxhash.xxh64(b, seed=1).intdigest().to_bytes(8, "little").hex()


def prefisso(voce, pallet="SubtensorModule"):
    return "0x" + tx128(pallet) + tx128(voce)


def chiave(voce, netuid):  # mappe per netuid con hasher Identity: chiave = prefisso + u16 LE
    return prefisso(voce) + netuid.to_bytes(2, "little").hex()


def le(h, signed=False):
    return None if h is None else int.from_bytes(bytes.fromhex(h[2:]), "little", signed=signed)


def hash_blocco(n):
    return rpc("chain_getBlockHash", [n])


def testa():
    h = rpc("chain_getFinalizedHead", [])
    return int(rpc("chain_getHeader", [h])["number"], 16), h


def leggi(voci, netuids, h):
    """voci: dict nome->voce storage. Ritorna {netuid: {nome: int|None}} al blocco h."""
    chiavi = [(n, k, chiave(v, n)) for n in netuids for k, v in voci.items()]
    out = {n: {} for n in netuids}
    for i in range(0, len(chiavi), 400):
        lotto = chiavi[i:i + 400]
        res, errore = None, None
        for url in NODI_STORICI:
            try:
                res = rpc("state_queryStorageAt", [[c for _, _, c in lotto], h], url=url, tentativi=4)
                break
            except Exception as e:
                errore = e
        if res is None:
            raise errore
        val = dict(res[0]["changes"]) if res else {}
        for n, k, c in lotto:
            out[n][k] = le(val.get(c))
    return out
