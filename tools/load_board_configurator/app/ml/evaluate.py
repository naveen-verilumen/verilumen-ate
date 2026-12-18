"""M8.1 / M8.2 - honest evaluation of the past-board models.

Every score is shown next to a baseline that uses no board information:
  regression      -> predict the training-fold mean          (baseline MAE)
  classification  -> predict the training-fold base rate     (baseline Brier / majority accuracy)
All numbers come from repeated K-fold cross-validation (held-out rows only). The same fold
splits are used for every model, so differences are paired.
The 40 past boards are SYNTHETIC (06_Past_Boards.xlsx), so results are a demonstration only.
"""
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import (GradientBoostingClassifier, GradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATS = ["Sites", "Signal_Nets_Total", "Diff_Pairs_Total", "Max_Rate_Gbps", "Total_Current_A", "Mat_Loss", "Worst_HS_Route_in"]
REG_TARGETS = ["Layers", "Cost_kUSD", "Lead_Time_wk"]
CLF_TARGETS = ["SI_Issue", "PI_Issue"]


def load_past(past_xlsx, board_xlsx):
    """Past boards + Mat_Loss column, built the same way loadboard_advisor.ml() does."""
    p = pd.read_excel(past_xlsx, sheet_name="Past_Boards")
    lam = pd.read_excel(board_xlsx, sheet_name="Laminates").set_index("Laminate")
    p["Mat_Loss"] = p["Laminate"].map(lam["Loss_dB_per_in_4GHz"])
    return p


def reg_models():
    """name -> estimator. 'current_rf' is exactly what loadboard_advisor.ml() uses."""
    return {
        "current_rf": RandomForestRegressor(n_estimators=400, min_samples_leaf=2, random_state=0),
        "gradient_boosting": GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=0),
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
    }


def clf_models():
    return {
        "current_logreg": make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000)),
        "random_forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=3, random_state=0),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=100, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=0),
    }


def _fold_predictions(model, X, y, splits, proba):
    pred = np.zeros(len(y))
    for tr, te in splits:
        m = clone(model).fit(X[tr], y[tr])
        pred[te] = m.predict_proba(X[te])[:, 1] if proba else m.predict(X[te])
    return pred


def evaluate(past, n_repeats=5, n_splits=5, seed=0, reg=None, clf=None):
    """Return a long DataFrame: one row per (target, model, repeat) plus baseline rows."""
    X = past[FEATS].to_numpy(float)
    reg = reg or reg_models()
    clf = clf or clf_models()
    rows = []
    for rep in range(n_repeats):
        splits = list(KFold(n_splits, shuffle=True, random_state=seed + rep).split(X))
        for t in REG_TARGETS:
            y = past[t].to_numpy(float)
            base = np.zeros(len(y))
            for tr, te in splits:
                base[te] = y[tr].mean()
            rows.append(dict(target=t, model="baseline_mean", repeat=rep, kind="reg", error=np.abs(base - y).mean()))
            for name, m in reg.items():
                p = _fold_predictions(m, X, y, splits, False)
                rows.append(dict(target=t, model=name, repeat=rep, kind="reg", error=np.abs(p - y).mean()))
        for t in CLF_TARGETS:
            y = (past[t] == "Y").to_numpy(int)
            base = np.zeros(len(y))
            for tr, te in splits:
                base[te] = y[tr].mean()
            rows.append(dict(target=t, model="baseline_base_rate", repeat=rep, kind="clf", error=np.mean((base - y) ** 2),
                             accuracy=np.mean((base >= 0.5) == y)))
            for name, m in clf.items():
                p = _fold_predictions(m, X, y, splits, True)
                rows.append(dict(target=t, model=name, repeat=rep, kind="clf", error=np.mean((p - y) ** 2),
                                 accuracy=np.mean((p > 0.5) == y)))
    return pd.DataFrame(rows)


def summarise(long_df):
    """Mean +- std over repeats, plus skill vs the baseline (1 = perfect, 0 = no better than baseline, <0 = worse)."""
    g = long_df.groupby(["target", "model"]).agg(kind=("kind", "first"), error=("error", "mean"), error_sd=("error", "std"),
                                                 accuracy=("accuracy", "mean")).reset_index()
    base = g[g.model.str.startswith("baseline")].set_index("target")["error"]
    g["baseline_error"] = g["target"].map(base)
    g["skill_vs_baseline"] = 1 - g["error"] / g["baseline_error"]
    g["metric"] = np.where(g.kind == "reg", "MAE", "Brier")
    return g.drop(columns="kind").round(4)
