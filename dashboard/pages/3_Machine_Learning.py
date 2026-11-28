"""Page 4 - Machine Learning Results (Executive summary, confusion matrix, per-class metrics, comparison)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402
import utils as U  # noqa: E402
from analysis import common as C  # noqa: E402
from i18n import t  # noqa: E402

U.setup_page("ml_title", "🤖")
st.title(f"🤖 {t('ml_title')}")

# 1. "What am I looking at?" box
U.what_box("ml_what_desc")

ev = U.load_json(C.REPORT_DIR / "evaluation_summary.json")
tr = U.load_json(C.REPORT_DIR / "training_summary.json")
if not ev or not tr:
    st.error("No evaluation results found in outputs/reports/. Run `./run_pipeline.sh` first.")
    st.stop()

# 2. SIMPLE SUMMARY SECTION AT THE TOP (Computed dynamically)
st.subheader(f"⚡ {t('ml_simple_summary_title')}")
main_models = ev["experiments"]["main"]["models"]
best_model_key = max(main_models.keys(), key=lambda k: main_models[k]["accuracy"])
best_res = main_models[best_model_key]

# Class ease/hardness
pc_best = best_res["per_class"]
easy_class = max(pc_best.keys(), key=lambda k: pc_best[k]["f1"])
easy_f1 = pc_best[easy_class]["f1"]
hard_class = min(pc_best.keys(), key=lambda k: pc_best[k]["f1"])
hard_f1 = pc_best[hard_class]["f1"]

# Confusion pair computation (max off-diagonal element)
cm_arr = np.array(best_res["confusion_matrix"])
classes = ev["classes"]
off_diag = cm_arr.copy()
np.fill_diagonal(off_diag, 0)
max_conf_idx = np.unravel_index(np.argmax(off_diag), off_diag.shape)
true_c, pred_c = classes[max_conf_idx[0]], classes[max_conf_idx[1]]
conf_count = int(off_diag[max_conf_idx])
conf_pair_str = f"True {true_c} misclassified as {pred_c}"

# Worked example computation
ex_class = hard_class
actual_count = int(pc_best[ex_class]["support"])
correct_count = int(cm_arr[classes.index(ex_class), classes.index(ex_class)])
mis_count = actual_count - correct_count
other_classes = [c for c in classes if c != ex_class]
other_c_name = other_classes[0] if other_classes else "other"
pct_val = (correct_count / actual_count) if actual_count > 0 else 1.0

summary_html = f"""
<div style="background: linear-gradient(135deg, rgba(67, 56, 202, 0.08) 0%, rgba(14, 165, 233, 0.06) 100%);
            border: 1px solid var(--border-card); border-radius: 14px; padding: 1.2rem 1.5rem; margin-bottom: 1.2rem;">
    <ul style="margin: 0; padding-left: 1.2rem; font-size: 0.93rem; line-height: 1.7; color: var(--text-primary);">
        <li>🏆 {t('ml_best_model', best_name=best_res['display_name'], best_acc=best_res['accuracy'], baseline=ev['majority_baseline_accuracy'])}</li>
        <li>🎯 {t('ml_class_ease', easy_class=easy_class, easy_f1=easy_f1, hard_class=hard_class, hard_f1=hard_f1)}</li>
        <li>🔄 {t('ml_confusion_insight', conf_pair=conf_pair_str, conf_count=conf_count)}</li>
        <li>📝 <em>{t('ml_worked_example', actual_count=actual_count, ex_class=ex_class, correct_count=correct_count, pct=pct_val, mis_count=mis_count, other_class=other_c_name)}</em></li>
    </ul>
</div>
"""
st.markdown(summary_html, unsafe_allow_html=True)

# 3. Test Dataset KPIs
split = ev["split"]
kpis_dataset = [
    {"title": t("ml_kpi_train_runs"), "value": str(len(split["train_runs"])), "icon": "📚", "color": U.PRIMARY_INDIGO},
    {"title": t("ml_kpi_test_runs"), "value": str(len(split["test_runs"])), "icon": "🧪", "color": U.CLASS_COLORS["VoIP"]},
    {"title": t("ml_kpi_test_windows"), "value": f"{ev['n_test']:,}", "icon": "🗂️", "color": U.CLASS_COLORS["Web"]},
    {"title": t("ml_kpi_baseline"), "value": f"{ev['majority_baseline_accuracy']:.1%}", "icon": "⚖️", "color": "#64748b"},
]
U.render_kpi_row(kpis_dataset)
st.caption(f"Test runs: {', '.join(split['test_runs'])} · Split strictly by simulation run (zero window overlap).")

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 4. Experiment & Model Selectors
exp_names = {
    "main": t("ml_exp_main"),
    "no_protocol": t("ml_exp_no_proto")
}
exp = st.radio(
    t("ml_exp_select"),
    list(ev["experiments"].keys()),
    format_func=lambda k: exp_names.get(k, k),
    horizontal=True,
    help="Compare full feature set vs ablation without the TCP/UDP protocol indicator."
)
models = ev["experiments"][exp]["models"]
mkey = st.selectbox(
    t("ml_model_select"),
    list(models.keys()),
    format_func=lambda k: models[k]["display_name"],
    help="Select machine learning algorithm to view detailed performance metrics."
)
res = models[mkey]

# Model Performance KPIs
kpis_model = [
    {"title": t("ml_kpi_acc"), "value": f"{res['accuracy']:.4f}", "icon": "🎯", "color": U.PRIMARY_INDIGO},
    {"title": t("ml_kpi_prec"), "value": f"{res['precision_macro']:.4f}", "icon": "🔍", "color": U.CLASS_COLORS["VoIP"]},
    {"title": t("ml_kpi_rec"), "value": f"{res['recall_macro']:.4f}", "icon": "📡", "color": U.CLASS_COLORS["Web"]},
    {"title": t("ml_kpi_f1"), "value": f"{res['f1_macro']:.4f}", "icon": "⭐", "color": U.CLASS_COLORS["Video"]},
]
U.render_kpi_row(kpis_model)

cv = tr["experiments"][exp]["models"][mkey]
if "cv_f1_macro_mean" in cv:
    st.caption(t(
        "ml_cv_note",
        folds=cv.get("cv_folds", 5),
        f1_mean=cv.get("cv_f1_macro_mean", 0.0),
        f1_std=cv.get("cv_f1_macro_std", 0.0),
        acc_mean=cv.get("cv_accuracy_mean", 0.0),
        acc_std=cv.get("cv_accuracy_std", 0.0)
    ))

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 5. Confusion Matrix & Per-Class Performance
left, right = st.columns(2)
with left:
    st.subheader(f"🔲 {t('ml_cm_title')}")
    norm = st.checkbox(t("ml_cm_norm"), value=False)
    cm = pd.DataFrame(res["confusion_matrix"], index=ev["classes"], columns=ev["classes"])
    z = cm.div(cm.sum(axis=1).replace(0, 1), axis=0) if norm else cm

    fig_cm = px.imshow(
        z, text_auto=".2f" if norm else True, color_continuous_scale="Blues",
        labels=dict(x="Predicted Class", y="True Ground Truth", color="Share" if norm else "Windows"),
    )
    U.style_fig(fig_cm, title=f"{res['display_name']} Confusion Matrix ({exp})", height=380)
    U.plot(fig_cm, key="cm")

    diag_count = int(np.trace(cm.values))
    total_count = int(cm.values.sum())
    diag_pct = (diag_count / total_count) if total_count > 0 else 1.0
    U.chart_takeaway(
        "ml_cm_how", "ml_cm_takeaway",
        takeaway_kw={"diag_count": diag_count, "total_count": total_count, "diag_pct": diag_pct}
    )

with right:
    st.subheader(f"📊 {t('ml_per_class_title')}")
    pc = pd.DataFrame(res["per_class"]).T[["precision", "recall", "f1", "support"]]
    U.show_df(pc.round(4))

    long_pc = pc.reset_index().melt(id_vars=["index", "support"], value_vars=["precision", "recall", "f1"])
    long_pc.columns = ["class", "support", "metric", "value"]
    f_pc = px.bar(
        long_pc, x="class", y="value", color="metric", barmode="group", range_y=[0, 1.05],
        labels={"value": "Score", "class": t("filter_class")}
    )
    U.style_fig(f_pc, title="Precision / Recall / F1-Score per Class", height=280)
    U.plot(f_pc, key="pc")

    pc_easy = pc["f1"].idxmax()
    pc_hard = pc["f1"].idxmin()
    U.chart_takeaway(
        "ml_per_class_how", "ml_per_class_takeaway",
        takeaway_kw={
            "pc_easy_class": str(pc_easy),
            "pc_easy_f1": float(pc.loc[pc_easy, "f1"]),
            "pc_hard_class": str(pc_hard),
            "pc_hard_f1": float(pc.loc[pc_hard, "f1"])
        }
    )

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 6. Classification Report
with st.expander(f"📋 {t('ml_report_title')}", expanded=False):
    st.code(res["classification_report"])

# 7. Model Comparison
st.subheader(f"🏁 {t('ml_comparison_title')}")
rows = []
for k, r in models.items():
    rows.append({
        "Model": r["display_name"],
        "Accuracy": r["accuracy"],
        "Precision (macro)": r["precision_macro"],
        "Recall (macro)": r["recall_macro"],
        "F1 (macro)": r["f1_macro"],
        "CV F1 (train runs)": tr["experiments"][exp]["models"][k].get("cv_f1_macro_mean", np.nan)
    })
cmp_df = pd.DataFrame(rows)
long_cmp = cmp_df.melt(
    id_vars="Model",
    value_vars=["Accuracy", "Precision (macro)", "Recall (macro)", "F1 (macro)"],
    var_name="Metric",
    value_name="Score"
)
f_cmpm = px.bar(
    long_cmp, x="Model", y="Score", color="Metric", barmode="group", range_y=[0, 1.05],
)
U.style_fig(f_cmpm, title=f"Model Comparison - Experiment '{exp}'", height=380)
U.plot(f_cmpm, key="cmpm")
U.show_df(cmp_df.round(4))

cmp_best = cmp_df.sort_values("F1 (macro)", ascending=False).iloc[0]
cmp_gain = float(cmp_best["Accuracy"]) - float(ev["majority_baseline_accuracy"])
U.chart_takeaway(
    "ml_comparison_how", "ml_comparison_takeaway",
    takeaway_kw={
        "cmp_best_model": str(cmp_best["Model"]),
        "cmp_best_f1": float(cmp_best["F1 (macro)"]),
        "cmp_gain": cmp_gain
    }
)

best_saved = tr.get("best_model_main", {})
if best_saved:
    st.caption(f"Saved deployment artifact: `models/best_model.joblib` ({best_saved.get('model', '?')}), "
               f"selected strictly by {best_saved.get('selected_by', '?')} without peeking at the test set.")

# 8. Methodology & Leakage Controls
with st.expander(f"🛡️ {t('ml_methodology_title')}", expanded=False):
    st.markdown(f"""
- **Features ({len(ev['experiments'][exp]['features'])})**: `{', '.join(ev['experiments'][exp]['features'])}`.
  IP addresses, port numbers, flow identifiers, and absolute timestamps are **strictly excluded** from training.
- **Split Integrity**: Independent simulation runs were partitioned into train/test sets (seed {split['seed']}).
  No packet or window from a test run was ever observed during training.
- **Preprocessing**: `StandardScaler` fitted strictly on training data inside each `sklearn.pipeline.Pipeline`.
- **Ablation Study**: The `'no_protocol'` experiment removes the TCP/UDP flag to evaluate whether VoIP is separable
  by size and timing statistics alone.
- **Honesty & Limitations**: Evaluation was performed on the same synthetic generator family. High accuracy indicates
  that the application models are distinct, but does not prove identification of arbitrary real-world encrypted traffic.
""")
