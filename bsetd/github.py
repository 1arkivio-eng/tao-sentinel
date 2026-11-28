"""Attività di sviluppo da GitHub: per ogni subnet, repo dichiarato nell'identità on-chain attuale.
Scarica solo la storia dei commit (git clone --bare --filter=blob:none): date e autori. Nessuna API a pagamento."""
import os, re, subprocess, json
import pandas as pd
from chain import prefisso, rpc, testa

IDENT = prefisso("SubnetIdentitiesV3")


def campi(b):
    out, i = [], 0
    while i < len(b) and len(out) < 8:
        m = b[i] & 3
        if m == 0: n, s = b[i] >> 2, 1
        elif m == 1: n, s = int.from_bytes(b[i:i + 2], "little") >> 2, 2
        elif m == 2: n, s = int.from_bytes(b[i:i + 4], "little") >> 2, 4
        else: break
        out.append(b[i + s:i + s + n].decode("utf-8", "replace").strip()); i += s + n
    return out


def identita():
    _, h = testa()
    chiavi = rpc("state_getKeysPaged", [IDENT, 1000, None, h])
    out = {}
    for i in range(0, len(chiavi), 200):
        for k, v in rpc("state_queryStorageAt", [chiavi[i:i + 200], h])[0]["changes"]:
            if v:
                f = campi(bytes.fromhex(v[2:]))
                out[int.from_bytes(bytes.fromhex(k[-4:]), "little")] = {
                    "nome": f[0] if f else "", "github": f[1] if len(f) > 1 else "", "sito": f[3] if len(f) > 3 else "",
                    "descrizione": f[5] if len(f) > 5 else ""}
    return out


def repo_da_url(u):
    m = re.search(r"github\.com/([^/\s]+)/([^/\s#?]+)", u or "")
    return (m.group(1), m.group(2).removesuffix(".git")) if m else None


def commit(owner, repo, base="data/git"):
    d = f"{base}/{owner}__{repo}"
    if not os.path.isdir(d):
        r = subprocess.run(["git", "clone", "-q", "--bare", "--filter=blob:none", f"https://github.com/{owner}/{repo}", d],
                           capture_output=True, text=True, timeout=180)
        if r.returncode:
            return None
    r = subprocess.run(["git", "-C", d, "log", "--all", "--format=%cs|%ae"], capture_output=True, text=True)
    return [l.split("|", 1) for l in r.stdout.splitlines() if "|" in l]


def main():
    ids = identita()
    json.dump(ids, open("data/identita.json", "w"), indent=1, ensure_ascii=False)
    righe = []
    for n, x in sorted(ids.items()):
        rp = repo_da_url(x["github"])
        if not rp:
            continue
        try:
            c = commit(*rp)
        except Exception:
            c = None
        print(n, rp, "commit:", None if c is None else len(c), flush=True)
        for data, autore in (c or []):
            righe.append({"netuid": n, "data": data, "autore": autore})
    pd.DataFrame(righe).to_csv("data/commit.csv", index=False)


if __name__ == "__main__":
    main()
