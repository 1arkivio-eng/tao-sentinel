"""Modelli A/B/C + ensemble, walk-forward con embargo, calibrazione, metriche e confronto con i benchmark."""
import json, sys, warnings
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score, brier_score_loss
import lightgbm as lgb
import features as F

warnings.filterwarnings("ignore")
COSTO = 0.01          # andata e ritorno: commissioni di swap + slippage su pool piccoli (stima prudente)
POOL_MIN = 300        # TAO nel pool: sotto è difficile entrare/uscire senza muovere il prezzo
PASSO = 14            # ogni quanti giorni si riaddestra (walk-forward)
TUTTE = sorted({c for v in F.GRUPPI.values() for c in v})


def universo(s):
    return s[(s["attiva"]) & (s["pool"] >= POOL_MIN) & (s["giorni_da_lancio"] >= 14)].copy()


def stimatore(tipo):
    if tipo == "lgb":
        return lgb.LGBMClassifier(n_estimators=200, learning_rate=0.03, num_leaves=15, min_child_samples=60,
                                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1)
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.3, max_iter=500))


class Calibrato:
    """Addestra sul 75% più vecchio della finestra, calibra (isotonica) sul 25% più recente, con embargo di h giorni."""
    def __init__(self, tipo, colonne, h):
        self.tipo, self.col, self.h = tipo, colonne, h

    def fit(self, d, y):
        giorni = d["giorno"]
        taglio = giorni.quantile(0.75)
        a = giorni <= taglio - pd.Timedelta(days=self.h)
        c = giorni > taglio
        if a.sum() < 300 or c.sum() < 100 or y[a].nunique() < 2:
            a, c = giorni <= taglio, giorni > taglio
        self.m = stimatore(self.tipo).fit(d.loc[a, self.col], y[a])
        self.iso = IsotonicRegression(out_of_bounds="clip").fit(self.m.predict_proba(d.loc[c, self.col])[:, 1], y[c])
        return self

    def proba(self, d):
        return self.iso.predict(self.m.predict_proba(d[self.col])[:, 1])


def walk_forward(s, h, tipo="lgb"):
    u = universo(s)
    u = u[u[f"y_{h}"].notna()]
    giorni = np.sort(u["giorno"].unique())
    inizio = giorni[0] + np.timedelta64(max(90, 3 * h), "D")
    out = []
    t = inizio
    while t <= giorni[-1]:
        tr = u[u["giorno"] <= t - np.timedelta64(h, "D")]     # etichette già note al giorno t (niente look-ahead)
        te = u[(u["giorno"] >= t) & (u["giorno"] < t + np.timedelta64(PASSO, "D"))]
        if len(te) and len(tr) > 500 and tr[f"y_{h}"].nunique() == 2:
            y = tr[f"y_{h}"]
            p = {}
            for nome, col in F.GRUPPI.items():
                p[nome] = Calibrato(tipo, col, h).fit(tr, y).proba(te)
            p["tutte"] = Calibrato(tipo, TUTTE, h).fit(tr, y).proba(te)
            r = te[["giorno", "netuid", "asset", f"y_{h}", f"fwd_{h}", f"fwd_usd_{h}", "ret_7", "ret_30", "pool"]].copy()
            for k, v in p.items():
                r[f"p_{k}"] = v
            r["p_ensemble"] = r[[f"p_{k}" for k in F.GRUPPI]].mean(axis=1)
            out.append(r)
        t = t + np.timedelta64(PASSO, "D")
    return pd.concat(out) if out else pd.DataFrame()


def metriche(oos, h, col):
    y, p = oos[f"y_{h}"], oos[col]
    prob = p.between(0, 1).all() and not col.startswith(("p_momentum", "p_casuale"))
    m = {"AUC": roc_auc_score(y, p.fillna(p.median())) if y.nunique() == 2 else np.nan,
         "Brier": brier_score_loss(y, p) if prob else np.nan,
         "Brier_base": brier_score_loss(y, np.full(len(y), y.mean())), "tasso_base": y.mean()}
    for k in (5, 10):
        top = oos.sort_values(col, ascending=False).groupby("giorno").head(k)
        m[f"Precision@{k}"] = top[f"y_{h}"].mean()
        m[f"rend_top{k}_TAO"] = top[f"fwd_{h}"].mean() - COSTO
        m[f"rend_top{k}_USD"] = top[f"fwd_usd_{h}"].mean() - COSTO
        m[f"falsi_segnali_top{k}"] = (top[f"fwd_{h}"] < 0).mean()
    m["Recall@10"] = oos.sort_values(col, ascending=False).groupby("giorno").head(10)[f"y_{h}"].sum() / max(y.sum(), 1)
    return m


def strategia(oos, h, col, k=5):
    """Portafoglio reale: ogni h giorni compra le prime k, equal weight, tiene h giorni (nessuna sovrapposizione)."""
    giorni = np.sort(oos["giorno"].unique())[::h]
    rend = []
    for g in giorni:
        top = oos[oos["giorno"] == g].sort_values(col, ascending=False).head(k)
        rend.append(top[f"fwd_{h}"].mean() - COSTO)
    r = pd.Series(rend).fillna(0)
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    sharpe = r.mean() / r.std() * np.sqrt(365 / h) if r.std() > 0 else np.nan
    return {"periodi": len(r), "rend_totale": eq.iloc[-1] - 1 if len(eq) else np.nan, "max_drawdown": dd, "sharpe": sharpe}


def valuta(s, h, tipo="lgb", seme=0):
    oos = walk_forward(s, h, tipo)
    if oos.empty:
        return None, None
    rng = np.random.default_rng(seme)
    oos["p_casuale"] = rng.random(len(oos))
    oos["p_momentum7"], oos["p_momentum30"] = oos["ret_7"], oos["ret_30"]
    righe = {}
    for col in ["p_A_accumulazione", "p_B_fondamentali", "p_C_breakout", "p_ensemble", "p_tutte", "p_momentum7", "p_momentum30", "p_casuale"]:
        righe[col.removeprefix("p_")] = {**metriche(oos, h, col), **{f"strat_{k}": v for k, v in strategia(oos, h, col).items()}}
    righe["universo_equal_weight"] = {"rend_top5_TAO": oos[f"fwd_{h}"].mean() - COSTO, "rend_top5_USD": oos[f"fwd_usd_{h}"].mean() - COSTO}
    righe["TAO_buy_hold"] = {"rend_top5_TAO": 0.0, "rend_top5_USD": None}
    return oos, pd.DataFrame(righe).T


if __name__ == "__main__":
    s = F.pannello()
    for h in [int(x) for x in (sys.argv[1:] or ["7"])]:
        oos, tab = valuta(s, h)
        print(f"\n=== ORIZZONTE {h} giorni | righe OOS {0 if oos is None else len(oos)} | giorni OOS {0 if oos is None else oos['giorno'].nunique()}")
        if tab is not None:
            print(tab[["AUC", "Brier", "Brier_base", "tasso_base", "Precision@5", "Precision@10", "rend_top5_TAO", "rend_top10_TAO", "strat_rend_totale", "strat_max_drawdown", "strat_sharpe"]].round(3).to_string())
