"""Optional, real HYDRUS-1D executable adapter. Never substitutes mock output.

A column benchmark, NOT HYDRUS-2D. Executables are installed separately.
Local paths are discovered from the sibling scientific installation, or env.
"""
import hashlib,json,math,os,re,shlex,subprocess,tempfile,shutil,uuid
from pathlib import Path
from .spatial import Config

REVISION='5796198b60002e4245d0d466f6f61bd3fae49c41'
SOURCE='https://github.com/phydrus/source_code/tree/'+REVISION

def installation():
    root=Path(__file__).resolve().parents[2]
    executable=Path(os.environ.get('HYDRUS_EXECUTABLE',str(root/'build/hydrus/h1d')))
    library=Path(os.environ.get('HYDRUS_LIBRARY_DIR',str(root/'toolchain/root/usr/lib/x86_64-linux-gnu')))
    return executable,library

def status():
    executable,_=installation()
    return dict(available=executable.is_file(),model='HYDRUS-1D',dimension=1,source=SOURCE,revision=REVISION,
                role='Executable water-column verification; not a 2-D production engine',binary_sha256=hashlib.sha256(executable.read_bytes()).hexdigest() if executable.is_file() else None)

def wsl_path(path):
    p=Path(path).resolve();return '/mnt/'+p.drive[0].lower()+p.as_posix()[2:]

def run_column(body):
    executable,library=installation()
    if not executable.is_file():raise ValueError('HYDRUS executable unavailable; configure HYDRUS_EXECUTABLE. No substitute solver was run.')
    c=Config(**body.get('config',{})).validate()
    if c.retention!=Config().retention or c.conductivity!=Config().conductivity:raise ValueError('Native HYDRUS requires original van Genuchten–Mualem constitutive functions')
    rows=body.get('rows',[])
    if not isinstance(rows,list) or not 1<=len(rows)<=30:raise ValueError('Native benchmark accepts 1–30 daily rows')
    for row in rows:
        if type(row) is not dict or type(row.get('infiltration_mm')) not in (int,float) or not math.isfinite(row['infiltration_mm']) or not 0<=row['infiltration_mm']<=500:raise ValueError('Native daily infiltration_mm must be in [0,500]')
    if c.bottom_boundary!='free_drainage':raise ValueError('Native column adapter currently requires free drainage')
    days=len(rows);times='\n'.join(str(i) for i in range(1,days+1))
    selector=f'''Pcp_File_Version=4
*** BLOCK A
Project
Richards column verification
units
cm
days
mg
lWat lChem lTemp lSink lRoot lShort lWDep lScreen AtmInf lEquil lInverse
t f f f f t f f t t f
lSnow lHP1 lMeteo lVapor lActRSU lFlux lIrrig
f f f f f f f
NMat NLay CosAlfa
1 1 1
*** BLOCK B
MaxIt TolTh TolH
50 0.000001 0.001
TopInf WLayer KodTop lInitW
t f -1 f
BotInf qGWLF FreeD SeepF KodBot qDrain hSeep
f f t f -1 f 0
ha hb
1e-6 100000
iModel iHyst
0 0
thr ths Alfa n Ks l
{c.theta_r} {c.theta_s} {c.alpha/100} {c.vg_n} {c.ksat*100} 0.5
*** BLOCK C
dt dtMin dtMax dMul dMul2 ItMin ItMax MPL
0.0001 0.0000001 0.01 1.3 0.7 3 7 {days}
tInit tMax
0 {days}
lPrint nPrintSteps tPrintInterval lEnter
t 1 1 f
TPrint
{times}
*** END
'''
    nodes=max(101,c.nz*2+1)
    profile='Pcp_File_Version=4\n0\n'+f'{nodes} 0 1 0\n'+''.join(f'{i+1} {-i*c.depth*100/(nodes-1):.9f} {c.initial_head*100} 1 1 0 1 1 1 20\n' for i in range(nodes))+f'3\n1 {(nodes+1)//2} {nodes}\n'
    atmosphere=f'''Pcp_File_Version=4
*** BLOCK I
MaxAL
{days}
lDailyVar lSinusVar lLai lBCCycles lInterc
f f f f f
hCritS
0
tAtm Prec rSoil rRoot hCritA rB hB ht tTop tBot Ampl
'''+''.join(f'{i} {row["infiltration_mm"]/10} 0 0 100000 0 0 0 0 0 0\n' for i,row in enumerate(rows,1))+'end\n'
    # No cached files can be mistaken for a new successful native invocation.
    scratch_root=Path(__file__).resolve().parents[1]/'data/native';scratch_root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='hydrus-',dir=scratch_root) as tmp:
        path=Path(tmp)
        inputs={'Selector.in':selector,'Profile.dat':profile,'ATMOSPH.IN':atmosphere}
        for name,value in inputs.items():(path/name).write_bytes(value.encode('ascii'))
        if os.name=='nt' and executable.suffix.lower()!='.exe':
            command='export LD_LIBRARY_PATH='+shlex.quote(wsl_path(library))+'; '+shlex.quote(wsl_path(executable))+' '+shlex.quote(wsl_path(path))
            args=['wsl.exe','-d',os.environ.get('HYDRUS_WSL_DISTRIBUTION','Ubuntu-24.04'),'--','bash','-lc',command]
        else:args=[str(executable),str(path)]
        result=subprocess.run(args,capture_output=True,timeout=90,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        output=path/'T_LEVEL.OUT'
        if result.returncode or not output.is_file():raise ValueError('Native HYDRUS execution failed: '+result.stderr.decode(errors='replace')[-300:])
        table=[list(map(float,line.split())) for line in output.read_text(errors='replace').splitlines() if re.match(r'^\s*\d+\.\d+',line)]
        if len(table)!=days or any(abs(r[0]-(i+1))>1e-6 or len(r)<17 or not all(map(math.isfinite,r)) for i,r in enumerate(table)):raise ValueError('Native HYDRUS did not produce all requested daily rows')
        records=[dict(day=r[0],storage_m=r[16]/100,cumulative_bottom_m=-r[10]/100,cumulative_top_m=-r[8]/100,head_top_m=r[11]/100,head_bottom_m=r[13]/100) for r in table]
        # Retain the final measured native nodal field for spatial error norms.
        # A single extrapolated surface point is not a grid-convergence norm.
        nodal=path/'NOD_INF.OUT'
        block=nodal.read_text(errors='replace').split('Time:')[-1]
        if abs(float(block.splitlines()[0])-days)>1e-6:raise ValueError('Native final nodal field has the wrong time')
        profile=[list(map(float,line.split())) for line in block.splitlines() if re.match(r'^\s*\d+\s+-?\d',line)]
        if len(profile)!=nodes or any(len(r)<4 or not all(map(math.isfinite,r)) for r in profile):raise ValueError('Native final nodal field is incomplete')
        profile=[dict(depth_m=-r[1]/100,head_m=r[2]/100,water_content=r[3]) for r in profile]
        artifact=uuid.uuid4().hex
        shutil.copytree(path,scratch_root/artifact)
        return dict(**status(),executed=True,artifact_id=artifact,rows=records,final_profile=profile,profile_time_d=days,input_sha256={k:hashlib.sha256((path/k).read_bytes()).hexdigest() for k in inputs},output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                    scope='Actual native 1-D water solve. Surface infiltration; no ET, N reactions, or lateral flow. Compare only matching column conditions.')

def register(app):
    from .engine import ModelError
    @app.get('/api/native/water')
    def native_status():return status()
    @app.post('/api/native/hydrus/column')
    def native_column(body:dict):
        try:return run_column(body)
        except (ValueError,TypeError,subprocess.SubprocessError,OSError) as exc:raise ModelError(str(exc)) from exc
