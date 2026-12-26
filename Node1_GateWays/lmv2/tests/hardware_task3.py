"""Physical two-radio acceptance. SELFTEST is separately labelled C simulation.
Does not claim that synthetic forwarded frames are a physical relay chain.
"""
from pathlib import Path
import json,re,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from gateway import Gateway,EventLog,ROOT
from protocol import *

cfg=json.loads((ROOT/'host/provisioning.json').read_text(encoding='utf-8'));cfg['interval_ms']=10000
log=EventLog('hardware_task3',quiet=True);gw=None;results=[]
def rows(event,start=0):return [r for r in log.rows if r['event']==event and r['t']>=start]
def mcu(text,start=0):return [r for r in rows('mcu',start)if text in r['line']]
def record(name,ok,mode='HARDWARE_TWO_RADIOS_ONE_RF_HOP',**detail):
 result=dict(name=name,passed=bool(ok),mode=mode,**detail);results.append(result)
 (ROOT/'logs/hardware_task3_results.json').write_text(json.dumps(dict(date='2026-11-29',passed=sum(r['passed']for r in results),total=len(results),results=results,log=str(log.path)),ensure_ascii=False,indent=2),encoding='utf-8')
 print(name,'PASS'if ok else'FAIL',flush=True)
def settle(seconds):gw.run_until(lambda:False,seconds)
def status():
 start=time.time();gw.debug_command('STATUS');gw.run_until(lambda:bool(mcu('STATUS version=',start)),5)
 if not mcu('STATUS version=',start):return {}
 fields=dict(re.findall(r'(\w+)=([^ ]+)',mcu('STATUS version=',start)[-1]['line']))
 return {k:int(v)if v.isdigit()else v for k,v in fields.items()}
def command(op,arg=0,timeout=75):
 msg=gw.control(2,op,arg);gw.run_until(lambda:msg.seq in gw.results,timeout)
 return msg,gw.results.get(msg.seq,dict(status=-99))
def inject(raw,seconds=3):gw.enqueue(raw);settle(seconds)
def fresh_raw(key=None,net=None):
 m=Message(net or gw.engine.net,1,gw.engine.boot,gw.engine.seq+1,1,2,gw.engine.boot,gw.engine.seq+1,CONTROL,flags=1)
 plain=pack(gw.epoch,8)+pack(gw.nodes[2]['boot'],8)+bytes((STATUS,))+pack(0,4)
 m.data=app_seal(key or bytes.fromhex(cfg['node_keys']['2']),m,plain);gw.engine.seq+=1
 return encode(gw.engine.key,m)

try:
 record('P01_flash_verified',json.loads((ROOT/'logs/deployment.json').read_text())['flash_verified'])
 gw=Gateway(cfg,log);gw.configure()
 got=gw.run_until(lambda:2 in gw.nodes and len(gw.telemetry)>0,100)
 record('P02_v2_authenticated_join',got)
 if not got:raise RuntimeError('JOIN/telemetry failed')
 sample=gw.telemetry[-1]
 record('P03_real_temperature_RF',sample['valid']and sample['hops']==1 and sample['pulse_us']==0,sample=sample)
 s=status();record('P04_actual_board_role_and_servo_off',s.get('version')=='TASK3_V2'and s.get('role')==RELAY and bool(mcu('HARDWARE servo_enabled=0 timer_running=0 pwm_channel=0 pa8_mode=3 adc_ready=1')),status=s)
 start=time.time();gw.debug_command('SELFTEST');gw.run_until(lambda:bool(mcu('SELFTEST_SUMMARY',start)),12)
 checks=[r['line']for r in mcu('TEST ',start)];summaries=mcu('SELFTEST_SUMMARY',start)
 record('P05_embedded_C_mesh_tests',len(checks)==27 and all(' PASS 'in s for s in checks),mode='SIMULATION_C_NO_RF',checks=checks,summary=summaries[-1]['line']if summaries else'')
 settle(2);msg,result=command(STATUS);record('P06_remote_unicast_control_ACK',result.get('status')==0,result=result)
 got=gw.run_until(lambda:2 in gw.engine.neighbors and gw.engine.neighbors[2]['active'],30)
 record('P07_HELLO_neighbor_discovery',got)
 record('P08_reverse_route_one_hop',gw.engine.routes.get(2,{}).get('next')==2 and gw.engine.routes[2]['cost']==1,route=gw.engine.routes.get(2))
 msg,result=command(SLEEP,5000);record('P09_relay_sleep_rejected',result.get('status')==2,result=result)
 before=status();raw=bytearray(fresh_raw());raw[HEADER]^=1;inject(bytes(raw));after=status()
 record('P10_corrupt_CRC_rejected',after.get('crc',0)>before.get('crc',0)and after.get('controls')==before.get('controls'))
 before=status();raw=bytearray(fresh_raw());raw[HEADER]^=1;raw[-2:]=pack(crc16(raw[:-2]),2);inject(bytes(raw));after=status()
 record('P11_forged_hop_CCM_rejected',after.get('auth',0)>before.get('auth',0)and after.get('controls')==before.get('controls'))
 before=status();inject(fresh_raw(key=bytes([0xa5])*16));after=status()
 record('P12_wrong_pairwise_key_rejected',after.get('app_auth',0)>before.get('app_auth',0)and after.get('controls')==before.get('controls'))
 msg,result=command(INTERVAL,10000);settle(2);before=status();inject(encode(gw.engine.key,msg));after=status()
 record('P13_exact_frame_replay_rejected',after.get('replay',0)>before.get('replay',0)and after.get('controls')==before.get('controls'))
 start=time.time();before=status();gw.engine.resend(msg);settle(4);after=status()
 record('P14_retry_control_executes_once',bool(mcu('CONTROL_DUPLICATE',start))and after.get('controls')==before.get('controls'))
 # Start a fresh join to clear any DATA left pending by the fault-injection phase.
 start=time.time();gw.debug_command('JOIN');gw.suppress_ack=1
 got=gw.run_until(lambda:bool(mcu('DATA_RETRY',start))and bool(rows('data_duplicate',start))and any(re.search(r'attempts=[23] ',r['line'])for r in mcu('DATA_ACK',start)),90)
 gw.suppress_ack=0;record('P15_lost_ACK_retry_and_dedup_v2',got)
 settle(2);gw.suppress_ack=3;start=time.time();gw.debug_command('SAMPLE')
 got=gw.run_until(lambda:bool(mcu('DATA_TIMEOUT',start))and bool(mcu('JOINED id=',start)),100)
 gw.suppress_ack=0;record('P16_three_attempt_timeout_rejoin',got,lines=[r['line']for r in mcu('DATA_TIMEOUT',start)])
 settle(3);msg,result=command(SET_ROLE,END);record('P17_authenticated_role_change',result.get('status')==0)
 command(INTERVAL,60000);settle(2);start=time.time();msg,result=command(SLEEP,5000)
 got=gw.run_until(lambda:bool(mcu('WAKE rc=0',start)),18)
 record('P18_end_node_sleep_wake',result.get('status')==0 and got,power_measured=False)
 settle(3);command(SET_ROLE,RELAY);command(INTERVAL,60000)
 start=time.time();got=gw.run_until(lambda:bool(rows('heartbeat',start)),45)
 record('P19_heartbeat_topology_report',got,heartbeat=rows('heartbeat',start)[-1]if rows('heartbeat',start)else{})
 # Restart gateway session while preserving serial ownership; node must recover itself.
 old=gw.epoch;gw.engine=Engine(1,cfg['network_id'],bytes.fromhex(cfg['network_key']),gw.enqueue,gw.deliver,role=GATEWAY,allowed=cfg['allowed_ids'])
 gw.epoch=gw.engine.boot;gw.nodes.clear();gw.candidates.clear();gw.pending.clear();gw.outgoing.clear();start=time.time();gw.debug_command('SAMPLE')
 got=gw.run_until(lambda:2 in gw.nodes and bool(mcu('JOINED id=',start)),120)
 record('P20_gateway_restart_automatic_rejoin',got,elapsed_s=round(time.time()-start,2),old_epoch=f'{old:016X}',new_epoch=f'{gw.epoch:016X}')
 if got:
  command(INTERVAL,15000);settle(2);start=time.time();gw.debug_command('STATUS');gw.debug_command('ROUTES');gw.debug_command('NEIGHBORS');settle(4)
  record('P21_final_healthy_state',status().get('role')==RELAY and gw.nodes[2]['online'])
except Exception as exc:
 record('RUN_ERROR',False,error=str(exc));raise
finally:
 if gw:
  gw.suppress_ack=0
  try:log('final_snapshot',snapshot=gw.snapshot())
  finally:gw.close()
 log.close()
print(json.dumps({'passed':sum(r['passed']for r in results),'total':len(results),'log':str(log.path)},ensure_ascii=False),flush=True)
