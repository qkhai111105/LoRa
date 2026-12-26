"""Repeatable hardware acceptance run: COM10 WB26 <RF> WB26/USART1 STM32, COM12 logs.
Only two RF boards are involved. Multi-hop results come from the C SELFTEST.
SG90 is moved only 1500 -> 1550 -> 1500 us, with range rejection tested at 2000 us.
"""
from pathlib import Path
import sys,json,time,re
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from gateway import Gateway,EventLog,ROOT
from protocol import *

log=EventLog('acceptance')
cfg=json.loads((ROOT/'host/provisioning.json').read_text())
gw=None
results=[]

def record(name,ok,**evidence):
    result=dict(name=name,passed=bool(ok),**evidence)
    results.append(result);log('validation',**result)
    (ROOT/'logs/hardware_results.json').write_text(json.dumps(dict(tested_at=time.time(),results=results,log=str(log.path)),ensure_ascii=False,indent=2),encoding='utf-8')

def settle(seconds=2):
    gw.run_until(lambda:False,seconds)

def since(event,start):
    return [r for r in log.rows if r['event']==event and r['t']>=start]

def mcu_contains(text,start):
    return [r for r in since('mcu',start) if text in r['line']]

def status():
    start=time.time();gw.debug_command('STATUS')
    if not gw.run_until(lambda:bool(mcu_contains('STATUS id=',start)),5):return {}
    line=mcu_contains('STATUS id=',start)[-1]['line']
    fields=dict(re.findall(r'(\w+)=([^ ]+)',line))
    return {k:int(v) if v.isdigit() else v for k,v in fields.items()}

def command(op,arg=0):
    if gw.nodes.get(2,{}).get('sleep_until',0)>time.monotonic():
        gw.run_until(lambda:gw.nodes.get(2,{}).get('sleep_until',0)<=time.monotonic(),12)
    msg=gw.control(2,op,arg)
    gw.run_until(lambda:msg.seq in gw.results,27)
    return msg,gw.results.get(msg.seq,dict(status=-99))

def fresh_raw(op=PULSE,arg=1600,pair_key=None,net=None,target_boot=None,epoch=None):
    seq=gw.engine.seq+1
    m=Message(net or gw.engine.net,1,gw.engine.boot,seq,1,2,gw.engine.boot,seq,CONTROL,flags=1)
    plain=pack(gw.epoch if epoch is None else epoch,8)+pack(gw.nodes[2]['boot'] if target_boot is None else target_boot,8)+bytes((op,))+pack(arg,4)
    key=pair_key or bytes.fromhex(cfg['node_keys']['2'])
    m=replace(m,data=app_seal(key,m,plain));gw.engine.seq=seq
    return encode(gw.engine.key,m)

def inject(raw):
    gw.enqueue(raw);settle(2.5)

try:
    gw=Gateway(cfg,log);gw.configure()
    joined=gw.run_until(lambda:2 in gw.nodes and len(gw.telemetry)>0,40)
    record('H01_pairwise_join_and_RF_telemetry',joined,mode='TWO_RADIOS_ONE_RF_HOP')
    if not joined:raise RuntimeError('Không ghép mạng được; dừng các phép thử phụ thuộc')
    record('H02_internal_temperature_ADC',all(t['valid'] and -40<=t['die_temp_c']<=140 and 2700<=t['vdda_mv']<=3700 for t in gw.telemetry),sample=gw.telemetry[-1])
    node_eui = str(status().get('eui', '')).upper()
    gateway_eui = str(gw.radio.eui or '').upper()
    valid_euis = all(re.fullmatch(r'[0-9A-F]{16}', eui) for eui in (node_eui, gateway_eui))
    expected_node = cfg.get('expected_node_eui', node_eui).upper()
    expected_gateway = cfg.get('expected_gateway_eui', gateway_eui).upper()
    record('H03_actual_wiring_and_module_ID',
           valid_euis and node_eui != gateway_eui and node_eui == expected_node and gateway_eui == expected_gateway,
           node_eui=node_eui, gateway_eui=gateway_eui)
    start=time.time();gw.debug_command('SELFTEST');gw.run_until(lambda:bool(mcu_contains('SELFTEST_SUMMARY',start)),8)
    checks=[r['line'] for r in mcu_contains('TEST ',start)]
    summaries=mcu_contains('SELFTEST_SUMMARY',start)
    record('H04_C_engine_five_node_simulation',bool(summaries) and all(' PASS ' in t for t in checks) and len(checks)==20,checks=checks,summary=summaries[-1]['line'] if summaries else '',mode='SIMULATION_C_NO_RF')
    settle(2)
    msg,result=command(STATUS);record('H05_remote_status_ACK',result.get('status')==0,result=result)
    msg_move,result=command(PULSE,1550);record('H06_SG90_accept_1550us',result.get('status')==0,result=result)
    settle(1);start=time.time();command(SAMPLE)
    got=gw.run_until(lambda:any(r['t']>=start and r.get('pulse_us')==1550 for r in log.rows if r['event']=='telemetry'),12)
    record('H07_PWM_setpoint_reported_via_RF',got,physical_angle_feedback=False)
    msg,result=command(PULSE,2000);record('H08_out_of_range_pulse_rejected',result.get('status')==2,result=result)
    centre,result=command(PULSE,1500);settle(1);record('H09_servo_return_to_centre',result.get('status')==0,result=result)
    before=status();inject(encode(gw.engine.key,centre));after=status()
    record('H10_identical_RF_frame_replay_blocked',after.get('replay',0)>before.get('replay',0) and after.get('controls')==before.get('controls'),before=before,after=after)
    start=time.time();before=status();gw.engine.resend(centre);settle(3);after=status()
    record('H11_retry_does_not_execute_control_twice',bool(mcu_contains('CONTROL_DUPLICATE',start)) and after.get('controls')==before.get('controls'),before=before.get('controls'),after=after.get('controls'))
    before=status();raw=bytearray(fresh_raw());raw[42]^=1;inject(bytes(raw));after=status()
    record('H12_RF_corruption_CRC_rejected',after.get('crc',0)>before.get('crc',0) and after.get('controls')==before.get('controls'))
    before=status();raw=bytearray(fresh_raw());raw[42]^=1;raw[-2:]=pack(crc16(raw[:-2]),2)
    for injection_attempt in range(1,5):
        inject(bytes(raw));after=status()
        if after.get('auth',0)>before.get('auth',0):break
    record('H13_forged_packet_CCM_rejected',after.get('auth',0)>before.get('auth',0) and after.get('controls')==before.get('controls'),injection_attempts=injection_attempt)
    before=status();inject(fresh_raw(pair_key=bytes([0xA5])*16));after=status()
    record('H14_transport_key_alone_cannot_forge_command',after.get('app_auth',0)>before.get('app_auth',0) and after.get('controls')==before.get('controls'))
    before=status();start=time.time();inject(fresh_raw(net=gw.engine.net+1));after=status()
    record('H15_wrong_network_dropped',bool(mcu_contains('DROP rc=-4',start)) and after.get('controls')==before.get('controls'))
    before=status();inject(fresh_raw(target_boot=gw.nodes[2]['boot']^1));after=status()
    record('H16_stale_node_session_not_executed',after.get('controls')==before.get('controls'))
    before=status();inject(fresh_raw(epoch=gw.epoch^1));after=status()
    record('H17_wrong_gateway_epoch_not_executed',after.get('controls')==before.get('controls'))
    command(INTERVAL,10000);count=len(gw.telemetry);gw.run_until(lambda:len(gw.telemetry)>=count+3,42)
    recent=[r for r in log.rows if r['event']=='telemetry'][-2:]
    delta=(recent[-1]['uptime_ms']-recent[-2]['uptime_ms'])/1000 if len(recent)==2 else -1
    record('H18_configurable_reporting_interval',len(gw.telemetry)>=count+3 and 9.9<=delta<=12,measured_MCU_interval_s=round(delta,3),requested_ms=10000)
    settle(2);gw.suppress_ack=1;start=time.time();gw.debug_command('SAMPLE')
    got=gw.run_until(lambda:bool(mcu_contains('DATA_RETRY',start)) and bool(since('data_duplicate',start)) and any('attempts=2' in r['line'] for r in mcu_contains('DATA_ACK',start)),24)
    gw.suppress_ack=0;record('H19_lost_ACK_retransmission_and_dedup',got,duplicates=len(since('data_duplicate',start)))
    settle(2);gw.suppress_ack=3;start=time.time();gw.debug_command('SAMPLE')
    got=gw.run_until(lambda:bool(mcu_contains('DATA_TIMEOUT',start)) and bool(mcu_contains('JOINED id=',start)),42)
    gw.suppress_ack=0;record('H20_retry_limit_timeout_and_rejoin',got,timeouts=[r['line'] for r in mcu_contains('DATA_TIMEOUT',start)])
    settle(3);command(INTERVAL,60000);settle(2)
    start=time.time();msg,result=command(SLEEP,5000)
    woke=gw.run_until(lambda:bool(mcu_contains('WAKE rc=0',start)),15)
    sleeps=mcu_contains('SLEEP duration_ms=',start);wakes=mcu_contains('WAKE rc=0',start)
    duration=wakes[-1]['t']-sleeps[-1]['t'] if sleeps and wakes else -1
    record('H21_radio_sleep_and_wake',result.get('status')==0 and woke and 4.5<=duration<=7,observed_sleep_s=round(duration,3),power_measured=False)
    settle(3);gw.debug_command('ROLE=RELAY');settle(1);msg,result=command(SLEEP,1000)
    record('H22_relay_disallows_sleep',result.get('status')==2,result=result)
    gw.debug_command('ROLE=END');settle(1)
    old_boot=gw.nodes[2]['boot'];gw.debug_command('NET=9730');settle(3);wrong=status()
    gw.debug_command('NET=9729');got=gw.run_until(lambda:gw.nodes.get(2,{}).get('boot')!=old_boot and any('JOINED id=' in s for s in gw.debug_lines[-20:]),35)
    record('H23_network_ID_configuration_and_rejoin',wrong.get('net')==9730 and wrong.get('joined')==0 and got,before_boot=f'{old_boot:016X}',after_boot=f'{gw.nodes[2]["boot"]:016X}')
    settle(3)
    old_epoch=gw.epoch;gw.engine=Engine(1,cfg['network_id'],bytes.fromhex(cfg['network_key']),gw.enqueue,gw.deliver,role=GATEWAY,allowed=cfg['allowed_ids'])
    gw.epoch=gw.engine.boot;gw.nodes.clear();gw.candidates.clear();gw.pending.clear();gw.outgoing.clear()
    start=time.time();gw.log('coordinator_session_restart',old_epoch=f'{old_epoch:016X}',new_epoch=f'{gw.epoch:016X}')
    gw.debug_command('SAMPLE')
    got=gw.run_until(lambda:2 in gw.nodes and bool(mcu_contains('JOINED id=',start)),48)
    record('H24_automatic_recovery_after_gateway_session_restart',got,elapsed_s=round(time.time()-start,3))
    if got:
        settle(3);before=status();inject(encode(bytes.fromhex(cfg['network_key']),centre));after=status()
        record('H25_old_gateway_command_after_restart_rejected',before.get('controls')==after.get('controls'))
        # Replay a historical encrypted handshake with fresh hop nonces. A relay
        # transport key must not roll an endpoint back to an old join transaction.
        old_challenge=old_accept=None
        for row in reversed(log.rows):
            if row['event']!='rf_tx':continue
            try:
                historical=decode(gw.engine.key,gw.engine.net,bytes.fromhex(row['raw']))
                if historical.boot!=gw.engine.boot:continue
                plain=app_open(bytes.fromhex(cfg['node_keys']['2']),historical)
                if historical.kind==ACCEPT and old_accept is None:old_accept=historical
                if historical.kind==CHALLENGE and len(plain)==32 and number(plain[:8])==gw.nodes[2]['boot']:
                    old_challenge=historical;break
            except PacketError:continue
        protected=False
        if old_challenge and old_accept:
            prior_nonce=gw.candidates[2]['join_nonce'];gw.pause_tx=True;start=time.time();gw.debug_command('JOIN')
            fresh_join=gw.run_until(lambda:gw.candidates.get(2,{}).get('join_nonce')!=prior_nonce,8)
            if fresh_join:
                for historical in (old_challenge,old_accept):
                    gw.engine.seq+=1
                    replayed=replace(historical,tx=1,tx_boot=gw.engine.boot,tx_seq=gw.engine.seq,next=2)
                    gw.radio.send(encode(gw.engine.key,replayed),service=gw.debug_poll);settle(1)
                still_unjoined=status().get('joined')==0
                gw.pause_tx=False
                resumed=gw.run_until(lambda:bool(mcu_contains('JOINED id=',start)),15)
                protected=still_unjoined and resumed
            gw.pause_tx=False
        record('H28_old_join_handshake_cannot_roll_back_session',protected)
        command(INTERVAL,5000);settle(3);start=time.time();gw.debug_command('SLEEP=55000')
        off=gw.run_until(lambda:bool(since('node_offline',start)),52)
        back=gw.run_until(lambda:gw.nodes[2]['online'] and bool(mcu_contains('WAKE rc=0',start)),20)
        record('H26_heartbeat_offline_online_detection',bool(mcu_contains('SLEEP duration_ms=55000',start)) and off and back,offline_events=since('node_offline',start),method='unannounced_local_debug_sleep',power_measured=False)
        command(INTERVAL,15000);command(PULSE,1500)
    final=status();record('H27_UART_integrity',final.get('uart_errors')==0 and final.get('overflow')==0 and final.get('parse')==0,status=final)
    gw.debug_command('ROUTES');settle(2)
except BaseException as exc:
    log('validation_exception',error=repr(exc));print(repr(exc),flush=True)
    record('RUN_COMPLETED',False,error=repr(exc))
finally:
    if gw:
        try:
            gw.suppress_ack=0
            if gw.debug:
                gw.debug_command('PULSE=1500');gw.debug_command('ROLE=END');gw.debug_command('INTERVAL=15000');settle(1)
            log('final_snapshot',**gw.snapshot())
        finally:gw.close()
    report=dict(tested_at=time.time(),passed=sum(r['passed'] for r in results),total=len(results),results=results,log=str(log.path),csv=str(log.csv_path))
    (ROOT/'logs/hardware_results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    log.close();print('VALIDATION_SUMMARY',report['passed'],report['total'],log.path,flush=True)
