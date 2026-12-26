"""Virtual links and test-only node endpoint. Uses production Gateway and Engine.
No serial ports, RF propagation, collisions, current or range are simulated.
"""
from pathlib import Path
import heapq,json,sys,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from protocol import *
from gateway import Gateway

class RadioFake:
 def __init__(self,bus):self.bus=bus;self.packets=deque();self.eui='SIMULATED';self.closed=False
 def configure(self,service=None):pass
 def poll(self):pass
 def send(self,raw,service=None):self.bus.emit(1,raw)
 def close(self):self.closed=True

class Endpoint:
 def __init__(self,bus,node,role,boot=None):
  self.bus,self.id,self.role=bus,node,role
  self.key=bytes.fromhex(bus.cfg['node_keys'][str(node)])
  self.engine=Engine(node,bus.cfg['network_id'],bytes.fromhex(bus.cfg['network_key']),lambda b:bus.emit(node,b),self.receive,role=role,boot=boot or 1000+node,allowed=bus.cfg['allowed_ids'])
  self.joined=False;self.stage=0;self.join_nonce=0;self.epoch=0;self.challenge=0;self.join_at=bus.now+node*.15
  self.join_started=0;self.join_counter=0;self.join_attempts=0;self.join_saved=None
  self.pending=None;self.attempts=0;self.deadline=0;self.sample_at=1e9;self.heartbeat_at=1e9;self.hello_at=bus.now+node
  self.interval=30.;self.acked=0;self.failed=0;self.applied=0;self.controls={};self.control_window=Window();self.sleep_until=0
  self.acks=[];self.sent=[];self.retry_events=[]
 def secure(self,dst,kind,plain,flags=0):
  m=Message(self.engine.net,self.id,self.engine.boot,self.engine.seq+1,self.id,dst,self.engine.boot,self.engine.seq+1,kind,flags=flags)
  return self.engine.send(dst,kind,app_seal(self.key,m,plain),flags)
 def receive(self,wire,duplicate):
  if wire.kind==HELLO:return
  try:m=replace(wire,data=app_open(self.key,wire))
  except PacketError:return
  now=self.bus.now
  if m.kind==CHALLENGE and len(m.data)==32 and not self.joined and self.stage and number(m.data[:8])==self.engine.boot and number(m.data[8:16])==self.join_nonce and m.boot==number(m.data[24:32]):
   self.epoch=number(m.data[24:32]);self.challenge=number(m.data[16:24])
   self.join_saved=self.secure(1,CONFIRM,pack(self.epoch,8)+pack(self.join_nonce,8)+pack(self.challenge,8))
   self.stage=2;self.join_attempts=1;self.join_at=now+20
   return
  if m.kind==ACCEPT and len(m.data)==28 and not self.joined and self.stage==2 and m.boot==self.epoch and m.data[:24]==pack(self.epoch,8)+pack(self.join_nonce,8)+pack(self.challenge,8):
   self.joined=True;self.stage=0;self.interval=number(m.data[24:28])/1000;self.sample_at=now+2+self.id*.2;self.heartbeat_at=now+30
   return
  if not self.joined or m.boot!=self.epoch or len(m.data)<8 or number(m.data[:8])!=self.epoch:return
  if m.kind==ACK and len(m.data)==22 and self.pending and number(m.data[8:16])==self.engine.boot and number(m.data[16:19])==self.pending.seq:
   self.acks.append(dict(seq=self.pending.seq,kind=self.pending.kind,attempts=self.attempts,hops=m.hops+1,time=now))
   self.acked+=1;self.pending=None;return
  if m.kind!=CONTROL or len(m.data)!=21 or number(m.data[8:16])!=self.engine.boot:return
  if m.seq in self.controls:status=self.controls[m.seq]
  elif not self.control_window.accept(m.seq):status=4
  else:
   op,arg=m.data[16],number(m.data[17:21]);status=0
   if op in (SAMPLE,STATUS):self.sample_at=now
   elif op==INTERVAL and 5000<=arg<=3600000:self.interval=arg/1000;self.sample_at=now+self.interval
   elif op==SLEEP and self.role==END and 1000<=arg<=60000:self.sleep_until=now+3+arg/1000
   elif op==SET_ROLE and arg in (END,RELAY):self.role=self.engine.role=arg
   else:status=2
   self.controls[m.seq]=status;self.applied+=status==0
  self.secure(1,ACK,pack(self.epoch,8)+pack(m.boot,8)+pack(m.seq,3)+bytes((status,))+pack(0,2))
 def step(self):
  now=self.bus.now;self.engine.tick(now)
  if now>=self.hello_at:self.engine.hello(int(now*1000));self.hello_at=now+20
  if not self.joined and now>=self.join_at:
   if self.stage and (self.join_attempts>=3 or now-self.join_started>=120):self.stage=0
   if not self.stage:
    self.join_counter+=1;self.join_nonce=self.engine.boot*100+self.join_counter;self.join_started=now
    self.join_saved=self.secure(1,JOIN,pack(self.engine.boot,8)+pack(self.join_nonce,8)+bytes((self.role,2)))
    self.stage=1;self.join_attempts=1
   else:self.engine.invalidate(1);self.engine.resend(self.join_saved);self.join_attempts+=1
   self.join_at=now+20
  if self.joined and self.pending and now>=self.deadline:
   if self.attempts>=3:
    self.failed+=1;self.pending=None;self.joined=False;self.stage=0;self.join_at=now;self.engine.invalidate(1)
   else:
    self.engine.invalidate(1);self.engine.resend(self.pending);self.attempts+=1;self.deadline=now+20
    self.retry_events.append(dict(time=now,seq=self.pending.seq,attempt=self.pending.attempt))
  if self.joined and not self.pending and now>=self.sample_at:
   plain=pack(self.epoch,8)+pack(int(now*1000),4)+int(2500+self.id).to_bytes(4,'big',signed=True)+pack(3300,2)+pack(0,2)+pack(780,2)+pack(1485,2)+bytes((1,self.role,0))
   self.pending=self.secure(1,DATA,plain,1);self.attempts=1;self.deadline=now+20;self.sample_at=now+self.interval;self.heartbeat_at=now+30
   self.sent.append(self.pending.seq)
  if self.joined and not self.pending and now>=self.heartbeat_at:
   neighbors=[(n,r)for n,r in self.engine.neighbors.items()if r['active']]
   plain=pack(self.epoch,8)+pack(int(now*1000),4)+bytes((self.role,len(neighbors)))
   for n,r in neighbors:plain+=pack(n,2)+pack(int(now-r['seen']),2)
   self.pending=self.secure(1,HEARTBEAT,plain,1);self.attempts=1;self.deadline=now+20;self.heartbeat_at=now+30

class Network:
 def __init__(self,cfg=None):
  self.cfg=json.loads((Path(__file__).resolve().parents[1]/'host/provisioning.json').read_text(encoding='utf-8')) if cfg is None else cfg.copy()
  # Public fixture keys are deliberately different from actual lab keys.
  self.cfg['network_key']=hashlib.sha256(b'TASK3_PUBLIC_TEST_NETWORK_KEY').hexdigest()[:32]
  self.cfg['node_keys']={str(i):hashlib.sha256(f'TASK3_PUBLIC_TEST_NODE_{i}'.encode()).hexdigest()[:32]for i in range(2,7)}
  self.cfg.update(tx_gap_ms=0,tx_jitter_ms=0)
  self.now=0.;self.serial=0;self.events=[];self.event_log=[];self.raw_trace=[];self.frames=[];self.drop=None;self.online=set(range(1,7))
  self.links={1:{2,6},2:{1,3},3:{2,4,5,6},4:{3},5:{3},6:{1,3}}
  self.radio=RadioFake(self)
  self.gw=Gateway(self.cfg,self.log,with_debug=False,radio=self.radio,clock=lambda:self.now)
  self.nodes={i:Endpoint(self,i,END if i in (4,5)else RELAY)for i in range(2,7)}
 def log(self,event,**values):self.event_log.append(dict(time=self.now,event=event,**values))
 def emit(self,sender,raw):
  self.frames.append((sender,raw))
  self.serial+=1;heapq.heappush(self.events,(self.now+.1,self.serial,sender,raw))
  m=decode(bytes.fromhex(self.cfg['network_key']),self.cfg['network_id'],raw)
  self.raw_trace.append(dict(time=self.now,tx=sender,src=m.src,dst=m.dst,next=m.next,seq=m.seq,attempt=m.attempt,hops=m.hops,kind=m.kind))
 def tick(self,dt=.05):
  self.now+=dt
  for i,n in self.nodes.items():
   if i in self.online:n.step()
  self.gw.step()
  count=0
  while self.events and self.events[0][0]<=self.now:
   _,_,sender,raw=heapq.heappop(self.events);count+=1
   if count>1000:raise RuntimeError('unbounded event processing')
   if sender not in self.online:continue
   m=decode(bytes.fromhex(self.cfg['network_key']),self.cfg['network_id'],raw)
   for dest in sorted(self.links[sender]&self.online):
    if self.drop and self.drop(sender,dest,m):continue
    if dest==1:self.radio.packets.append(raw)
    else:self.nodes[dest].engine.receive(raw)
 def run(self,seconds):
  until=self.now+seconds
  while self.now<until:self.tick()
 def until(self,condition,seconds=180):
  deadline=self.now+seconds
  while not condition() and self.now<deadline:self.tick()
  return bool(condition())
