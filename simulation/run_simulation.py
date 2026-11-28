#!/usr/bin/env python3
"""Run the traffic simulation (ns-3 if available, otherwise the clearly-labelled surrogate).

Examples
  python3 simulation/run_simulation.py --backend auto --runs 10 --duration 60
  python3 simulation/run_simulation.py --backend ns3 --ns3-dir ~/ns-3-dev
  python3 simulation/run_simulation.py --backend surrogate --runs 3 --duration 20
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import surrogate_generator as sg  # noqa: E402

CC_FILE = HERE / "traffic-analysis.cc"
DEFAULT_CFG = HERE / "config" / "default_experiment.json"
RESULTS = HERE / "results"


def log(msg):
    print(f"[simulation] {msg}", flush=True)


# ------------------------------------------------------------------ ns-3 discovery
def find_ns3(explicit=None):
    cands = []
    if explicit:
        cands.append(explicit)
    if os.environ.get("NS3_DIR"):
        cands.append(os.environ["NS3_DIR"])
    home = str(Path.home())
    for pat in (f"{home}/ns-3-dev", f"{home}/ns-3*", f"{home}/ns-allinone-3*/ns-3*",
                f"{home}/workspace/ns-3*", "/opt/ns-3*", "/usr/local/ns-3*", "/opt/ns-allinone-3*/ns-3*"):
        cands.extend(sorted(glob.glob(pat), reverse=True))
    for c in cands:
        p = Path(c).expanduser()
        if (p / "ns3").exists() or (p / "waf").exists():
            return p.resolve()
    return None


def ns3_info(ns3_dir: Path):
    ver = "unknown"
    vf = ns3_dir / "VERSION"
    if vf.exists():
        ver = vf.read_text().strip()
    mode = "cmake" if (ns3_dir / "ns3").exists() else "waf"
    return {"dir": str(ns3_dir), "version": ver, "build_system": mode}


def ns3_prepare(ns3_dir: Path, info):
    scratch = ns3_dir / "scratch"
    scratch.mkdir(exist_ok=True)
    shutil.copy2(CC_FILE, scratch / "traffic-analysis.cc")
    log(f"copied {CC_FILE.name} -> {scratch}")
    if info["build_system"] == "cmake":
        cmd = [str(ns3_dir / "ns3"), "run", "traffic-analysis --PrintHelp"]
    else:
        cmd = [str(ns3_dir / "waf"), "--run", "scratch/traffic-analysis --PrintHelp"]
    log("compiling: " + " ".join(cmd))
    r = subprocess.run(cmd, cwd=ns3_dir, capture_output=True, text=True)
    (RESULTS / "logs").mkdir(parents=True, exist_ok=True)
    (RESULTS / "logs" / "ns3_build.log").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr)
    if r.returncode != 0:
        tail = (r.stdout + r.stderr)[-3000:]
        log("ns-3 build FAILED. Last output:\n" + tail)
        log("Hint (CMake ns-3): if the target is not found run './ns3 configure' once in the ns-3 "
            "directory so the new scratch file is detected.")
        return False
    log("compilation OK")
    return True


def ns3_run_one(ns3_dir, info, args_list):
    arg_str = " ".join(args_list)
    if info["build_system"] == "cmake":
        cmd = [str(ns3_dir / "ns3"), "run", "--no-build", f"traffic-analysis {arg_str}"]
    else:
        cmd = [str(ns3_dir / "waf"), "--run", f"scratch/traffic-analysis {arg_str}", "--no-build"]
    r = subprocess.run(cmd, cwd=ns3_dir, capture_output=True, text=True)
    return r, " ".join(cmd)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--config", default=str(DEFAULT_CFG))
    ap.add_argument("--backend", choices=["auto", "ns3", "surrogate"], default="auto")
    ap.add_argument("--ns3-dir", default=None)
    ap.add_argument("--runs", type=int)
    ap.add_argument("--duration", type=float)
    ap.add_argument("--clients-per-class", type=int)
    ap.add_argument("--seed", type=int, help="base seed")
    ap.add_argument("--out-dir", default=str(RESULTS))
    ap.add_argument("--no-clean", action="store_true", help="keep results of earlier invocations")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text())
    for k_cli, k_cfg in (("runs", "runs"), ("duration", "duration"),
                         ("clients_per_class", "clients_per_class"), ("seed", "base_seed")):
        v = getattr(args, k_cli)
        if v is not None:
            cfg[k_cfg] = v

    out = Path(args.out_dir).resolve()
    if not args.no_clean:
        for sub, pat in (("pcap", "*.pcap"), ("flowmon", "*.xml"), ("config", "*.json"), ("logs", "*")):
            for f in (out / sub).glob(pat):
                f.unlink()
    for sub in ("pcap", "flowmon", "config", "logs"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    # ---- backend selection
    ns3_dir = find_ns3(args.ns3_dir)
    backend = args.backend
    info = None
    if backend in ("auto", "ns3"):
        if ns3_dir:
            info = ns3_info(ns3_dir)
            log(f"ns-3 found: {info}")
            if not ns3_prepare(ns3_dir, info):
                if backend == "ns3":
                    sys.exit(2)
                log("falling back to the SURROGATE generator because the ns-3 build failed")
                backend = "surrogate"
            else:
                backend = "ns3"
        else:
            if backend == "ns3":
                log("ERROR: ns-3 not found. Pass --ns3-dir or set NS3_DIR (see README, 'ns-3 requirements').")
                sys.exit(2)
            backend = "surrogate"
    if backend == "surrogate":
        bar = "=" * 78
        log(bar)
        log("USING THE PYTHON SURROGATE GENERATOR -- this is NOT ns-3 output.")
        log("Install ns-3 and re-run (or pass --backend ns3) for the real simulation.")
        log(bar)

    conds = cfg["network_conditions"]
    summary = {"backend": backend, "ns3": info, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
               "python": platform.python_version(), "runs": [], "config": cfg}
    failures = 0
    t_all = time.time()
    for r in range(1, cfg["runs"] + 1):
        run_id = f"run_{r:03d}"
        cond = conds[(r - 1) % len(conds)]
        seed, t0 = cfg["base_seed"], time.time()
        common = dict(
            duration=cfg["duration"], clients_per_class=cfg["clients_per_class"], **cond,
            voip_packet_size=cfg["voip_packet_size"], voip_interval_ms=cfg["voip_interval_ms"],
            start_jitter=cfg["start_jitter"], tcp_segment_size=cfg["tcp_segment_size"],
            video_top_mbps=cfg["video_top_mbps"], video_segment_s=cfg["video_segment_s"],
            web_mean_think_s=cfg["web_mean_think_s"])
        ok, cmdline = True, ""
        if backend == "surrogate":
            try:
                _, npk = sg.generate_run(run_id, out, seed=seed, run_number=r, **common)
                log(f"{run_id}: surrogate wrote {npk} packets  cond={cond}")
            except Exception as exc:  # noqa: BLE001
                ok = False
                log(f"{run_id}: FAILED {exc!r}")
        else:
            a = [f"--duration={common['duration']}", f"--clientsPerClass={common['clients_per_class']}",
                 f"--accessRate={cond['access_rate']}", f"--accessDelay={cond['access_delay']}",
                 f"--bottleneckRate={cond['bottleneck_rate']}", f"--bottleneckDelay={cond['bottleneck_delay']}",
                 f"--voipPacketSize={common['voip_packet_size']}", f"--voipIntervalMs={common['voip_interval_ms']}",
                 f"--startJitter={common['start_jitter']}", f"--tcpSegSize={common['tcp_segment_size']}",
                 f"--videoMbps={common['video_top_mbps']}", f"--videoSegDur={common['video_segment_s']}",
                 f"--webThink={common['web_mean_think_s']}", f"--seed={seed}", f"--run={r}",
                 f"--outDir={out}", f"--runId={run_id}"]
            res, cmdline = ns3_run_one(ns3_dir, info, a)
            (out / "logs" / f"{run_id}.stdout.txt").write_text(res.stdout + "\n--- stderr ---\n" + res.stderr)
            pcaps = list((out / "pcap").glob(f"{run_id}-*.pcap"))
            xml = (out / "flowmon" / f"{run_id}.xml").exists()
            ok = res.returncode == 0 and bool(pcaps) and xml
            log(f"{run_id}: ns-3 rc={res.returncode} pcap_files={len(pcaps)} flowmon_xml={xml}")
            cfg_path = out / "config" / f"{run_id}.json"
            if cfg_path.exists():
                c = json.loads(cfg_path.read_text())
                c["ns3"] = info
                c["command"] = cmdline
                cfg_path.write_text(json.dumps(c, indent=2))
        summary["runs"].append({"run_id": run_id, "ok": ok, "seconds": round(time.time() - t0, 2),
                                "conditions": cond})
        failures += 0 if ok else 1
    summary["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    summary["total_seconds"] = round(time.time() - t_all, 2)
    summary["failed_runs"] = failures
    (out / "experiment_summary.json").write_text(json.dumps(summary, indent=2))
    log(f"done: backend={backend} runs={cfg['runs']} failed={failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
