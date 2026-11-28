"""Page 3 - Traffic Fingerprinting (Window features, distributions, correlation, rankings)."""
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

U.setup_page("tf_title", "🔍")
st.title(f"🔍 {t('tf_title')}")

# 1. "What am I looking at?" box
U.what_box("tf_what_desc")

_, _, wn = U.require_data()
feats = [f for f in C.FEATURES_MAIN if f in wn.columns]

# 2. Statistical feature comparison
st.subheader(f"📊 {t('tf_stat_comp_title')}")
stat = st.radio(t("tf_stat_radio"), ["mean", "median", "std"], horizontal=True)
tab = wn.groupby("label")[feats].agg(stat).reindex(U.LABELS).T
U.show_df(tab.round(4))

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 3. Feature Distributions
st.subheader(f"🎻 {t('tf_dist_title')}")
c1, c2 = st.columns([1, 2])
feat = c1.selectbox(
    t("tf_feat_select"),
    feats,
    index=feats.index("mean_pkt_size") if "mean_pkt_size" in feats else 0,
    help="Select statistical feature to inspect distribution differences across classes."
)
kind = c1.radio(t("tf_plot_type"), ["Box", "Violin", "Histogram"], horizontal=True)
logy = c1.checkbox(t("tf_log_scale"), value=False)

d = wn[["label", feat]].copy()
if kind == "Box":
    fig = px.box(d, x="label", y=feat, color="label", color_discrete_map=U.CLASS_COLORS, log_y=logy)
elif kind == "Violin":
    fig = px.violin(d, x="label", y=feat, color="label", color_discrete_map=U.CLASS_COLORS, log_y=logy, box=True)
else:
    fig = px.histogram(d, x=feat, color="label", barmode="overlay", opacity=0.65, nbins=60,
                       color_discrete_map=U.CLASS_COLORS, log_x=logy)

U.style_fig(fig, title=f"{feat} - {kind} Plot", height=380)
with c2:
    U.plot(fig, key="dist")

# Dynamic takeaway for distribution
g_mean = wn.groupby("label")[feat].mean()
hi_class = str(g_mean.idxmax())
hi_val = float(g_mean.max())
lo_class = str(g_mean.idxmin())
lo_val = float(g_mean.min())
U.chart_takeaway(
    "tf_dist_how", "tf_dist_takeaway",
    how_kw={"feat": feat},
    takeaway_kw={"feat": feat, "hi_class": hi_class, "hi_val": hi_val, "lo_class": lo_class, "lo_val": lo_val}
)

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 4. Two-Feature View
st.subheader(f"🎯 {t('tf_scatter_title')}")
a, b = st.columns(2)
fx = a.selectbox("X-axis Feature", feats, index=feats.index("mean_pkt_size") if "mean_pkt_size" in feats else 0, key="fx",
                 help="Feature projected onto the horizontal axis.")
fy = b.selectbox("Y-axis Feature", feats, index=feats.index("mean_iat") if "mean_iat" in feats else 1, key="fy",
                 help="Feature projected onto the vertical axis.")
smp = U.sample(wn, 8000)
f_sc = px.scatter(
    smp, x=fx, y=fy, color="label", color_discrete_map=U.CLASS_COLORS, opacity=0.55,
    labels={"label": t("filter_class")}
)
U.style_fig(f_sc, title=f"{fx} vs {fy} (8,000 Sampled Windows)", height=450, x_title=fx, y_title=fy)
U.plot(f_sc, key="sc")
U.chart_takeaway("tf_scatter_how", "tf_scatter_takeaway", takeaway_kw={"fx": fx, "fy": fy})

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 5. Feature Correlation Heatmap
st.subheader(f"🔥 {t('tf_corr_title')}")
method = st.radio(t("tf_corr_method"), ["spearman", "pearson"], horizontal=True)
corr = wn[feats].corr(method=method)
f_corr = px.imshow(
    corr, color_continuous_scale="RdBu_r", zmin=-1, zmax=1, aspect="auto",
    labels=dict(color="Correlation")
)
U.style_fig(f_corr, title=f"{method.title()} Correlation Matrix ({len(feats)} Window Features)", height=500)
U.plot(f_corr, key="corr")

# Dynamic takeaway for correlation
corr_off = corr.copy()
np.fill_diagonal(corr_off.values, 0)
max_pair = corr_off.abs().unstack().idxmax()
max_val = float(corr.loc[max_pair[0], max_pair[1]])
U.chart_takeaway(
    "tf_corr_how", "tf_corr_takeaway",
    takeaway_kw={"f1": str(max_pair[0]), "f2": str(max_pair[1]), "max_corr": max_val}
)

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 6. Most Discriminative Features
st.subheader(f"🏆 {t('tf_rank_title')}")
rk_path = C.REPORT_DIR / "feature_ranking.csv"
if rk_path.exists():
    rk = pd.read_csv(rk_path)
    top = rk.sort_values("mutual_info", ascending=False).head(12).iloc[::-1]
    f_rank = px.bar(
        top, x="mutual_info", y="feature", orientation="h",
        color="mutual_info", color_continuous_scale="Viridis",
        labels={"mutual_info": t("tf_mi_label"), "feature": ""}
    )
    U.style_fig(f_rank, title="Top Discriminative Features by Mutual Information", height=420)
    U.plot(f_rank, key="rank")

    top_row = rk.sort_values("mutual_info", ascending=False).iloc[0]
    U.chart_takeaway(
        "tf_mi_how", "tf_mi_takeaway",
        takeaway_kw={"top_feat": str(top_row["feature"]), "top_mi": float(top_row["mutual_info"])}
    )

    with st.expander(t("details_expander")):
        U.show_df(rk.sort_values("mutual_info", ascending=False).round(4))
        st.caption("ANOVA F-score is empty (NaN) when within-class variance is zero (e.g. constant VoIP payload size).")

    imp_path = C.REPORT_DIR / "feature_importance_rf.csv"
    if imp_path.exists():
        st.markdown(f"**{t('tf_rf_importance')}**")
        U.show_df(pd.read_csv(imp_path).round(4))
else:
    st.warning("feature_ranking.csv missing - run exploratory_analysis.py")

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 7. Domain Interpretation (Computed from real data)
st.subheader(f"💡 {t('tf_interp_title')}")
g = wn.groupby("label")
lines = []
for lab in U.LABELS:
    if lab in g.groups:
        r = g.get_group(lab)
        lines.append(
            f"- **{lab}**: Mean packet size **{r['mean_pkt_size'].mean():,.0f} B**, "
            f"mean IAT **{r['mean_iat'].mean() * 1e3:,.2f} ms**, "
            f"mean throughput **{r['throughput_bps'].mean() / 1e6:,.3f} Mbit/s**, "
            f"share of upstream bytes **{r['frac_up_bytes'].mean():.1%}**."
        )
st.markdown("\n".join(lines))

st.markdown(f"#### {t('tf_interp_why_title')}")
st.markdown(f"""
- {t('tf_interp_p1')}
- {t('tf_interp_p2')}
- {t('tf_interp_p3')}
- {t('tf_interp_p4')}
""")
