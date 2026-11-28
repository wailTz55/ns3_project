"""Page 1 - Project Overview (Hero, pipeline workflow, dataset metrics, architecture)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import utils as U  # noqa: E402
from analysis import common as C  # noqa: E402
from i18n import t  # noqa: E402

U.setup_page("ov_hero_title", "📡")

# 1. Hero Header with colored class chips
U.render_hero(
    title=t("ov_hero_title"),
    subtitle=t("ov_hero_subtitle")
)

# 2. "What am I looking at?" box
U.what_box("ov_what_desc")

# 3. 4-step Visual Workflow Flow
st.markdown(f"### 🔄 {t('ov_hero_title')}")
c1, c2, c3, c4 = st.columns(4)
steps = [
    (c1, t("ov_step1_title"), t("ov_step1_desc"), "🎮", U.PRIMARY_INDIGO),
    (c2, t("ov_step2_title"), t("ov_step2_desc"), "📡", U.CLASS_COLORS["VoIP"]),
    (c3, t("ov_step3_title"), t("ov_step3_desc"), "📊", U.CLASS_COLORS["Web"]),
    (c4, t("ov_step4_title"), t("ov_step4_desc"), "🤖", U.CLASS_COLORS["Video"]),
]
for col, title, desc, icon, color in steps:
    col.markdown(f"""
    <div class="step-card" style="border-top: 3px solid {color};">
        <div class="step-title">{icon} {title}</div>
        <div class="step-desc">{desc}</div>
    </div>
    """, unsafe_allow_html=True)

st.markdown("<div style='height: 1.5rem;'></div>", unsafe_allow_html=True)

# 4. Dataset At a Glance (KPI cards)
summary = U.dataset_summary()
if not summary:
    st.warning(t("data_source_no_data"))
    st.stop()

st.subheader(f"📊 {t('ov_composition_title')}")
kpis = [
    {"title": t("ov_kpi_packets"), "value": f"{summary['n_packets']:,}", "icon": "📦", "color": U.PRIMARY_INDIGO},
    {"title": t("ov_kpi_flows"), "value": f"{summary['n_flows']:,}", "icon": "🔀", "color": U.CLASS_COLORS["VoIP"]},
    {"title": t("ov_kpi_windows"), "value": f"{summary['n_windows']:,}", "icon": "⏱️", "color": U.CLASS_COLORS["Web"]},
    {"title": t("ov_kpi_runs"), "value": str(summary["n_runs"]), "icon": "🔄", "color": U.CLASS_COLORS["Video"]},
    {"title": t("ov_kpi_backend"), "value": U.backend_label(), "icon": "⚙️", "color": "#0ea5e9"},
]
U.render_kpi_row(kpis)

st.markdown("<div style='height: 1.5rem;'></div>", unsafe_allow_html=True)

# 5. Architecture & Traffic Categories
left, right = st.columns([1.1, 1])
with left:
    st.subheader(f"🏗️ {t('ov_arch_title')}")
    st.graphviz_chart("""
    digraph G {
      rankdir=LR; bgcolor="transparent";
      node [shape=box, style="rounded,filled", fillcolor="#f8fafc", fontname="Helvetica", color="#4338ca", fontsize=11];
      edge [color="#6366f1", penwidth=1.3];
      voip  [label="VoIP Clients\\nUDP :5004\\n160 B / 20 ms", fillcolor="#e6f7f5", color="#2a9d8f"];
      web   [label="Web Clients\\nTCP :8080\\nbursty req/resp", fillcolor="#fef5ea", color="#e9a23b"];
      video [label="Video Clients\\nTCP :8081\\nsegmented streaming", fillcolor="#f1effd", color="#6c5ce7"];
      router [label="Router", shape=ellipse, fillcolor="#ffffff", color="#4338ca"];
      server [label="Server\\n(Capture NIC)", fillcolor="#ffffff", color="#4338ca"];
      voip -> router [label="p2p"];
      web -> router [label="p2p"];
      video -> router [label="p2p"];
      router -> server [label="bottleneck p2p", penwidth=2.0];
    }""")
    st.caption(t("ov_arch_caption"))

with right:
    st.subheader(f"🏷️ {t('ov_categories_title')}")
    cat_df = pd.DataFrame({
        t("ov_table_col_class"): [f"VoIP ({t('class_voip')})", f"Web ({t('class_web')})", f"Video ({t('class_video')})"],
        t("ov_table_col_transport"): ["UDP", "TCP", "TCP"],
        t("ov_table_col_model"): [
            t("ov_voip_model"),
            t("ov_web_model"),
            t("ov_video_model"),
        ],
    }).set_index(t("ov_table_col_class"))
    U.show_df(cat_df)

st.markdown("<div style='height: 1.5rem;'></div>", unsafe_allow_html=True)

# 6. Dataset Composition Breakdown
cc = st.columns([1, 1])
with cc[0]:
    st.markdown(f"**{t('ov_records_by_class')}**")
    comp = pd.DataFrame({
        t("metric_packets"): summary["packets_by_label"],
        t("ov_kpi_flows"): summary["flows_by_label"],
        t("ov_kpi_windows"): summary["windows_by_label"]
    }).reindex(U.LABELS)
    U.show_df(comp)

with cc[1]:
    st.markdown(f"**{t('ov_proto_dist')}**")
    pdist = pd.DataFrame(summary["protocol_distribution"])
    if not pdist.empty:
        pdist["bytes"] = pdist["bytes"].map(U.fmt_bytes)
        pdist = pdist.rename(columns={"label": t("filter_class"), "protocol": t("ov_table_col_transport"), "bytes": t("metric_volume"), "packets": t("metric_packets")})
        U.show_df(pdist.set_index([t("filter_class"), t("ov_table_col_transport")]))

# 7. Simulation Configuration
st.subheader(f"⚙️ {t('ov_config_title')}")
exp = U.load_json(C.RESULTS_DIR / "experiment_summary.json")
if exp:
    cfg = exp.get("config", {})
    a, b = st.columns(2)
    a.json({k: v for k, v in cfg.items() if k != "network_conditions"})
    b.markdown(f"**{t('ov_net_conditions')}**")
    b.table(pd.DataFrame(cfg.get("network_conditions", [])))
    st.caption(f"Backend `{exp['backend']}` · started {exp.get('started', '?')} · total {exp.get('total_seconds', '?')} s · "
               f"failed runs: {exp.get('failed_runs', '?')}")
else:
    st.caption("experiment_summary.json not found.")

# 8. Prominent Visible Limitations Box (Bilingual / Active language)
st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
limitations_html = f"""
<div style="background: rgba(233, 162, 59, 0.08); border-left: 4px solid #e9a23b; border-radius: 10px; padding: 1.1rem 1.4rem; margin-top: 1rem;">
    <div style="font-weight: 700; color: #b45309; font-size: 1.02rem; margin-bottom: 0.5rem;">
        ⚠️ {t('limitations_header')}
    </div>
    <ul style="margin: 0; padding-left: 1.2rem; font-size: 0.88rem; color: #1e293b; line-height: 1.55;">
        <li>{t('limitations_point1')}</li>
        <li>{t('limitations_point2')}</li>
        <li>{t('limitations_point3')}</li>
        <li>{t('limitations_point4')}</li>
    </ul>
</div>
"""
st.markdown(limitations_html, unsafe_allow_html=True)
