"""Symulacje P1.7. Bez dostępu do akceleratorów, modelu i usług."""
import json,unittest,runpy,tempfile,os
from pathlib import Path
from unittest.mock import patch,Mock
from types import SimpleNamespace
r=runpy.run_path(str(Path(__file__).with_name('run.py')))
class Checks(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.w=Path(t.name)
        self.log='Biblioteka '+str(r['LAB'])+'/runtimes/hipep-0.5.6/lib/libamdgpu-ep.so\nTOKEN 1 1.0\nP17_OK\n'
        (self.w/'answer.txt').write_text('391')
        self.row=dict(ram=1000,acpi=30000,critical=105000,used=1,total=100)
        self.metrics=dict(swap=0,anon=3,oom=0,oom_kill=0)
        self.limits=dict(soft=100,maximum=200,watermark=20)
    def test_isolation(self):
        d=runpy.run_path(str(r['TOOLS']/'controller.py'))
        p=d['p']
        p.BIN=r['BIN']
        args=('ai-lab-p17-test.service',self.w,'0000:c6:00.0',606)
        new=r['command'](p.command,*args,self.limits,90)
        self.assertIn('--property=PrivateNetwork=yes',new)
        self.assertIn('--property=TimeoutStopSec=90',new)
        self.assertIn('--property=MemorySwapMax=0',new)
        self.assertIn('--property=MemoryMax=200',new)
        self.assertIn('--property=MemoryHigh=100',new)
        self.assertEqual(new[-2],'P1.7')
        self.assertEqual([x for x in new if 'DeviceAllow=' in x],['--property=DeviceAllow=/dev/kfd rw','--property=DeviceAllow=/dev/dri/renderD128 rw'])
    def test_output(self):
        out=r['evidence'](self.w,0,self.log)
        self.assertTrue(out['answer_ok'])
        self.assertEqual(out['execution_path'],'WYMAGA_WERYFIKACJI')
    def test_wrong(self):
        (self.w/'answer.txt').write_text('390')
        self.assertRaises(RuntimeError,r['evidence'],self.w,0,self.log)
    def test_no_ep(self):self.assertRaises(RuntimeError,r['evidence'],self.w,0,self.log.replace('amdgpu','cpu'))
    def test_failed(self):self.assertRaises(RuntimeError,r['evidence'],self.w,1,self.log)
    def test_no_token(self):self.assertRaises(RuntimeError,r['evidence'],self.w,0,self.log.replace('TOKEN',''))
    def test_no_marker(self):self.assertRaises(RuntimeError,r['evidence'],self.w,0,self.log.replace('P17_OK',''))
    def test_healthy(self):r['guard'](self.row,self.metrics,self.limits)
    def test_recover(self):
        g=r['run'].__globals__
        for path in ('bin','results'):(self.w/path).mkdir()
        binary=self.w/'probe'
        files=[binary]+[self.w/'bin'/x for x in r['EXE']]
        for x in files:x.touch(mode=0o600)
        state=self.w/'pending.json'
        state.write_bytes(b'LAB')
        s=Mock(STATE=state)
        s.ready=lambda fn,t:fn()
        s.devices.return_value=[]
        p=Mock()
        p.probe.side_effect=RuntimeError('test STOP')
        p.health.return_value=self.row
        d=dict(s=s,p=p,idle=Mock(),verify_install=Mock(),stage=Mock())
        b=dict(limit=9999999999,budget=1,reserve=1)
        with patch.dict(g,ROOT=self.w,LAB=self.w,BIN=binary,pinned=Mock(),pre=lambda d,b:('mock',90,self.row),budgets=lambda:self.limits):
            self.assertRaisesRegex(RuntimeError,'test STOP',r['run'],d,b,b'LAB')
        self.assertTrue(all(x.stat().st_mode&0o777==0o600 for x in files))
        self.assertEqual(json.loads(next((self.w/'results').glob('*/status.json')).read_bytes())['status'],'STOP')
        self.assertEqual(state.read_bytes(),b'LAB')
def selected(field,value):
    def test(self):
        (self.row if field in self.row else self.metrics)[field]=value
        self.assertRaises(RuntimeError,r['guard'],self.row,self.metrics,self.limits)
    return test
for name,v in dict(swap=1,oom=1,oom_kill=1,anon=100,ram=0,acpi=105000,used=100).items():
    setattr(Checks,'test_'+name,selected(name,v))
if __name__=='__main__':unittest.main()
