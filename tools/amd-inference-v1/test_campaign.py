"""Symulacje bez usług, urządzeń i sudo."""
import importlib.util,json,unittest,time,datetime
from pathlib import Path
from unittest.mock import patch,Mock
def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
c=load('campaign')
base=load('test_switch')
s=base.s

def status():
    resources={}
    for k,n in c.EXPECTED.items():
        resources[k]=dict(native_model=n,native_warm=True,native_inference_active=False,
            state='llm',recovery_required=False,cleanup_evidence=dict(native_model_resident=n,native_slot_idle=True))
    return dict(gpu_residency=dict(resources=resources,recovery_required=False,fence_persisted=False),
        active=[],queued=[],active_count=0,queued_count=0,admission_blocked=False,
        resource_leases=dict(lease_count=0),resource_manager=dict(state='IDLE',resources={k:dict(state='IDLE') for k in resources}))

class Campaign(unittest.TestCase):
    def setUp(self):
        sim=base.SwitchTest()
        sim.setUp()
        self.addCleanup(sim.doCleanups)
        self.sim=sim
        self.b=sim.b
        self.w=dict(models={},children={})
        self.b.update(campaign=1,phase='OPENING',warm=self.w,history=[],lab_completed=False)
        self.arm=Mock(side_effect=lambda b:b.update(timer='ai-lab-k-'+'a'*16))
        for item in (patch.multiple(c,s=s,check=s.check,ROOT=s.ROOT,arm=self.arm,
                    timer_check=Mock(),disarm=Mock(),policy=Mock(),children=Mock(),
                    snapshot=Mock(return_value=self.w),check_owners=Mock()),
                    patch.object(s,'STAGE',s.ROOT),
                    patch.object(c.subprocess,'Popen',side_effect=AssertionError('zakaz procesów'))):
            item.start()
            self.addCleanup(item.stop)
    def test_on_off(self):
        c.start(self.b)
        self.assertEqual(c.state(self.b),'LAB')
        self.assertFalse(self.sim.live)
        self.assertTrue(s.STATE.exists())
        c.finish(self.b)
        self.assertEqual(self.sim.live,set(s.ORDER))
        self.assertFalse(s.STATE.exists())
    def test_restart(self):
        c.start(self.b)
        self.b['boot']='inne'
        self.assertEqual(c.state(self.b),'REBOOT_REVIEW')
        for f in (c.finish,c.resume,c.probe):
            with self.assertRaises(RuntimeError):f(self.b)
        self.assertFalse(self.sim.live)
    def test_foreign_front(self):
        c.start(self.b)
        self.sim.live.add(s.OC)
        with self.assertRaises(RuntimeError):c.state(self.b)
    def test_foreign_router(self):
        c.start(self.b)
        self.sim.live.add(s.ROUTERS[0])
        with self.assertRaises(RuntimeError):c.state(self.b)
    def test_stage_window(self):
        c.start(self.b)
        self.b['limit']=time.time()+10
        self.assertEqual(c.state(self.b),'K_CHECK')
        with self.assertRaises(RuntimeError):c.probe(self.b)
    def pause(self):
        c.start(self.b)
        self.b['limit']=int(time.time())-600
        self.sim.live.update(c.STACK)
        self.assertEqual(c.state(self.b),'K_PAUSE')
        self.assertFalse(set(s.FRONT)&self.sim.live)
    def report(self,offset):
        for tier in ['daily','weekly']:
            stamp=datetime.datetime.fromtimestamp(time.time()+offset,datetime.timezone.utc).isoformat()
            (s.ROOT/(tier+'.json')).write_text(json.dumps(dict(status='PASS',started_at=stamp,completed_at=stamp)))
    def test_old_pass(self):
        self.pause()
        self.report(-90000)
        with self.assertRaises(RuntimeError):c.resume(self.b)
    def test_resume(self):
        self.pause()
        self.report(-60)
        c.resume(self.b)
        self.assertEqual(c.state(self.b),'LAB')
        self.assertFalse(self.sim.live)
        self.assertEqual(self.arm.call_count,2)
        c.finish(self.b)
        for n in s.FRONT:self.assertEqual(self.sim.events.count(('stop',n)),1)
    def test_finish_paused(self):
        self.pause()
        c.finish(self.b)
        self.assertEqual(self.sim.live,set(s.ORDER))
    def test_foreign_owner(self):
        c.check_owners.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):c.start(self.b)
        self.assertFalse(self.sim.events)
    def test_arm_failed(self):
        self.arm.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):c.start(self.b)
        self.assertFalse(self.sim.events)
    def test_warm(self):
        self.w['models']=c.residents(status())
        def graceful(b,w):
            self.assertTrue(set(s.BACK)<=self.sim.live)
            self.assertFalse(set(s.FRONT)&self.sim.live)
            self.sim.change(s.GW,'stop')
            b['warm_released']=True
        with patch.object(c,'graceful',side_effect=graceful):
            c.start(self.b)
        self.assertTrue(self.b['warm_released'])
        c.finish(self.b)
    def test_warm_uncertain(self):
        self.w['models']=c.EXPECTED
        def uncertain(b,w):
            b['term_sent']=True
            raise RuntimeError()
        with patch.object(c,'graceful',side_effect=uncertain):
            with self.assertRaises(RuntimeError):c.start(self.b)
        self.assertTrue(set(s.BACK)<=self.sim.live)
        self.assertTrue(s.STATE.exists())
    def test_preexisting(self):
        s.STATE.write_text('{}')
        with self.assertRaises(RuntimeError):c.preflight()
    def test_conflict(self):
        c.start(self.b)
        self.b['probe_unit']='fake'
        with patch.object(c.p,'gone',side_effect=RuntimeError()):
            with self.assertRaises(RuntimeError):c.finish(self.b)
        self.assertFalse(self.sim.live)
    def test_policy_gate(self):
        for k,v in [('native_inference_active',True),('native_model','X'),('fence_persisted',True),
                    ('native_warm',False),('cleanup_evidence',{}),('recovery_required',True)]:
            d=status()
            d['gpu_residency']['resources']['radeon'][k]=v
            with self.subTest(k=k),self.assertRaises(RuntimeError):c.residents(d)
    def test_lease(self):
        d=status()
        d['resource_leases']['lease_count']=1
        with self.assertRaises(RuntimeError):c.residents(d)
    def test_queue(self):
        d=status()
        d['queued_count']=1
        with self.assertRaises(RuntimeError):c.residents(d)
    def test_change_at_entry(self):
        c.snapshot.return_value={'models':c.EXPECTED}
        with self.assertRaises(RuntimeError):c.start(self.b)
        self.assertFalse(self.sim.events)
    def test_timer_code(self):
        src=c.timer_code(10,20)
        compile(src,'timer','exec')
        self.assertIn('ctl,"start","ai-gateway.service"',src)
        self.assertNotIn('open-webui',src)
    def test_graceful(self):
        self.b['pending']=[s.GW]
        self.sim.unit0=self.sim.unit
        def unit(n):
            return dict(self.sim.unit0(n),TimeoutStopUSec='40s',NRestarts='0')
        def cmd(*a,**kw):
            if a[0]=='journalctl':return 'Application shutdown complete.'
            self.assertEqual(a[-4:],('kill','--kill-whom=main','--signal=SIGTERM','ai-gateway.service'))
            self.sim.live.remove(s.GW)
        s.get.return_value=status()
        self.w['models']=c.EXPECTED
        with patch.object(s,'unit',unit),patch.object(s,'cmd',cmd):
            c.graceful(self.b,self.w)
        self.assertTrue(self.b['warm_released'])
    def test_failed_probe(self):
        c.start(self.b)
        binary=s.ROOT/'probe'
        binary.touch(mode=0o600)
        (s.ROOT/'results').mkdir()
        with patch.multiple(c.p,LAB=s.ROOT,BIN=binary,verify=Mock(),probe=Mock(side_effect=RuntimeError()),
                            gone=Mock(),topology=Mock(return_value='mock'),health=Mock(return_value={})):
            with self.assertRaises(RuntimeError):c.probe(self.b)
        self.assertEqual(self.b['probe'],'STOP')
        self.assertEqual(self.b['phase'],'LAB')
        self.assertFalse(self.sim.live)
        self.assertEqual(binary.stat().st_mode&0o777,0o600)
    def test_review(self):
        self.b['boot']='old'
        for n in self.b['before']:self.b['before'][n][0]='old'
        with patch.object(s,'cmd',return_value=''):
            c.reconcile(self.b)
        self.assertFalse(s.STATE.exists())
        self.assertFalse(self.sim.events)
    def test_review_incomplete(self):
        self.b['boot']='old'
        self.sim.live.remove(s.GW)
        s.save(self.b)
        with self.assertRaises(RuntimeError):c.reconcile(self.b)
        self.assertTrue(s.STATE.exists())
        self.assertFalse(self.sim.events)
    def test_watchdog(self):
        self.w['models']=c.EXPECTED
        self.b['pending']=[s.GW]
        s.get.return_value=status()
        def unit(n):return dict(self.sim.unit(n),TimeoutStopUSec='40s',NRestarts='0')
        with patch.object(s,'unit',unit),patch.object(s,'cmd',return_value='') as cmd,patch.object(c.time,'monotonic',side_effect=[0,999]):
            with self.assertRaises(RuntimeError):c.graceful(self.b,self.w)
            self.assertEqual(cmd.call_count,1)
            self.assertIn('--signal=SIGTERM',cmd.call_args.args)
            self.assertIn(s.GW,self.sim.live)

class Timer(unittest.TestCase):
    def simulate(self,reason):
        from types import SimpleNamespace
        import urllib.request
        starts=[]
        def run(a,**kw):
            if '--probe' in a:return json.dumps(dict(flags=['OB' if reason=='ups' else 'OL']))
            if 'list-units' in a:return 'lab' if reason=='job' else ''
            if 'MainPID' in a:return '5'
            if 'ActiveState' in a:return 'active' if reason=='backend' else 'inactive'
            if 'journalctl' in a[0]:return 'amdgpu reset' if reason=='fault' else ''
            raise AssertionError(a)
        def start(args,**kw):
            self.assertEqual(args,['/usr/bin/systemctl','start','ai-gateway.service'])
            starts.append(args)
        health=Mock()
        health.read.return_value=b'{"status":"ok","resource_manager":{"state":"IDLE"},"maintenance":false}'
        opener=Mock()
        opener.open.return_value=health
        src=c.timer_code(1,2 if reason=='late' else int(time.time())+600)
        # Zastępujemy wyłącznie inwentaryzację roota atrapą listy PID.
        body=src.split('import subprocess,time,json,pathlib,re',1)[1]
        with patch.object(c.subprocess,'check_output',run),patch.object(c.subprocess,'run',start),patch.object(c.os.path,'lexists',return_value=False),patch.object(c.os,'listdir',return_value=['22'] if reason=='kfd' else []),patch.object(Path,'read_text',return_value='active' if reason=='npu' else 'suspended'),patch.object(urllib.request,'build_opener',return_value=opener):
            env=dict(owners={77} if reason=='foreign' else set(),os=c.os,subprocess=c.subprocess,time=time,json=json,pathlib=__import__('pathlib'),re=c.re)
            try:exec(body,env)
            except SystemExit:
                if not reason:raise
        self.assertEqual(len(starts),int(not reason))

for reason in ('','ups','job','backend','fault','late','kfd','npu','foreign'):
    setattr(Timer,'test_timer_'+(reason or 'ok'),lambda self,r=reason:self.simulate(r))

if __name__=='__main__':unittest.main()
