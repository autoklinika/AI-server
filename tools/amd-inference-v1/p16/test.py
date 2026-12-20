"""Symulacje walidatora oraz negatywna kontrola rzeczywistego profilu CPU."""
import json,unittest,runpy,tempfile
from pathlib import Path
r=runpy.run_path(str(Path(__file__).with_name('run.py')))
class Checks(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.w=Path(t.name)
        self.f=self.w/'profile_x.json'
        self.rows=[dict(cat='Node',name='LAB_MM_kernel_time',args=dict(op_name='MatMul',provider='LAB-HIP')) for i in range(3)]
        self.log='ASSIGN LAB-HIP MatMul LAB_MM\nCHECK 1 65536 0\nCHECK 2 65536 0\nCHECK 3 65536 0\nPROFILE profile_x.json\nP16_OK\n'
    def check_run(self,rc=0):
        self.f.write_text(json.dumps(self.rows))
        return r['evidence'](self.w,rc,self.log)
    def test_pass(self):self.assertEqual(len(self.check_run()),3)
    def test_cpu_real(self):
        f,=(r['ROOT']/'cpu-ref').glob('profile*.json')
        self.rows=json.loads(f.read_bytes())
        self.assertEqual(sum(row.get('args',{}).get('op_name')=='MatMul' and row['args'].get('provider')=='CPUExecutionProvider' for row in self.rows),3)
        self.assertRaises(RuntimeError,self.check_run)
    def test_mixed(self):
        self.rows[1]['args']['provider']='CPUExecutionProvider'
        self.assertRaises(RuntimeError,self.check_run)
    def test_cast(self):
        self.rows.append(dict(cat='Node',name='Cast',args=dict(op_name='Cast',provider='CPUExecutionProvider')))
        self.assertRaises(RuntimeError,self.check_run)
    def test_partial(self):
        self.rows.pop()
        self.assertRaises(RuntimeError,self.check_run)
    def test_missing(self):
        self.rows[0]['args'].pop('provider')
        self.assertRaises(RuntimeError,self.check_run)
    def test_bad_output(self):
        self.log=self.log.replace('65536 0','65536 1')
        self.assertRaises(RuntimeError,self.check_run)
    def test_bad_assignment(self):
        self.log=self.log.replace('LAB-HIP','CPUExecutionProvider')
        self.assertRaises(RuntimeError,self.check_run)
    def test_nonzero(self):self.assertRaises(RuntimeError,self.check_run,1)
    def test_missing_marker(self):
        self.log=self.log.replace('P16_OK','')
        self.assertRaises(RuntimeError,self.check_run)
    def test_command(self):
        d=runpy.run_path(str(r['TOOLS']/'controller.py'))
        p=d['p']
        p.BIN=r['BIN']
        args=('ai-lab-p16-test.service',self.w,'0000:c6:00.0',90)
        old=p.command(*args)
        new=r['command'](p.command,*args)
        old[-2]='P1.6'
        self.assertEqual(old,new)
        self.assertIn('--property=PrivateNetwork=yes',new)
        self.assertEqual([x for x in new if 'DeviceAllow=' in x],['--property=DeviceAllow=/dev/kfd rw','--property=DeviceAllow=/dev/dri/renderD128 rw'])
if __name__=='__main__':unittest.main()
