"""Checks analysis/flowmon_summary.py on a hand-written XML that follows the ns-3 FlowMonitor format.
(This is NOT real ns-3 output - it only verifies the parser logic.)"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.flowmon_summary import parse_flowmon

XML = """<?xml version="1.0" ?>
<FlowMonitor>
 <FlowStats>
  <Flow flowId="1" timeFirstTxPacket="+1000000000.0ns" txBytes="1880" rxBytes="1880" txPackets="10" rxPackets="10"
        lostPackets="0" delaySum="+200000000.0ns" jitterSum="+9000.0ns"/>
 </FlowStats>
 <Ipv4FlowClassification>
  <Flow flowId="1" sourceAddress="10.1.1.1" destinationAddress="10.9.0.2" protocol="17" sourcePort="49153" destinationPort="5004"/>
 </Ipv4FlowClassification>
</FlowMonitor>"""
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "x.xml"; p.write_text(XML)
    df = parse_flowmon(p)
r = df.iloc[0]
assert r.dst_port == 5004 and r.tx_packets == 10 and abs(r.mean_delay_s - 0.02) < 1e-9, r
assert abs(r.mean_jitter_s - 1e-6) < 1e-12
print("flowmon parser OK")
