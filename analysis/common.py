"""Shared paths, constants and helpers. All paths are resolved relative to this file,
so every script works regardless of the current working directory."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIM_DIR = ROOT / "simulation"
RESULTS_DIR = SIM_DIR / "results"
PCAP_DIR = RESULTS_DIR / "pcap"
FLOWMON_DIR = RESULTS_DIR / "flowmon"
RUNCFG_DIR = RESULTS_DIR / "config"
LOG_DIR = RESULTS_DIR / "logs"
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
OUT_DIR = ROOT / "outputs"
CHART_DIR = OUT_DIR / "charts"
REPORT_DIR = OUT_DIR / "reports"

PACKET_CSV = DATA_DIR / "packet_metrics.csv"
FLOW_CSV = DATA_DIR / "flow_metrics.csv"
WINDOW_CSV = DATA_DIR / "window_metrics.csv"

LABELS = ["VoIP", "Web", "Video"]
LABEL_COLORS = {"VoIP": "#2a9d8f", "Web": "#e9a23b", "Video": "#6c5ce7"}

# --- ML feature definitions -------------------------------------------------------
# Only traffic *metadata* statistics. Ports, IP addresses, flow ids, run ids, labels and
# timestamps are deliberately NOT model inputs (they would allow trivial classification
# or leak the experiment structure).
WINDOW_STAT_FEATURES = [
    "packet_count", "total_bytes", "mean_pkt_size", "std_pkt_size", "min_pkt_size",
    "max_pkt_size", "mean_iat", "std_iat", "min_iat", "max_iat", "packet_rate",
    "throughput_bps", "up_pkts", "down_pkts", "frac_up_pkts", "frac_up_bytes",
]
PROTOCOL_FEATURE = "is_tcp"
FEATURES_MAIN = WINDOW_STAT_FEATURES + [PROTOCOL_FEATURE]
FEATURES_NO_PROTOCOL = list(WINDOW_STAT_FEATURES)
EXPERIMENTS = {"main": FEATURES_MAIN, "no_protocol": FEATURES_NO_PROTOCOL}
# Columns kept only as metadata (never fed to models)
METADATA_COLUMNS = ["run_id", "flow_id", "label", "server_port", "window_start", "protocol",
                    "backend"]

for _d in (PCAP_DIR, FLOWMON_DIR, RUNCFG_DIR, LOG_DIR, DATA_DIR, MODELS_DIR, CHART_DIR,
           REPORT_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=_json_default)


def _json_default(o):
    try:
        import numpy as np
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
    except Exception:  # pragma: no cover
        pass
    return str(o)
