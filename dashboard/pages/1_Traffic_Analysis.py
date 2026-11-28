"""Page 2 - Traffic Analysis (Packet sizes, IAT, dynamic throughput, volume comparison)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402
import utils as U  # noqa: E402
from i18n import t  # noqa: E402

U.setup_page("ta_title", "📈")
st.title(f"📈 {t('ta_title')}")

# 1. "What am I looking at?" box
U.what_box("ta_what_desc")

pk, fl, wn = U.require_data()

# 2. Controls & Filters
c1, c2 = st.columns([1, 1])
choice = c1.selectbox(
    t("filter_class"),
    [t("all_traffic")] + U.LABELS,
    help="Select an individual traffic class or analyze all three simultaneously."
)
runs = sorted(pk["run_id"].unique())
run_scope = c2.selectbox(
    t("filter_runs"),
    [t("all_runs")] + runs,
    help="Filter by specific simulation run or compute statistics across all runs."
)
labels = U.LABELS if choice == t("all_traffic") else [choice]

pk_s = pk[pk["label"].isin(labels)]
fl_s = fl[fl["label"].isin(labels)]
if run_scope != t("all_runs"):
    pk_s = pk_s[pk_s["run_id"] == run_scope]
    fl_s = fl_s[fl_s["run_id"] == run_scope]

if pk_s.empty:
    st.warning("No packets found for the active filter selection.")
    st.stop()

# 3. Styled KPI Cards
kpis = [
    {"title": t("metric_packets"), "value": f"{len(pk_s):,}", "icon": "📦", "color": U.PRIMARY_INDIGO},
    {"title": t("metric_volume"), "value": U.fmt_bytes(pk_s["pkt_len"].sum()), "icon": "💾", "color": "#0ea5e9"},
    {"title": t("metric_avg_size"), "value": f"{pk_s['pkt_len'].mean():,.0f} B", "icon": "📏", "color": U.CLASS_COLORS["VoIP"]},
    {"title": t("metric_avg_iat"), "value": f"{pk_s['iat'].mean() * 1e3:,.2f} ms", "icon": "⏱️", "color": U.CLASS_COLORS["Web"]},
    {"title": t("metric_avg_thr"), "value": f"{fl_s['throughput_bps'].mean() / 1e6:,.3f} Mbit/s", "icon": "🚀", "color": U.CLASS_COLORS["Video"]},
    {"title": t("metric_avg_rate"), "value": f"{fl_s['packet_rate'].mean():,.1f} pkt/s", "icon": "⚡", "color": "#b45309"},
]
U.render_kpi_row(kpis)

st.caption("IAT is computed per flow (both directions, chronological). Throughput and packet rate are per-flow averages over flow lifetime.")
st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

# 4. Tabs for Visualizations
smp = U.sample(pk_s)
t1, t2, t3, t4 = st.tabs([
    f"📦 {t('ta_tab_ps')}",
    f"⏱️ {t('ta_tab_iat')}",
    f"📈 {t('ta_tab_thr')}",
    f"📊 {t('ta_tab_cmp')}"
])

# Tab 1: Packet Size Distribution
with t1:
    fig = px.histogram(
        smp, x="pkt_len", color="label", nbins=60, barmode="overlay", opacity=0.65,
        histnorm="probability", color_discrete_map=U.CLASS_COLORS,
        labels={"pkt_len": "Packet size [bytes]", "label": t("filter_class")},
    )
    U.style_fig(fig, title=t("ta_tab_ps"), x_title="Packet size [bytes]", y_title="Probability Fraction")
    U.plot(fig, key="ps")

    # Dynamic Takeaway computation
    g_pk = pk.groupby("label")["pkt_len"].mean()
    voip_mean = float(g_pk.get("VoIP", 160))
    web_mean = float(g_pk.get("Web", 1000))
    vid_mean = float(g_pk.get("Video", 1200))
    U.chart_takeaway("ta_ps_how", "ta_ps_takeaway",
                     takeaway_kw={"voip_mean": voip_mean, "web_mean": web_mean, "vid_mean": vid_mean})

# Tab 2: Inter-Arrival Time Distribution
with t2:
    d = smp.dropna(subset=["iat"])
    d = d[d["iat"] > 0].copy()
    d["log10_iat_ms"] = np.log10(d["iat"] * 1e3)
    fig = px.histogram(
        d, x="log10_iat_ms", color="label", nbins=80, barmode="overlay", opacity=0.65,
        histnorm="probability", color_discrete_map=U.CLASS_COLORS,
        labels={"log10_iat_ms": "log10( IAT [ms] )", "label": t("filter_class")},
    )
    U.style_fig(fig, title=t("ta_tab_iat"), x_title="log10( IAT [ms] )", y_title="Probability Fraction")
    U.plot(fig, key="iat")

    # Dynamic Takeaway computation
    g_iat = pk[pk["label"] == "VoIP"]["iat"].mean() * 1e3
    voip_iat = float(g_iat) if not np.isnan(g_iat) else 20.0
    U.chart_takeaway("ta_iat_how", "ta_iat_takeaway", takeaway_kw={"voip_iat": voip_iat})

# Tab 3: Throughput & Packet Rate Over Time
with t3:
    ts_run = st.selectbox(t("filter_runs"), runs, key="ts_run",
                          help="Select simulation run to visualize continuous window throughput.")
    cc = st.columns(2)
    thr = U.timeseries(wn, ts_run, "throughput_bps", labels)
    thr["throughput_mbps"] = thr["throughput_bps"] / 1e6
    f1 = px.line(
        thr, x="window_start", y="throughput_mbps", color="label", color_discrete_map=U.CLASS_COLORS,
        labels={"window_start": "Simulation time [s]", "throughput_mbps": "Throughput [Mbit/s]", "label": t("filter_class")},
    )
    U.style_fig(f1, title=f"Throughput Over Time ({ts_run})", x_title="Simulation Time [s]", y_title="Throughput [Mbit/s]")
    with cc[0]:
        U.plot(f1, key="thr")

    rate = U.timeseries(wn, ts_run, "packet_rate", labels)
    f2 = px.line(
        rate, x="window_start", y="packet_rate", color="label", color_discrete_map=U.CLASS_COLORS,
        labels={"window_start": "Simulation time [s]", "packet_rate": "Packet rate [packets/s]", "label": t("filter_class")},
    )
    U.style_fig(f2, title=f"Packet Rate Over Time ({ts_run})", x_title="Simulation Time [s]", y_title="Packet Rate [pkts/s]")
    with cc[1]:
        U.plot(f2, key="rate")

    # Dynamic Takeaway computation
    peak_thr = float(thr["throughput_mbps"].max()) if not thr.empty else 0.0
    peak_rate = float(rate["packet_rate"].max()) if not rate.empty else 0.0
    U.chart_takeaway("ta_thr_how", "ta_thr_takeaway",
                     takeaway_kw={"peak_thr": peak_thr, "peak_rate": peak_rate})

# Tab 4: Traffic Comparison
with t4:
    agg = (pk[pk["label"].isin(labels)].groupby("label")
           .agg(packets=("pkt_len", "size"), bytes=("pkt_len", "sum"), mean_size=("pkt_len", "mean"),
                mean_iat_ms=("iat", lambda s: s.mean() * 1e3)).reindex(labels).reset_index())
    agg["MB"] = agg["bytes"] / 1e6

    cc = st.columns(2)
    with cc[0]:
        f_cmp1 = px.bar(
            agg, x="label", y="packets", color="label", color_discrete_map=U.CLASS_COLORS, log_y=True,
            labels={"packets": "Packets (log)", "label": t("filter_class")},
        )
        U.style_fig(f_cmp1, title="Total Packets per Class (Log Scale)", y_title="Packets")
        U.plot(f_cmp1, key="cmp1")

    with cc[1]:
        f_cmp2 = px.bar(
            agg, x="label", y="MB", color="label", color_discrete_map=U.CLASS_COLORS, log_y=True,
            labels={"MB": "Volume [MB] (log)", "label": t("filter_class")},
        )
        U.style_fig(f_cmp2, title="Total Data Volume (Log Scale)", y_title="Data Volume [MB]")
        U.plot(f_cmp2, key="cmp2")

    U.show_df(agg.round(3))

    # Dynamic Takeaway computation
    top_vol_row = agg.sort_values("MB", ascending=False).iloc[0]
    top_pkt_row = agg.sort_values("packets", ascending=False).iloc[0]
    U.chart_takeaway(
        "ta_cmp_how", "ta_cmp_takeaway",
        takeaway_kw={
            "top_vol_class": str(top_vol_row["label"]),
            "top_vol_mb": float(top_vol_row["MB"]),
            "top_pkt_class": str(top_pkt_row["label"]),
            "top_pkt_count": int(top_pkt_row["packets"])
        }
    )
