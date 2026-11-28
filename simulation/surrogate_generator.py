"""Python SURROGATE traffic generator -- NOT ns-3.

Purpose: allow the analysis/ML/dashboard pipeline to be exercised on machines where ns-3 is
not installed. It reproduces the *structure* of the ns-3 model in simulation/traffic-analysis.cc
(same topology semantics, same ports, same application behaviour, same pcap link type) with a
crude analytical TCP approximation (slow-start-like flights, delayed ACKs, fixed fair share of
the bottleneck). It does NOT model congestion control, queueing or loss.

Every run configuration written by this module carries  "backend": "python-surrogate"  so that
the datasets, reports and dashboard can never mistake it for ns-3 output.
"""
from __future__ import annotations

import json
import math
import re
import struct
from pathlib import Path

import numpy as np

VOIP_PORT, WEB_PORT, VIDEO_PORT = 5004, 8080, 8081
TCP_HDR = 32          # TCP header with timestamp option (ns-3 default)
TCP_HDR_SYN = 40
FLAGS = {"F": 0x01, "S": 0x02, "R": 0x04, "P": 0x08, "A": 0x10}


def parse_rate(s) -> float:
    """'20Mbps' -> 20e6 (bit/s)"""
    m = re.fullmatch(r"\s*([\d.]+)\s*([kMG]?)bps\s*", str(s))
    if not m:
        raise ValueError(f"bad data rate {s!r}")
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6, "G": 1e9}[m.group(2)]


def parse_delay(s) -> float:
    """'10ms' -> 0.01 (s)"""
    m = re.fullmatch(r"\s*([\d.]+)\s*(ms|us|s)\s*", str(s))
    if not m:
        raise ValueError(f"bad delay {s!r}")
    return float(m.group(1)) * {"s": 1.0, "ms": 1e-3, "us": 1e-6}[m.group(2)]


class _Events:
    def __init__(self):
        self.rows = []

    def add(self, ts, src, dst, proto, sport, dport, ip_len, flags="", tcp_hdr=TCP_HDR):
        self.rows.append((ts, src, dst, proto, sport, dport, int(ip_len), flags, tcp_hdr))


def _tcp_connect(ev, ct, c_ip, c_port, s_ip, s_port, ow):
    """3-way handshake. Returns client-side time at which the connection is established."""
    ev.add(ct + ow, c_ip, s_ip, "TCP", c_port, s_port, 20 + TCP_HDR_SYN, "S", TCP_HDR_SYN)
    ev.add(ct + ow + 2e-5, s_ip, c_ip, "TCP", s_port, c_port, 20 + TCP_HDR_SYN, "SA", TCP_HDR_SYN)
    ev.add(ct + 3 * ow, c_ip, s_ip, "TCP", c_port, s_port, 20 + TCP_HDR, "A")
    return ct + 2 * ow


class _TcpConn:
    """Very small analytical TCP model: request up, response down in slow-start-like flights."""

    def __init__(self, ev, rng, c_ip, c_port, s_ip, s_port, ow, rate_bps, mss):
        self.ev, self.rng = ev, rng
        self.c_ip, self.c_port, self.s_ip, self.s_port = c_ip, c_port, s_ip, s_port
        self.ow, self.rate, self.mss = ow, rate_bps, mss
        self.cwnd = 10
        self.last_active = -1e9

    def request(self, ct, req_len, obj_bytes):
        """Client sends a request at client-time ct; returns client-time of object completion."""
        ev, ow, mss = self.ev, self.ow, self.mss
        if ct - self.last_active > 1.0:
            self.cwnd = 10  # idle restart
        ev.add(ct + ow, self.c_ip, self.s_ip, "TCP", self.c_port, self.s_port,
               20 + TCP_HDR + req_len, "PA")
        t_flight = ct + ow + 1e-3           # server time when it starts replying
        nseg = max(1, math.ceil(obj_bytes / mss))
        sent, last_seg_ts = 0, t_flight
        while sent < nseg:
            flight = min(self.cwnd, nseg - sent)
            for k in range(flight):
                size = mss if (sent + k) < nseg - 1 or obj_bytes % mss == 0 else obj_bytes % mss
                ser = (size + 20 + TCP_HDR) * 8.0 / self.rate * self.rng.uniform(0.9, 1.1)
                ts = t_flight + k * ser
                ev.add(ts, self.s_ip, self.c_ip, "TCP", self.s_port, self.c_port,
                       20 + TCP_HDR + size, "A")
                last_seg_ts = ts
                if (k % 2) == 1 or k == flight - 1:    # delayed ACK every 2 segments
                    ev.add(ts + 2 * ow + 1e-4, self.c_ip, self.s_ip, "TCP", self.c_port,
                           self.s_port, 20 + TCP_HDR, "A")
            flight_len = last_seg_ts - t_flight
            t_flight = t_flight + max(flight_len + 1e-4, 2 * ow + 2e-4)
            sent += flight
            self.cwnd = min(self.cwnd * 2, 120)
        self.last_active = last_seg_ts
        return last_seg_ts + ow            # client receives last segment


def _gen_voip(ev, c_ip, s_ip, port, start, stop, size, interval, ow, rng):
    t = start
    sport = port_ephemeral = 49153 + int(rng.integers(0, 1000))
    ip_len = 20 + 8 + size
    while t < stop:
        ev.add(t + ow, c_ip, s_ip, "UDP", sport, port, ip_len)
        ev.add(t + ow + 2e-5, s_ip, c_ip, "UDP", port, sport, ip_len)   # echo reply
        t += interval


def _gen_web(ev, rng, c_ip, c_port, s_ip, start, stop, ow, rate, mss, think):
    conn = _TcpConn(ev, rng, c_ip, c_port, s_ip, WEB_PORT, ow, rate, mss)
    ct = _tcp_connect(ev, start, c_ip, c_port, s_ip, WEB_PORT, ow)
    while ct < stop:
        n_objs = min(8, 1 + int(rng.uniform(0, 8)))
        for _ in range(n_objs):
            if ct >= stop:
                break
            size = int(np.clip(rng.lognormal(9.8, 1.4), 400, 2_000_000))
            req = int(rng.uniform(250, 700))
            ct = conn.request(ct, req, size)
            ct += min(rng.exponential(0.05), 1.0)
        ct += 0.3 + min(rng.exponential(think), 20.0)


def _gen_video(ev, rng, c_ip, c_port, s_ip, start, stop, ow, rate, mss, top_mbps, seg_dur):
    ladder = [0.35 * top_mbps * 1e6, 0.65 * top_mbps * 1e6, 1.0 * top_mbps * 1e6]
    conn = _TcpConn(ev, rng, c_ip, c_port, s_ip, VIDEO_PORT, ow, rate, mss)
    ct = _tcp_connect(ev, start, c_ip, c_port, s_ip, VIDEO_PORT, ow)
    level, buffer, playing, seg_idx, last_upd = 1, 0.0, False, 0, ct
    sigma = 0.25
    while ct < stop:
        f = float(np.clip(rng.lognormal(-0.5 * sigma * sigma, sigma), 0.5, 2.0))
        nbytes = int(ladder[level] * seg_dur / 8.0 * f)
        t_req = ct
        ct = conn.request(ct, int(rng.uniform(300, 500)), nbytes)
        dt = max(1e-3, ct - t_req)
        thr = nbytes * 8.0 / dt
        if playing:
            buffer = max(0.0, buffer - (ct - last_upd))
        last_upd = ct
        buffer += seg_dur
        seg_idx += 1
        if not playing and seg_idx >= 2:
            playing, last_upd = True, ct
        level = max([i for i, b in enumerate(ladder) if b <= 0.8 * thr] or [0])
        ct += max(0.0, buffer - 12.0)


def _write_pcap(path: Path, rows, snaplen=128):
    """Classic pcap, link type 9 (PPP) exactly like ns-3 point-to-point devices.
    Records are truncated to headers (snaplen) with the true length in orig_len."""
    ident = 0
    with open(path, "wb") as fh:
        fh.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, snaplen, 9))
        for ts, src, dst, proto, sport, dport, ip_len, flags, tcp_hdr in rows:
            ident = (ident + 1) & 0xFFFF
            ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, min(ip_len, 65535), ident, 0x4000, 64,
                             6 if proto == "TCP" else 17, 0,
                             bytes(int(x) for x in src.split(".")),
                             bytes(int(x) for x in dst.split(".")))
            if proto == "TCP":
                fl = sum(FLAGS[c] for c in flags)
                tp = struct.pack("!HHIIBBHHH", sport, dport, ident * 1000, 0, (tcp_hdr // 4) << 4,
                                 fl, 65535, 0, 0) + b"\x01\x01\x08\x0a" + b"\x00" * (tcp_hdr - 24)
            else:
                tp = struct.pack("!HHHH", sport, dport, ip_len - 20, 0)
            frame = b"\x00\x21" + ip + tp
            wire = 2 + ip_len
            sec = int(ts)
            usec = int(round((ts - sec) * 1e6))
            if usec >= 1_000_000:
                sec, usec = sec + 1, usec - 1_000_000
            cap = frame[:snaplen]
            fh.write(struct.pack("<IIII", sec, usec, len(cap), wire))
            fh.write(cap)


def generate_run(run_id, out_root, *, seed, run_number, duration, clients_per_class,
                 access_rate, access_delay, bottleneck_rate, bottleneck_delay,
                 voip_packet_size=160, voip_interval_ms=20.0, start_jitter=1.0,
                 tcp_segment_size=1448, video_top_mbps=2.0, video_segment_s=2.0,
                 web_mean_think_s=3.0, voip_start=1.0, web_start=1.0, video_start=1.0):
    out_root = Path(out_root)
    rng = np.random.default_rng(seed * 100003 + run_number)
    n = 3 * clients_per_class
    stop = duration + 1.0
    s_ip = "10.9.0.2"
    acc_bps, bot_bps = parse_rate(access_rate), parse_rate(bottleneck_rate)
    ow = parse_delay(access_delay) + parse_delay(bottleneck_delay)   # one-way client->capture point
    n_tcp = max(1, 2 * clients_per_class)
    voip_load = clients_per_class * 2 * (20 + 8 + voip_packet_size) * 8 / (voip_interval_ms / 1000)
    tcp_rate = min(acc_bps, max(1e5, (bot_bps - voip_load) * 0.95 / n_tcp))

    ev = _Events()
    clients = []
    for i in range(n):
        label = ["VoIP", "Web", "Video"][i % 3]
        base = {"VoIP": voip_start, "Web": web_start, "Video": video_start}[label]
        start = base + rng.uniform(0, start_jitter)
        c_ip = f"10.1.{i + 1}.1"
        clients.append({"index": i, "ip": c_ip, "label": label, "start_time": round(start, 6)})
        c_port = 49153 + i
        if label == "VoIP":
            _gen_voip(ev, c_ip, s_ip, VOIP_PORT, start, stop, voip_packet_size,
                      voip_interval_ms / 1000.0, ow, rng)
        elif label == "Web":
            _gen_web(ev, rng, c_ip, c_port, s_ip, start, stop, ow, tcp_rate, tcp_segment_size,
                     web_mean_think_s)
        else:
            _gen_video(ev, rng, c_ip, c_port, s_ip, start, stop, ow, tcp_rate, tcp_segment_size,
                       video_top_mbps, video_segment_s)

    rows = sorted((r for r in ev.rows if r[0] <= stop + 1.0), key=lambda r: r[0])
    pcap_dir = out_root / "pcap"
    pcap_dir.mkdir(parents=True, exist_ok=True)
    pcap_path = pcap_dir / f"{run_id}-{n + 1}-0.pcap"
    _write_pcap(pcap_path, rows)

    cfg = {
        "run_id": run_id, "backend": "python-surrogate", "seed": seed, "run_number": run_number,
        "duration": duration, "stop_time": stop, "server_ip": s_ip,
        "service_ports": {str(VOIP_PORT): "VoIP", str(WEB_PORT): "Web", str(VIDEO_PORT): "Video"},
        "params": {
            "clients_per_class": clients_per_class, "access_rate": access_rate,
            "access_delay": access_delay, "bottleneck_rate": bottleneck_rate,
            "bottleneck_delay": bottleneck_delay, "voip_packet_size": voip_packet_size,
            "voip_interval_ms": voip_interval_ms, "start_jitter": start_jitter,
            "tcp_segment_size": tcp_segment_size, "video_top_mbps": video_top_mbps,
            "video_segment_s": video_segment_s, "web_mean_think_s": web_mean_think_s,
            "voip_start": voip_start, "web_start": web_start, "video_start": video_start,
        },
        "clients": clients,
        "note": ("Generated by simulation/surrogate_generator.py, NOT by ns-3. "
                 "No FlowMonitor XML is produced for surrogate runs."),
    }
    (out_root / "config").mkdir(parents=True, exist_ok=True)
    with open(out_root / "config" / f"{run_id}.json", "w") as fh:
        json.dump(cfg, fh, indent=2)
    (out_root / "logs").mkdir(parents=True, exist_ok=True)
    with open(out_root / "logs" / f"{run_id}.log", "w") as fh:
        fh.write(f"[surrogate] run={run_id} seed={seed} packets={len(rows)} pcap={pcap_path.name}\n")
    return pcap_path, len(rows)
