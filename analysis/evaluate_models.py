#!/usr/bin/env python3
"""Evaluate saved models on the held-out *test runs* (same test data for every model)."""
from __future__ import annotations

import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,  # noqa: E402
                             precision_recall_fscore_support)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import common as C  # noqa: E402
from analysis.train_models import MODEL_DISPLAY  # noqa: E402


def evaluate(pipe, X, y, labels):
    pred = pipe.predict(X)
    p, r, f, s = precision_recall_fscore_support(y, pred, labels=labels, zero_division=0)
    pm, rm, fm, _ = precision_recall_fscore_support(y, pred, labels=labels, average="macro", zero_division=0)
    pw, rw, fw, _ = precision_recall_fscore_support(y, pred, labels=labels, average="weighted", zero_division=0)
    return {
        "accuracy": float(accuracy_score(y, pred)),
        "precision_macro": float(pm), "recall_macro": float(rm), "f1_macro": float(fm),
        "precision_weighted": float(pw), "recall_weighted": float(rw), "f1_weighted": float(fw),
        "per_class": {l: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]),
                          "support": int(s[i])} for i, l in enumerate(labels)},
        "confusion_matrix": confusion_matrix(y, pred, labels=labels).tolist(),
        "classification_report": classification_report(y, pred, labels=labels, zero_division=0, digits=4),
    }


def main():
    split = C.read_json(C.REPORT_DIR / "split.json")
    if split is None:
        sys.exit("[evaluate] split.json missing -- run train_models.py first")
    wn = pd.read_csv(C.WINDOW_CSV)
    te = wn[wn.run_id.isin(split["test_runs"])]
    y = te["label"].to_numpy()
    labels = C.LABELS
    counts = te["label"].value_counts().reindex(labels).fillna(0).astype(int)
    out = {"split": split, "classes": labels, "n_test": int(len(te)),
           "test_class_counts": counts.to_dict(),
           "majority_baseline_accuracy": float(counts.max() / counts.sum()),
           "backend": sorted(wn.backend.unique().tolist()), "experiments": {}}

    for exp, feats in C.EXPERIMENTS.items():
        X = te[feats].to_numpy(float)
        out["experiments"][exp] = {"features": feats, "models": {}}
        for key in MODEL_DISPLAY:
            art = joblib.load(C.MODELS_DIR / f"{exp}__{key}.joblib")
            assert art["features"] == feats
            res = evaluate(art["pipeline"], X, y, labels)
            res["display_name"] = MODEL_DISPLAY[key]
            out["experiments"][exp]["models"][key] = res
            (C.REPORT_DIR / f"classification_report_{exp}__{key}.txt").write_text(
                f"{MODEL_DISPLAY[key]}  |  experiment: {exp}\n"
                f"test runs: {split['test_runs']}  (n={len(te)} windows)\n\n{res['classification_report']}")
            print(f"[evaluate] {exp:12s} {key:14s} acc={res['accuracy']:.4f} f1_macro={res['f1_macro']:.4f}")
    C.write_json(C.REPORT_DIR / "evaluation_summary.json", out)

    # ---- charts
    for exp in C.EXPERIMENTS:
        fig, axes = plt.subplots(1, 4, figsize=(16, 4.2))
        for ax, key in zip(axes, MODEL_DISPLAY):
            cm = np.array(out["experiments"][exp]["models"][key]["confusion_matrix"])
            ax.imshow(cm, cmap="Blues")
            ax.set_xticks(range(3)); ax.set_xticklabels(labels); ax.set_yticks(range(3)); ax.set_yticklabels(labels)
            ax.set_xlabel("Predicted"); ax.set_ylabel("True"); ax.grid(False)
            ax.set_title(f"{MODEL_DISPLAY[key]}\nacc={out['experiments'][exp]['models'][key]['accuracy']:.3f}")
            for i in range(3):
                for j in range(3):
                    ax.text(j, i, cm[i, j], ha="center", va="center",
                            color="white" if cm[i, j] > cm.max() / 2 else "black")
        fig.suptitle(f"Confusion matrices on held-out runs - experiment '{exp}'")
        fig.tight_layout(); fig.savefig(C.CHART_DIR / f"10_confusion_matrices_{exp}.png"); plt.close(fig)

    names = [MODEL_DISPLAY[k] for k in MODEL_DISPLAY]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    w = 0.38
    for off, exp in ((-w / 2, "main"), (w / 2, "no_protocol")):
        v = [out["experiments"][exp]["models"][k]["f1_macro"] for k in MODEL_DISPLAY]
        ax.bar(np.arange(4) + off, v, w, label=f"{exp} (macro-F1)")
    ax.axhline(out["majority_baseline_accuracy"], color="grey", ls="--", label="majority-class accuracy")
    ax.set_xticks(range(4)); ax.set_xticklabels(names, rotation=10); ax.set_ylim(0, 1.05)
    ax.set_ylabel("Macro F1 on held-out runs"); ax.set_title("Model comparison (same test runs for all models)")
    ax.legend(loc="lower right"); fig.tight_layout(); fig.savefig(C.CHART_DIR / "11_model_comparison.png"); plt.close(fig)

    # ---- feature importance (Random Forest, main experiment, permutation on test runs)
    art = joblib.load(C.MODELS_DIR / "main__random_forest.joblib")
    feats = art["features"]
    rf = art["pipeline"].named_steps["randomforestclassifier"]
    pi = permutation_importance(art["pipeline"], te[feats].to_numpy(float), y, n_repeats=10,
                                random_state=0, scoring="f1_macro", n_jobs=1)
    imp = pd.DataFrame({"feature": feats, "rf_impurity_importance": rf.feature_importances_,
                        "permutation_importance_f1": pi.importances_mean,
                        "permutation_importance_std": pi.importances_std}).sort_values(
        "rf_impurity_importance", ascending=False)
    imp.to_csv(C.REPORT_DIR / "feature_importance_rf.csv", index=False)
    top = imp.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    ax.barh(top.feature, top.rf_impurity_importance, color="#6c5ce7")
    ax.set_xlabel("Random Forest impurity importance"); ax.set_title("Random Forest feature importance (main)")
    fig.tight_layout(); fig.savefig(C.CHART_DIR / "12_rf_feature_importance.png"); plt.close(fig)
    print("[evaluate] done")


if __name__ == "__main__":
    main()
