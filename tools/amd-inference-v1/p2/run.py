import fcntl,hashlib,json,os,runpy,signal,stat,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
LAB=Path('/srv/ai-data/lab/amd-inference-v1')
TOOLS=Path.home()/'ai-lab-p01'
BIN=ROOT/'probe'
PINS={'controller.py':'612b8fcf6e6cb85a48057dedc8413400cd824d51833836ff82b1027a54ff3854',
      'ai_mode.py':'fa48760b8180308465bb5b653a09873288e789275c24da2701a02617eee35a5a',
      'campaign.py':'db91eea63f49211569d5c0251fe077544c7611e66f12fa1e9b0965781cc5b843',
      'p15.py':'280ca7eadad0f2d3d34355f235444d0a732ce48a2269c1aaf61be0179169c011',
      'switch.py':'1874e4a5bc6528adc5d00f03e781744f202785de842cdc6dfc6f95b3373c26c7'}
PROBE_SHA='2e98225f163d10dc08c7bb440a94f31c59ba0916975dbc07f49c3fa0a175680b'
MODE='2048'
import ctypes,mmap
def cache(model):
    out={}
    for f in model.glob('*.onnx.data'):
        with f.open('rb') as fd,mmap.mmap(fd.fileno(),0,access=mmap.ACCESS_COPY) as mm:
            pages=(len(mm)+4095)//4096
            buf=ctypes.create_string_buffer(pages)
            if ctypes.CDLL(None).mincore(ctypes.byref(ctypes.c_char.from_buffer(mm)),ctypes.c_size_t(len(mm)),buf):raise OSError('mincore')
            out[f.name]=buf.raw.count(b'\x01')*4096
    return out

def memory(pid):
    gpu=Path('/sys/class/drm/renderD128/device')
    data={}
    for name in ('gpu_busy_percent','mem_info_gtt_used'):
        try:data[name]=int((gpu/name).read_text())
        except (OSError,ValueError):data[name]=None
    proc=Path('/proc',str(pid))
    try:
        data['rss_kib']={l.split(':')[0]:int(l.split()[1]) for l in (proc/'status').read_text().splitlines() if l.startswith(('RssAnon:','RssFile:','VmRSS:'))}
        data['mapped_kib']={}
        key=None
        for line in (proc/'smaps').read_text().splitlines():
            if line[0] in '0123456789abcdef' and '-' in line.split()[0]:
                key=line.split('/')[-1] if line.endswith('.onnx.data') else None
            if key and line.startswith('Rss:'):
                data['mapped_kib'][key]=data['mapped_kib'].get(key,0)+int(line.split()[1])
    except OSError:data['smaps']='UNKNOWN'
    return data

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def pinned(f,h):
    st=f.lstat()
    need(f.resolve()==f and stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid()
         and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o600 and sha(f)==h,'Integralność '+f.name)
REV="ddd740721c058a6cb261f39b37251c7f224fc874"
REPO="amd/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32"
MODEL=LAB/'models'/REPO.split('/')[1]/REV
M=LAB/'manifests/p17'
EXE={'clang++':'c7a024f04a32cc52c992ead9f123c7b8ad1edc292578a248d51207db9511bcc1',
     'ld.lld':'4f2427adf4e3681a81a6fda070d42ce0dacb88a6c60e615153de8d4aa172a1c6',
     'hip-compiler':'9937327f7ad1c831b55f1fcb4ce91717cd1e09eda080049676217bc8cb1d0a74'}
def verify_model():
    pinned(M/'origin.json','575b4856c1c517a5456c1b078c208c048637e90d69d567482a1bcffadb366255')
    j=json.loads((M/'origin.json').read_bytes())
    need(j['id']==REPO and j['sha']==REV and MODEL.resolve()==MODEL,'Rewizja')
    files=j['files']
    need(set(files)=={f.name for f in MODEL.iterdir()},'Niepełny lub zmieniony katalog')
    rows=(M/'SHA256SUMS').read_text().splitlines()
    sums={row[66:]:row[:64] for row in rows}
    need(len(rows)==len(files)==len(sums)==16,'Manifest')
    for n,f in files.items():
        path=MODEL/n
        st=path.lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_size==f['size'] and st.st_uid==os.getuid()
             and not st.st_mode&0o077 and st.st_nlink==1,n)
        with path.open('rb') as stream:
            digest=hashlib.sha256()
            while True:
                offset=stream.tell()
                block=stream.read(8<<20)
                if not block:break
                digest.update(block)
                if n.endswith('.onnx.data'):
                    os.posix_fadvise(stream.fileno(),offset,len(block),os.POSIX_FADV_DONTNEED)
            h=digest.hexdigest()
        need(h==sums[n],'SHA256 '+n)
        if 'lfs' in f:need(h==f['lfs']['sha256'],n)
        else:need(hashlib.sha1(b'blob '+str(f['size']).encode()+bytes([0])+path.read_bytes()).hexdigest()==f['blobId'],n)
    cfg=json.loads((MODEL/'genai_config.json').read_bytes())
    for name in ('decoder','embedding','vision','engram'):
        opts=cfg['model'][name]['session_options']
        need(opts['session.disable_cpu_ep_fallback']=='1' and
             opts['provider_options'][0]['AMDGPU']['profile']=='hip','Konfiguracja '+name)
    return sum(f['size'] for f in files.values())
def vm():
    return {r.split()[0]:int(r.split()[1]) for r in Path('/proc/vmstat').read_text().splitlines()
            if r.split()[0] in ('pswpout','oom_kill')}
def budgets():
    mem={r.split(':')[0]:int(r.split()[1])*1024 for r in Path('/proc/meminfo').read_text().splitlines()}
    high=sum(int(r.split()[1]) for r in Path('/proc/zoneinfo').read_text().splitlines() if r.split()[:1]==['high'])*os.sysconf('SC_PAGE_SIZE')
    available=mem['MemAvailable']
    reserve=max(high,mem['MemTotal']-available)
    base=vm()
    need(set(base)=={'pswpout','oom_kill'} and available>reserve+high and high>0,'RAM lub swap')
    time.sleep(1)
    need(vm()==base,'Aktywny swap lub OOM')
    return dict(maximum=available,soft=available-reserve,watermark=high,baseline=base)
def command(original,u,work,pci,t,limits,stop):
    args=original(u,work,pci,t)
    need(args[-3:]==[str(BIN),'P1.5',pci],'Argumenty systemd')
    for i,x in enumerate(args):
        if x.startswith('--property=TimeoutStopSec='):args[i]='--property=TimeoutStopSec='+str(stop)
        if x.startswith('--setenv=LD_LIBRARY_PATH='):args[i]+=':'+str(LAB/'runtimes/xml-tools/usr/lib/x86_64-linux-gnu')
    blas_args(args)
    args[-2]=MODE
    return args[:-3]+['--setenv=PATH='+str(ROOT/'bin')+':/usr/bin:/bin',
        '--setenv=AMDGPU_EP_PATH='+str(LAB/'runtimes/hipep-0.5.6-blas150/lib/libamdgpu-ep.so'),
        '--property=MemoryAccounting=yes','--property=MemorySwapMax=0','--property=OOMPolicy=kill',
        '--property=MemoryHigh='+str(limits['soft']),'--property=MemoryMax='+str(limits['maximum'])]+args[-3:]
def guard(row,metrics,limits):
    need(row['ram']*1024>limits['watermark'],'Niski zapas RAM')
    need(metrics['swap']==0 and metrics['oom']==0 and metrics['oom_kill']==0,'Swap lub OOM')
    need(metrics['anon']<limits['soft'],'Presja pamięci anonimowej')
    need(row['total']>row['used'] and row['acpi']<row['critical'],'Pamięć GPU lub temperatura')
def watch(original,b,pid,limits):
    row=original(b,pid)
    row.update(memory(pid))
    try:
        hw=next(Path('/sys/class/drm/renderD128/device/hwmon').glob('hwmon*'))
        if (hw/'power1_label').read_text().strip()=='PPT':row['ppt_uw']=int((hw/'power1_input').read_text())
    except (OSError,ValueError,StopIteration):pass
    need(vm()==limits["baseline"],"Nowy zapis swap lub OOM")
    cg=Path('/sys/fs/cgroup/system.slice')/b['probe_unit']
    try:
        events=dict(line.split() for line in (cg/'memory.events').read_text().splitlines())
        stats=dict(line.split() for line in (cg/'memory.stat').read_text().splitlines())
        metrics=dict(swap=int((cg/'memory.swap.current').read_text()),anon=int(stats['anon']),
                     file=int(stats['file']),oom=int(events['oom']),oom_kill=int(events['oom_kill']),
                     peak=int((cg/'memory.peak').read_text()))
        guard(row,metrics,limits)
        row['cgroup']=metrics
    except FileNotFoundError:
        need(not Path('/proc',str(pid)).exists(),'Brak licznika pamięci')
    return row
import statistics,re,math
SIZES=(2048,16384,32768,65536)
def prompt(cap):
    manifest=ROOT/'inputs.json'
    pinned(manifest,'5504c547ec734ae87d9f987eaf71b5448506fa3f72c754c1b0eeeb9753396a0a')
    item=json.loads(manifest.read_bytes())[str(cap)]
    pinned(ROOT/f'input-{cap}.txt',item['sha'])
    need(item['input']==cap-256,'Limit kontekstu')
    return item

def telemetry_summary(work):
    rows=[json.loads(line) for line in (work/'monitor.jsonl').read_text().splitlines()]
    need(len(rows)>=2,'Brak telemetrii')
    out=dict(samples=len(rows),peak_vram=max(x['used'] for x in rows),min_ram_kib=min(x['ram'] for x in rows),
             edge_max_mC=max(x['edge'] for x in rows),peak_gpu=max((x.get('gpu_busy_percent') or 0) for x in rows),
             cgroup_peak=max(x.get('cgroup',{}).get('peak',0) for x in rows),
             psi_full_us=int(rows[-1]['psi'].split('total=')[-1])-int(rows[0]['psi'].split('total=')[-1]))
    if all((x.get('ppt_uw') or 0)>0 for x in rows):
        energy=sum((a['ppt_uw']+b['ppt_uw'])*(b['time']-a['time'])/2e15 for a,b in zip(rows,rows[1:]))
        if energy>0 and all(a['time']<b['time'] for a,b in zip(rows,rows[1:])):
            out.update(ppt_sampled_j=energy,ppt_peak_w=max(x['ppt_uw'] for x in rows)/1e6)
    return out

def metrics(work,lines,cap,item):
    runs=[]
    ticks=[]
    for line in lines:
        if line.startswith('MEASURE '):
            _,i,n,k,a,t,d,w=line.split()
            i,n,k=map(int,(i,n,k))
            a,t,d,w=map(float,(a,t,d,w))
            need(i==len(runs)<4 and n==cap-256 and 1<k<=256 and 0<a<=t and d>0 and w>=t+d-1e-6 and math.isfinite(w),'Pomiary')
            runs.append(dict(trial=i,input=n,output=k,append_s=a,append_tps=n/a,ttft_s=t,decode_tps=(k-1)/d,request_s=w))
            ticks.append([])
        elif line.startswith('TOKEN '):
            _,idx,ts=line.split()
            need(ticks and int(idx)==len(ticks[-1])+1 and float(ts)>(ticks[-1][-1] if ticks[-1] else 0),'Znaczniki')
            ticks[-1].append(float(ts))
    need(len(runs)==4,'Brak czterech prób')
    answers=[]
    for i,(r,ts) in enumerate(zip(runs,ticks)):
        need(len(ts)==r['output'] and abs(ts[0]-r['ttft_s'])<1e-6 and abs((len(ts)-1)/(ts[-1]-ts[0])-r['decode_tps'])<1e-5,'Tempo tokenów')
        ans=(work/f'answer{i}.txt').read_text()
        need(ans.strip(),'Brak odpowiedzi')
        answers.append(ans)
        keys=re.findall(r'(?<!\d)\d{6}(?!\d)',ans.strip().splitlines()[0])
        r.update(codes_ok=keys==item['codes'],codes_found=sum(k in keys for k in item['codes']),sha256=hashlib.sha256(ans.encode()).hexdigest())
    full=all(x['output']==256 for x in runs)
    equal=len(set(answers))==1
    med={k:statistics.median(r[k] for r in runs[1:]) for k in ('append_tps','ttft_s','decode_tps','request_s')} if full and equal else None
    return dict(measurements=runs,full=full,identical=equal,warm_median=med,recall=sum(r['codes_ok'] for r in runs))

def evidence(work,rc,log):
    lines=log.splitlines()
    need(rc==0 and lines[-1:]==['P2_OK'],'Kod '+str(rc)+', sprawdź probe.log')
    lib=LAB/'runtimes/hipep-0.5.6-blas150/lib'
    for name in ('libamdgpu-ep.so','libhipblaslt.so.1'):
        need('Biblioteka '+str(lib/name) in lines,'Brak '+name)
    cap=int(MODE)
    need(f'CONTEXT {cap}' in lines,'Okno')
    item=prompt(cap)
    stats=metrics(work,lines,cap,item)
    load,=[float(x.split()[1]) for x in lines if x.startswith('LOAD_S ')]
    need(0<load<math.inf,'Ładowanie')
    sensors=telemetry_summary(work)
    if 'ppt_sampled_j' in sensors:sensors['output_tokens_per_ppt_j']=sum(r['output'] for r in stats['measurements'])/sensors['ppt_sampled_j']
    return dict(answer_ok=True,context=cap,load_s=load,input_sha256=item['sha'],sensors=sensors,**stats)

def pre(d,b):
    s,p=d['s'],d['p']
    need(d['describe'](b)=='LAB' and b.get('probe')=='OK' and b.get('cold'),'Stan LAB i P1.5')
    p.gone(b['probe_unit'])
    d['verify_install']()
    s.validate(b)
    need(all(s.off(s.unit(n)) for n in s.ORDER),'Usługi')
    s.power()
    s.workers()
    s.gpu_errors(0)
    need(not s.ports() and not s.kfd_queues() and s.npu_state()=='suspended','Zajęte zasoby')
    pci=p.topology()
    need(pci==b['pci'],'Zmiana GPU')
    t=s.seconds(s.unit(s.ROUTERS[0])['TimeoutStartUSec'])
    b['limit']=d['stage']()
    need(t>0 and time.time()+4*t+b['reserve']+b['budget']<b['limit'],'Okno Stage K')
    fs=os.statvfs(LAB/'results')
    need(fs.f_bavail*fs.f_frsize>42049039155,'Rezerwa dysku poniżej rozmiaru modelu')
    row=p.health()
    # Rezerwa dodatkowa odpowiada pełnemu KV F16 dla 40 warstw, bez założenia kompresji.
    kv=int(MODE)*40*2*256*2*2
    need(row['total']-row['used']>42049039155+kv,'VRAM poniżej rozmiaru modelu z rezerwą KV')
    return pci,t,row
from contextlib import contextmanager
API='infotab-services-api'
GROUP='/user.slice/user-1000.slice/user@1000.service/app.slice/'+API+'.service'
SMI='/usr/bin/nvidia-smi'
QUERY=[SMI,'--query-gpu=index,name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,fan.speed','--format=csv,noheader,nounits']
SMI_SHA='23448637d24ac559d1eafff075cde5ec97c1e6779c55d5d3fbdfb431d5bf3657'
EVENTS=[]
def parent_id(s):
    try:
        unit=s.unit(API,True)
        parent=int(unit['MainPID'])
        if parent<=1 or unit['ActiveState']!='active' or unit['ControlGroup']!=GROUP:return 0
        base=Path.home()/'.local/share/infotab-services-api'
        if sha(base/'infotab_resources.py')!='77b7e6eeaec6a048de7c0cd1238b1cd347f6a98f34778d7a542858ef1fba908b':return 0
        if sha(base/'infotab_services.py')!='2f6d8f5ccc9230282e337b61b7d81841fd7304b2236e18d1efba2b7e4b05a9b7':return 0
        return parent
    except (OSError,ValueError,KeyError,RuntimeError):return 0

SCAN=r"""
import hashlib
from pathlib import Path
rtx={os.stat(p).st_rdev for p in ('/dev/nvidiactl','/dev/nvidia0')}
def identity(pid):
    task=Path('/proc')/str(pid)
    if parent<=1 or os.readlink(task/'exe')!=SMI:return None
    if (task/'cgroup').read_text()!='0::'+GROUP+'\n':return None
    fields=(task/'stat').read_text().rsplit(')',1)[1].split()
    if int(fields[1])!=parent:return None
    if (Path('/proc')/str(parent)/'cgroup').read_text()!='0::'+GROUP+'\n':return None
    uid=next(x for x in (task/'status').read_text().splitlines() if x.startswith('Uid:'))
    if uid.split()[1:]!=['1000']*4:return None
    if (task/'cmdline').read_bytes()!=b'\0'.join(x.encode() for x in QUERY)+b'\0':return None
    st=(task/'exe').stat()
    if st.st_uid or st.st_mode&0o022 or not os.path.samestat(st,os.stat(SMI)):return None
    return fields[19]
def verified(pid,seen):
    if not seen or not seen<=rtx:return False
    try:
        start=identity(pid)
        if not start:return False
        with open(SMI,'rb') as binary:
            if hashlib.file_digest(binary,'sha256').hexdigest()!=SMI_SHA:return False
        return identity(pid)==start
    except (OSError,ValueError,IndexError,StopIteration):return False
accepted=set()
"""
def scanner(template,parent):
    src='parent,SMI,GROUP,QUERY,SMI_SHA='+repr((parent,SMI,GROUP,QUERY,SMI_SHA))+'\n'
    template=template.replace('owners=set()',src+SCAN+'\nowners=set()')
    template=template.replace('    for fd in names:', '    seen=set()\n    for fd in names:')
    template=template.replace('owners.add(int(pid))',"""seen.add(s.st_rdev)
    if seen:
        if verified(pid,seen):accepted.add(int(pid))
        else:owners.add(int(pid))""")
    template=template.replace("print('OK',*sorted(owners))","print('OK',*sorted(owners),'INFO',*sorted(accepted))")
    need('if verified(pid,seen)' in template and 'seen=set()' in template,'Wersja skanera')
    compile(template,'fd-scan','exec')
    return template

@contextmanager
def telemetry(d):
    s=d['s']
    parent=parent_id(s)
    source=scanner(s.FD_PROBE,parent)
    raw=s.cmd
    def audit(*args,**kw):
        answer=raw(*args,**kw)
        if args!=('sudo','-n','/usr/bin/python3','-I','-S','-B','-c',source):return answer
        fields=answer.split()
        need(fields[:1]==['OK'] and fields.count('INFO')==1,'Skan urządzeń')
        i=fields.index('INFO')
        need(all(x.isdecimal() for x in fields[1:i]+fields[i+1:]),'Nieznany PID')
        if fields[i+1:]:
            need(parent>1 and parent_id(s)==parent,'Zmiana usługi InfoTab')
            EVENTS.append(dict(time_ns=time.time_ns(),parent=parent,pids=list(map(int,fields[i+1:]))))
        return ' '.join(fields[:i])
    with d['c'].local_hooks(FD_PROBE=source,cmd=audit):
        yield

def finish_stage(check,result):
    for attempt in range(4):
        try:
            check()
            result['stage_final']='OK'
            return
        except Exception as exc:
            result['stage_final']='STOP'
            if str(exc) not in ('Trwa Stage K monitor','Jednostka zajęta lub brak ai-platform-stage-k-monitor') or attempt==3:raise
            result['monitor_rechecks']=attempt+1
            time.sleep(1)

def cleanup(result,actions):
    issues=result['cleanup_errors']=[]
    for label,fn in actions:
        try:fn()
        except Exception as e:issues.append(dict(step=label,error=str(e)[:300]))
    if issues and 'primary_error' not in result:
        raise RuntimeError('Kontrola końcowa '+issues[0]['step']+' — '+issues[0]['error'])

def run(d,b,prior):
    s,p=d['s'],d['p']
    d['idle']()
    pci,t,health=pre(d,b)
    s.gate(b)
    u='ai-lab-p2-'+MODE+'-'+os.urandom(8).hex()+'.service'
    work=LAB/'results'/u
    work.mkdir(mode=0o700)
    print('Wyniki',work,flush=True)
    # Limit operacji wynika z czasu pozostałego do kopii oraz rezerwy kampanii.
    deadline=int(b['limit']-time.time()-b['budget']-b['reserve']-2*t)
    need(deadline>t,'Okno Stage K')
    limits=budgets()
    b.update(probe_unit=u,probe_limit=deadline,pci=pci)
    result={'mode':MODE,'cache_before':cache(MODEL),'limits':limits,'revision':REV,'unit':u,'pci':pci,'before':health,'status':'STARTING','started_ns':time.time_ns()}
    def save():
        tmp=work/'status.tmp'
        tmp.write_text(json.dumps(result,indent=2))
        tmp.replace(work/'status.json')
    save()
    original=p.command
    monitor=p.watch
    def monitored(b,pid):
        try:
            return watch(monitor,b,pid,limits)
        except Exception as exc:
            if str(exc)=='Obcy właściciel urządzenia':
                try:
                    record={'time_ns':time.time_ns(),'probe_pid':pid,'other':[]}
                    result['device_stop']=record
                    tb=exc.__traceback__
                    while tb and tb.tb_frame.f_code is not monitor.__code__:
                        tb=tb.tb_next
                    if tb:
                        local=tb.tb_frame.f_locals
                        owners=local['owners']
                        record['scan_ok']=owners[:1]==['OK']
                        record['allowed']=sorted(local['allowed'])
                        for other in sorted(set(map(int,owners[1:]))-local['allowed']):
                            item={'pid':other}
                            record['other'].append(item)
                            root=Path('/proc')/str(other)
                            for key in ('comm','cgroup'):
                                try:item[key]=(root/key).read_text(errors='replace').strip()[:180]
                                except OSError:item[key]='UNKNOWN'
                            item['devices']=[]
                            try:
                                for fd in (root/'fd').iterdir():
                                    try:dev=os.readlink(fd)
                                    except OSError:continue
                                    if dev.startswith(('/dev/dri/','/dev/kfd','/dev/accel/','/dev/nvidia')):
                                        item['devices'].append(dev[:80])
                            except OSError:item['devices_unknown']=True
                except Exception:
                    result['diagnostic_incomplete']=True
            raise
    p.watch=monitored
    p.BIN=BIN
    p.command=lambda *args:command(original,*args,limits,t)
    p.qualify=lambda rc,log:result.update(evidence(work,rc,log))
    try:
        try:
            pinned(BIN,PROBE_SHA)
            for name,h in EXE.items():
                pinned(ROOT/'bin'/name,h)
                (ROOT/'bin'/name).chmod(0o700)
            BIN.chmod(0o700)
            p.probe(b,work)
        except BaseException as exc:
            result['primary_error']=str(exc)[:300]
            raise
        finally:
            actions=[('probe',lambda:BIN.chmod(0o600))]
            actions.extend((name,lambda name=name:(ROOT/'bin'/name).chmod(0o600)) for name in EXE)
            actions.extend([
              ('jednostka',lambda:s.ready(lambda:p.gone(u),t)),
              ('urządzenia',lambda:s.ready(lambda:need(not s.devices(settling=True),'Zajęte urządzenie'),t)),
              ('stan',lambda:result.update(after=p.health())),
              ('pamięć',lambda:result.update(vm_after=vm())),
              ('cache',lambda:result.update(cache_after=cache(MODEL))),
              ('kampania',lambda:need(s.STATE.read_bytes()==prior,'Zmiana kampanii')),
              ('bezczynność',d['idle']),
              ('konfiguracja',lambda:s.validate(b)),
              ('instalacja',d['verify_install']),
              ('Stage K',lambda:finish_stage(d['stage'],result)),
              ('swap',lambda:need(limits['baseline']==result['vm_after'],'Swap lub OOM'))])
            cleanup(result,actions)
        need(result.get('answer_ok'),'Brak dowodu')
        s.gpu_errors(b['since'])
        need(not s.kfd_queues() and s.npu_state()=='suspended','Zajęty akcelerator')
        result['status']='P2_REVIEW'
    except BaseException as e:
        result.update(status='STOP',reason=result.get('primary_error',str(e)[:300]))
        raise
    finally:
        result['infotab_events']=EVENTS
        result['ended_ns']=time.time_ns()
        save()
    print(result['status'],'LAB aktywny.')

def verify_blas():
    manifest=LAB/'manifests/blas150/runtime.sha256'
    pinned(manifest,'55141a1bd8256114cbdd6b59dcc59cd9790010cefd522c87033779ceb1aba360')
    lib=LAB/'runtimes/hipep-0.5.6-blas150/lib'
    need(lib.resolve()==lib,'Biblioteki')
    expected=set()
    for row in manifest.read_text().splitlines():
        h,name=row.split('  ',1)
        f=lib/name
        pinned(f,h)
        expected.add(f)
    alias=lib/'libhipblaslt.so'
    need(alias.is_symlink() and alias.resolve()==lib/'libhipblaslt.so.1','Alias BLAS')
    need({f for f in lib.rglob('*') if f.is_symlink() or not f.is_dir()}==expected|{alias},'Zawartość runtime')
    print('hipBLASLt 1.5.0, pliki',len(expected),flush=True)

def blas_args(argv):
    key='--setenv=LD_LIBRARY_PATH='
    hits=[i for i,x in enumerate(argv) if x.startswith(key)]
    need(len(hits)==1,'LD_LIBRARY_PATH')
    i=hits[0]
    argv[i]=argv[i].replace('/hipep-0.5.6/','/hipep-0.5.6-blas150/')
    need(argv[i].startswith(key+str(LAB/'runtimes/hipep-0.5.6-blas150/lib')+':'),'Kolejność bibliotek')
    return argv

def series(d,prior):
    global MODE
    ident='p2-'+time.strftime('%Y%m%d-%H%M%S')+'-'+os.urandom(4).hex()
    folder=LAB/'results'/ident
    folder.mkdir(mode=0o700)
    print('Seria',folder,flush=True)
    report=dict(series=ident,started_ns=time.time_ns(),status='RUNNING',runs=[])
    def save():
        tmp=folder/'summary.tmp'
        tmp.write_text(json.dumps(report,indent=2,ensure_ascii=False))
        tmp.replace(folder/'summary.json')
    save()
    try:
        for cap in SIZES:
            MODE=str(cap)
            EVENTS.clear()
            print('Kontekst',cap,'wejście',cap-256,'wyjście 256',flush=True)
            row={'context':cap,'status':'PRECHECK'}
            report['runs'].append(row)
            save()
            b=json.loads(prior)
            previous=b['probe_unit']
            need(d['s'].STATE.read_bytes()==prior,'Dziennik')
            prompt(cap)
            if cap!=SIZES[0]:
                verify_blas()
                print('Pliki P1.5',d['p'].verify(),flush=True)
                need(verify_model()==42049039155,'Wagi')
            original=(d['p'].command,d['p'].BIN,d['p'].watch,d['p'].qualify)
            try:
                run(d,b,prior)
            finally:
                d['p'].command,d['p'].BIN,d['p'].watch,d['p'].qualify=original
                if b['probe_unit']!=previous:
                    row['unit']=b['probe_unit']
                    path=LAB/'results'/b['probe_unit']/'status.json'
                    if path.is_file():
                        item=json.loads(path.read_bytes())
                        for key in ('status','load_s','warm_median','recall','sensors','reason','cleanup_errors','stage_final','full','identical','measurements'):
                            if key in item:row[key]=item[key]
                save()
            need(row.get('status')=='P2_REVIEW' and row.get('stage_final')=='OK' and row.get('cleanup_errors')==[],'Kontrola końcowa')
            need(row.get('full'),'Niepełna generacja, sprawdź EOS')
            print('Mediana',row.get('warm_median'),'Kody',row.get('recall'),'/4',flush=True)
        report['status']='REVIEW'
    except BaseException as e:
        report.update(status='STOP',reason=str(e)[:300])
        raise
    finally:
        report['ended_ns']=time.time_ns()
        save()

def main():
    os.umask(0o077)
    need(sys.argv[1:] in ([],['test']),'Argument')
    for cap in SIZES:prompt(cap)
    need(os.getuid()==1000 and os.uname().nodename=='harrypotter-AI-Series','Host')
    need(ROOT==LAB/'benchmarks/p2' and TOOLS.resolve()==TOOLS,'Katalog')
    for f in (ROOT,LAB,LAB/'results',TOOLS):
        need(f.resolve()==f and f.is_dir() and f.stat().st_uid==os.getuid() and not f.stat().st_mode&0o077,'Uprawnienia '+str(f))
    fd=os.open(TOOLS,os.O_DIRECTORY|os.O_NOFOLLOW)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for k,h in PINS.items():pinned(TOOLS/k,h)
    pinned(BIN,PROBE_SHA)
    d=runpy.run_path(str(TOOLS/'controller.py'))
    s,p=d['s'],d['p']
    prior=s.STATE.read_bytes()
    b=json.loads(prior)
    verify_blas()
    print('Pliki P1.5',p.verify(),flush=True)
    for name,h in EXE.items():pinned(ROOT/'bin'/name,h)
    need(set(x.name for x in (ROOT/'bin').iterdir())==set(EXE),'Zawartość bin')
    need((ROOT/'lib').resolve()==LAB/'runtimes/hipep-0.5.6-blas150/lib','Ścieżka narzędzi')
    print('Weryfikacja 16 plików modelu...',flush=True)
    print('Bajty',verify_model(),flush=True)
    print('Kontrola',pre(d,b),budgets(),flush=True)
    if len(sys.argv)==1:return
    need(sys.stdin.isatty() and sys.stdout.isatty(),'Terminal lokalny')
    subprocess.run(['/usr/bin/sudo','-v'],env=s.ENV,check=True)
    def stop(*args):
        for sig in signals:signal.signal(sig,signal.SIG_IGN)
        raise InterruptedError('Przerwanie')
    signals=(signal.SIGINT,signal.SIGTERM,signal.SIGHUP)
    for sig in signals:signal.signal(sig,stop)
    with d['freeze'](),d['c'].local_hooks(stage=d['stage'],stopped_ok=d['allowed_off']):
        need(s.STATE.read_bytes()==prior,'Dziennik')
        with telemetry(d):series(d,prior)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('STOP P2',type(e).__name__,str(e),file=sys.stderr)
        sys.exit(1)
