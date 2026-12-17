"""Start the local Python solver and open the English simulation workspace."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time,urllib.request,webbrowser
ROOT=Path(__file__).resolve().parent
URL='http://127.0.0.1:8770'
def alive():
    try:
        with urllib.request.urlopen(URL+'/api/health',timeout=1) as response:return json.load(response).get('service')=='subsurface-nitrogen-lab'
    except Exception:return False
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--no-browser',action='store_true');args=parser.parse_args()
    if not (ROOT/'frontend/dist/index.html').exists():raise SystemExit('Build the UI first: cd frontend; npm ci; npm run build')
    if not alive():
        (ROOT/'logs').mkdir(exist_ok=True)
        with (ROOT/'logs/service.log').open('a',encoding='utf-8') as output:
            options=dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name=='nt' else dict(start_new_session=True)
            subprocess.Popen([sys.executable,'-m','uvicorn','backend.app:app','--host','127.0.0.1','--port','8770'],cwd=ROOT,stdout=output,stderr=output,env={**os.environ,'PYTHONUTF8':'1'},**options)
        for _ in range(60):
            if alive():break
            time.sleep(.25)
        else:raise SystemExit('Service did not start; inspect logs/service.log and port 8770')
    from backend.legacy_entry import ensure_legacy_entry
    entry=ensure_legacy_entry(8770,ROOT/'logs')
    if entry['status'] not in ('started','already_running'):print('Legacy preview entry: '+entry['status'])
    print(URL+'/#spatial')
    if not args.no_browser:webbrowser.open(URL+'/#spatial')
if __name__=='__main__':main()
