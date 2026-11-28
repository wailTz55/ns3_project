"""PCAP reading that yields *metadata only* (no payload bytes are ever inspected).

Two readers with an identical output schema:
  * Scapy reader   (preferred; used when scapy is installed)
  * Built-in reader (pure Python struct parser; fallback for environments without scapy)

Supported link types for the built-in reader: Ethernet (1), raw IP (101), Linux cooked (113),
PPP (9, what ns-3 point-to-point devices write).
"""
from __future__ import annotations

import struct
from typing import Dict, Iterator

TCP_FLAG_BITS = [(0x01, "F"), (0x02, "S"), (0x04, "R"), (0x08, "P"), (0x10, "A"), (0x20, "U"),
                 (0x40, "E"), (0x80, "C")]


def flags_to_str(v: int) -> str:
    return "".join(ch for bit, ch in TCP_FLAG_BITS if v & bit)


def scapy_available() -> bool:
    try:
        import scapy.all  # noqa: F401
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- built-in reader
def iter_packets_builtin(path) -> Iterator[Dict]:
    with open(path, "rb") as fh:
        gh = fh.read(24)
        if len(gh) < 24:
            return
        magic = gh[:4]
        if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            endian = "<"
        elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            endian = ">"
        else:
            raise ValueError(f"{path}: not a classic pcap file (magic={magic!r})")
        nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
        linktype = struct.unpack(endian + "I", gh[20:24])[0]
        l2 = {1: 14, 101: 0, 113: 16, 9: 2, 12: 0}.get(linktype)
        if l2 is None:
            raise ValueError(f"{path}: unsupported link type {linktype}")
        div = 1e9 if nano else 1e6
        rec_hdr = struct.Struct(endian + "IIII")
        while True:
            h = fh.read(16)
            if len(h) < 16:
                break
            ts_s, ts_f, caplen, wirelen = rec_hdr.unpack(h)
            data = fh.read(caplen)
            if len(data) < caplen:
                break
            ts = ts_s + ts_f / div
            if linktype == 1:
                if len(data) < 14 or data[12:14] != b"\x08\x00":
                    continue
            if linktype == 9:
                if len(data) < 2 or data[0:2] != b"\x00\x21":  # PPP protocol: IPv4
                    continue
            ip = data[l2:]
            if len(ip) < 20 or (ip[0] >> 4) != 4:
                continue
            ihl = (ip[0] & 0x0F) * 4
            ip_len = struct.unpack("!H", ip[2:4])[0]
            proto = ip[9]
            src = ".".join(str(b) for b in ip[12:16])
            dst = ".".join(str(b) for b in ip[16:20])
            rec = {"timestamp": ts, "pkt_len": wirelen, "ip_len": ip_len, "src_ip": src,
                   "dst_ip": dst, "tcp_flags": "", "payload_len": 0, "src_port": 0, "dst_port": 0}
            tp = ip[ihl:]
            if proto == 6 and len(tp) >= 14:
                sport, dport = struct.unpack("!HH", tp[0:4])
                doff = (tp[12] >> 4) * 4
                rec.update(protocol="TCP", src_port=sport, dst_port=dport,
                           tcp_flags=flags_to_str(tp[13]),
                           payload_len=max(0, ip_len - ihl - doff))
            elif proto == 17 and len(tp) >= 8:
                sport, dport = struct.unpack("!HH", tp[0:4])
                rec.update(protocol="UDP", src_port=sport, dst_port=dport,
                           payload_len=max(0, ip_len - ihl - 8))
            else:
                continue  # not TCP/UDP
            yield rec


# ---------------------------------------------------------------- scapy reader
def iter_packets_scapy(path) -> Iterator[Dict]:
    from scapy.all import IP, TCP, UDP, PcapReader  # type: ignore
    with PcapReader(str(path)) as reader:
        for pkt in reader:
            ip = pkt.getlayer(IP)
            if ip is None:
                # e.g. PPP frames if the dissector did not bind IPv4: re-dissect the payload
                try:
                    ip = IP(bytes(pkt.payload))
                except Exception:
                    continue
                if ip.version != 4:
                    continue
            wire = getattr(pkt, "wirelen", None) or len(pkt)
            rec = {"timestamp": float(pkt.time), "pkt_len": int(wire), "ip_len": int(ip.len),
                   "src_ip": ip.src, "dst_ip": ip.dst, "tcp_flags": "", "payload_len": 0,
                   "src_port": 0, "dst_port": 0}
            ihl = int(ip.ihl) * 4
            if ip.proto == 6 and ip.haslayer(TCP):
                t = ip[TCP]
                rec.update(protocol="TCP", src_port=int(t.sport), dst_port=int(t.dport),
                           tcp_flags=flags_to_str(int(t.flags)),
                           payload_len=max(0, int(ip.len) - ihl - int(t.dataofs) * 4))
            elif ip.proto == 17 and ip.haslayer(UDP):
                u = ip[UDP]
                rec.update(protocol="UDP", src_port=int(u.sport), dst_port=int(u.dport),
                           payload_len=max(0, int(ip.len) - ihl - 8))
            else:
                continue
            yield rec


def iter_packets(path, reader: str = "auto") -> Iterator[Dict]:
    if reader == "scapy" or (reader == "auto" and scapy_available()):
        return iter_packets_scapy(path)
    return iter_packets_builtin(path)


def reader_name(reader: str = "auto") -> str:
    if reader == "scapy" or (reader == "auto" and scapy_available()):
        return "scapy"
    return "builtin"
