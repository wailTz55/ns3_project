#!/usr/bin/env python3
"""Sanity checks on the generated datasets. Exit code 1 if any *critical* check fails."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import common as C  # noqa: E402


def main():
    checks = []

    def check(name, ok, detail="", critical=True):
        checks.append({"check": name, "passed": bool(ok), "detail": str(detail), "critical": critical})
        print(f"[validate] {'PASS' if ok else ('FAIL' if critical else 'WARN')}  {name}  {detail}")

    for p in (C.PACKET_CSV, C.FLOW_CSV, C.WINDOW_CSV):
        check(f"{p.name} exists", p.exists())
    if not all(p.exists() for p in (C.PACKET_CSV, C.FLOW_CSV, C.WINDOW_CSV)):
        C.write_json(C.REPORT_DIR / "validation_report.json", {"checks": checks, "ok": False})
        sys.exit(1)

    pk, fl, wn = (pd.read_csv(C.PACKET_CSV), pd.read_csv(C.FLOW_CSV), pd.read_csv(C.WINDOW_CSV))
    check("packet table non-empty", len(pk) > 0, len(pk))
    check("flow table non-empty", len(fl) > 0, len(fl))
    check("window table non-empty", len(wn) > 0, len(wn))
    for name, df in (("packet", pk), ("flow", fl), ("window", wn)):
        check(f"{name}: labels within {C.LABELS}", set(df["label"].unique()) <= set(C.LABELS),
              sorted(df["label"].unique()))
        check(f"{name}: all three classes present", set(df["label"].unique()) == set(C.LABELS),
              df["label"].value_counts().to_dict())
    # numeric validity
    num_cols = [c for c in C.FEATURES_MAIN if c in wn.columns]
    check("window features finite", np.isfinite(wn[num_cols].to_numpy(dtype=float)).all(),
          "NaN/inf found" if not np.isfinite(wn[num_cols].to_numpy(dtype=float)).all() else "")
    check("window features non-negative", (wn[num_cols] >= 0).all().all())
    check("packet sizes positive", (pk["pkt_len"] > 0).all() and (pk["ip_len"] > 0).all())
    check("timestamps non-negative", (pk["timestamp"] >= 0).all())
    check("IAT >= 0 (ignoring first packet of each flow)", (pk["iat"].dropna() >= 0).all())
    mono = pk.groupby("flow_id")["timestamp"].apply(lambda s: s.is_monotonic_increasing).all()
    check("timestamps monotonic within each flow", mono)
    check("IAT NaN only at first packet of each flow",
          pk["iat"].isna().sum() == pk["flow_id"].nunique(),
          f"NaN={pk['iat'].isna().sum()} flows={pk['flow_id'].nunique()}")
    check("each flow has exactly one label", (pk.groupby("flow_id")["label"].nunique() == 1).all())
    # label <-> protocol sanity (VoIP must be UDP; Web/Video must be TCP)
    exp_proto = {"VoIP": "UDP", "Web": "TCP", "Video": "TCP"}
    check("label/protocol consistent", (pk["protocol"] == pk["label"].map(exp_proto)).all())
    check("flow packet counts sum to packet table", int(fl["packet_count"].sum()) == len(pk),
          f"{int(fl['packet_count'].sum())} vs {len(pk)}")
    check("window packet counts <= packets", int(wn["packet_count"].sum()) <= len(pk))
    check("more than one run present (needed for run-wise split)", pk["run_id"].nunique() > 1,
          pk["run_id"].nunique(), critical=False)
    check("no ML feature is a port/address/id column",
          not (set(C.FEATURES_MAIN) & {"src_port", "dst_port", "server_port", "src_ip", "dst_ip",
                                      "flow_id", "run_id", "label"}))
    ok = all(c["passed"] for c in checks if c["critical"])
    C.write_json(C.REPORT_DIR / "validation_report.json", {"checks": checks, "ok": ok})
    print(f"[validate] {'ALL CRITICAL CHECKS PASSED' if ok else 'CRITICAL CHECKS FAILED'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
