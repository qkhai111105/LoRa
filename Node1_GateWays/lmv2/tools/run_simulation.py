"""Reproducible six-device/five-node software demo. Never opens a COM port."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from simulator import Network
def main():
 n=Network();n.run(100)
 assert len(n.gw.nodes)==5 and all(x.joined for x in n.nodes.values())
 n.nodes[4].engine.static_route(1,3,3);n.nodes[3].engine.static_route(1,2,2)
 n.online.remove(2);n.nodes[4].sample_at=n.now;before=n.nodes[4].acked;failed_at=n.now
 assert n.until(lambda:n.nodes[4].acked>before,44)
 recovered_at=n.now
 summary=dict(mode='SIMULATION_NO_RF',devices_including_gateway=6,end_relay_nodes=5,
  physical_radios_used=0,all_nodes_registered_before_failure=True,
  maximum_delivered_hops=max(r['hops']for r in n.gw.telemetry),
  failed_relay=2,alternate_relay=6,recovery_s=round(recovered_at-failed_at,2),
  recovered_trace=[r for r in n.raw_trace if r['src']==4 and r['kind']==5 and r['time']>=failed_at],
  packet_count=len(n.gw.telemetry),notes=['Virtual links have 100 ms delay','No RF collision, range or energy model'])
 logs=ROOT/'logs';logs.mkdir(exist_ok=True)
 (logs/'simulation_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 (logs/'simulation_events.jsonl').write_text('\n'.join(json.dumps(r,ensure_ascii=False)for r in n.event_log),encoding='utf-8')
 print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
