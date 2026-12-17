"""Redirect retired local preview pages to the canonical workbench, without proxying writes."""
import argparse,json,os,socket,subprocess,sys,threading,time,urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

PORTS={8767:8773,8770:8774}


def handler_for(target_port):
    if target_port not in PORTS:raise ValueError('Unknown canonical workbench port')
    target=f'http://127.0.0.1:{target_port}'
    class Entry(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def reply(self,status,payload,head=False):
            raw=json.dumps(payload).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.end_headers()
            if not head:self.wfile.write(raw)
        def do_GET(self):self.page()
        def do_HEAD(self):self.page(True)
        def page(self,head=False):
            parts=urlsplit(self.path)
            if parts.scheme or parts.netloc or not self.path.startswith('/') or self.path.startswith('//'):
                self.reply(400,dict(error='Use a local workbench page path'),head);return
            if parts.path=='/_entry/health':
                self.reply(200,dict(service='nitrogen-legacy-entry',legacy_port=self.server.server_port,target_port=target_port),head);return
            if parts.path.startswith('/api/'):
                self.reply(410,dict(error='Preview retired. Reload the page to open the canonical workbench.',canonical_url=target),head);return
            self.send_response(302);self.send_header('Location',target+self.path);self.send_header('Cache-Control','no-store');self.send_header('Content-Length','0');self.end_headers()
        def retired(self):self.reply(410,dict(error='Preview retired. No operation was forwarded.',canonical_url=target))
        do_POST=retired;do_PUT=retired;do_PATCH=retired;do_DELETE=retired;do_OPTIONS=retired
    return Entry


def identity(port):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/_entry/health',timeout=.8) as response:return json.load(response)
    except Exception:return None


def ensure_legacy_entry(target_port,log_directory):
    if target_port not in PORTS:raise ValueError('Unknown canonical workbench port')
    port=PORTS[target_port]
    def healthy():
        record=identity(port)
        return bool(record and record.get('service')=='nitrogen-legacy-entry' and record.get('target_port')==target_port and record.get('legacy_port')==port)
    if healthy():return dict(port=port,target_port=target_port,status='already_running')
    with socket.socket() as probe:
        probe.settimeout(.5)
        if probe.connect_ex(('127.0.0.1',port))==0:return dict(port=port,target_port=target_port,status='occupied_preserved')
    logs=Path(log_directory);logs.mkdir(parents=True,exist_ok=True)
    with (logs/'legacy-entry.log').open('a',encoding='utf-8') as output:
        options=dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name=='nt' else dict(start_new_session=True)
        subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'--port',str(port),'--target',str(target_port)],stdout=output,stderr=output,env={**os.environ,'PYTHONUTF8':'1'},**options)
    for _ in range(30):
        if healthy():return dict(port=port,target_port=target_port,status='started')
        time.sleep(.1)
    return dict(port=port,target_port=target_port,status='failed_check_log')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port',type=int,required=True);parser.add_argument('--target',type=int,choices=list(PORTS),required=True);args=parser.parse_args()
    if PORTS[args.target]!=args.port:parser.error('The preview port must match its original language workbench')
    with ThreadingHTTPServer(('127.0.0.1',args.port),handler_for(args.target)) as server:server.serve_forever()
if __name__=='__main__':main()
