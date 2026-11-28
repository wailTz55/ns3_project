#!/usr/bin/env bash
# Full workflow: simulation -> PCAP/FlowMonitor -> metrics -> datasets -> EDA -> ML -> evaluation.
# Works from any directory.  Configure with environment variables, e.g.
#   BACKEND=ns3 NS3_DIR=~/ns-3-dev RUNS=12 DURATION=90 ./run_pipeline.sh
#   BACKEND=surrogate RUNS=4 DURATION=20 ./run_pipeline.sh        # quick test without ns-3
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
BACKEND="${BACKEND:-auto}"          # auto | ns3 | surrogate
RUNS="${RUNS:-}"                    # empty -> value from simulation/config/default_experiment.json
DURATION="${DURATION:-}"
CLIENTS_PER_CLASS="${CLIENTS_PER_CLASS:-}"
SEED="${SEED:-}"
NS3_DIR="${NS3_DIR:-}"
WINDOW="${WINDOW:-1}"               # primary window length [s]
EXTRA_WINDOWS="${EXTRA_WINDOWS:-5}" # additional window lengths [s]
READER="${READER:-auto}"            # auto | scapy | builtin
TEST_FRAC="${TEST_FRAC:-0.3}"       # fraction of *runs* held out for testing
ML_SEED="${ML_SEED:-42}"

mkdir -p outputs/reports
LOG="outputs/reports/pipeline.log"
exec > >(tee "$LOG") 2>&1

step() { echo; echo "=================== $* ==================="; }

step "0/7  environment"
"$PYTHON" --version
"$PYTHON" - <<'PY'
import importlib
for m in ("numpy","pandas","sklearn","matplotlib","joblib","scapy","plotly","streamlit"):
    try:
        mod = importlib.import_module(m); print(f"  {m:12s} {getattr(mod,'__version__','ok')}")
    except Exception:
        print(f"  {m:12s} NOT INSTALLED" + ("  (optional for the pipeline; built-in reader is used)" if m=="scapy" else
              "  (needed only for the dashboard)" if m in ("plotly","streamlit") else "  <-- required"))
PY

step "1/7  simulation (backend=$BACKEND)  -> PCAP + FlowMonitor + configs + logs"
SIM_ARGS=(--backend "$BACKEND")
[[ -n "$RUNS" ]] && SIM_ARGS+=(--runs "$RUNS")
[[ -n "$DURATION" ]] && SIM_ARGS+=(--duration "$DURATION")
[[ -n "$CLIENTS_PER_CLASS" ]] && SIM_ARGS+=(--clients-per-class "$CLIENTS_PER_CLASS")
[[ -n "$SEED" ]] && SIM_ARGS+=(--seed "$SEED")
[[ -n "$NS3_DIR" ]] && SIM_ARGS+=(--ns3-dir "$NS3_DIR")
"$PYTHON" simulation/run_simulation.py "${SIM_ARGS[@]}"

step "2/7  extract packet / flow / window metrics"
"$PYTHON" analysis/extract_metrics.py --window "$WINDOW" --extra-windows $EXTRA_WINDOWS --reader "$READER"

step "3/7  validate datasets"
"$PYTHON" analysis/validate_datasets.py

step "4/7  exploratory analysis"
"$PYTHON" analysis/exploratory_analysis.py

step "5/7  train models (run-wise split)"
"$PYTHON" analysis/train_models.py --test-frac "$TEST_FRAC" --seed "$ML_SEED"

step "6/7  evaluate models on held-out runs"
"$PYTHON" analysis/evaluate_models.py

step "7/7  done"
echo "Datasets : $ROOT/data"
echo "Charts   : $ROOT/outputs/charts"
echo "Reports  : $ROOT/outputs/reports"
echo "Models   : $ROOT/models"
echo "Dashboard: streamlit run $ROOT/dashboard/app.py"
