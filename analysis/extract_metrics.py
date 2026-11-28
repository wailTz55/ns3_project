#!/usr/bin/env python3
"""PCAP -> packet_metrics.csv, flow_metrics.csv, window_metrics.csv (metadata only).

usage: python3 analysis/extract_metrics.py [--window 1] [--extra-windows 5] [--reader auto|scapy|builtin]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import common as C  # noqa: E402
from analysis import feature_engineering as FE  # noqa: E402
from analysis import flowmon_summary  # noqa: E402
from analysis import pcap_io  # noqa: E402


def packets_for_run(pcap_path: Path, cfg: dict, reader: str) -> pd.DataFrame:
    server_ip = cfg["server_ip"]
    ports = {int(k): v for k, v in cfg["service_ports"].items()}
    rows, skipped = [], 0
    for i, r in enumerate(pcap_io.iter_packets(pcap_path, reader)):
        up = r["src_ip"] != server_ip              # client -> server
        if r["src_ip"] != server_ip and r["dst_ip"] != server_ip:
            skipped += 1
            continue
        if up:
            c_ip, c_port, s_port = r["src_ip"], r["src_port"], r["dst_port"]
        else:
            c_ip, c_port, s_port = r["dst_ip"], r["dst_port"], r["src_port"]
        label = ports.get(s_port)
        if label is None:
            skipped += 1
            continue
        rows.append((cfg["run_id"], cfg.get("backend", "unknown"), i, r["timestamp"], r["pkt_len"],
                     r["ip_len"], r["protocol"], r["src_ip"], r["dst_ip"], r["src_port"],
                     r["dst_port"], "up" if up else "down", int(up), r["tcp_flags"],
                     r["payload_len"], s_port, label,
                     f"{cfg['run_id']}|{r['protocol']}|{c_ip}:{c_port}>{server_ip}:{s_port}"))
    cols = ["run_id", "backend", "pkt_index", "timestamp", "pkt_len", "ip_len", "protocol", "src_ip",
            "dst_ip", "src_port", "dst_port", "direction", "is_up", "tcp_flags", "payload_len",
            "server_port", "label", "flow_id"]
    df = pd.DataFrame(rows, columns=cols)
    df.attrs["skipped"] = skipped
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=float, default=1.0, help="primary window length [s]")
    ap.add_argument("--extra-windows", type=float, nargs="*", default=[5.0],
                    help="additional window lengths -> window_metrics_<W>s.csv")
    ap.add_argument("--reader", choices=["auto", "scapy", "builtin"], default="auto")
    ap.add_argument("--pcap-dir", default=str(C.PCAP_DIR))
    args = ap.parse_args()

    t0 = time.time()
    pcaps = sorted(Path(args.pcap_dir).glob("run_*.pcap"))
    if not pcaps:
        sys.exit(f"[extract] no run_*.pcap files in {args.pcap_dir} -- run the simulation first")
    print(f"[extract] reader = {pcap_io.reader_name(args.reader)}; {len(pcaps)} pcap file(s)")
    if pcap_io.reader_name(args.reader) == "builtin":
        print("[extract] NOTE: scapy not installed -> built-in metadata-only pcap parser used "
              "(identical output schema). `pip install scapy` to use Scapy.")

    frames, skipped = [], 0
    for p in pcaps:
        run_id = p.name.split("-")[0]
        cfg = C.read_json(C.RUNCFG_DIR / f"{run_id}.json")
        if cfg is None:
            sys.exit(f"[extract] missing run config for {p.name}: {C.RUNCFG_DIR / (run_id + '.json')}")
        df = packets_for_run(p, cfg, args.reader)
        skipped += df.attrs.get("skipped", 0)
        print(f"[extract] {p.name}: {len(df)} packets (skipped {df.attrs.get('skipped', 0)})")
        frames.append(df)
    pk = pd.concat(frames, ignore_index=True)
    if pk.empty:
        sys.exit("[extract] no packets extracted")
    pk = FE.add_iat(pk)

    flows = FE.build_flow_metrics(pk)
    wins = {args.window: FE.build_window_metrics(pk, args.window)}
    for w in args.extra_windows or []:
        if w != args.window:
            wins[w] = FE.build_window_metrics(pk, w)

    pk.to_csv(C.PACKET_CSV, index=False)
    flows.to_csv(C.FLOW_CSV, index=False)
    wins[args.window].to_csv(C.WINDOW_CSV, index=False)
    for w, df in wins.items():
        if w != args.window:
            df.to_csv(C.DATA_DIR / f"window_metrics_{w:g}s.csv", index=False)

    # FlowMonitor summary (ns-3 runs only)
    fm = flowmon_summary.summarize_dir(C.FLOWMON_DIR)
    if not fm.empty:
        fm.to_csv(C.DATA_DIR / "flowmon_summary.csv", index=False)
        print(f"[extract] FlowMonitor summary: {len(fm)} flow records")

    proto_dist = (pk.groupby(["label", "protocol"]).agg(packets=("pkt_len", "size"),
                                                         bytes=("pkt_len", "sum")).reset_index())
    summary = {
        "backend": sorted(pk["backend"].unique().tolist()),
        "reader": pcap_io.reader_name(args.reader),
        "n_pcap_files": len(pcaps), "n_runs": int(pk["run_id"].nunique()),
        "n_packets": int(len(pk)), "n_flows": int(len(flows)),
        "n_windows": int(len(wins[args.window])), "primary_window_s": args.window,
        "windows_dropped_undefined_iat": int(wins[args.window].attrs.get("dropped_undefined_iat", 0)),
        "packets_skipped_non_service": int(skipped),
        "packets_by_label": pk["label"].value_counts().to_dict(),
        "flows_by_label": flows["label"].value_counts().to_dict(),
        "windows_by_label": wins[args.window]["label"].value_counts().to_dict(),
        "protocol_distribution": proto_dist.to_dict(orient="records"),
        "duration_s": float(pk["timestamp"].max() - pk["timestamp"].min()),
        "extraction_seconds": round(time.time() - t0, 2),
    }
    C.write_json(C.REPORT_DIR / "dataset_summary.json", summary)
    print(f"[extract] wrote {C.PACKET_CSV.name} ({len(pk)}), {C.FLOW_CSV.name} ({len(flows)}), "
          f"{C.WINDOW_CSV.name} ({len(wins[args.window])}) in {summary['extraction_seconds']} s")


if __name__ == "__main__":
    main()
