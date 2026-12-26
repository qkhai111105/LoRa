"""Isolate fault scenarios and verify C relay over RF using two-board loopback.
The loopback has one logical PC source; it is NOT three independent RF devices.
"""
from pathlib import Path
import json,re,secrets,shutil,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from gateway import Gateway,EventLog,ROOT
from protocol import *
cfg=json.loads((ROOT/'host/provisioning.json').read_text());cfg['interval_ms']=60000
log=EventLog('isolated_physical',quiet=True);gw=None;results=[]
def mcu(text,start=0):return [r for r in log.rows if r['event']=='mcu'and r['t']>=start and text in r['line']]
def settle(s):gw.run_until(lambda:False,s)
def command(op,arg=0):
 m=gw.control(2,op,arg);gw.run_until(lambda:m.seq in gw.results,75);return gw.results.get(m.seq,{'status':-99})
def ready(seconds=100):
 return gw.run_until(lambda:gw.nodes.get(2,{}).get('online') and bool(mcu('DATA_ACK ')),seconds)
def idle():
 tx=[r for r in log.rows if r['event']=='mcu'and r['line'].startswith('MESH_TX src=2 dst=1 ')and re.search(r'kind=(5|8)$',r['line'])]
 if not tx:return True
 seq=re.search(r'seq=(\d+)',tx[-1]['line']).group(1)
 return bool(mcu('DATA_ACK seq='+seq+' ',tx[-1]['t']))
def add(name,ok,mode='HARDWARE_TWO_RADIOS_ONE_RF_HOP',**data):
 r=dict(name=name,passed=bool(ok),mode=mode,isolated_transaction=True,log=str(log.path),**data);results.append(r);print(name,'PASS'if ok else'FAIL',flush=True)
try:
 gw=Gateway(cfg,log);gw.configure();gw.suppress_ack=1;start=time.time()
 def retry_success():
  return bool(mcu('DATA_RETRY',start))and any(re.search(r'attempts=[23] ',r['line'])for r in mcu('DATA_ACK',start))and any(r['event']=='data_duplicate'for r in log.rows)
 ok=gw.run_until(retry_success,100);gw.suppress_ack=0
 add('P15_lost_ACK_retry_and_dedup_v2',ok,lines=[r['line']for r in mcu('DATA_RETRY',start)+mcu('DATA_ACK',start)])
 if not ready():raise RuntimeError('Node not ready after isolated retry')
 command(SET_ROLE,END);settle(3)
 # Wait for any current telemetry/heartbeat ACK before sleeping.
 gw.run_until(idle,90);start=time.time();result=command(SLEEP,5000)
 got=gw.run_until(lambda:bool(mcu('WAKE rc=0',start)),25)
 add('P18_end_node_sleep_wake',result.get('status')==0 and got,result=result,power_measured=False,
     lines=[r['line']for r in mcu('SLEEP duration',start)+mcu('WAKE ',start)])
 settle(3)
 # If a sleep ACK was lost, force a clean session before the relay proof.
 start=time.time();gw.debug_command('ROLE=RELAY');gw.debug_command('JOIN')
 gw.run_until(lambda:bool(mcu('JOINED id=',start))and any(r['event']=='telemetry'and r['t']>=start for r in log.rows),100)
 settle(3);before=time.time();gw.debug_command('STATUS');settle(.8)
 boot=secrets.randbits(64)or 1
 msg=Message(cfg['network_id'],4,boot,1,4,1,boot,1,HEARTBEAT,next=2)
 plain=pack(gw.epoch,8)+pack(0,4)+bytes((END,0))
 msg.data=app_seal(bytes.fromhex(cfg['node_keys']['4']),msg,plain)
 gw.enqueue(encode(bytes.fromhex(cfg['network_key']),msg));start=time.time()
 def forwarded():
  for r in list(log.rows):
   if r['event']=='rf_rx'and r['t']>=start:
    m=decode(gw.engine.key,gw.engine.net,bytes.fromhex(r['raw']))
    if m.src==4 and m.boot==boot and m.tx==2 and m.dst==1 and m.hops==1:return True
  return False
 got=gw.run_until(forwarded,15)
 for attempt in (1,2):
  if got:break
  retry=replace(msg,tx_seq=attempt+1,attempt=attempt)
  gw.enqueue(encode(gw.engine.key,retry));got=gw.run_until(forwarded,15)
 add('P22_STM32_real_RF_relay_loopback',got,mode='HARDWARE_TWO_RADIO_LOOPBACK_LOGICAL_SOURCE',
     physical_radios=2,independent_physical_nodes=1,logical_source_id=4,forwarder_id=2,
     does_not_prove_three_device_multihop=True,
     lines=[r['line']for r in mcu('MESH_TX src=4',start)])
 if gw.nodes.get(2,{}).get('online'):command(INTERVAL,15000)
finally:
 if gw:gw.suppress_ack=0;gw.close()
 log.close()
 path=ROOT/'logs/hardware_task3_results.json';baseline=ROOT/'logs/hardware_task3_results_baseline.json'
 if not baseline.exists():shutil.copy2(path,baseline)
 summary=json.loads(path.read_text(encoding='utf-8'))
 for replacement in results:
  summary['results']=[r for r in summary['results']if r['name']!=replacement['name']]+[replacement]
 summary.update(passed=sum(r['passed']for r in summary['results']),total=len(summary['results']))
 path.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(results,ensure_ascii=False),flush=True)
if not all(r['passed']for r in results):raise SystemExit(1)
