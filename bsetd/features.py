"""Costruzione del pannello giornaliero e degli indicatori. Solo informazione disponibile al giorno t (niente futuro).
Ogni registrazione di un netuid è un asset distinto (netuid riusati = subnet diverse): controllo del survivorship bias,
le subnet poi cancellate restano nel dataset fino all'ultimo giorno osservato."""
import json
import numpy as np, pandas as pd

RAO = 1e9
SOGLIE = {7: 0.05, 30: 0.15, 90: 0.30}  # sovraperformance vs TAO (rendimento dell'alpha in TAO)


def carica():
    s = pd.read_csv("data/storico.csv").drop_duplicates(["giorno", "netuid"])
    s["giorno"] = pd.to_datetime(s["giorno"])
    s = s.sort_values(["netuid", "giorno"])
    s["asset"] = s["netuid"].astype(str) + "_" + s["reg"].astype("Int64").astype(str)
    s["attiva"] = (s["subtoken"].fillna(0) == 1) & (s["alpha_in"] > 0) & (s["tao"] > 0)
    s["prezzo"] = np.where(s["attiva"], s["tao"] / s["alpha_in"].replace(0, np.nan), np.nan)
    s["pool"] = s["tao"] / RAO
    s["mcap"] = s["prezzo"] * s["alpha_out"] / RAO
    usd = pd.DataFrame(json.load(open("data/tao_usd.json"))["prices"], columns=["ts", "tao_usd"])
    usd["giorno"] = pd.to_datetime(usd["ts"], unit="ms").dt.normalize()
    s = s.merge(usd.groupby("giorno")["tao_usd"].last().reset_index(), on="giorno", how="left")
    s["tao_usd"] = s["tao_usd"].ffill()
    return s


def rsi(x, n):
    d = x.diff()
    su, giu = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + su / giu.replace(0, np.nan))


def per_asset(g):
    g = g.sort_values("giorno").copy()
    p = g["prezzo"]
    lp = np.log(p)
    for k in (1, 3, 7, 14, 30):
        g[f"ret_{k}"] = p / p.shift(k) - 1
    g["accel_7"] = g["ret_7"] - g["ret_7"].shift(7)
    g["accel_30"] = g["ret_30"] - g["ret_30"].shift(30)
    g["rsi_7"], g["rsi_14"] = rsi(p, 7), rsi(p, 14)
    e12, e26 = p.ewm(span=12, adjust=False).mean(), p.ewm(span=26, adjust=False).mean()
    macd = e12 - e26
    g["macd_n"] = macd / p
    g["macd_hist_n"] = (macd - macd.ewm(span=9, adjust=False).mean()) / p
    for k in (7, 14, 30, 50):
        g[f"p_ema_{k}"] = p / p.ewm(span=k, adjust=False).mean() - 1
    r1 = lp.diff()
    g["vol_14"], g["vol_30"] = r1.rolling(14).std(), r1.rolling(30).std()
    g["dd_90"] = p / p.rolling(90, min_periods=20).max() - 1
    g["da_min_90"] = p / p.rolling(90, min_periods=20).min() - 1
    vol_g = (g["volume"].diff() / RAO).clip(lower=0)
    g["volume_g"] = vol_g
    g["vol_mcap_7"] = vol_g.rolling(7).sum() / g["mcap"]
    g["vol_trend"] = vol_g.rolling(7).mean() / vol_g.rolling(30).mean() - 1
    g["liq_7"], g["liq_30"] = g["pool"] / g["pool"].shift(7) - 1, g["pool"] / g["pool"].shift(30) - 1
    # flusso netto di staking ≈ variazione della riserva TAO meno il TAO iniettato dalle emissioni (stima: valore per blocco x blocchi)
    blocchi = g["blocco"].diff()
    flusso = g["tao"].diff() / RAO - g["tao_em"].fillna(0) / RAO * blocchi
    g["flusso_g"] = flusso
    g["flusso_7"] = flusso.rolling(7).sum() / g["pool"]
    g["flusso_30"] = flusso.rolling(30).sum() / g["pool"]
    g["neuroni"] = g["n"]
    g["neuroni_30"] = g["n"] / g["n"].shift(30) - 1
    g["eta_giorni"] = (g["blocco"] - g["reg"]) * 12 / 86400
    g["giorni_da_lancio"] = (g["blocco"] - g["first_em"]) * 12 / 86400
    # divergenze (variabili candidate; il loro valore predittivo è verificato dal backtest, non assunto)
    g["div_flusso_prezzo"] = g["flusso_30"] - g["ret_30"]
    g["div_volume_prezzo"] = g["vol_trend"] - g["ret_7"].abs() * 5
    for h in SOGLIE:
        g[f"fwd_{h}"] = p.shift(-h) / p - 1
        usd = p * g["tao_usd"]
        g[f"fwd_usd_{h}"] = usd.shift(-h) / usd - 1
        # se l'asset sparisce prima di h giorni (cancellazione / riuso del netuid), l'etichetta resta vuota:
        # NON si assume nessun rimborso (dato non verificato); questi casi sono contati a parte nel rapporto di qualità
    return g


def emissioni(s):
    tot = s.groupby("giorno")["tao_em"].transform("sum")
    s["quota_em"] = s["tao_em"] / tot
    s = s.sort_values(["asset", "giorno"])
    s["quota_em_7"] = s.groupby("asset")["quota_em"].transform(lambda x: x / x.shift(7) - 1)
    s["quota_em_30"] = s.groupby("asset")["quota_em"].transform(lambda x: x / x.shift(30) - 1)
    return s


def github(s):
    try:
        c = pd.read_csv("data/commit.csv", parse_dates=["data"])
    except Exception:
        return s
    giorni = s["giorno"].drop_duplicates().sort_values()
    righe = []
    for n, g in c.groupby("netuid"):
        g = g.set_index("data").sort_index()
        for d in giorni:
            w30 = g.loc[d - pd.Timedelta(days=30):d]
            w60 = g.loc[d - pd.Timedelta(days=60):d - pd.Timedelta(days=30)]
            righe.append({"netuid": n, "giorno": d, "gh_commit_30": len(w30), "gh_autori_30": w30["autore"].nunique(),
                          "gh_accel": (len(w30) + 1) / (len(w60) + 1) - 1})
    gh = pd.DataFrame(righe)
    s = s.merge(gh, on=["netuid", "giorno"], how="left")
    # l'identità (e quindi il repo) è quella della registrazione ATTUALE: valida solo per l'ultimo asset di ogni netuid
    ultimo = s.groupby("netuid")["reg"].transform("max")
    for k in ("gh_commit_30", "gh_autori_30", "gh_accel"):
        s.loc[s["reg"] != ultimo, k] = np.nan
    return s


def pannello():
    s = carica()
    s = pd.concat([per_asset(g) for _, g in s.groupby("asset")], ignore_index=True)
    s = emissioni(s)
    s = github(s)
    # forza relativa vs mercato delle subnet (mediana trasversale)
    for k in (7, 30):
        s[f"rs_{k}"] = s[f"ret_{k}"] - s.groupby("giorno")[f"ret_{k}"].transform("median")
    for h, soglia in SOGLIE.items():
        f = s[f"fwd_{h}"]
        s[f"y_{h}"] = np.where(f.isna(), np.nan, (f > soglia).astype(float))
        s[f"classe_{h}"] = pd.cut(f, [-np.inf, -soglia, soglia, 2 * soglia, np.inf],
                                   labels=["sottoperformance", "neutrale", "moderata", "forte"])
    return s


GRUPPI = {
    "A_accumulazione": ["flusso_7", "flusso_30", "vol_mcap_7", "vol_trend", "liq_7", "liq_30", "div_flusso_prezzo",
                        "div_volume_prezzo", "ret_7", "ret_30", "vol_30", "dd_90", "pool"],
    "B_fondamentali": ["quota_em", "quota_em_7", "quota_em_30", "neuroni", "neuroni_30", "gh_commit_30", "gh_autori_30",
                       "gh_accel", "eta_giorni", "giorni_da_lancio", "ret_30", "pool"],
    "C_breakout": ["ret_1", "ret_3", "ret_7", "ret_14", "accel_7", "accel_30", "rsi_7", "rsi_14", "macd_n", "macd_hist_n",
                   "p_ema_7", "p_ema_14", "p_ema_30", "p_ema_50", "vol_14", "da_min_90", "rs_7", "rs_30"],
}
