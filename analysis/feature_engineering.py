"""Packet table -> flow-level and window-level metric tables.

Notes
* Packet size = on-wire frame length ("pkt_len"); IP size is kept separately ("ip_len").
* IAT is computed *per flow* on chronologically ordered packets (both directions of one
  5-tuple), so timestamps of unrelated flows are never mixed.
* Windows are aligned to absolute simulation time (floor(t / W) * W). Windows in which a flow
  has no packets are not emitted (documented limitation).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def add_iat(pk: pd.DataFrame) -> pd.DataFrame:
    """Sort by (flow, time) and add per-flow IAT (seconds). First packet of a flow -> NaN."""
    pk = pk.sort_values(["flow_id", "timestamp", "pkt_index"], kind="mergesort").reset_index(drop=True)
    pk["iat"] = pk.groupby("flow_id")["timestamp"].diff()
    return pk


def build_flow_metrics(pk: pd.DataFrame) -> pd.DataFrame:
    g = pk.groupby("flow_id", sort=True)
    fm = g.agg(
        run_id=("run_id", "first"), backend=("backend", "first"), label=("label", "first"),
        protocol=("protocol", "first"), server_port=("server_port", "first"),
        first_ts=("timestamp", "min"), last_ts=("timestamp", "max"),
        packet_count=("pkt_len", "size"), total_bytes=("pkt_len", "sum"),
        mean_pkt_size=("pkt_len", "mean"), std_pkt_size=("pkt_len", "std"),
        min_pkt_size=("pkt_len", "min"), max_pkt_size=("pkt_len", "max"),
        mean_iat=("iat", "mean"), std_iat=("iat", "std"),
        min_iat=("iat", "min"), max_iat=("iat", "max"),
        up_pkts=("is_up", "sum"),
    ).reset_index()
    up_bytes = pk[pk["is_up"] == 1].groupby("flow_id")["pkt_len"].sum()
    fm["up_bytes"] = fm["flow_id"].map(up_bytes).fillna(0).astype(float)
    fm["down_pkts"] = fm["packet_count"] - fm["up_pkts"]
    fm["down_bytes"] = fm["total_bytes"] - fm["up_bytes"]
    fm["duration"] = fm["last_ts"] - fm["first_ts"]
    dur = fm["duration"].where(fm["duration"] > 0)
    fm["packet_rate"] = (fm["packet_count"] / dur).fillna(0.0)
    fm["throughput_bps"] = (fm["total_bytes"] * 8.0 / dur).fillna(0.0)
    fm["frac_up_pkts"] = fm["up_pkts"] / fm["packet_count"]
    fm["frac_up_bytes"] = fm["up_bytes"] / fm["total_bytes"]
    fm["is_tcp"] = (fm["protocol"] == "TCP").astype(int)
    fm["std_pkt_size"] = fm["std_pkt_size"].fillna(0.0)
    fm["std_iat"] = fm["std_iat"].fillna(0.0)
    return fm


def build_window_metrics(pk: pd.DataFrame, window_s: float = 1.0) -> pd.DataFrame:
    if window_s <= 0:
        raise ValueError("window_s must be > 0")
    pk = pk.copy()
    pk["window_start"] = np.floor(pk["timestamp"] / window_s) * window_s
    keys = ["run_id", "flow_id", "window_start"]
    g = pk.groupby(keys, sort=True)
    wm = g.agg(
        backend=("backend", "first"), label=("label", "first"), protocol=("protocol", "first"),
        server_port=("server_port", "first"),
        packet_count=("pkt_len", "size"), total_bytes=("pkt_len", "sum"),
        mean_pkt_size=("pkt_len", "mean"), std_pkt_size=("pkt_len", "std"),
        min_pkt_size=("pkt_len", "min"), max_pkt_size=("pkt_len", "max"),
        mean_iat=("iat", "mean"), std_iat=("iat", "std"),
        min_iat=("iat", "min"), max_iat=("iat", "max"),
        up_pkts=("is_up", "sum"),
    ).reset_index()
    up_bytes = (pk[pk["is_up"] == 1].groupby(keys)["pkt_len"].sum().rename("up_bytes").reset_index())
    wm = wm.merge(up_bytes, on=keys, how="left")
    wm["up_bytes"] = wm["up_bytes"].fillna(0.0)
    wm["down_pkts"] = wm["packet_count"] - wm["up_pkts"]
    wm["window_s"] = window_s
    wm["packet_rate"] = wm["packet_count"] / window_s
    wm["throughput_bps"] = wm["total_bytes"] * 8.0 / window_s
    wm["frac_up_pkts"] = wm["up_pkts"] / wm["packet_count"]
    wm["frac_up_bytes"] = wm["up_bytes"] / wm["total_bytes"]
    wm["is_tcp"] = (wm["protocol"] == "TCP").astype(int)
    wm["std_pkt_size"] = wm["std_pkt_size"].fillna(0.0)
    wm["std_iat"] = wm["std_iat"].fillna(0.0)
    # window containing only the very first packet of a flow has undefined IAT -> drop
    before = len(wm)
    wm = wm.dropna(subset=["mean_iat", "min_iat", "max_iat"]).reset_index(drop=True)
    wm.attrs["dropped_undefined_iat"] = before - len(wm)
    return wm
