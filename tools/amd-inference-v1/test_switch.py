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
                           devices=Mock(), stage=Mock(return_value=self.b["limit"]), log=Mock(),
                           digest=Mock(return_value={}), shutdown_ok=Mock(), rm=Mock(),
                           get=Mock(return_value={"active_count": 0, "queued_count": 0,
                                    "admission_blocked": False, "resource_leases": {"lease_count": 0},
                                    "resource_manager": {"state": "IDLE"}}),
                           observe=Mock(), seconds=Mock(return_value=0), restored_web=Mock())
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
