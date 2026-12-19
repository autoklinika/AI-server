"""Symulacje. Testy nie wywołują systemctl, sudo ani urządzeń."""
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("lab_switch", Path(__file__).with_name("switch.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


real_change = s.change
real_devices = s.devices
real_probe = s.service_probe
real_free = s.oc_free
real_identity = s.oc_identity


class SwitchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.live = set(s.ORDER)
        self.events = []
        self.failure = None
        self.b = dict(before={n: [n, "enabled"] for n in self.live}, boot=s.BOOT.read_text().strip(),
                      pending=[], stopped=[], since=int(time.time()), hashes={}, budget=1200,
                      reserve=300, limit=time.time() + 7000)
        p = patch.multiple(s, ROOT=root, STATE=root/"pending.json", cmd=Mock(side_effect=AssertionError),
                           unit=self.unit, change=Mock(side_effect=self.change), power=Mock(),
                           ports=Mock(side_effect=lambda connected=False: set() if connected else
                               {s.SERVICE_PORT[n] for n in self.live if n in s.SERVICE_PORT}), workers=Mock(), gpu_errors=Mock(),
                           devices=Mock(return_value=[]), service_probe=Mock(return_value=""), stage=Mock(return_value=self.b["limit"]), log=Mock(),
                           digest=Mock(return_value={}), shutdown_ok=Mock(), rm=Mock(),
                           get=Mock(return_value={"active_count": 0, "queued_count": 0,
                                    "admission_blocked": False, "resource_leases": {"lease_count": 0},
                                    "resource_manager": {"state": "IDLE"}}),
                           oc_identity=Mock(return_value=dict(pid=25, group="/test", invocation=s.OC, restarts="0")),
                           oc_free=Mock(return_value=True), observe=Mock(return_value=dict(ram_available_kib=100, radeon_used_bytes=10, rtx_used_mib=4)), seconds=Mock(return_value=90), restored_web=Mock())
        p.start()
        self.addCleanup(p.stop)

    def unit(self, n):
        on = n in self.live
        return dict(ActiveState="active" if on else "inactive", SubState="running" if on else "dead",
                    InvocationID=n, UnitFileState="enabled", Result="success", MainPID="1" if on else "0",
                    TimeoutStartUSec="90s")

    def change(self, n, action):
        self.events.append((action, n))
        if self.failure == (action, n):
            raise RuntimeError("awaria")
        if action == "stop":
            self.live.remove(n)
        else:
            self.live.add(n)

    def simulate_exit(self, **overrides):
        def read(n):
            d = self.unit(n)
            if n == s.OC and n not in self.live:
                d.update(ActiveState="failed", SubState="failed", Result="exit-code", ExecMainCode="1",
                         ExecMainStatus="143", ExecMainPID="25", KillSignal="15", NRestarts="0",
                         ExecMainExitTimestampMonotonic=self.exited)
                d.update(overrides)
            return d

        def command(*args, **kwargs):
            # Tylko atrapa procesu systemctl. Oryginalna logika change i confirm_stop.
            action, service = args[-2:]
            name = service.removesuffix(".service")
            self.assertIn(name, s.ORDER)
            if name == s.OC and action == "stop":
                self.exited = str(time.monotonic_ns() // 1000)
            self.change(name, action)

        s.unit = read
        s.change.side_effect = real_change
        s.cmd.side_effect = command

    def receipt(self):
        return json.loads(next(s.ROOT.glob("receipt-*")).read_text())

    def test_replay_exit_143(self):
        self.simulate_exit()
        s.trial(self.b)
        r = self.receipt()
        self.assertEqual(r["oc"]["accepted_exit"], 143)
        self.assertEqual(self.live, set(s.ORDER))
        self.assertTrue(r["production_verified"] and r["lab_completed"] and r["telemetry_complete"])
        steps = [v["step"] for v in r["samples"]]
        self.assertEqual(steps, ["PRODUKCJA/przed"] + ["stop/"+n for n in s.ORDER] + ["LAB"]
                         + ["start/"+n for n in reversed(s.ORDER)] + ["PRODUKCJA/kontrola","PRODUKCJA/po"])
        self.assertTrue(all({"time_ns","monotonic_ns","ram_available_kib","radeon_used_bytes",
                             "rtx_used_mib"} <= row.keys() for row in r["samples"]))

    def test_143_then_backend_stop_fails(self):
        self.simulate_exit()
        self.failure = ("stop", s.GW)
        with self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertFalse(self.receipt()["lab_completed"])
        self.assertEqual(self.live, set(s.ORDER))
        self.assertEqual(self.events[-3:], [("start", n) for n in reversed(s.USER)])

    def test_interrupted_after_ack(self):
        self.simulate_exit()
        with patch.object(s, "confirm_stop", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                s.stop_one(self.b, s.OC)
        b = json.loads(s.STATE.read_text())
        self.assertEqual(b["stopped"], [])
        s.restore(b)
        self.assertIn(s.OC, self.live)

    def rejected(self):
        with self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertTrue(s.STATE.exists())
        self.assertEqual(self.live, set(s.ORDER)-{s.OC})
        self.assertNotIn(("stop",s.GW), self.events)
        self.assertNotIn(("start",s.OC), self.events)
        self.assertEqual(self.events[-2:], [("start","hermes-gateway"),("start","open-webui")])

    def test_missing_exit_time(self):
        self.simulate_exit(ExecMainExitTimestampMonotonic="")
        self.rejected()

    def test_unacknowledged_stop(self):
        self.simulate_exit()
        original = s.cmd.side_effect
        def fail(*args, **kwargs):
            original(*args, **kwargs)
            if args[-2:] == ("stop", s.OC+".service"):
                raise RuntimeError("utrata potwierdzenia")
        s.cmd.side_effect = fail
        self.rejected()

    def test_wrong_exit(self):
        self.simulate_exit(ExecMainStatus="1")
        self.rejected()

    def test_wrong_pid(self):
        self.simulate_exit(ExecMainPID="26")
        self.rejected()

    def test_wrong_invocation(self):
        self.simulate_exit(InvocationID="inna")
        self.rejected()

    def test_exit_outside_stop(self):
        self.simulate_exit(ExecMainExitTimestampMonotonic="1")
        self.rejected()

    def test_job_pending(self):
        self.simulate_exit(Job="123")
        self.rejected()

    def test_auto_restart(self):
        self.simulate_exit(NRestarts="1")
        self.rejected()

    def test_owner_remains(self):
        self.simulate_exit()
        s.oc_free.return_value = False
        self.rejected()

    def test_143_other_service_rejected(self):
        self.assertFalse(s.stopped_ok(self.b,"hermes-gateway",
                         dict(ActiveState="failed", ExecMainStatus="143")))

    def test_partial_client_start_failure(self):
        self.failure = ("start",s.OC)
        self.rejected_start()
        self.failure = None
        s.restore(json.loads(s.STATE.read_text()))
        self.assertEqual(self.live, set(s.ORDER))

    def rejected_start(self):
        with self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertEqual(self.live,set(s.ORDER)-{s.OC})
        self.assertTrue(s.STATE.exists())

    def test_real_identity(self):
        group = "/user.slice/app.slice/ai-opencode.service"
        tmp = s.ROOT / "cgroup"
        tmp.write_text("0::" + group)
        d = dict(MainPID="25", ExecMainPID="25", ControlGroup=group, KillSignal="15",
                 ExecMainExitTimestampMonotonic="0", InvocationID="inst", NRestarts="0")
        with patch.object(s, "Path", return_value=tmp), patch.object(s, "cmd", return_value="pid=25,fd=7") as ss:
            self.assertEqual(real_identity(d)["pid"], 25)
            ss.return_value = "pid=26,fd=7"
            with self.assertRaises(RuntimeError):
                real_identity(d)

    def test_real_free_checks(self):
        proof = dict(pid=25, group="/test")
        root = s.ROOT
        with patch.object(s, "Path", side_effect=lambda *p: root/str(Path(*p)).lstrip("/")):
            s.ports.side_effect = lambda *a: set()
            self.assertTrue(real_free(proof))
            proc = root/"proc/25"
            proc.mkdir(parents=True)
            self.assertFalse(real_free(proof))
            proc.rmdir()
            group = root/"sys/fs/cgroup/test"
            group.mkdir(parents=True)
            (group/"cgroup.events").write_text("populated 1\n")
            self.assertFalse(real_free(proof))
            (group/"cgroup.events").write_text("populated 0\n")
            (group/"cgroup.procs").write_text("26")
            self.assertFalse(real_free(proof))
            (group/"cgroup.procs").write_text("")
            self.assertTrue(real_free(proof))
            s.ports.side_effect = lambda *a: {14096}
            self.assertFalse(real_free(proof))

    def test_sampling_failure_during_restore(self):
        s.observe.side_effect = lambda: (_ for _ in ()).throw(OSError()) if self.events and self.events[-1][0]=="start" else {}
        s.trial(self.b)
        self.assertEqual(self.live, set(s.ORDER))
        self.assertFalse(self.receipt()["telemetry_complete"])

    def simulate_devices(self, states, queues=None, owners="OK 1", cuda=""):
        s.devices.side_effect = real_devices
        def read(*args, **kw):
            if args[0] == "sudo":
                return owners
            if args[0] == "nvidia-smi":
                return cuda
            raise AssertionError(args[0])
        s.cmd.side_effect = read
        for key, value in (("npu_state", Mock(side_effect=states)),
                           ("kfd_queues", Mock(return_value=queues or {}))):
            p = patch.object(s, key, value)
            p.start()
            self.addCleanup(p.stop)

    def test_trial2_timing(self):
        def probe(name):
            if name == s.ROUTERS[0] and not getattr(self, "delayed", False):
                self.delayed = True
                self.assertNotIn(s.GW, self.live)
                self.assertNotIn(s.BACK[0], self.live)
                return "ConnectionRefusedError"
            return ""
        s.service_probe.side_effect = probe
        def device(settling=False):
            if settling and self.events[-1] == ("start", s.BACK[0]) and not getattr(self, "woke", False):
                self.assertNotIn(s.GW, self.live)
                self.woke = True
                return ["NPU resuming"]
            return []
        s.devices.side_effect = device
        with patch.object(s.time,"sleep") as pause:
            s.trial(self.b)
        self.assertEqual(pause.call_count, 2)
        self.assertTrue(self.receipt()["production_verified"])
        self.assertEqual(len(self.events), 16)

    def test_npu_waking_then_idle(self):
        self.simulate_devices(["resuming", "active", "suspending", "suspended"])
        with patch.object(s.time,"sleep") as pause:
            s.wait_backend(self.b, s.BACK[0])
        self.assertEqual(pause.call_count, 3)
        self.assertEqual(s.TRACE["devices"]["npu"], "suspended")

    def test_npu_entry_stays_strict(self):
        self.simulate_devices(["resuming"])
        with self.assertRaisesRegex(s.GuardError,"NPU resuming"):
            s.devices()

    def test_kfd_initializing(self):
        self.simulate_devices(["suspended"]*2)
        s.kfd_queues.side_effect = [{1:2},{1:0}]
        with patch.object(s.time,"sleep") as pause:
            s.wait_backend(self.b,s.ROUTERS[0])
        pause.assert_called_once()

    def test_foreign_queue_is_fatal(self):
        self.simulate_devices(["suspended"], queues={20:1})
        with self.assertRaisesRegex(s.GuardError, "Obcy klient KFD"):
            s.wait_backend(self.b, s.ROUTERS[0])

    def test_foreign_device_is_fatal(self):
        self.simulate_devices(["resuming"], owners="OK 1 77")
        with self.assertRaisesRegex(s.GuardError,"Obcy właściciel"):
            s.wait_backend(self.b, s.ROUTERS[0])
        self.assertEqual(s.TRACE["devices"]["owners"],[1,77])

    def test_cuda_active_is_fatal(self):
        self.simulate_devices(["suspended"],cuda="411")
        with self.assertRaisesRegex(s.GuardError,"CUDA"):
            s.wait_backend(self.b, s.ROUTERS[1])

    def test_npu_unknown_is_fatal(self):
        self.simulate_devices(["error"])
        with self.assertRaisesRegex(s.GuardError,"Nieznany stan NPU"):
            s.wait_backend(self.b,s.BACK[0])

    def test_power_fails_while_waiting(self):
        s.devices.return_value = ["NPU active"]
        s.power.side_effect = [None, s.GuardError("Blokada UPS")]
        with patch.object(s.time,"sleep"), self.assertRaisesRegex(s.GuardError,"UPS"):
            s.wait_backend(self.b,s.BACK[0])
        self.assertEqual(s.devices.call_count,1)

    def test_router_identity_change(self):
        name=s.ROUTERS[0]
        d=self.unit(name)
        s.unit=Mock(side_effect=[d,dict(d,InvocationID="inna")])
        with self.assertRaisesRegex(s.GuardError,"Zmiana procesu"):
            s.wait_backend(self.b,name)

    def test_router_status(self):
        s.get.return_value={"status":"ok"}
        self.assertEqual(real_probe(s.ROUTERS[0]),"")
        s.get.assert_called_once_with(11437,"/health")
        s.get.side_effect=ConnectionRefusedError()
        self.assertEqual(real_probe(s.ROUTERS[1]),"ConnectionRefusedError")
        s.get.side_effect=None
        s.get.return_value={"status":"error"}
        with self.assertRaises(s.GuardError):
            real_probe(s.ROUTERS[1])

    def test_radio_socket(self):
        s.cmd.side_effect=["", "u_str LISTEN 0 5 /run/ai-platform-radio/executor.sock 10 * 0"]
        self.assertTrue(real_probe(s.BACK[0]))
        self.assertFalse(real_probe(s.BACK[0]))

    def test_resume_settles_before_gateway(self):
        self.b["pending"]=list(s.ORDER)
        self.b["stopped"]=list(s.ORDER)
        self.b["ack"]=list(s.ORDER)
        self.b["oc"]=dict(invocation=s.OC)
        self.live=set(s.BACK)
        s.devices.side_effect=[["NPU resuming"]]+[[]]*8
        with patch.object(s.time,"sleep") as pause:
            s.restore(self.b)
        self.assertEqual(self.events[0],("start",s.GW))
        pause.assert_called_once()

    def test_durable_timeout_diagnostic(self):
        def device(settling=False):
            if settling and self.events[-1] == ("start",s.BACK[0]):
                s.TRACE["devices"]={"npu":"resuming","kfd":{1:0}}
                return ["NPU resuming"]
            return []
        s.devices.side_effect=device
        with patch.object(s,"WRITE_DIAG",True), patch.object(s.time,"sleep"), \
                patch.object(s.time,"monotonic",side_effect=[0,0,1,1,2,2,93]):
            with self.assertRaisesRegex(s.GuardError,"Timeout gotowości"):
                s.trial(self.b)
        row=json.loads((s.ROOT/"stop.jsonl").read_text())
        self.assertEqual(row["devices"]["npu"],"resuming")
        self.assertEqual(row["unit"],s.BACK[0])
        self.assertEqual(row["last_sample"],"start/"+s.BACK[0])
        self.assertTrue(row["path"])
        self.assertTrue(s.STATE.exists())
        self.assertNotIn(("start",s.GW),self.events)

    def test_dual_failure_records_and_redaction(self):
        s.rm.side_effect=ValueError("NIE_LOGOWAC")
        s.shutdown_ok.side_effect=s.GuardError("Blokada powrotu")
        with patch.object(s,"WRITE_DIAG",True), self.assertRaises(s.GuardError):
            s.trial(self.b)
        raw=(s.ROOT/"stop.jsonl").read_text()
        self.assertNotIn("NIE_LOGOWAC",raw)
        self.assertEqual([json.loads(r)["phase"] for r in raw.splitlines()],["stop","powrót"])

    def test_diagnostics_write_failure(self):
        (s.ROOT/"stop.jsonl").mkdir()
        self.failure=("stop",s.GW)
        with patch.object(s,"WRITE_DIAG",True), patch("sys.stderr"), self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertEqual(self.live,set(s.ORDER))


    def test_roundtrip(self):
        s.trial(self.b)
        self.assertEqual(self.events, [("stop", n) for n in s.ORDER] +
                         [("start", n) for n in reversed(s.ORDER)])
        self.assertFalse(s.STATE.exists())
        self.assertEqual(len(list(s.ROOT.glob("receipt-*"))), 1)

    def test_inactive_client(self):
        n = s.USER[0]
        self.live.remove(n)
        del self.b["before"][n]
        s.trial(self.b)
        self.assertNotIn(n, self.live)
        self.assertNotIn(n, [e[1] for e in self.events])

    def test_every_stop_failure(self):
        for i, n in enumerate(s.ORDER):
            with self.subTest(n=n):
                self.events.clear()
                self.failure = ("stop", n)
                b = dict(self.b, pending=[], stopped=[])
                with self.assertRaises(RuntimeError):
                    s.trial(b)
                self.assertEqual(self.live, set(s.ORDER))
                self.assertEqual(self.events[i+1:], [("start", v) for v in reversed(s.ORDER[:i])])

    def test_partial_restore(self):
        self.failure = ("start", s.GW)
        with self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertEqual(self.live, set(s.BACK))
        self.failure = None
        self.events.clear()
        s.restore(json.loads(s.STATE.read_text()))
        self.assertEqual(self.live, set(s.ORDER))
        self.assertEqual(self.events[0], ("start", s.GW))

    def test_busy(self):
        s.rm.side_effect = RuntimeError("RM zajęty")
        with self.assertRaises(RuntimeError):
            s.enter(self.b)
        self.assertFalse(self.events)

    def test_stage(self):
        s.stage.return_value = time.time() + 100
        with self.assertRaises(RuntimeError):
            s.enter(self.b)
        self.assertFalse(self.events)

    def test_no_ups(self):
        s.power.side_effect = RuntimeError("UPS")
        with self.assertRaises(RuntimeError):
            s.enter(self.b)
        self.assertFalse(self.events)

    def test_device_conflict(self):
        s.devices.side_effect = RuntimeError("obcy klient")
        with self.assertRaises(RuntimeError):
            s.enter(self.b)
        self.assertFalse(self.events)

    def test_new_request(self):
        s.get.return_value["queued_count"] = 1
        with self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertNotIn(("stop", s.GW), self.events)
        self.assertEqual(self.live, set(s.ORDER))

    def test_configuration_change(self):
        s.digest.return_value = {"x": "y"}
        with self.assertRaises(RuntimeError):
            s.restore(self.b)
        self.assertFalse(self.events)

    def test_uncertain_stop(self):
        self.b["pending"] = [s.GW]
        self.live.remove(s.GW)
        with self.assertRaises(RuntimeError):
            s.restore(self.b)
        self.assertFalse(self.events)

    def test_boot_changed(self):
        self.b["boot"] = "inny"
        with self.assertRaises(RuntimeError):
            s.restore(self.b)
        self.assertFalse(self.events)

    def test_blocked_shutdown(self):
        s.shutdown_ok.side_effect = RuntimeError("blokada")
        with self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertTrue(s.STATE.exists())
        self.assertEqual(self.live, set(s.BACK))

    def test_residual_ports(self):
        s.ports.side_effect = lambda connected=False: set() if connected else {11435}
        with self.assertRaises(RuntimeError):
            s.trial(self.b)
        self.assertFalse(self.live)
        self.assertTrue(s.STATE.exists())


if __name__ == "__main__":
    unittest.main()
