"""P8-B05 risk prediction (exploratory). Run in an ephemeral environment; project deps unchanged:

    uv run --with scikit-learn python scripts/p8_ml.py --records results/tables/p8/p8_records.json \
        --out results/tables/p8/p8_ml.json

- Features: `obs_*` columns only (observable at decision time). References, outcomes, injection
  labels and task IDs are never features (checked below).
- Train / validate on p8_dev with 5-fold GroupKFold by task (out-of-fold predictions); fit on all
  of dev, then test once on p8_eval.
- Models: logistic regression (pre-specified for the B04 risk-aware policy), random forest,
  histogram gradient boosting (sklearn; XGBoost unavailable: libomp missing, not installed).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 20261209
ACTIONS = ("keep", "reverify", "retry", "replan")
GROUPS = {
    "verifier": [
        "obs_decision_accept",
        "obs_decision_revise",
        "obs_decision_reject",
        "obs_answer_changed",
        "obs_verifier_rationale_chars",
        "obs_verifier_out_tokens",
    ],
    "detection_only": ["obs_det_reject", "obs_det_confidence"],
    "logprob": ["obs_p_cand", "obs_p_final"],
    "structure": [
        "obs_plan_facts",
        "obs_plan_subtasks",
        "obs_cand_reasoning_chars",
        "obs_cand_intermediate_n",
        "obs_cand_answer_chars",
        "obs_exec_out_tokens",
        "obs_planner_out_tokens",
    ],
    "domain": ["obs_domain_math"],
}
FORBIDDEN = ("y_", "ctl_", "cost_", "task_id", "run_id", "reference", "fault", "inject", "label")


def models():
    return {
        "logreg": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)),
        "random_forest": lambda: RandomForestClassifier(
            n_estimators=300, min_samples_leaf=5, random_state=SEED, n_jobs=1
        ),
        "hist_gboost": lambda: HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.05, max_iter=200, random_state=SEED
        ),
    }


def matrix(states, feats, fill=None):
    X = np.array(
        [[np.nan if s[f] is None else float(s[f]) for f in feats] for s in states], dtype=float
    )
    if fill is None:
        fill = np.nanmedian(X, axis=0)
        fill = np.where(np.isnan(fill), 0.0, fill)
    miss = np.isnan(X)
    X = np.where(miss, fill, X)
    return X, fill


def targets(s):
    k = s["y_keep"]
    t = {"c0_wrong": None if s["y_c0"] is None else 1 - int(s["y_c0"]), "f_wrong": None}
    if k is not None:
        t["f_wrong"] = 1 - int(k)
    for a in ACTIONS:
        y = s[f"y_{a}"]
        t[f"{a}_success"] = None if y is None else int(y)
        if a != "keep":
            t[f"{a}_improve"] = None if (y is None or k is None) else int(not k and y)
            t[f"{a}_damage"] = None if (y is None or k is None) else int(k and not y)
    return t


def metrics(y, p):
    y, p = np.asarray(y), np.asarray(p)
    if len(set(y.tolist())) < 2:
        return {
            "n": len(y),
            "pos": int(y.sum()),
            "auroc": None,
            "auprc": None,
            "brier": round(float(brier_score_loss(y, p)), 4),
        }
    return {
        "n": len(y),
        "pos": int(y.sum()),
        "auroc": round(float(roc_auc_score(y, p)), 4),
        "auprc": round(float(average_precision_score(y, p)), 4),
        "brier": round(float(brier_score_loss(y, p)), 4),
    }


def calib(y, p, bins=10):
    y, p = np.asarray(y), np.asarray(p)
    out = []
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        m = (p >= lo) & ((p < hi) if i < bins - 1 else (p <= hi))
        if m.sum():
            out.append(
                {
                    "bin": [lo, hi],
                    "n": int(m.sum()),
                    "mean_p": round(float(p[m].mean()), 4),
                    "frac_pos": round(float(y[m].mean()), 4),
                }
            )
    return out


def fit_predict(make, Xtr, ytr, Xte):
    if len(set(ytr.tolist())) < 2:
        return np.full(len(Xte), float(ytr.mean()))
    m = make()
    m.fit(Xtr, ytr)
    return m.predict_proba(Xte)[:, 1]


def oof(make, X, y, groups):
    p = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, groups):
        p[te] = fit_predict(make, X[tr], y[tr], X[te])
    return p


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    R = json.loads(Path(a.records).read_text())
    feats = sorted(f for g in GROUPS.values() for f in g)
    assert set(feats) <= set(R["obs_features"]), set(feats) - set(R["obs_features"])
    assert not [f for f in feats if any(b in f.lower() for b in FORBIDDEN)], "forbidden feature"
    states = [s for s in R["states"] if s["y_keep"] is not None]
    dev = [s for s in states if s["split"] == "dev"]
    ev = [s for s in states if s["split"] == "eval"]
    Xd, fill = matrix(dev, feats)
    Xe, _ = matrix(ev, feats, fill)
    gd = np.array([s["task_id"] for s in dev])
    Td = [targets(s) for s in dev]
    Te = [targets(s) for s in ev]
    names = sorted(Td[0])
    out: dict = {
        "label": "P8-B05 EXPLORATORY risk prediction",
        "features": feats,
        "feature_groups": GROUPS,
        "n_dev": len(dev),
        "n_eval": len(ev),
        "xgboost": "unavailable (libomp missing); not installed system-wide",
        "targets": {},
    }
    preds = {"dev_oof": {}, "eval": {}}
    for t in names:
        md = np.array([x[t] is not None for x in Td])
        me = np.array([x[t] is not None for x in Te])
        yd = np.array([x[t] for x in Td if x[t] is not None], dtype=int)
        ye = np.array([x[t] for x in Te if x[t] is not None], dtype=int)
        res = {"base_rate_dev": round(float(yd.mean()), 4) if len(yd) else None}
        for mn, mk in models().items():
            po = oof(mk, Xd[md], yd, gd[md])
            pe = fit_predict(mk, Xd[md], yd, Xe[me])
            res[mn] = {
                "dev_oof": metrics(yd, po),
                "eval": metrics(ye, pe),
                "eval_calibration": calib(ye, pe) if mn == "logreg" else None,
            }
            if mn == "logreg":
                preds["dev_oof"][t] = {
                    s["run_id"]: round(float(v), 6)
                    for s, v in zip([d for d, k in zip(dev, md) if k], po, strict=True)
                }
                preds["eval"][t] = {
                    s["run_id"]: round(float(v), 6)
                    for s, v in zip([e for e, k in zip(ev, me) if k], pe, strict=True)
                }
        out["targets"][t] = res
    # single-feature baselines (no fitting) for the wrongness targets on eval
    base = {}
    for t, feat, sign in (
        ("f_wrong", "obs_p_final", -1),
        ("c0_wrong", "obs_p_cand", -1),
        ("c0_wrong", "obs_det_confidence", -1),
        ("f_wrong", "obs_decision_revise", 1),
    ):
        rows = [
            (x[t], s[feat])
            for x, s in zip(Te, ev, strict=True)
            if x[t] is not None and s[feat] is not None
        ]
        if rows:
            y = np.array([r[0] for r in rows])
            v = np.array([sign * float(r[1]) for r in rows])
            base[f"{t}~{feat}"] = metrics(y, (v - v.min()) / (v.max() - v.min() + 1e-12))
    out["single_feature_baselines_eval"] = base
    # feature-group ablation (logreg) for the wrongness targets
    abl = {}
    for t in ("f_wrong", "c0_wrong"):
        md = np.array([x[t] is not None for x in Td])
        me = np.array([x[t] is not None for x in Te])
        yd = np.array([x[t] for x in Td if x[t] is not None], dtype=int)
        ye = np.array([x[t] for x in Te if x[t] is not None], dtype=int)
        abl[t] = {}
        for g, cols in GROUPS.items():
            keep_drop = [i for i, f in enumerate(feats) if f not in cols]
            keep_only = [i for i, f in enumerate(feats) if f in cols]
            for tag, idx in (("drop_" + g, keep_drop), ("only_" + g, keep_only)):
                pe = fit_predict(models()["logreg"], Xd[md][:, idx], yd, Xe[me][:, idx])
                abl[t][tag] = metrics(ye, pe)
    out["ablation_logreg_eval"] = abl
    # cross-domain transfer (logreg; train on dev of one domain, test on eval of the other)
    xd = {}
    dom_d = np.array([s["domain"] for s in dev])
    dom_e = np.array([s["domain"] for s in ev])
    for t in ("f_wrong", "c0_wrong"):
        yd_all = np.array([np.nan if x[t] is None else x[t] for x in Td])
        ye_all = np.array([np.nan if x[t] is None else x[t] for x in Te])
        for tr_d, te_d in (("math", "qa"), ("qa", "math"), ("math", "math"), ("qa", "qa")):
            mtr = (dom_d == tr_d) & ~np.isnan(yd_all)
            mte = (dom_e == te_d) & ~np.isnan(ye_all)
            pe = fit_predict(models()["logreg"], Xd[mtr], yd_all[mtr].astype(int), Xe[mte])
            xd[f"{t}:{tr_d}->{te_d}"] = metrics(ye_all[mte].astype(int), pe)
    out["cross_domain_logreg"] = xd
    out["predictions_logreg"] = preds
    p = Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    for t in ("c0_wrong", "f_wrong", "reverify_improve", "retry_damage"):
        if t in out["targets"]:
            print(t, {m: out["targets"][t][m]["eval"] for m in models()})


if __name__ == "__main__":
    main()
