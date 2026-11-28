"""Page 5 - Dataset Explorer (Browse, filter, inspect flows, and download datasets)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402
import utils as U  # noqa: E402
from analysis import common as C  # noqa: E402
from i18n import t  # noqa: E402

U.setup_page("de_title", "🗂️")
st.title(f"🗂️ {t('de_title')}")

# 1. "What am I looking at?" box
U.what_box("de_what_desc")

files = {
    "Window metrics (primary 1s)": C.WINDOW_CSV,
    "Flow metrics": C.FLOW_CSV,
    "Packet metrics": C.PACKET_CSV
}
for p in sorted(C.DATA_DIR.glob("window_metrics_*s.csv")):
    files[f"Window metrics ({p.stem.split('_')[-1]})"] = p
if (C.DATA_DIR / "flowmon_summary.csv").exists():
    files["FlowMonitor summary (ns-3)"] = C.DATA_DIR / "flowmon_summary.csv"

files = {k: v for k, v in files.items() if v.exists()}
if not files:
    st.error(t("data_source_no_data"))
    st.stop()

# 2. Dataset Selection & Filters
name = st.selectbox(
    t("de_select_dataset"),
    list(files.keys()),
    help=t("de_help_dataset")
)
df = U.load_csv(files[name])
st.caption(f"`{files[name].relative_to(C.ROOT)}` — {len(df):,} rows × {df.shape[1]} columns")

f1, f2 = st.columns(2)
if "label" in df.columns:
    sel = f1.multiselect(
        t("de_filter_class"),
        U.LABELS,
        default=U.LABELS,
        help=t("de_help_class")
    )
    df = df[df["label"].isin(sel)]
if "run_id" in df.columns:
    runs = sorted(df["run_id"].unique())
    rsel = f2.multiselect(
        t("de_filter_runs"),
        runs,
        default=runs,
        help=t("de_help_runs")
    )
    df = df[df["run_id"].isin(rsel)]

cols = st.multiselect(
    t("de_filter_cols"),
    list(df.columns),
    default=list(df.columns)[:14],
    help=t("de_help_cols")
)
if not cols:
    st.info("Please select at least one column to display.")
    st.stop()

n = st.slider(t("de_slider_rows"), 10, 2000, 200, step=10)
U.show_df(df[cols].head(n))
st.caption(t("de_rows_matching", match=len(df), show=min(n, len(df))))

# Download Buttons
c_dl1, c_dl2 = st.columns([1, 1])
with c_dl1:
    st.download_button(
        f"📥 {t('de_btn_download_filtered')}",
        df[cols].to_csv(index=False).encode("utf-8"),
        file_name=f"{files[name].stem}_filtered.csv",
        mime="text/csv",
        use_container_width=True
    )

with st.expander(f"📦 {t('de_download_originals')}", expanded=False):
    for k, p in files.items():
        if p.stat().st_size < 150 * 1024 * 1024:
            st.download_button(
                f"Download {p.name} ({U.fmt_bytes(p.stat().st_size)})",
                p.read_bytes(),
                file_name=p.name,
                mime="text/csv",
                key=f"dl_{p.name}"
            )

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 3. Numerical Summary
st.subheader(f"📊 {t('de_summary_title')}")
num = df[cols].select_dtypes("number")
if not num.empty:
    U.show_df(num.describe().T.round(4))

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 4. Individual Flow Inspector
st.subheader(f"🔬 {t('de_inspect_flow_title')}")
flows = U.load_csv(C.FLOW_CSV)
pk = U.load_csv(C.PACKET_CSV)
if flows is not None and pk is not None:
    c_fl1, c_fl2 = st.columns(2)
    lab = c_fl1.selectbox(t("de_flow_class"), U.LABELS, key="fl_class")
    available_flows = sorted(flows.loc[flows["label"] == lab, "flow_id"].unique())
    if not available_flows:
        st.info("No flows available for this class.")
    else:
        fid = c_fl2.selectbox(t("de_flow_id"), available_flows)
        row = flows[flows["flow_id"] == fid].iloc[0]
        with st.expander(f"Attributes of Flow {fid}", expanded=False):
            U.show_df(row.to_frame("value").astype(str))

        fp = pk[pk["flow_id"] == fid]
        if not fp.empty:
            t_lo, t_hi = float(fp["timestamp"].min()), float(fp["timestamp"].max())
            span = st.slider(t("de_time_range"), t_lo, t_hi, (t_lo, min(t_hi, t_lo + 10.0)))
            fps = fp[(fp["timestamp"] >= span[0]) & (fp["timestamp"] <= span[1])]

            fig_flow = px.scatter(
                fps, x="timestamp", y="pkt_len", color="direction",
                hover_data=["tcp_flags", "iat"] if "tcp_flags" in fps.columns else ["iat"],
                labels={"timestamp": "Time [s]", "pkt_len": "Packet size [B]", "direction": "Direction"},
                color_discrete_map={"upstream": "#0ea5e9", "downstream": "#6c5ce7", "up": "#0ea5e9", "down": "#6c5ce7"}
            )
            U.style_fig(fig_flow, title=f"Timeline of Packets for Flow {fid}", height=380,
                        x_title="Timestamp [s]", y_title="Packet Size [bytes]")
            U.plot(fig_flow, key="flowpk")

            # Dynamic Takeaway computation
            n_pkts = len(fps)
            n_up = int((fps["direction"].isin(["upstream", "up"])).sum())
            n_down = int((fps["direction"].isin(["downstream", "down"])).sum())
            dur = (span[1] - span[0])
            U.chart_takeaway(
                "de_flow_chart_how", "de_flow_chart_takeaway",
                how_kw={"fid": fid},
                takeaway_kw={"fid": fid, "n_pkts": n_pkts, "up_pkts": n_up, "down_pkts": n_down, "dur": dur}
            )
