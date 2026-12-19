#!/usr/bin/python3 -I
"""P0.1. Lokalne przełączenie bez obciążenia. Domyślna operacja to tylko odczyt."""
import argparse
import configparser
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "pending.json"
BOOT = Path("/proc/sys/kernel/random/boot_id")
GW = "ai-gateway"
ROUTERS = ("ai-llama@radeon", "ai-llama@rtx")
BACK = ("ai-platform-radio", *ROUTERS)
USER = ("open-webui", "hermes-gateway", "ai-opencode")
FRONT = (*USER, "ai-bridge")
ORDER = (*FRONT, GW, *BACK)
GUARDS = ("ai-ups-protect", "ai-ups-rm-coordinator", "ai-vision-gpu-observer",
          "ai-egpu-gen3-ha", "docker")
STAGE = Path("/srv/ai-data/platform/backup-status/stage-k")
UPS = "/usr/local/lib/ai-ups-rm/coordinator.py"
SERVICE_PORT = dict(zip((*FRONT, GW, *ROUTERS), (3000, 8642, 14096, 8080, 11435, 11437, 11438)))
PORTS = set(SERVICE_PORT.values())
ENV = dict(PATH="/usr/bin:/bin", LC_ALL="C", HOME=str(Path.home()),
           XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}",
           DBUS_SESSION_BUS_ADDRESS=f"unix:path=/run/user/{os.getuid()}/bus")
# Górna suma aktualnych TimeoutStopSec i TimeoutStartSec, odczytana z systemd.
# Do tego operator dodaje czas na kontrolę i interwencję przed Stage K.


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def cmd(*args, timeout=15):
    p = subprocess.run(args, capture_output=True, timeout=timeout, env=ENV, text=True)
    check(p.returncode == 0, f"Błąd {args[0]} (kod {p.returncode})")
    return p.stdout.strip()


def unit(name, user=False, suffix=".service"):
    fields = ("LoadState,ActiveState,SubState,Result,Job,InvocationID,MainPID,"
              "ControlGroup,ExecMainPID,ExecMainCode,ExecMainStatus,KillSignal,ExecMainExitTimestampMonotonic,"
              "NRestarts,UnitFileState,FragmentPath,DropInPaths,Requires,After,"
              "NextElapseUSecRealtime,TimeoutStartUSec,TimeoutStopUSec")
    args = ["systemctl"] + (["--user"] if user or name in USER else [])
    data = cmd(*args, "show", name + suffix, "--property=" + fields)
    d = dict(line.split("=", 1) for line in data.splitlines() if "=" in line)
    check(d.get("LoadState") == "loaded" and not d.get("Job"), "Jednostka zajęta lub brak " + name)
    return d


def active(d):
    return d["ActiveState"] == "active" and d["SubState"] == "running"


def off(d):
    return (d["ActiveState"] == "inactive" and d["SubState"] == "dead"
            and d["Result"] == "success" and d["MainPID"] == "0")


def get(port, endpoint):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        c.request("GET", endpoint)
        r = c.getresponse()
        check(r.status == 200, "HTTP " + str(r.status))
        return json.loads(r.read())
    finally:
        c.close()


def rm(empty=True):
    h = get(11435, "/health")
    check(h["status"] == h["llama_cpp"] == "ok" and not h["maintenance"]
          and not h["gpu_residency"]["recovery_required"], "Gateway lub recovery")
    d = get(11435, "/status")
    r = d["gpu_residency"]["resources"]
    check(set(r) == {"radeon", "rtx"} and not d["admission_blocked"], "Zasoby RM")
    if empty:
        check(d["resource_manager"]["state"] == "IDLE" and d["active_count"] == 0
              and d["queued_count"] == 0 and d["resource_leases"]["lease_count"] == 0
              and not d["active"] and not d["queued"], "RM zajęty")
    for k, v in r.items():
        check(not v["recovery_required"] and not v.get("fence_persisted"), "Blokada " + k)
        if empty:
            check(v["state"] == "llm" and v["native_model"] is None
                  and not v["native_warm"] and not v["native_inference_active"]
                  and d["resource_manager"]["resources"][k]["state"] == "IDLE",
                  "Model zajęty lub rezydentny " + k)


def power():
    for name in GUARDS:
        d = unit(name)
        check(active(d) or (name == "ai-egpu-gen3-ha" and d["ActiveState"] == "active"
                           and d["SubState"] == "exited" and d["Result"] == "success"), name)
    flags = json.loads(cmd("python3", "-IB", UPS, "--probe"))["flags"]
    check("OL" in flags and not {"OB", "LB", "FSD"}.intersection(flags)
          and not os.path.lexists("/run/ai-ups-rm/power_failure"), "Blokada UPS")


def stage():
    times = []
    for tier in ("daily", "weekly", "monitor"):
        n = "ai-platform-stage-k-" + tier
        d = unit(n, True)
        t = unit(n, True, ".timer")
        check(t["ActiveState"] == "active" and t["SubState"] == "waiting"
              and off(d) and json.loads((STAGE / (tier + ".json")).read_text())["status"] == "PASS",
              "Stage K " + tier)
        if tier != "monitor":
            times.append(int(cmd("date", "-d", t["NextElapseUSecRealtime"], "+%s")))
    with (STAGE / "run.lock").open("rb") as f:
        fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
    return min(times)


def digest():
    conf = Path("/etc/ai-platform/llama")
    files = [conf / "models.json"]
    for gpu, model, size in (("radeon", "DIRECT-QWEN4", 524288), ("rtx", "DIRECT-QWEN4-RTX-32K", 98304)):
        path = conf / ("models." + gpu + ".ini")
        cfg = configparser.ConfigParser(interpolation=None, strict=False)
        cfg.read(path)
        check(cfg.getint(model, "ctx-size") == size, "Zmieniony kontekst " + gpu)
        files.append(path)
    code = Path("/opt/ai-platform/direct-v2/src/ai_bridge/gateway")
    files.extend(code / (n + ".py") for n in ("app", "scheduler", "admission", "resource_leases"))
    for name in ORDER + GUARDS:
        d = unit(name)
        files.extend(Path(p) for p in [d["FragmentPath"], *d.get("DropInPaths", "").split()])
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(files))}


def ports(connected=False):
    data = cmd("ss", "-Htn" if connected else "-Hltn", "state", "established" if connected else "listening")
    found = set()
    for line in data.splitlines():
        for addr in line.split()[2:4]:
            port = addr.rsplit(":", 1)[-1]
            if port.isdecimal():
                found.add(int(port))
    return found & PORTS


def workers():
    check(not cmd("systemctl", "list-units", "--no-legend", "--plain", "ai-radio-*.service"),
          "Worker RADIO")
    for role in ("admin", "workshop"):
        rows = cmd("docker", "top", "ai-open-terminal-" + role, "-eo", "pid,comm").splitlines()[1:]
        check(sorted(row.split()[1] for row in rows) == ["open-terminal", "sudo", "tini"],
              "Zajęty terminal " + role)


def observe():
    mem = Path("/proc/meminfo").read_text()
    row = dict(ram_available_kib=int(re.search(r"MemAvailable:\s+(\d+)", mem)[1]),
               radeon_used_bytes=int(Path("/sys/class/drm/renderD128/device/mem_info_vram_used").read_text()),
               kfd=len(list(Path("/sys/class/kfd/kfd/proc").iterdir())),
               npu=Path("/sys/class/accel/accel0/device/power/runtime_status").read_text().strip(),
               rtx_used_mib=int(cmd("nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits")))
    return row


def sample(b, step):
    row = dict(step=step, time_ns=time.time_ns(), monotonic_ns=time.monotonic_ns())
    try:
        row.update(observe())
    except Exception as exc:
        # Awaria telemetrii nie może zatrzymać odtwarzania produkcji.
        row["missing"] = type(exc).__name__
    b.setdefault("samples", []).append(row)
    save(b)
    log("Pomiar " + json.dumps(row, sort_keys=True))


OC = "ai-opencode"


def oc_identity(d):
    pid = int(d["MainPID"])
    group = d["ControlGroup"]
    check(pid > 1 and str(pid) == d["ExecMainPID"] and d["KillSignal"] == "15"
          and int(d["ExecMainExitTimestampMonotonic"]) == 0
          and group.startswith("/") and group.endswith("/ai-opencode.service")
          and Path(f"/proc/{pid}/cgroup").read_text().strip() == "0::" + group,
          "Nieznana tożsamość procesu OpenCode")
    listener = cmd("ss", "-Hltnp", "sport = :14096")
    check(set(re.findall(r"pid=(\d+)", listener)) == {str(pid)}, "Właściciel portu OpenCode")
    return dict(pid=pid, group=group, invocation=d["InvocationID"], restarts=d["NRestarts"])


def oc_free(proof):
    try:
        Path("/proc", str(proof["pid"])).stat()
        return False
    except FileNotFoundError:
        pass
    if SERVICE_PORT[OC] in ports() or SERVICE_PORT[OC] in ports(True):
        return False
    group = Path("/sys/fs/cgroup") / proof["group"].lstrip("/")
    try:
        group.stat()
    except FileNotFoundError:
        return True
    events = dict(line.split() for line in (group / "cgroup.events").read_text().splitlines())
    return events.get("populated") == "0" and not (group / "cgroup.procs").read_text().strip()


def stopped_ok(b, n, d):
    if n != OC:
        return off(d)
    proof = b.get("oc", {})
    if (not proof or n not in b["pending"] or n not in b.get("ack", [])
            or proof["invocation"] != b["before"][n][0]):
        return False
    if off(d):
        return oc_free(proof)
    # Wyjątek dotyczy tylko tej instancji i czasu konkretnego polecenia stop.
    expected = dict(ActiveState="failed", SubState="failed", Result="exit-code", MainPID="0",
                    ExecMainCode="1", ExecMainStatus="143", KillSignal="15",
                    InvocationID=proof["invocation"], NRestarts=proof["restarts"],
                    ExecMainPID=str(proof["pid"]))
    exited = d.get("ExecMainExitTimestampMonotonic", "")
    return (not d.get("Job") and all(d.get(k) == v for k, v in expected.items())
            and exited.isdecimal() and proof["begin_us"] <= int(exited) <= proof.get("end_us", -1)
            and oc_free(proof))


def gpu_errors(since):
    log = cmd("journalctl", "--no-pager", "-k", "-b", "--since", "@" + str(since))
    check(not re.search(r"amdgpu.*(fault|reset|timeout|hang)|MES.*(failed|timeout)|NVRM: Xid|"
                        r"amdxdna.*(error|timeout|reset)|out of memory: killed", log, re.I),
          "Błąd sprzętowy lub OOM, wymagana diagnostyka")


# Stała sonda lokalna. Zwraca tylko PID właścicieli uchwytów urządzeń.
FD_PROBE = """
import os, glob, stat
assert os.geteuid()==0
paths=['/dev/kfd','/dev/nvidia0','/dev/accel/accel0','/dev/dri/renderD128','/dev/dri/renderD129']
paths += glob.glob('/dev/dri/card*') + glob.glob('/dev/nvidia*') + glob.glob('/dev/accel/accel*')
devs={os.stat(p).st_rdev for p in paths if stat.S_ISCHR(os.stat(p).st_mode)}
assert len(devs)>=5
owners=set()
for pid in os.listdir('/proc'):
    if not pid.isdecimal(): continue
    root='/proc/'+pid+'/fd/'
    try: names=os.listdir(root)
    except (FileNotFoundError,ProcessLookupError): continue
    for fd in names:
        try: s=os.stat(root+fd)
        except (FileNotFoundError,ProcessLookupError): continue
        if stat.S_ISCHR(s.st_mode) and s.st_rdev in devs: owners.add(int(pid))
print('OK',*sorted(owners))
"""


def devices():
    known = set()
    for n in (*ROUTERS, "nvidia-persistenced"):
        d = unit(n)
        if active(d):
            known.add(int(d["MainPID"]))
    check(not cmd("nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"),
          "Aktywne obliczenia CUDA")
    raw = cmd("sudo", "-n", "/usr/bin/python3", "-I", "-S", "-B", "-c", FD_PROBE).split()
    check(raw and raw[0] == "OK", "Brak inwentaryzacji urządzeń")
    foreign = set(map(int, raw[1:])) - known
    check(not foreign, "Obcy właściciel urządzenia, PID " + str(sorted(foreign)))
    for p in Path("/sys/class/kfd/kfd/proc").iterdir():
        check(int(p.name) in known and not list((p / "queues").iterdir()), "Kolejka KFD")
    check(Path("/sys/class/accel/accel0/device/power/runtime_status").read_text().strip()
          == "suspended", "NPU nie jest uśpione")


def seconds(s):
    us = re.search(r"(?:us|μs|µs):\s*(\d+)", cmd("systemd-analyze", "timespan", s))
    check(us, "Nieznany timeout " + s)
    return (int(us[1]) + 999999) // 1000000


def inspect():
    power()
    deadline = stage()
    workers()
    rm()
    print("Zasoby", observe(), flush=True)
    gpu_errors(int(time.time()) - 300)
    d = {n: unit(n) for n in ORDER}
    for n, x in d.items():
        check(active(x) or (n in FRONT and off(x)), "Stan początkowy " + n)
    if active(d[OC]):
        oc_identity(d[OC])
    required = {n + ".service" for n in BACK}
    check(all(required <= set(d[GW][k].split()) for k in ("Requires", "After")), "Zależności Gateway")
    names = [n for n in ORDER if active(d[n])]
    window = sum(seconds(d[n][k]) for n in names for k in ("TimeoutStartUSec", "TimeoutStopUSec"))
    before = {n: [d[n]["InvocationID"], d[n]["UnitFileState"]] for n in names}
    baseline = dict(boot=BOOT.read_text().strip(), since=int(time.time()), before=before,
                    hashes=digest(), pending=[], stopped=[], limit=deadline, budget=window)
    check({SERVICE_PORT[n] for n in names if n in SERVICE_PORT} <= ports(), "Brak nasłuchu przed próbą")
    print("Najbliższa kopia", time.strftime("%F %T", time.localtime(deadline)),
          "suma timeoutów [s]", window, "pliki", len(baseline["hashes"]),
          "połączenia na portach", sorted(ports(True)), flush=True)
    return baseline


def save(b):
    tmp = ROOT / ".pending.tmp"
    with tmp.open("w") as f:
        json.dump(b, f, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(STATE)
    syncdir()


def syncdir():
    fd = os.open(ROOT, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def log(msg):
    with (ROOT / "events.log").open("a") as f:
        f.write(time.strftime("%FT%T%z ") + msg + "\n")
    try:
        print(msg, flush=True)
    except OSError:
        pass


def change(n, action):
    check(n in ORDER and action in ("stop", "start"), "Niedozwolona operacja")
    prefix = ["systemctl", "--user"] if n in USER else ["sudo", "-n", "/usr/bin/systemctl"]
    log(action + " " + n)
    cmd(*prefix, "--no-ask-password", action, n + ".service", timeout=None)
    if action == "start":
        check(active(unit(n)), "Weryfikacja " + n)


def quiet():
    # HTTP health wykonuje własne odczyty obu routerów. Czekamy tylko na zamknięcie.
    for _ in range(12):
        if not ports(True):
            return
        time.sleep(1)
    raise RuntimeError("Pozostały aktywne połączenia")


def validate(b):
    check(b["boot"] == BOOT.read_text().strip(), "Inny start hosta, tylko ręczna kontrola")
    check(set(b["before"]) <= set(ORDER) and set((*BACK, GW)) <= set(b["before"])
          and set(b["stopped"]) <= set(b["pending"]) <= set(b["before"]), "Niespójny zapis")
    check(b["hashes"] == digest(), "Zmiana konfiguracji")
    for n, val in b["before"].items():
        check(unit(n)["UnitFileState"] == val[1], "Zmiana autostartu " + n)


def safety(b):
    power()
    gpu_errors(b["since"])
    devices()
    workers()


def stop_one(b, n):
    d = unit(n)
    check(active(d) and d["InvocationID"] == b["before"][n][0], "Zmiana właściciela " + n)
    if n == OC:
        b["oc"] = oc_identity(d)
        b["oc"]["begin_us"] = time.monotonic_ns() // 1000
    b["pending"].append(n)
    save(b)
    try:
        change(n, "stop")
        if n == OC:
            b["oc"]["end_us"] = time.monotonic_ns() // 1000
        b.setdefault("ack", []).append(n)
        save(b)
        confirm_stop(b, n, unit(n))
    finally:
        sample(b, "stop/" + n)


def confirm_stop(b, n, d):
    check(stopped_ok(b, n, d), "Niepotwierdzone zatrzymanie " + n)
    if n == OC and not off(d):
        b["oc"]["accepted_exit"] = 143
        b["oc"]["exit_us"] = int(d["ExecMainExitTimestampMonotonic"])
        log("OpenCode 143 potwierdzony. PID, grupa i port zwolnione.")
    b["stopped"].append(n)
    save(b)


def gate(b):
    check(time.time() + b["budget"] + b["reserve"] < min(stage(), b["limit"]),
          "Za mało czasu do kopii Stage K")
    for n in ORDER:
        d = unit(n)
        if n in b["stopped"]:
            check(stopped_ok(b, n, d), "Nieoczekiwany stan " + n)
        elif n not in b["before"]:
            check(off(d), "Nieoczekiwany start " + n)
        else:
            check(active(d) and d["InvocationID"] == b["before"][n][0], "Zmiana " + n)
    safety(b)


def shutdown_ok(b):
    if GW in b["pending"] and off(unit(GW)):
        data = cmd("journalctl", "--no-pager", "-b", "--since", "@" + str(b["since"]),
                   "-u", GW + ".service")
        check(not re.search("Native shutdown blocked|warm_shutdown|timed out|Failed with result", data, re.I),
              "Niepewne zamknięcie Gateway")


def enter(b):
    validate(b)
    quiet()
    gate(b)
    sample(b, "PRODUKCJA/przed")
    check("missing" not in b["samples"][-1], "Brak pomiaru początkowego")
    for n in ORDER:
        if n not in b["before"]:
            continue
        if n in FRONT or n == GW:
            rm()
        gate(b)
        if n == GW:
            quiet()
            # Status bez wywoływania health po kontroli gniazd.
            d = get(11435, "/status")
            check(d["active_count"] == d["queued_count"] == d["resource_leases"]["lease_count"] == 0
                  and not d["admission_blocked"] and d["resource_manager"]["state"] == "IDLE",
                  "Nowe zadanie")
        stop_one(b, n)
        if n == GW:
            shutdown_ok(b)
    gate(b)
    check(not ports(), "Pozostał nasłuch produkcji")
    validate(b)
    log("LAB bez obciążenia")
    sample(b, "LAB")
    # Jedyny zakres P0.1 to pomiar i powrót. Brak uruchamiania kodu operatora.
    gate(b)


def ready(test, seconds_limit):
    until = time.monotonic() + seconds_limit
    while True:
        try:
            test()
            return
        except Exception:
            if time.monotonic() >= until:
                raise
            time.sleep(1)


def restored_web():
    check(get(3000, "/api/version")["version"] == "0.13.5", "Wersja WebUI")


def restore(b):
    validate(b)
    shutdown_ok(b)
    unresolved = set()
    # Odtwarzamy potwierdzone kroki nawet po przerwaniu między stop i weryfikacją.
    for n in b["pending"]:
        if n not in b["stopped"]:
            d = unit(n)
            if active(d) and d["InvocationID"] == b["before"][n][0]:
                continue
            if n in b.get("ack", []) and stopped_ok(b, n, d):
                confirm_stop(b, n, d)
            elif n == OC and set(b["pending"]) <= set(USER):
                # Stan OpenCode niepewny. Nie dotykać tej jednostki ani backendu.
                unresolved.add(n)
                log("OpenCode wymaga ręcznej kontroli. Powrót pozostałych klientów.")
            else:
                raise RuntimeError("Niepotwierdzone zatrzymanie, sprawdź ręcznie " + n)
    if b["stopped"]:
        safety(b)
        listening = ports()
        for n in b["stopped"]:
            if not active(unit(n)) and SERVICE_PORT.get(n) in listening:
                if n in USER:
                    unresolved.add(n)
                else:
                    raise RuntimeError("Port nadal zajęty " + n)
    for n in reversed(ORDER):
        if n in unresolved:
            continue
        if n not in b["before"]:
            check(off(unit(n)), "Obcy start " + n)
            continue
        d = unit(n)
        if n not in b["stopped"]:
            check(active(d) and d["InvocationID"] == b["before"][n][0], "Zmiana poza LAB " + n)
        elif not active(d):
            if not stopped_ok(b, n, d):
                check(n in USER, "Stan niepewny " + n)
                unresolved.add(n)
                log("Brak potwierdzenia zwolnienia klienta " + n)
                continue
            power()
            gpu_errors(b["since"])
            if n in BACK or n == GW:
                devices()
            if n == GW:
                check(all(active(unit(k)) for k in BACK), "Zależności Gateway")
            check(SERVICE_PORT.get(n) not in ports(), "Port zajęty " + n)
            try:
                change(n, "start")
            except Exception:
                if n not in USER:
                    raise
                unresolved.add(n)
                log("Nieudany start klienta " + n)
                continue
            finally:
                sample(b, "start/" + n)
        if n == GW:
            ready(lambda: rm(False), seconds(d["TimeoutStartUSec"]))
        if n == "open-webui":
            ready(restored_web, seconds(d["TimeoutStartUSec"]))
    sample(b, "PRODUKCJA/kontrola")
    check(not unresolved, "Wymagana kontrola " + ", ".join(sorted(unresolved)))
    validate(b)
    power()
    rm(False)
    stage()
    for n in b["before"]:
        check(active(unit(n)), "Nieaktywna usługa " + n)
    def listening_ok():
        check({SERVICE_PORT[n] for n in b["before"] if n in SERVICE_PORT} <= ports(),
              "Nie przywrócono kompletu nasłuchów")
    ready(listening_ok, max(seconds(unit(n)["TimeoutStartUSec"]) for n in b["before"]))
    gpu_errors(b["since"])
    rm(False)
    sample(b, "PRODUKCJA/po")
    b["production_verified"] = True
    b["telemetry_complete"] = not any("missing" in row for row in b["samples"])
    b["finished"] = int(time.time())
    save(b)
    STATE.replace(ROOT / ("receipt-" + str(b["since"]) + ".json"))
    syncdir()
    log("PRODUKCJA zweryfikowana, czas [s] " + str(b["finished"] - b["since"]))
    if not b["telemetry_complete"]:
        log("Część próbek niedostępna. Pomiar niekompletny.")


def trial(b):
    check(not STATE.exists(), "Oczekujące przywrócenie")
    b["lab_completed"] = False
    save(b)
    try:
        enter(b)
        b["lab_completed"] = True
        save(b)
    finally:
        restore(json.loads(STATE.read_text()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "trial", "restore"], default="check", nargs="?")
    parser.add_argument("--reserve-min", type=int, help="Dodatkowy zapas na powrót przed Stage K")
    args = parser.parse_args()
    check(os.getuid() != 0 and os.uname().nodename == (ROOT / "host").read_text().strip(),
          "Uruchom jako operator na właściwym hoście")
    check(ROOT.owner() == Path.home().owner() and ROOT.stat().st_mode & 0o077 == 0,
          "Prywatny katalog operatora 0700")
    os.umask(0o077)
    lock = os.open(ROOT, os.O_DIRECTORY)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if args.mode == "check":
        check(not STATE.exists(), "Oczekuje przywrócenie, sprawdź pending.json")
        inspect()
        quiet()
        print("Odczyt OK. Pełna kontrola uchwytów i przełączenie NOT_RUN.")
        return
    check(sys.stdin.isatty() and sys.stdout.isatty(), "Wymagany terminal lokalny")
    if args.mode == "trial":
        check(not STATE.exists(), "Istnieje niedokończona próba")
        check(args.reserve_min and args.reserve_min > 0, "Podaj zapas --reserve-min")
        print("Wyłączenie usług AI do próby bez modelu. Potwierdź wolne okno, brak zadań"
              " B3, Hermes, Magazynu, Vision oraz dostęp lokalny i zgodę na przerwę Bridge.")
        check(input("Wpisz LAB P0.1 > ") == "LAB P0.1", "Anulowano")
    else:
        check(STATE.exists(), "Brak niedokończonej próby")
        check(input("Po kontroli urządzeń i braku obciążeń wpisz PRODUKCJA > ") == "PRODUKCJA",
              "Anulowano")
    subprocess.run(["/usr/bin/sudo", "-v"], env=ENV, check=True)
    if args.mode == "restore":
        restore(json.loads(STATE.read_text()))
        return
    b = inspect()
    b["reserve"] = 60 * args.reserve_min
    gate(b)
    # Sygnał w czasie przejścia kieruje do powrotu. SIGKILL wymaga trybu restore.
    def interrupted(signum, frame):
        raise InterruptedError("Przerwanie próby")
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, interrupted)
    trial(b)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("STOP", type(exc).__name__, str(exc) if isinstance(exc, RuntimeError) else "",
              "Sprawdź pending.json i instrukcję powrotu.", file=sys.stderr)
        sys.exit(1)
