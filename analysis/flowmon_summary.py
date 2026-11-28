"""Parse ns-3 FlowMonitor XML files into a tidy CSV (only present for ns-3 runs)."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd


def _ns(v: str) -> float:
    """'+1000000000.0ns' -> seconds"""
    m = re.match(r"([+-]?[\d.eE+-]+)ns", v or "")
    return float(m.group(1)) * 1e-9 if m else float("nan")


def parse_flowmon(path) -> pd.DataFrame:
    root = ET.parse(path).getroot()
    cls = {}
    for f in root.iter("Flow"):
        if f.get("sourceAddress"):
            cls[f.get("flowId")] = (f.get("sourceAddress"), f.get("destinationAddress"),
                                    f.get("protocol"), f.get("sourcePort"), f.get("destinationPort"))
    rows = []
    stats = root.find("FlowStats")
    if stats is None:
        return pd.DataFrame()
    for f in stats.findall("Flow"):
        fid = f.get("flowId")
        src, dst, proto, sp, dp = cls.get(fid, (None,) * 5)
        txp, rxp = int(f.get("txPackets", 0)), int(f.get("rxPackets", 0))
        rows.append({
            "flow_id_fm": int(fid), "src_ip": src, "dst_ip": dst,
            "protocol_num": int(proto) if proto else None,
            "src_port": int(sp) if sp else None, "dst_port": int(dp) if dp else None,
            "tx_packets": txp, "rx_packets": rxp, "lost_packets": int(f.get("lostPackets", 0)),
            "tx_bytes": int(f.get("txBytes", 0)), "rx_bytes": int(f.get("rxBytes", 0)),
            "mean_delay_s": _ns(f.get("delaySum")) / rxp if rxp else float("nan"),
            "mean_jitter_s": _ns(f.get("jitterSum")) / (rxp - 1) if rxp > 1 else float("nan"),
        })
    return pd.DataFrame(rows)


def summarize_dir(flowmon_dir, run_cfgs=None) -> pd.DataFrame:
    frames = []
    for p in sorted(Path(flowmon_dir).glob("*.xml")):
        try:
            df = parse_flowmon(p)
        except ET.ParseError:
            continue
        df.insert(0, "run_id", p.stem)
        frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
