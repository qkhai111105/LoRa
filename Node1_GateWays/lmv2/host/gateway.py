"""PC coordinator/mesh gateway for WB26 private LoRa. No network service needed."""
from __future__ import annotations
from pathlib import Path
import argparse
from collections import deque, OrderedDict
import csv
import datetime as dt
import json
import secrets
import sys
import time
import threading
import queue
from protocol import *
from transport import Radio, Lines

ROOT = Path(__file__).resolve().parents[1]

class EventLog:
    def __init__(self, name='gateway', quiet=False):
        self.quiet = quiet
        stamp = dt.datetime.now().strftime('%Y%m%d_%H%M%S')
        self.path = ROOT/'logs'/f'{name}_{stamp}.jsonl'
        self.file = self.path.open('w', encoding='utf-8')
        self.csv_path = ROOT/'logs'/f'{name}_{stamp}_telemetry.csv'
        self.csv_file = self.csv_path.open('w', newline='', encoding='utf-8-sig')
        self.csv = csv.DictWriter(self.csv_file, fieldnames=('time','node','seq','boot','die_temp_c','valid','vdda_mv','pulse_us','raw_temp','raw_vref','hops','uptime_ms'))
        self.csv.writeheader()
        self.rows = deque(maxlen=10000)

    def __call__(self, event, **values):
        row = dict(t=time.time(), time=dt.datetime.now().astimezone().isoformat(timespec='milliseconds'),event=event, **values)
        self.file.write(json.dumps(row,ensure_ascii=False)+'\n')
        self.file.flush()
        self.rows.append(row)
        if event == 'telemetry':
            self.csv.writerow({k:row.get(k,'') for k in self.csv.fieldnames})
            self.csv_file.flush()
        if not self.quiet:
            if event == 'telemetry':
                print(f"Node {values['node']} | nhiệt độ chip {values['die_temp_c']:.2f} °C | VDDA {values['vdda_mv']} mV | PWM {values['pulse_us']} µs | seq {values['seq']} | {values['hops']} hop",flush=True)
            elif event in ('joined','control_ack','node_offline','control_timeout','validation'):
                print(event, json.dumps(values,ensure_ascii=False),flush=True)
            elif event=='mcu' and not values['line'].startswith('RADIO '):
                print('STM32:',values['line'],flush=True)

    def close(self):
        self.file.close()
        self.csv_file.close()

class Gateway:
    def __init__(self, cfg, log, with_debug=True, radio=None, clock=time.monotonic):
        self.cfg, self.log = cfg, log
        self.clock=clock
        self.outgoing = deque(maxlen=64)
        self.nodes = {}
        self.candidates = {}
        self.pending = {}
        self.results = {}
        self.telemetry = []
        self.debug_lines = []
        self.suppress_ack = 0
        self.next_tx = 0.0
        self.pause_tx = False
        self.discovered={}
        self.topology={}
        self.next_hello=self.clock()+3
        self.engine = Engine(cfg['gateway_id'], cfg['network_id'], bytes.fromhex(cfg['network_key']),self.enqueue,self.deliver,
                             role=GATEWAY,allowed=cfg['allowed_ids'])
        self.epoch = self.engine.boot
        self.debug = None
        self.radio = None
        try:
            if with_debug and radio is None:
                self.debug = Lines(cfg['debug_port'],115200,log)
            self.radio = radio if radio is not None else Radio(cfg['radio_port'],log)
            self.log('gateway_start',net=cfg['network_id'],epoch=f'{self.epoch:016X}',mode='PRIVATE_LORA_MESH',allowed=cfg['allowed_ids'])
        except BaseException:
            self.close()
            raise

    def enqueue(self, raw):
        if len(self.outgoing) >= self.outgoing.maxlen:
            raise RuntimeError('bounded TX queue full')
        # Leave time for a node's concurrently queued reply to finish on this
        # half-duplex modem. ACK has priority over new application controls.
        if raw[34]==ACK:
            self.outgoing.appendleft(raw)
            self.next_tx=max(self.next_tx,self.clock()+1.5+secrets.randbelow(1000)/1000)
        else:
            if not self.outgoing:self.next_tx=max(self.next_tx,self.clock()+.25+secrets.randbelow(1000)/1000)
            self.outgoing.append(raw)

    def debug_poll(self):
        if self.debug:
            for line in self.debug.read():
                self.debug_lines.append(line)
                self.log('mcu',line=line)

    def debug_command(self, command):
        if not self.debug:
            raise RuntimeError('ST-Link debug port disabled')
        self.log('debug_command',command=command)
        self.debug.command(command)

    def configure(self):
        self.radio.configure(service=self.debug_poll)
        if self.debug:
            self.debug_command('STATUS')
            self.debug_command('JOIN')

    def ack_data(self, m, status=0):
        if self.suppress_ack:
            self.suppress_ack -= 1
            self.log('ack_intentionally_dropped',seq=m.seq)
            return
        payload = pack(self.epoch,8)+pack(m.boot,8)+pack(m.seq,3)+bytes((status,))+b'\x00\x00'
        self.secure_send(m.src,ACK,payload)

    def secure_send(self, dst, kind, plain=b'', flags=0):
        key=bytes.fromhex(self.cfg['node_keys'][str(dst)])
        m=Message(self.engine.net,self.engine.id,self.engine.boot,self.engine.seq+1,
                  self.engine.id,dst,self.engine.boot,self.engine.seq+1,kind,flags=flags)
        return self.engine.send(dst,kind,app_seal(key,m,plain),flags)

    def deliver(self, m, duplicate):
        now = self.clock()
        if m.kind==HELLO:
            self.discovered[m.src]=dict(role=m.data[0],last_seen=now,group_authenticated=True,registered=m.src in self.nodes)
            self.log('discovered',node=m.src,role=m.data[0],hops=1,registered=m.src in self.nodes)
            return
        try:
            key=bytes.fromhex(self.cfg['node_keys'][str(m.src)])
            m=replace(m,data=app_open(key,m))
        except (KeyError,PacketError):
            self.log('application_auth_rejected',node=m.src,seq=m.seq)
            return
        self.log('app_rx',src=m.src,dst=m.dst,kind=m.kind,seq=m.seq,boot=f'{m.boot:016X}',hops=m.hops+1,duplicate=duplicate)
        if m.kind == JOIN and len(m.data)==18 and number(m.data[:8])==m.boot and m.src!=1:
            if m.data[16] not in (END,RELAY) or not number(m.data[8:16]):
                self.log('join_rejected',node=m.src,reason='role')
                return
            candidate = self.candidates.get(m.src)
            if not candidate or candidate['boot']!=m.boot or candidate['join_nonce']!=number(m.data[8:16]) or now-candidate['created']>120:
                candidate = dict(boot=m.boot,join_nonce=number(m.data[8:16]),challenge=secrets.randbits(64) or 1,created=now,role=m.data[16])
                self.candidates[m.src]=candidate
                if m.src in self.nodes:self.nodes[m.src].update(online=False,joining=True)
            self.secure_send(m.src,CHALLENGE,pack(m.boot,8)+pack(candidate['join_nonce'],8)+pack(candidate['challenge'],8)+pack(self.epoch,8))
            return
        if m.kind==CONFIRM and len(m.data)==24:
            c = self.candidates.get(m.src)
            if not c or c['boot']!=m.boot or now-c['created']>120 or number(m.data[:8])!=self.epoch or number(m.data[8:16])!=c['join_nonce'] or number(m.data[16:24])!=c['challenge']:
                self.log('join_rejected',node=m.src,reason='challenge')
                return
            period=self.cfg['interval_ms']
            existing=self.nodes.get(m.src)
            if not existing or existing['boot']!=m.boot:
                self.nodes[m.src]=dict(boot=m.boot,role=c['role'],last_seen=now,online=False,joining=True,window=Window(),interval_ms=period,sleep_until=0)
                self.log('joined',node=m.src,boot=f'{m.boot:016X}',role=c['role'],hops=m.hops+1)
            else:
                existing.update(last_seen=now,online=False,joining=True)
            self.secure_send(m.src,ACCEPT,pack(self.epoch,8)+pack(c['join_nonce'],8)+pack(c['challenge'],8)+pack(period,4))
            return
        node = self.nodes.get(m.src)
        if not node or node['boot']!=m.boot or len(m.data)<8 or number(m.data[:8])!=self.epoch:
            self.log('app_rejected',node=m.src,reason='not_joined_or_epoch')
            return
        if m.kind==DATA and len(m.data)==27:
            fresh=node['window'].accept(m.seq)
            if fresh:
                node.update(last_seen=now,online=True,joining=False,hops=m.hops+1,sleep_until=0)
                row=dict(node=m.src,seq=m.seq,boot=f'{m.boot:016X}',uptime_ms=number(m.data[8:12]),
                    die_temp_c=int.from_bytes(m.data[12:16],'big',signed=True)/100,
                    vdda_mv=number(m.data[16:18]),pulse_us=number(m.data[18:20]),raw_temp=number(m.data[20:22]),
                    raw_vref=number(m.data[22:24]),valid=bool(m.data[24]),role=m.data[25],sensor_error=m.data[26],hops=m.hops+1)
                self.telemetry.append(row)
                if len(self.telemetry)>2000:self.telemetry=self.telemetry[-2000:]
                node.update(latest=row,role=row['role'])
                self.log('telemetry',**row)
            else:
                self.log('data_duplicate',node=m.src,seq=m.seq)
            self.ack_data(m)
        elif m.kind==HEARTBEAT and len(m.data)>=14 and len(m.data)==14+4*m.data[13] and m.data[12] in (END,RELAY):
            fresh=node['window'].accept(m.seq)
            if fresh:
                node.update(last_seen=now,online=True,joining=False,hops=m.hops+1)
                node['role']=m.data[12]
                neighbors=[]
                for i in range(m.data[13]):
                    off=14+4*i;n=number(m.data[off:off+2]);age=number(m.data[off+2:off+4])
                    if n in self.engine.allowed and n!=m.src and age<45:neighbors.append(dict(id=n,age_s=age))
                self.topology[m.src]=dict(time=now,neighbors=neighbors)
                self.log('heartbeat',node=m.src,role=node['role'],neighbors=neighbors,hops=m.hops+1)
            self.ack_data(m)
        elif m.kind==ACK and len(m.data)==22 and number(m.data[8:16])==self.engine.boot:
            seq=number(m.data[16:19]);p=self.pending.get(seq)
            if p and p['msg'].dst==m.src:
                node.update(last_seen=now,online=True,hops=m.hops+1)
                result=dict(node=m.src,seq=seq,reply_seq=m.seq,status=m.data[19],pulse_us=number(m.data[20:22]),
                            attempts=p['attempts'],roundtrip_ms=round((now-p['start'])*1000,1),op=p['op'],arg=p['arg'])
                self.results[seq]=result
                if result['status']==0 and p['op']==INTERVAL:
                    node['interval_ms']=p['arg']
                if result['status']==0 and p['op']==SLEEP:
                    node['sleep_until']=now+p['arg']/1000+6
                if result['status']==0 and p['op']==6:node['role']=p['arg']
                del self.pending[seq]
                self.log('control_ack',**result)

    def control(self, node_id, op, arg=0):
        node=self.nodes.get(node_id)
        if not node or not node['online']:
            raise ValueError('Node chưa đăng ký hoặc đang offline')
        if node.get('sleep_until',0)>self.clock():
            raise ValueError('Node đang trong cửa sổ ngủ đã thông báo')
        payload=pack(self.epoch,8)+pack(node['boot'],8)+bytes((op,))+pack(arg,4)
        msg=self.secure_send(node_id,CONTROL,payload,flags=1)
        now=self.clock()
        self.pending[msg.seq]=dict(msg=msg,op=op,arg=arg,start=now,deadline=now+self.cfg.get('ack_timeout_ms',20000)/1000+secrets.randbelow(5000)/1000,attempts=1)
        self.log('control_sent',node=node_id,seq=msg.seq,op=op,arg=arg)
        return msg

    def step(self):
        now=self.clock()
        self.engine.tick(now)
        self.debug_poll()
        self.radio.poll()
        while self.radio.packets:
            self.engine.receive(self.radio.packets.popleft())
        for node_id,node in self.nodes.items():
            # Telemetry doubles as authenticated heartbeat; sleeping nodes have a grace period.
            timeout=self.cfg.get('offline_timeout_ms',90000)/1000
            if node['online'] and now>=node.get('sleep_until',0) and now-node['last_seen']>timeout:
                node['online']=False
                self.engine.invalidate(node_id)
                self.log('node_offline',node=node_id,timeout_s=timeout)
        for seq,p in list(self.pending.items()):
            if now>=p['deadline']:
                if p['attempts']>=3:
                    self.log('control_timeout',node=p['msg'].dst,seq=seq,attempts=3)
                    self.results[seq]=dict(status=-1,node=p['msg'].dst,seq=seq)
                    del self.pending[seq]
                else:
                    p['attempts']+=1;p['deadline']=now+self.cfg.get('ack_timeout_ms',20000)/1000+secrets.randbelow(5000)/1000
                    self.engine.invalidate(p['msg'].dst)
                    self.engine.resend(p['msg'])
                    self.log('control_retry',seq=seq,attempt=p['attempts'])
        if self.outgoing and not self.pause_tx and now>=self.next_tx:
            raw=self.outgoing.popleft()
            try:
                self.radio.send(raw,service=self.debug_poll)
            except (TimeoutError,RuntimeError) as exc:
                self.log('radio_tx_error',error=str(exc))
            self.next_tx=self.clock()+self.cfg.get('tx_gap_ms',350)/1000+secrets.randbelow(self.cfg.get('tx_jitter_ms',350)+1)/1000
        if now>=self.next_hello:
            self.engine.hello(int(now*1000)&0xffffffff)
            self.next_hello=now+20+secrets.randbelow(1500)/1000
        self.candidates={n:c for n,c in self.candidates.items() if now-c['created']<=120}

    def run_until(self, condition, timeout=30):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            self.step()
            if condition():
                return True
            time.sleep(.005)
        return False

    def snapshot(self):
        now=self.clock()
        edges=[]
        for n,r in self.engine.neighbors.items():
            if r['active']:edges.append(dict(a=1,b=n,age_s=round(now-r['seen'],1),evidence='direct_RF'))
        for n,t in self.topology.items():
            if now-t['time']<45:
                for r in t['neighbors']:
                    age=now-t['time']+r['age_s']
                    if age<45:edges.append(dict(a=n,b=r['id'],age_s=round(age,1),evidence='authenticated_heartbeat_report'))
        return dict(epoch=f'{self.epoch:016X}',stats=dict(self.engine.stats),
                    nodes={str(i):{k:(f'{v:016X}' if k=='boot' else v) for k,v in n.items() if k!='window'} for i,n in self.nodes.items()},
                    routes=self.engine.routes,telemetry_count=len(self.telemetry),pending=list(self.pending),
                    discovered=self.discovered,links=edges,expected_ids=self.cfg['allowed_ids'],
                    mode='HARDWARE_RF',wire_version=2)

    def close(self):
        if getattr(self,'radio',None):
            self.radio.close()
        if getattr(self,'debug',None):
            self.debug.close()

def cli():
    parser=argparse.ArgumentParser(description='Gateway PC + WB26 private LoRa')
    parser.add_argument('--config',type=Path,default=Path(__file__).with_name('provisioning.json'))
    parser.add_argument('--seconds',type=float,default=0)
    parser.add_argument('--no-debug',action='store_true')
    args=parser.parse_args()
    cfg=json.loads(args.config.read_text())
    log=EventLog()
    gateway=None
    commands=queue.Queue()
    def input_loop():
        while True:
            try:commands.put(input())
            except EOFError:return
    try:
        gateway=Gateway(cfg,log,not args.no_debug)
        gateway.configure()
        print('Lệnh: nodes | routes | sample 2 | pulse 2 1550 | interval 2 15000 | sleep 2 5000 | status | quit',flush=True)
        if not args.seconds:
            threading.Thread(target=input_loop,daemon=True).start()
        start=time.monotonic()
        while not args.seconds or time.monotonic()-start<args.seconds:
            gateway.step()
            if not commands.empty():
                c=commands.get().strip().split()
                if not c:continue
                try:
                    if c[0]=='quit':break
                    if c[0] in ('nodes','routes','status'):
                        print(json.dumps(gateway.snapshot(),ensure_ascii=False,indent=2),flush=True)
                        if c[0]=='status' and gateway.debug:gateway.debug_command('STATUS')
                    else:
                        ops={'pulse':PULSE,'interval':INTERVAL,'sample':SAMPLE,'sleep':SLEEP}
                        gateway.control(int(c[1]),ops[c[0]],int(c[2]) if len(c)>2 else 0)
                except (KeyError,ValueError,IndexError) as exc:
                    print('Lệnh chưa hợp lệ:',exc,flush=True)
            time.sleep(.005)
    except KeyboardInterrupt:
        pass
    finally:
        if gateway:
            log('gateway_stop',**gateway.snapshot())
            gateway.close()
        log.close()
        print('Log:',log.path,'\nCSV:',log.csv_path)

if __name__=='__main__':
    cli()
