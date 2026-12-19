"""Wyłącznie atrapy. Nie uruchamia sondy ani systemctl."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

def module(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

p=module('p15')
base=module('test_switch')

class Simulation(unittest.TestCase):
    def setUp(self):
        sim=base.SwitchTest()
        self.sim=sim
        sim.setUp()
        self.addCleanup(sim.doCleanups)
        self.b=sim.b
        self.b.update(probe_unit='fake.service',probe_limit=0)
        patches=patch.multiple(p,s=base.s,probe=Mock(),health=Mock(return_value={}),
                               gone=Mock(),check=base.s.check)
        patches.start()
        self.addCleanup(patches.stop)
        deny=patch.object(p.subprocess,'Popen',side_effect=AssertionError('Proces zabroniony'))
        deny.start()
        self.addCleanup(deny.stop)
    def cycle(self):
        p.cycle(self.b,base.s.ROOT)
    def receipt(self):
        return json.loads(next(base.s.ROOT.glob('receipt-*')).read_text())
    def test_full(self):
        def fake(b,w):
            self.assertFalse(self.sim.live)
            self.assertEqual(len(b['stopped']),8)
        p.probe.side_effect=fake
        self.cycle()
        r=self.receipt()
        self.assertTrue(r['production_verified'] and r['lab_completed'])
        self.assertEqual(len(r['samples']),21)
        self.assertEqual(self.sim.live,set(base.s.ORDER))
    def test_failure_restore(self):
        p.probe.side_effect=RuntimeError('HIP')
        with self.assertRaises(RuntimeError):self.cycle()
        r=self.receipt()
        self.assertFalse(r['lab_completed'])
        self.assertTrue(r['production_verified'])
    def test_interrupt(self):
        p.probe.side_effect=InterruptedError()
        with self.assertRaises(InterruptedError):self.cycle()
        self.assertTrue(self.receipt()['production_verified'])
    def test_timeout(self):
        p.probe.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):self.cycle()
        self.assertFalse(self.receipt()['lab_completed'])
    def test_still_running(self):
        p.gone.side_effect=RuntimeError('proces')
        with self.assertRaises(RuntimeError):self.cycle()
        self.assertTrue(base.s.STATE.exists())
        self.assertFalse(self.sim.live)
    def test_busy_after(self):
        p.probe.side_effect=lambda *a:setattr(base.s.devices,'return_value',['NPU'])
        with self.assertRaises(RuntimeError):self.cycle()
        self.assertFalse(self.sim.live)
    def test_gpu_error(self):
        p.probe.side_effect=lambda *a:setattr(base.s.gpu_errors,'side_effect',RuntimeError('MES'))
        with self.assertRaises(RuntimeError):self.cycle()
        self.assertFalse(self.sim.live)
    def test_bad_preflight(self):
        base.s.stage.return_value=0
        with self.assertRaises(RuntimeError):self.cycle()
        p.probe.assert_not_called()
        self.assertFalse(self.sim.events)
    def test_pending(self):
        base.s.STATE.write_text('{}')
        with self.assertRaises(RuntimeError):self.cycle()
        p.probe.assert_not_called()
    def test_incomplete(self):
        self.sim.live.remove(base.s.OC)
        self.b['before'].pop(base.s.OC)
        with self.assertRaises(RuntimeError):self.cycle()
        p.probe.assert_not_called()
    def test_no_marker(self):
        with self.assertRaises(RuntimeError):p.qualify(0,'HIP OK')
    def test_crash(self):
        with self.assertRaises(RuntimeError):p.qualify(139,'P15_OK')
    def test_exact(self):
        p.qualify(0,'P15_OK\n')
        with self.assertRaises(RuntimeError):p.qualify(0,'NOT_P15_OK')
    def test_intruder(self):
        with patch.object(base.s,'kfd_queues',return_value={66:1}),patch.object(base.s,'ports',return_value=set()):
            with self.assertRaises(RuntimeError):p.watch(self.b,1)

class Supervisor(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.w=Path(self.tmp.name)
        self.b=dict(probe_unit='fake.service',probe_limit=90,pci='mock')
        self.proc=Mock(returncode=0)
        self.proc.stdin.closed=False
        self.proc.poll.return_value=0
        def start(*args,**kw):
            kw['stdout'].write(b'P15_OK\n')
            return self.proc
        self.state=Mock(side_effect=[{'LoadState':'not-found'},{'ActiveState':'active','MainPID':'1'}])
        self.alive=Mock(return_value={})
        for item in [patch.object(p.subprocess,'Popen',side_effect=start),
                     patch.object(p,'command',return_value=['fake']),patch.object(p,'status',self.state),
                     patch.object(p,'watch',self.alive),patch.object(p,'topology',return_value='mock'),
                     patch.object(p.s,'gate'),patch.object(p.s,'cmd',side_effect=AssertionError),
                     patch.object(p,'BIN',self.w),patch.object(Path,'resolve',return_value=self.w)]:
            item.start()
            self.addCleanup(item.stop)
    def test_gate(self):
        p.probe(self.b,self.w)
        self.proc.stdin.write.assert_called_once_with(b'G')
    def test_refuse(self):
        self.alive.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):p.probe(self.b,self.w)
        self.proc.stdin.write.assert_not_called()
    def test_changed_pci(self):
        self.b['pci']='inne'
        with self.assertRaises(RuntimeError):p.probe(self.b,self.w)
        self.proc.stdin.write.assert_not_called()
    def test_collision(self):
        self.state.side_effect=[{'LoadState':'loaded'}]
        with self.assertRaises(RuntimeError):p.probe(self.b,self.w)
        self.proc.stdin.write.assert_not_called()
    def test_kill_own(self):
        self.proc.poll.return_value=None
        self.proc.wait.side_effect=[p.subprocess.TimeoutExpired('fake',1),0]
        self.alive.side_effect=[{},RuntimeError()]
        with patch.object(p.s,'cmd') as cmd:
            with self.assertRaises(RuntimeError):p.probe(self.b,self.w)
            cmd.assert_called_once_with('sudo','-n','/usr/bin/systemctl','stop','fake.service',timeout=95)
if __name__=='__main__':unittest.main()
