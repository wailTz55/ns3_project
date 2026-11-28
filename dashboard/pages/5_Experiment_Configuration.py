"""Page 6 - Experiment Configuration (Inspect active setup, view logs, launch pipeline)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import utils as U  # noqa: E402
from analysis import common as C  # noqa: E402
from i18n import t  # noqa: E402

U.setup_page("ec_title", "⚙️")
st.title(f"⚙️ {t('ec_title')}")

# 1. "What am I looking at?" box
U.what_box("ec_what_desc")

# 2. Current Experiment Overview
st.subheader(f"🔍 {t('ec_current_title')}")
exp = U.load_json(C.RESULTS_DIR / "experiment_summary.json")
if exp:
    kpis_exp = [
        {"title": t("ec_kpi_backend"), "value": exp.get("backend", "?"), "icon": "⚙️", "color": U.PRIMARY_INDIGO},
        {"title": t("ec_kpi_failed"), "value": str(exp.get("failed_runs", 0)), "icon": "⚠️", "color": "#e11d48" if exp.get("failed_runs") else "#10b981"},
        {"title": t("ov_kpi_runs"), "value": str(len(exp.get("runs", []))), "icon": "🔄", "color": U.CLASS_COLORS["VoIP"]},
        {"title": "Total Runtime", "value": f"{exp.get('total_seconds', 0):.1f} s", "icon": "⏱️", "color": U.CLASS_COLORS["Web"]},
    ]
    U.render_kpi_row(kpis_exp)

    if exp.get("ns3"):
        st.markdown(t("ec_ns3_path", path=exp["ns3"]))

    st.markdown(f"**{t('ec_runs_breakdown')}**")
    runs_df = pd.DataFrame(exp["runs"])
    if not runs_df.empty:
        cond = pd.json_normalize(runs_df["conditions"])
        U.show_df(pd.concat([runs_df.drop(columns=["conditions"]), cond], axis=1))

    cfgs = sorted(C.RUNCFG_DIR.glob("run_*.json"))
    if cfgs:
        with st.expander(t("ec_per_run_cfg"), expanded=False):
            pick = st.selectbox("Run", [p.stem for p in cfgs])
            st.json(U.load_json(C.RUNCFG_DIR / f"{pick}.json"))
else:
    st.info("No active experiment found in outputs/reports/.")

st.markdown("<div style='height: 1.5rem;'></div>", unsafe_allow_html=True)

# 3. Launch a New Experiment
st.subheader(f"🚀 {t('ec_launch_title')}")
st.warning(f"⚠️ {t('ec_launch_warning')}")

with st.form("run_form"):
    c1, c2, c3 = st.columns(3)
    backend = c1.selectbox(
        t("ec_param_backend"),
        ["auto", "ns3", "surrogate"],
        help=t("ec_help_backend")
    )
    runs = c2.number_input(
        t("ec_param_runs"),
        3, 60, 6,
        help=t("ec_help_runs")
    )
    duration = c3.number_input(
        t("ec_param_duration"),
        5, 600, 30,
        help=t("ec_help_duration")
    )
    c4, c5, c6 = st.columns(3)
    cpc = c4.number_input(
        t("ec_param_cpc"),
        1, 20, 2,
        help=t("ec_help_cpc")
    )
    seed = c5.number_input(
        t("ec_param_seed"),
        0, 10**6, 42,
        help=t("ec_help_seed")
    )
    window = c6.number_input(
        t("ec_param_window"),
        0.5, 30.0, 1.0,
        help=t("ec_help_window")
    )
    ns3_dir = st.text_input(
        t("ec_param_ns3_dir"),
        value=os.environ.get("NS3_DIR", ""),
        help=t("ec_help_ns3_dir")
    )
    go = st.form_submit_button(f"⚡ {t('ec_btn_run')}")

if go:
    env = dict(
        os.environ,
        BACKEND=backend,
        RUNS=str(int(runs)),
        DURATION=str(int(duration)),
        CLIENTS_PER_CLASS=str(int(cpc)),
        SEED=str(int(seed)),
        WINDOW=str(window),
        PYTHON=sys.executable
    )
    if ns3_dir.strip():
        env["NS3_DIR"] = ns3_dir.strip()
    with st.spinner("Executing simulation and processing pipeline ..."):
        try:
            proc = subprocess.run(
                ["bash", str(C.ROOT / "run_pipeline.sh")],
                cwd=str(C.ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=3 * 3600
            )
            rc, out = proc.returncode, proc.stdout + proc.stderr
        except subprocess.TimeoutExpired:
            rc, out = -1, "Pipeline execution timed out after 3 hours."

    if rc == 0:
        st.success("Pipeline executed successfully (Exit Code 0). Reloading cached datasets ...")
        st.cache_data.clear()
    else:
        st.error(f"Pipeline failed (Exit Code {rc}). Detailed logs below:")
    st.code(out[-6000:] or "(no terminal output)")

st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

# 4. Logs & Defaults
st.subheader(f"📜 {t('ec_log_title')}")
log = C.REPORT_DIR / "pipeline.log"
if log.exists():
    with st.expander("outputs/reports/pipeline.log (recent entries)", expanded=False):
        st.code("\n".join(log.read_text(errors="replace").splitlines()[-80:]))

with st.expander(f"⚙️ {t('ec_defaults_title')}", expanded=False):
    st.json(U.load_json(C.SIM_DIR / "config" / "default_experiment.json"))
    st.caption("Command line equivalent: `BACKEND=auto RUNS=10 DURATION=60 ./run_pipeline.sh`")
