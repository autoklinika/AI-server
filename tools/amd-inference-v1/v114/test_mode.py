"""Symulacje na wygenerowanych plikach. Bez subprocess poza atrapami, bez dostępu do produkcji."""
import ast,contextlib,datetime,fcntl,importlib.util,io,json,os,subprocess,sys,tempfile,time,unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock
from pathlib import Path
plan=Path(sys.argv.pop(1)).resolve()
tools=Path(sys.argv.pop(1)).resolve()
def module(path):
    spec=importlib.util.spec_from_file_location(path.stem,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
d=module(plan/'operator/controller.py')
a,s=d.a,d.s
base=module(tools/'test_switch.py')
def code(n,*names):
    tree=ast.parse((plan/'stage'/(n+'.py')).read_text())
    tree.body=[k for k in tree.body if isinstance(k,ast.FunctionDef) and k.name in names]
    env={'require':a.need,'Path':Path,'json':json,'os':os,'time':time,'sys':sys,'fcntl':fcntl,
         'datetime':datetime.datetime,'timezone':datetime.timezone,'subprocess':subprocess}
    exec(compile('from __future__ import annotations\n'+ast.unparse(tree),n,'exec'),env)
    return env
class Safe(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.folder=self.root/'mode'
        self.folder.mkdir()
        self.uid=os.getuid()
        self.patch(patch.object(subprocess,'Popen',side_effect=AssertionError('zewnętrzny proces')))
        self.patch(patch.dict(sys.modules,ai_mode=a))
    def patch(self,item):
        m=item.start()
        self.addCleanup(item.stop)
        return m
    def read(self):return a.mode(self.folder,self.uid)
    def setmode(self,name): (self.folder/name).touch()
class Modes(Safe):
    def test_roundtrip(self):
        self.setmode('production')
        for old,new in [('production','lab'),('lab','production')]:
            inode=(self.folder/old).stat().st_ino
            a.commit(old,new,self.folder,self.uid)
            self.assertEqual(self.read(),new)
            self.assertEqual(inode,(self.folder/new).stat().st_ino)
    def test_missing(self):
        with self.assertRaises(RuntimeError):self.read()
    def test_conflict(self):
        self.setmode('production')
        self.setmode('lab')
        with self.assertRaises(RuntimeError):self.read()
    def test_links(self):
        (self.folder/'lab').symlink_to(self.root/'gone')
        with self.assertRaises(RuntimeError):self.read()
    def test_ownership(self):
        self.setmode('production')
        with self.assertRaises(RuntimeError):a.mode(self.folder,self.uid+1)
    def test_mode_writable(self):
        self.setmode('lab')
        self.folder.chmod(0o777)
        with self.assertRaises(RuntimeError):self.read()
    def test_wrong_old(self):
        self.setmode('lab')
        with self.assertRaises(RuntimeError):a.commit('production','lab',self.folder,self.uid)
    def test_rules(self):
        files=list((plan/'rules').rglob('*.conf'))
        self.assertEqual(len(files),8)
        self.assertTrue(all(f.read_text()==a.RULE for f in files))
        self.assertEqual({f.parent.name for f in files},{k+'.service.d' for k in a.USER+a.SYSTEM})
    def test_no_timer(self):
        self.assertNotIn('systemd-run',(plan/'operator/campaign.py').read_text())
        self.assertNotIn('systemd-run',(plan/'operator/controller.py').read_text())
    def test_oc(self):
        u=dict(LoadState='loaded',ActiveState='failed',SubState='failed',MainPID='0',Result='exit-code',ExecMainStatus='143')
        a.stopped('ai-opencode',u)
        with self.assertRaises(RuntimeError):a.stopped('ai-gateway',u)
    def test_pid(self):
        with self.assertRaises(RuntimeError):a.stopped('ai-gateway',dict(ActiveState='inactive',SubState='dead',Result='success',LoadState='loaded',MainPID='42'))
    def test_lock(self):
        f=self.root/'run.lock'
        f.touch()
        self.patch(patch.object(a,'LOCK',f))
        with d.freeze(), f.open('rb') as other:
            with self.assertRaises(BlockingIOError):fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with f.open('rb') as other:
            fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError),d.freeze():pass

class Cycle(Safe):
    def setUp(self):
        super().setUp()
        sim=base.SwitchTest()
        sim.setUp()
        self.addCleanup(sim.doCleanups)
        self.sim=sim
        self.b=sim.b
        self.b.update(phase='OPENING',campaign=1,warm=dict(models={},children={}),history=[])
        self.ss=base.s
        self.setmode('production')
        self.patch(patch.object(a,'mode',side_effect=lambda:self.current))
        self.current='production'
        self.patch(patch.multiple(d,s=self.ss,check=self.ss.check,original_off=self.ss.stopped_ok,ROOT=self.ss.ROOT,
                   idle=Mock(),stage=Mock(return_value=self.b['limit']),choose=self.change))
        self.patch(patch.multiple(d.c,s=self.ss,check=self.ss.check,preflight=Mock(return_value=self.b),
                   snapshot=Mock(return_value=self.b['warm']),check_owners=Mock()))
    def change(self,old,new):
        self.assertEqual(old,self.current)
        self.current=new
    def test_open_close(self):
        d.begin()
        self.assertFalse(self.sim.live)
        self.assertEqual(d.describe(self.b),'LAB')
        d.back(self.b)
        self.assertEqual(self.current,'production')
        self.assertEqual(self.sim.live,set(s.ORDER))
    def test_interrupted_entry(self):
        self.sim.failure=('stop','ai-bridge')
        with self.assertRaises(RuntimeError):d.begin()
        self.assertEqual(self.current,'lab')
        self.assertTrue(self.ss.STATE.exists())
        self.assertNotIn('start',[x[0] for x in self.sim.events])
    def test_reboot_lab(self):
        d.begin()
        self.b['boot']='old'
        self.assertEqual(d.describe(self.b),'LAB_PO_RESTARCIE')
        with self.assertRaises(RuntimeError):d.trial(self.b)
        d.review(self.b)
        self.assertEqual(self.current,'lab')
        self.assertFalse(self.sim.live)
        self.assertEqual(d.describe(self.b),'LAB')
        with patch.object(self.ss,'stopped_ok',d.allowed_off):d.back(self.b)
        self.assertEqual(self.current,'production')
    def test_reboot_occupied(self):
        d.begin()
        self.b['boot']='old'
        self.sim.live.add(s.GW)
        with self.assertRaises(RuntimeError):d.review(self.b)
        self.assertEqual(self.current,'lab')
    def test_untracked(self):
        self.current='lab'
        self.assertEqual(d.describe(None),'LAB_BRAK_DZIENNIKA')
    def test_reboot_production(self):
        self.assertEqual(d.describe(None),'PRODUKCJA')
    def test_config(self):
        d.begin()
        self.b['boot']='old'
        self.b['hashes']={'a':'b'}
        with self.assertRaises(RuntimeError):d.review(self.b)
    def test_probe_running(self):
        d.begin()
        self.b['probe_unit']='fake'
        with patch.object(d.p,'gone',side_effect=RuntimeError()),self.assertRaises(RuntimeError):
            d.back(self.b)
        self.assertEqual(self.current,'lab')
    def test_ups(self):
        d.begin()
        self.ss.power.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):d.back(self.b)
        self.assertEqual(self.current,'lab')

class Backup(Safe):
    def setUp(self):
        super().setUp()
        self.gate=self.patch(patch.object(a,'offline_gate'))
        self.mode=self.patch(patch.object(a,'mode',return_value='lab'))
        self.calls=[]
        self.receipts={}
        self.env=code('k5_run','run','latest_id')
        self.env.update(STATUS_ROOT=self.root,LOCK_PATH=self.root/'lock',STAGE_K=self.root,
          TARGET_ROOT=self.root,git_head=lambda:'sim',now_iso=lambda:'time',notify=Mock(),
          write_status=self.receipts.__setitem__,run_json=self.fake,shutil=SimpleNamespace(disk_usage=lambda p:SimpleNamespace(free=10**12)))
    def fake(self,label,args,**kw):
        self.calls.append(label)
        return dict(status=kw.get('expected','PASS'),backup_id='id',knowledge_set='/tmp/id',ers_set='ers',ers_manifest='ers',
                    platform_manifest='platform',hermes_manifest='hermes',adapter_manifest='adapters',full_restore='DEFERRED_AI')
    def test_daily(self):
        self.assertEqual(self.env['run']('daily')['status'],'PASS')
        self.assertIn('retention',self.calls)
        self.assertNotIn('restore_knowledge',self.calls)
    def test_weekly(self):
        r=self.env['run']('weekly')
        self.assertEqual(r['status'],'DEFERRED_AI')
        self.assertNotIn('weekly-restore',self.receipts)
        self.assertIn('weekly-offline',self.receipts)
        self.assertEqual(self.receipts['weekly-backup']['status'],'PASS')
        self.assertNotIn('retention',self.calls)
        for key in ('restore_domains','restore_adapters','restore_knowledge'):self.assertIn(key,self.calls)
    def test_live(self):
        self.mode.return_value='production'
        self.assertEqual(self.env['run']('weekly')['status'],'PASS')
        self.assertIn('weekly-restore',self.receipts)
        self.assertIn('retention',self.calls)
        self.gate.assert_not_called()
    def test_busy(self):
        self.gate.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):self.env['run']('daily')
        self.assertFalse(self.calls)
        self.assertEqual(self.receipts['daily']['status'],'FAIL')
    def test_bad_id(self):
        self.env['latest_id']=lambda p:'wrong'
        with self.assertRaises(RuntimeError):self.env['run']('weekly')
        self.assertEqual(self.receipts['weekly']['status'],'FAIL')
    def test_lock(self):
        self.patch(patch.object(a,'LOCK',self.root/'lock'))
        a.LOCK.touch()
        with d.freeze(),self.assertRaises(RuntimeError):self.env['run']('daily')
        self.assertFalse(self.calls)
    def test_no_gateway(self):
        k=code('k3_openwebui','ot_idle_gate')
        k.update(runpy=SimpleNamespace(run_path=lambda p:dict(classify=lambda s:'ON_LINE',nut_snapshot=lambda:{})),
                 OT_ROLES=[],urllib=Mock(),Path=lambda p:SimpleNamespace(exists=lambda:False))
        k['ot_idle_gate']()
        self.gate.assert_called_once()
        k['urllib'].request.build_opener.assert_not_called()
    def test_real_gate_prod(self):
        self.mode.return_value='production'
        k=code('k3_openwebui','ot_idle_gate')
        req=Mock()
        req.build_opener.side_effect=ConnectionRefusedError()
        k.update(runpy=SimpleNamespace(run_path=lambda p:dict(classify=lambda s:'ON_LINE',nut_snapshot=lambda:{})),
                 OT_ROLES=[],urllib=SimpleNamespace(request=req),Path=lambda p:SimpleNamespace(exists=lambda:False))
        with self.assertRaises(ConnectionRefusedError):k['ot_idle_gate']()
        self.gate.assert_not_called()
    def test_ups(self):
        k=code('k3_openwebui','ot_idle_gate')
        k.update(runpy=SimpleNamespace(run_path=lambda p:dict(classify=lambda s:'FAIL',nut_snapshot=lambda:{})))
        with self.assertRaises(RuntimeError):k['ot_idle_gate']()
    def test_restore_data(self):
        k=code('restore_validate','validate')
        backup=self.root/'source'
        backup.mkdir()
        (backup/'manifest.json').write_text(json.dumps(dict(backup_id='id',postgres=dict(table_counts={}))))
        stop=Mock()
        k.update(verify_backup=lambda b:{},RESTORE_ROOT=self.root,atomic_text=lambda p,t:p.write_text(t),
            start_postgres=lambda p:(1,'usr','data'),restore_database=lambda *args:1,restore_objects=lambda *args:1,
            relocate_and_verify=lambda **kw:dict(reset_index_jobs=1),stop_qdrant=Mock(),stop_postgres=stop,
            production_qdrant_points=Mock(side_effect=AssertionError),restore_env=Mock(side_effect=AssertionError))
        with contextlib.redirect_stdout(io.StringIO()):
            ev=k['validate'](backup)
        self.assertTrue((ev/'OFFLINE_VERIFIED').exists())
        self.assertFalse((ev/'PASS').exists())
        stop.assert_called_once()
    def monitor(self,free):
        k=code('k5_monitor','check')
        rows={'nas':dict(purpose='ai-platform-stage-k',nas='GlobalNAS',share='AI_Platform'),
              'weekly.json':dict(status='DEFERRED_AI'),'weekly-backup.json':dict(status='PASS',completed_at='new'),
              'weekly-restore.json':dict(status='PASS',completed_at='old')}
        k.update(STATUS_ROOT=self.root,MARKER=self.root/'nas',mount_state=lambda:(True,'fake'),
                 load_json=lambda p:rows.get(p.name),age_hours=lambda v:300 if v=='old' else 1,
                 MAX_BACKUP_AGE_HOURS=36,MAX_WEEKLY_AGE_HOURS=192,MIN_FREE_BYTES=100,
                 TARGET_ROOT=self.root,shutil=SimpleNamespace(disk_usage=lambda p:SimpleNamespace(free=free)),
                 atomic_text=Mock(),notify=Mock(),now=lambda:datetime.datetime.now(),hashlib=__import__('hashlib'))
        with patch.object(Path,'is_dir',return_value=False),patch.object(Path,'mkdir'):return k['check']()
    def test_old_restore(self):
        r=self.monitor(1000)
        self.assertEqual(r['status'],'DEFERRED_AI')
        self.assertEqual(r['weekly_age_hours'],300)
        self.assertEqual(r['phases']['backup'],'PASS')
    def test_capacity(self):self.assertEqual(self.monitor(1)['status'],'FAIL')
class Offline(Safe):
    def simulate(self,reason):
        def unit(n):
            return dict(LoadState="loaded",ActiveState="active" if reason=="gateway" and n=="ai-gateway" else "inactive",
                Result="success",SubState="dead",MainPID="0",Job="1" if reason=="job" else "")
        def command(*args):
            if args[0].endswith("systemctl"):return "ai-lab-p15-x.service" if reason=="probe" else ""
            if args[0].endswith("nvidia-smi"):return "555" if reason=="cuda" else ""
            if args[0].endswith("ss"):return "LISTEN 0 128 127.0.0.1:11435 0.0.0.0:*" if reason=="port" else ""
            raise AssertionError(args)
        with patch.object(a,"unit",unit),patch.object(a,"cmd",command),patch.object(a,"verify_rules"),patch.object(a,"mode",side_effect=["lab","production" if reason=="change" else "lab"]),patch.object(Path,"iterdir",return_value=iter(["pid"] if reason=="kfd" else [])),patch.object(Path,"read_text",return_value="active" if reason=="npu" else "suspended"):
            if reason:
                with self.assertRaises(RuntimeError):a.offline_gate()
            else:a.offline_gate()
for reason in ("","gateway","job","probe","port","cuda","change","kfd","npu"):
    setattr(Offline,"test_"+(reason or "idle"),lambda self,r=reason:self.simulate(r))

if __name__=='__main__':unittest.main()
