"""Local service for the hardware Mesh dashboard. No Internet connection required."""
from pathlib import Path
from collections import deque
import datetime as dt,json,queue,sys,threading,time,os
from gateway import Gateway
from protocol import INTERVAL,SAMPLE,SLEEP,STATUS,SET_ROLE
ROOT=Path(os.environ.get('TASK3_DATA_ROOT',Path(__file__).resolve().parents[1]))

class MeshService:
 def __init__(self,config_path=None,radio_port=None,debug_port=None):
  self.cfg=json.loads(Path(config_path or Path(__file__).with_name('provisioning.json')).read_text(encoding='utf-8'))
  if radio_port:self.cfg['radio_port']=radio_port
  if debug_port:self.cfg['debug_port']=debug_port
  self.commands=queue.Queue(maxsize=32);self.stop=threading.Event();self.lock=threading.Lock()
  self.state=dict(mode='HARDWARE_RF',status='starting',nodes={},links=[],routes={},expected_ids=self.cfg['allowed_ids'],events=[],ports=dict(radio=self.cfg['radio_port'],debug=self.cfg['debug_port']),wire_version=2)
  self.events=deque(maxlen=60);self.hardware={};self.acks=0;self.telemetry=0;self.latest=None;self.gw=None
  (ROOT/'logs').mkdir(exist_ok=True,parents=True)
  stamp=dt.datetime.now().strftime('%Y%m%d_%H%M%S');self.log_path=ROOT/'logs'/f'mesh_{stamp}.jsonl';self.csv_path=ROOT/'logs'/f'mesh_{stamp}.csv'
  self.state_path=ROOT/'logs/mesh_state.json'
 def snapshot(self):
  with self.lock:return json.loads(json.dumps(self.state))
 def command(self,node,op,arg=0):
  if node not in self.cfg['allowed_ids'] or node==1:raise ValueError('Node ID không hợp lệ')
  if op not in (INTERVAL,SAMPLE,SLEEP,STATUS,SET_ROLE):raise ValueError('Lệnh không hợp lệ')
  if op==INTERVAL and not 5000<=arg<=3600000:raise ValueError('Chu kỳ 5000 đến 3600000 ms')
  if op==SLEEP and not 1000<=arg<=60000:raise ValueError('Ngủ 1000 đến 60000 ms')
  if op==SET_ROLE and arg not in (0,1):raise ValueError('Vai trò 0 hoặc 1')
  self.commands.put_nowait((node,op,arg))
 def start(self):self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
 def persist(self):
  text=json.dumps(self.snapshot(),ensure_ascii=False,indent=2)
  temp=self.state_path.with_suffix('.tmp');temp.write_text(text,encoding='utf-8')
  try:temp.replace(self.state_path)
  except PermissionError:pass
 def run(self):
  import csv,re
  gw=None
  with self.log_path.open('w',encoding='utf-8')as logfile,self.csv_path.open('w',newline='',encoding='utf-8-sig')as csvfile:
   writer=csv.DictWriter(csvfile,fieldnames=('time','node','seq','boot','die_temp_c','vdda_mv','valid','role','hops','uptime_ms'));writer.writeheader()
   def log(event,**values):
    row=dict(time=dt.datetime.now().astimezone().isoformat(timespec='milliseconds'),event=event,**values)
    logfile.write(json.dumps(row,ensure_ascii=False)+'\n');logfile.flush()
    if event=='telemetry':
     writer.writerow({k:row.get(k,'')for k in writer.fieldnames});csvfile.flush();self.telemetry+=1;self.latest=row
    if event=='mcu':
     line=values['line']
     if line.startswith('HARDWARE '):self.hardware=dict(re.findall(r'(\w+)=(\d+)',line))
     if line.startswith('DATA_ACK ')and 'status=0 'in line:self.acks+=1
    if event in ('joined','discovered','node_offline','control_sent','control_ack','control_retry','control_timeout','heartbeat','application_auth_rejected','command_error'):
     self.events.append(row)
   try:
    gw=self.gw=Gateway(self.cfg,log,with_debug=bool(self.cfg.get('debug_port')));gw.configure();save_at=0
    while not self.stop.is_set():
     gw.step()
     try:
      node,op,arg=self.commands.get_nowait()
      try:gw.control(node,op,arg)
      except Exception as e:log('command_error',node=node,error=str(e))
     except queue.Empty:pass
     if time.monotonic()>=save_at:
      with self.lock:self.state.update(gw.snapshot(),status='running',samples=self.telemetry,mcu_ack=self.acks,latest=self.latest,hardware=self.hardware,events=list(self.events),updated=dt.datetime.now().astimezone().isoformat(timespec='seconds'))
      self.persist();save_at=time.monotonic()+.5
     time.sleep(.005)
   except Exception as e:
    with self.lock:self.state.update(status='error',error=str(e))
   finally:
    if gw:gw.close()
    with self.lock:
     if self.state['status']!='error':self.state['status']='stopped'
    self.persist()
