"""Loopback-only Mesh dashboard with token-protected control requests."""
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
import argparse,json,secrets,threading,time,webbrowser
from mesh_service import MeshService,ROOT

def main():
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8766);p.add_argument('--radio-port');p.add_argument('--debug-port');p.add_argument('--no-browser',action='store_true');p.add_argument('--seconds',type=int,default=0);a=p.parse_args()
 service=MeshService(radio_port=a.radio_port,debug_port=a.debug_port);token=secrets.token_hex(24)
 page=Path(__file__).with_name('dashboard.html').read_text(encoding='utf-8').replace('__CONTROL_TOKEN__',token).encode('utf-8')
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def reply(self,status,data,mime='application/json; charset=utf-8'):
   self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
  def do_GET(self):
   if self.path=='/':self.reply(200,page,'text/html; charset=utf-8')
   elif self.path=='/api/state':self.reply(200,json.dumps(service.snapshot(),ensure_ascii=False).encode('utf-8'))
   else:self.reply(404,b'{}')
  def do_POST(self):
   if self.headers.get('X-Control-Token')!=token:self.reply(403,b'{}');return
   try:
    length=int(self.headers.get('Content-Length','0'))
    if not 1<=length<=512:raise ValueError('Invalid request length')
    body=json.loads(self.rfile.read(length))
    if self.path=='/api/command':service.command(int(body['node']),int(body['op']),int(body.get('arg',0)))
    elif self.path=='/api/stop':service.stop.set();threading.Thread(target=server.shutdown,daemon=True).start()
    else:self.reply(404,b'{}');return
    self.reply(200,b'{"ok":true}')
   except Exception as e:self.reply(400,json.dumps({'error':str(e)},ensure_ascii=False).encode('utf-8'))
 server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler);service.start()
 url=f'http://127.0.0.1:{server.server_address[1]}/'
 print(url,flush=True)
 (ROOT/'logs/dashboard_connection.json').write_text(json.dumps({'url':url,'loopback_only':True}),encoding='utf-8')
 if not a.no_browser:webbrowser.open(url)
 if a.seconds:threading.Timer(a.seconds,server.shutdown).start()
 try:server.serve_forever(poll_interval=.2)
 except KeyboardInterrupt:pass
 finally:service.stop.set();service.thread.join(timeout=10);server.server_close()
if __name__=='__main__':main()
