#!/usr/bin/env python3
"""Train RF / DT / KNN / SVM on window-level metadata features.

Leakage control
  * The split is by *simulation run* (run_id): all windows of a run are either in train or test.
  * Cross-validation inside the training set is GroupKFold over runs, too.
  * Ports, IP addresses, flow ids, run ids and timestamps are never model inputs.
Two experiments:
  main        : all window statistics + is_tcp (transport protocol indicator)
  no_protocol : ablation without is_tcp (forces the model to use size / timing / direction only)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold, cross_validate
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import common as C  # noqa: E402

MODEL_DISPLAY = {"random_forest": "Random Forest", "decision_tree": "Decision Tree",
                 "knn": "K-Nearest Neighbors", "svm": "Support Vector Machine"}


def make_models(seed: int):
    return {
        "random_forest": make_pipeline(StandardScaler(), RandomForestClassifier(
            n_estimators=200, class_weight="balanced", random_state=seed, n_jobs=1)),
        "decision_tree": make_pipeline(StandardScaler(), DecisionTreeClassifier(
            max_depth=8, min_samples_leaf=3, class_weight="balanced", random_state=seed)),
        "knn": make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=7, weights="distance")),
        "svm": make_pipeline(StandardScaler(), SVC(kernel="rbf", C=3.0, gamma="scale",
                                                   class_weight="balanced", random_state=seed)),
    }


def split_runs(runs, test_frac, seed):
    runs = sorted(runs)
    rng = np.random.default_rng(seed)
    perm = list(rng.permutation(len(runs)))
    n_test = max(1, int(round(test_frac * len(runs))))
    test = sorted(runs[i] for i in perm[:n_test])
    train = sorted(runs[i] for i in perm[n_test:])
    return train, test


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-frac", type=float, default=0.3, help="fraction of *runs* held out")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--data", default=str(C.WINDOW_CSV))
    args = ap.parse_args()

    wn = pd.read_csv(args.data)
    runs = sorted(wn["run_id"].unique())
    if len(runs) < 3:
        sys.exit(f"[train] need >= 3 independent runs for a run-wise train/test split, found {len(runs)}. "
                 "Increase RUNS in the pipeline.")
    train_runs, test_runs = split_runs(runs, args.test_frac, args.seed)
    tr, te = wn[wn.run_id.isin(train_runs)], wn[wn.run_id.isin(test_runs)]
    assert not (set(tr.run_id) & set(te.run_id)), "run leakage between train and test"
    missing = set(C.LABELS) - set(tr.label.unique())
    if missing:
        sys.exit(f"[train] training runs lack classes: {missing}")
    print(f"[train] runs: {len(train_runs)} train / {len(test_runs)} test | windows: {len(tr)} / {len(te)}")

    summary = {"seed": args.seed, "train_runs": train_runs, "test_runs": test_runs,
               "n_train": int(len(tr)), "n_test": int(len(te)), "classes": C.LABELS,
               "backend": sorted(wn.backend.unique().tolist()), "experiments": {}, "notes": []}
    n_splits = min(5, len(train_runs))
    if n_splits < 3:
        summary["notes"].append("Fewer than 3 training runs: cross-validation skipped.")

    best = None
    for exp, feats in C.EXPERIMENTS.items():
        Xtr, ytr = tr[feats].to_numpy(float), tr["label"].to_numpy()
        summary["experiments"][exp] = {"features": feats, "models": {}}
        for key, model in make_models(args.seed).items():
            t0 = time.time()
            rec = {"display_name": MODEL_DISPLAY[key]}
            if n_splits >= 3:
                cv = cross_validate(model, Xtr, ytr, groups=tr["run_id"].to_numpy(),
                                    cv=GroupKFold(n_splits=n_splits),
                                    scoring=["accuracy", "f1_macro"])
                rec.update(cv_folds=n_splits, cv_accuracy_mean=float(cv["test_accuracy"].mean()),
                           cv_accuracy_std=float(cv["test_accuracy"].std()),
                           cv_f1_macro_mean=float(cv["test_f1_macro"].mean()),
                           cv_f1_macro_std=float(cv["test_f1_macro"].std()))
            model.fit(Xtr, ytr)
            joblib.dump({"pipeline": model, "features": feats, "classes": list(model.classes_),
                         "experiment": exp, "model": key, "train_runs": train_runs},
                        C.MODELS_DIR / f"{exp}__{key}.joblib")
            rec["train_seconds"] = round(time.time() - t0, 2)
            summary["experiments"][exp]["models"][key] = rec
            print(f"[train] {exp:12s} {key:14s} cv_f1_macro={rec.get('cv_f1_macro_mean', float('nan')):.4f} "
                  f"({rec['train_seconds']}s)")
            if exp == "main":
                score = rec.get("cv_f1_macro_mean", 0.0)
                if best is None or score > best[0]:
                    best = (score, key)
    # model selection uses training-set CV only (never the held-out test runs)
    bkey = best[1]
    joblib.dump(joblib.load(C.MODELS_DIR / f"main__{bkey}.joblib"), C.MODELS_DIR / "best_model.joblib")
    summary["best_model_main"] = {"model": bkey, "selected_by": "grouped CV macro-F1 on training runs",
                                  "cv_f1_macro_mean": best[0]}
    C.write_json(C.REPORT_DIR / "split.json", {"train_runs": train_runs, "test_runs": test_runs,
                                                "seed": args.seed, "test_frac": args.test_frac})
    C.write_json(C.REPORT_DIR / "training_summary.json", summary)
    print(f"[train] best (by grouped CV on training runs): {bkey}; models saved to {C.MODELS_DIR}")


if __name__ == "__main__":
    main()
