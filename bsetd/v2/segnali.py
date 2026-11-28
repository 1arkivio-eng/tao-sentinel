"""BSETD 2.0 – segnali sperimentali definiti A PRIORI (prima di guardare i risultati), senza parametri ottimizzati.
Usa il pannello di BSETD 1.0 in sola lettura (features.pannello): database e modelli originali non vengono toccati.
Tutti i calcoli al giorno t usano solo dati <= t."""
import sys, numpy as np, pandas as pd
import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import features as F

POOL_MIN = 300


def regimi(s):
    """Regime del mercato TAO (prezzo in USD) e del mercato delle subnet (indice equal-weight in TAO). Solo passato."""
    t = s.groupby("giorno")["tao_usd"].first().sort_index().ffill()
    r = pd.DataFrame(index=t.index)
    r["tao_ret30"] = t / t.shift(30) - 1
    lr = np.log(t).diff()
    r["tao_vol30"] = lr.rolling(30).std() * np.sqrt(365)
    soglia_vol = r["tao_vol30"].expanding(min_periods=60).quantile(0.75)   # percentile solo sul passato
    r["regime_tao"] = np.select([r["tao_vol30"] > soglia_vol, r["tao_ret30"] > 0.10, r["tao_ret30"] < -0.10],
                                ["alta_volatilita", "rialzista", "ribassista"], "laterale")
    r.loc[r["tao_ret30"].isna(), "regime_tao"] = np.nan
    u = s[s["attiva"] & (s["pool"] >= POOL_MIN)]
    idx = (1 + u.groupby("giorno")["ret_1"].median().fillna(0)).cumprod()
    r["subnet_ret30"] = idx / idx.shift(30) - 1
    r["regime_subnet"] = np.select([r["subnet_ret30"] > 0.05, r["subnet_ret30"] < -0.05], ["subnet_su", "subnet_giu"], "subnet_piatte")
    r.loc[r["subnet_ret30"].isna(), "regime_subnet"] = np.nan
    r["mercato_ret1"] = u.groupby("giorno")["ret_1"].median()
    return r.reset_index()


def per_asset(g, mercato):
    g = g.sort_values("giorno").copy()
    p = g["prezzo"]
    r1 = p.pct_change()
    m = g["giorno"].map(mercato)
    # 1) FORZA RELATIVA: resistenza nei ribassi e recupero nei rialzi del mercato delle subnet (ultimi 30 giorni)
    giu, su = m < 0, m > 0
    ex = r1 - m
    g["resistenza_30"] = ex.where(giu).rolling(30, min_periods=8).mean()
    g["recupero_30"] = ex.where(su).rolling(30, min_periods=8).mean()
    g["ret_14"] = p / p.shift(14) - 1
    g["persistenza_rs"] = (ex.rolling(7).sum() > 0).astype(float).rolling(30, min_periods=15).mean()
    g["volume_rel"] = g["volume_g"].rolling(7).mean() / g["volume_g"].rolling(60, min_periods=20).mean()
    # 2) COMPRESSIONE DI VOLATILITÀ
    lr = np.log(p).diff()
    g["vol_rapporto"] = lr.rolling(14).std() / lr.rolling(90, min_periods=45).std()
    ma, sd = p.rolling(20).mean(), p.rolling(20).std()
    g["bollinger_ampiezza"] = 4 * sd / ma
    g["bollinger_pct"] = g["bollinger_ampiezza"].rolling(120, min_periods=60).rank(pct=True)
    g["atr_rel"] = lr.abs().rolling(14).mean() / lr.abs().rolling(90, min_periods=45).mean()
    g["escursione_14"] = p.rolling(14).max() / p.rolling(14).min() - 1
    # 3) CAMBIAMENTI STRUTTURALI sui flussi netti normalizzati (CUSUM a due lati + BOCPD semplificato)
    f = (g["flusso_g"] / g["pool"]).replace([np.inf, -np.inf], np.nan)
    mu = f.rolling(60, min_periods=30).mean().shift(1)
    sg = f.rolling(60, min_periods=30).std().shift(1)
    z = ((f - mu) / sg).clip(-5, 5).fillna(0)
    cp, cn, piu, meno = 0.0, 0.0, [], []
    for v in z.values:  # k=0.5, reset a soglia 5 (valori standard da manuale, non ottimizzati)
        cp, cn = max(0, cp + v - 0.5), max(0, cn - v - 0.5)
        piu.append(cp); meno.append(cn)
        if cp > 5: cp = 0
        if cn > 5: cn = 0
    g["cusum_pos"], g["cusum_neg"] = piu, meno
    g["cusum_allarme_14"] = (pd.Series(piu, index=g.index) > 5).astype(float).rolling(14, min_periods=1).max()
    g["bocpd_salto_14"] = bocpd(z.values)
    g["shift_flussi"] = (f.rolling(14).mean() - f.rolling(60, min_periods=30).mean().shift(14)) / f.rolling(60, min_periods=30).std().shift(14)
    g["shift_emissioni"] = g["quota_em"].rolling(7).mean() / g["quota_em"].rolling(30).mean().shift(7) - 1
    g["shift_neuroni"] = g["n"] / g["n"].shift(14) - 1
    return g


def bocpd(x, hazard=1 / 60, rmax=90):
    """Bayesian Online Change Point Detection (Adams & MacKay) con media ignota e varianza unitaria (serie già standardizzata).
    Restituisce, per ogni giorno, la probabilità che sia avvenuto un cambiamento negli ultimi 14 giorni con media nuova > 0."""
    n = len(x)
    R = np.zeros(rmax + 1); R[0] = 1.0
    mu0, k0 = 0.0, 1.0
    mus, ks = np.array([mu0]), np.array([k0])
    out = np.zeros(n)
    for t in range(n):
        pv = 1 + 1 / ks
        pred = np.exp(-(x[t] - mus) ** 2 / (2 * pv)) / np.sqrt(2 * np.pi * pv)
        L = len(mus)
        growth = R[:L] * pred * (1 - hazard)
        cpm = (R[:L] * pred * hazard).sum()
        newR = np.zeros(rmax + 1)
        newR[0] = cpm
        newR[1:min(L, rmax) + 1] = growth[:min(L, rmax)]
        newR /= newR.sum() if newR.sum() > 0 else 1
        R = newR
        mus = np.concatenate([[mu0], (ks * mus + x[t]) / (ks + 1)])[:rmax + 1]
        ks = np.concatenate([[k0], ks + 1])[:rmax + 1]
        L2 = len(mus)
        out[t] = (R[1:min(15, L2)] * (mus[1:min(15, L2)] > 0.3)).sum()   # run corto (cambiamento recente) e media alta
    return out


def pannello2():
    s = F.pannello()
    reg = regimi(s)
    merc = reg.set_index("giorno")["mercato_ret1"]
    s = pd.concat([per_asset(g, merc) for _, g in s.groupby("asset")], ignore_index=True)
    s = s.merge(reg[["giorno", "regime_tao", "regime_subnet"]], on="giorno", how="left")
    # rendimenti con esecuzione il giorno DOPO il segnale (controllo di robustezza sul momento di disponibilità del dato)
    s = s.sort_values(["asset", "giorno"])
    for h in (7, 30, 90):
        s[f"fwd_lag_{h}"] = s.groupby("asset")["prezzo"].transform(lambda p: p.shift(-1 - h) / p.shift(-1) - 1)
    return s, reg


def rango(s, col, alto=True):
    return s.groupby("giorno")[col].rank(pct=True, ascending=alto)


def punteggi(s):
    """Famiglia FISSA di 5 ipotesi (+ benchmark). Pesi uguali, nessun parametro stimato sui risultati."""
    S = {}
    def media(cols, minimo=0.6):
        d = pd.concat([rango(s, c, a) for c, a in cols], axis=1)
        return d.mean(axis=1).where(d.notna().mean(axis=1) >= minimo)
    S["H1_forza_relativa"] = media([("rs_7", True), ("ret_14", True), ("rs_30", True), ("persistenza_rs", True),
                                    ("resistenza_30", True), ("recupero_30", True), ("volume_rel", True), ("liq_30", True)])
    # compressione: volatilità bassa rispetto alla propria storia + forza relativa positiva + flussi non negativi (filtro direzionale)
    S["H2_compressione"] = media([("vol_rapporto", False), ("bollinger_pct", False), ("atr_rel", False), ("rs_30", True), ("flusso_30", True)])
    S["H3_cusum_flussi"] = (s["cusum_allarme_14"].fillna(0) + rango(s, "cusum_pos").fillna(0.5) + rango(s, "shift_flussi").fillna(0.5)) / 3 \
        - 0.5 * (s["ret_14"] > 0.5).astype(float)          # esclude chi è già esploso (non inseguire)
    S["H4_bocpd_flussi"] = rango(s, "bocpd_salto_14").fillna(0.5) * 0.5 + rango(s, "shift_flussi").fillna(0.5) * 0.25 + rango(s, "shift_neuroni").fillna(0.5) * 0.25
    S["H5_combinato"] = pd.concat([S[k].groupby(s["giorno"]).rank(pct=True) for k in list(S)], axis=1).mean(axis=1)
    S["B_momentum7"] = s["ret_7"]
    S["B_momentum30"] = s["ret_30"]
    S["B_casuale"] = pd.Series(np.random.default_rng(42).random(len(s)), index=s.index)
    return pd.DataFrame(S, index=s.index)
