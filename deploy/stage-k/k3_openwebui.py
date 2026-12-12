#!/usr/bin/env python3
"""Stage K encrypted Open WebUI snapshot, envelope verify and offline recovery drill.

No new service or timer. Private data stay inside the age payload; temporary
consistent copies are restricted to a private RAM-filesystem directory.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import re
import runpy
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import stat
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import urllib.error

from common import atomic_text, file_sha256, require
from k3_recipients import yubikey_metadata

ROOT = Path("/srv/ai-data/open-webui")
UNIT = Path("/home/harrypotter/.config/systemd/user/open-webui.service")
PYTHON = ROOT / "venv/bin/python"
AGE_DIR = Path("/srv/ai-data/tools/age/usr/bin")
RECIPIENTS = Path("/srv/ai-data/platform/recovery/stage-k/age-recipients.txt")
RAM_ROOT = Path("/dev/shm")
EVIDENCE_ROOT = Path("/srv/ai-data/backups/stage-k/k3-restore-validation")
BUNDLE = "open-webui.tar.gz.age"
PUBLIC = "open-webui-recipients.txt"
DBS = ("data/webui.db", "data/vector_db/chroma.sqlite3")
FIXED = ("config/service.env", "runtime/.webui_secret_key", "data/audit.log")
SQL_SIDECARS = {str(ROOT / (name + suffix)) for name in DBS for suffix in ("-wal", "-shm", "-journal")}
REQUIRED_TREES = ("data/uploads", "data/vector_db", "context-gauge-v2")
MAG_ROOT = Path("/srv/ai-data/magazyn-v1")
MAG_UNIT = UNIT.parent / "magazyn-webgui.service"
MAG_DROP = MAG_UNIT.parent / (MAG_UNIT.name + ".d") / "zz-openwebui-read.conf"
MAG_VERIFIER = MAG_ROOT / "private/openwebui-read.env"
MAG_ID = "magazyn-read-pilot"
DEGOOG_ROOT = Path("/srv/ai-data/degoog")
DEGOOG_ENV = DEGOOG_ROOT / "degoog.env"
DEGOOG_DATA = DEGOOG_ROOT / "data"
DEGOOG_REQUIRED = ("default-engines.json", "plugin-settings.json", "repos.json",
                   "server-settings.json", "settings-tokens.json")
DEGOOG_ENGINES = {"degoog-org-official-extensions-" + name + "-engine"
                  for name in ("bing", "duckduckgo", "startpage")}
OT_ROOT = Path("/srv/ai-data/open-terminal")
OT_IMAGE = "ghcr.io/open-webui/open-terminal@sha256:371f9de22a06a5d3edef4a8b001d44d9c842cdf7417c6513f8be6ade097556b8"
OT_QEMU_IMAGE = "sha256:55b637880454a01096c4d3917a4f91918bb50152f29f7e0c626d3b58cabd1965"
# Bundle-relative path only; the live role tree stays strictly unchanged.
OT_QEMU_ARCHIVE = Path("rootfs/srv/ai-data/platform/recovery/stage-k/open-terminal-admin-qemu.tar")
OT_ROLES = (("admin", "P5.OT.1", 18883, "p5-ot-admin"),
            ("workshop", "P5.OT.2", 18884, "p5-ot-workshop"))
# Backup admission bounds, NOT live disk quotas or automatic file deletion.
OT_MAX_BYTES = 1024**3
OT_MAX_ENTRIES = 20000
OT_ENV = {"OPEN_TERMINAL_MULTI_USER": "false", "OPEN_TERMINAL_ALLOWED_DOMAINS": "",
          "OPEN_TERMINAL_ENABLE_BROWSER": "false", "OPEN_TERMINAL_ENABLE_DESKTOP": "false",
          "OPEN_TERMINAL_ENABLE_AGENTS": "false", "OPEN_TERMINAL_ENABLE_NOTEBOOKS": "false",
          "OPEN_TERMINAL_BROWSER_NO_SANDBOX": "false",
          "OPEN_TERMINAL_CORS_ALLOWED_ORIGINS": "https://ai-server.tail759e12.ts.net:10443"}
REVA_ROOT = Path("/srv/ai-data/tools/reva-ghidra")
REVA_NAME = "ai-reva-ghidra"
REVA_NETWORK = "ai-reva-ghidra-net"
REVA_IMAGE = "sha256:54ea326856c3cec47d3678b8f4eeef5b95902a5af85f32367d6a0e34cb41c0c4"
REVA_URL = "http://172.30.251.2:8080/mcp/message"
REVA_TOOLS = {"list-project-files", "get-functions", "get-function-count",
              "get-decompilation", "find-cross-references", "get-memory-blocks"}
REVA_MAX_BYTES = 1024**3
REVA_MAX_ENTRIES = 20000
CHROMA_SMOKE = r"""
import json, math, sys
import chromadb
from chromadb.config import Settings
client = chromadb.PersistentClient(path=sys.argv[1],settings=Settings(anonymized_telemetry=False,allow_reset=False))
counts = {"collections":0,"nonempty_collections":0,"vectors":0,"query_pass":0}
for item in client.list_collections():
    c = client.get_collection(item if isinstance(item,str) else item.name,embedding_function=None)
    n = c.count()
    counts["collections"] += 1
    counts["vectors"] += n
    if n:
        counts["nonempty_collections"] += 1
        e = c.get(limit=1,include=["embeddings"])
        assert len(e["ids"]) == 1 and len(e["embeddings"]) == 1
        query = c.query(query_embeddings=[e["embeddings"][0].tolist()],n_results=1,include=["distances"])
        assert len(query["ids"]) == 1 and len(query["ids"][0]) == 1
        distance=float(query["distances"][0][0])
        assert math.isfinite(distance) and abs(distance)<0.001
        counts["query_pass"] += 1
print(json.dumps(counts,sort_keys=True))
"""

class SnapshotChanged(RuntimeError):
    """Retry a read-only capture if the live durable state changed."""


def installed() -> bool:
    # Partial installations fail in capture instead of silently omitting data.
    return ROOT.exists() or UNIT.exists()


def native_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = str(AGE_DIR) + ":" + env.get("PATH", "/usr/bin:/bin")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def regular(path: Path) -> os.stat_result:
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode), "non-regular WebUI source refused")
    return st


def walk(root: Path) -> list[Path]:
    require(root.is_dir() and not root.is_symlink(), "required WebUI source directory missing/unsafe")
    files = []
    for current, dirs, names in os.walk(root, followlinks=False):
        for d in dirs:
            require(not (Path(current) / d).is_symlink(), "WebUI symlink directory refused")
        for name in names:
            p = Path(current) / name
            if str(p) not in SQL_SIDECARS:
                regular(p)
                files.append(p)
    return sorted(files)


def magazyn_sources(rootfs: Path) -> list[Path]:
    """Only the deployed integration files, inside the existing age payload."""
    def at(path):
        return rootfs / path.relative_to("/")
    verifier, drop, unit = map(at, (MAG_VERIFIER, MAG_DROP, MAG_UNIT))
    present = lambda p: p.exists() or p.is_symlink()
    if not present(verifier) and not present(drop):
        return []
    require(present(verifier) and present(drop), "partial Magazyn integration configuration")
    for p in (verifier, drop, unit):
        regular(p)
        require(p.resolve() == p, "unsafe Magazyn integration path")
    if rootfs == Path("/"):
        st = regular(verifier)
        require(stat.S_IMODE(st.st_mode) == 0o600 and st.st_uid == os.getuid(),
                "unsafe Magazyn verifier permissions")
    lines = drop.read_text().splitlines()
    wd = [line.split("=", 1)[1] for line in lines if line.startswith("WorkingDirectory=")]
    require(len(wd) == 1, "invalid Magazyn release configuration")
    app = Path(wd[0])
    releases = MAG_ROOT / "releases"
    require(app.is_relative_to(releases) and ".." not in app.parts, "invalid Magazyn release path")
    rel = app.relative_to(releases)
    require(len(rel.parts) == 3 and rel.parts[1:] == ("apps", "magazyn"),
            "invalid Magazyn release layout")
    require(lines == ["[Service]", f"WorkingDirectory={app}",
                      f'Environment="PYTHONPATH={app}"', f"EnvironmentFile={MAG_VERIFIER}"],
            "unsupported Magazyn integration drop-in")
    release = at(app.parent.parent)
    require(release.resolve() == release and (at(app) / "magazyn/server.py").is_file(),
            "Magazyn release missing or unsafe")
    dropins = walk(drop.parent)
    require(dropins and dropins[-1] == drop, "unexpected Magazyn drop-in precedence")
    files = [verifier, unit, *dropins, *walk(release)]
    require(all(p.resolve() == p for p in files), "unsafe Magazyn source path")
    return sorted(set(files))


def degoog_sources(rootfs: Path) -> list[Path]:
    """Degoog durable state in the existing encrypted bundle; disk bus is transient."""
    base = rootfs / DEGOOG_ROOT.relative_to("/")
    if not base.exists() and not base.is_symlink():
        return []
    env, data = base / "degoog.env", base / "data"
    require(base.is_dir() and not base.is_symlink() and data.is_dir()
            and not data.is_symlink(), "partial or unsafe Degoog installation")
    st = regular(env)
    require(st.st_size > 0, "empty Degoog environment")
    if rootfs == Path("/"):
        for path, mode in ((base, 0o700), (data, 0o700), (env, 0o600)):
            info = path.lstat()
            require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == mode,
                    "unsafe Degoog private source permissions")
    for name in DEGOOG_REQUIRED:
        regular(data / name)
    for name in ("engines", "favicon", "store"):
        require((data / name).is_dir() and not (data / name).is_symlink(),
                "required Degoog extension directory missing")
    files = [env]
    for path in sorted(data.iterdir()):
        require(not path.is_symlink(), "Degoog symlink refused")
        if path.name == "bus":
            require(path.is_dir(), "invalid Degoog transient disk bus")
        elif path.is_dir():
            files += walk(path)
        else:
            regular(path)
            files.append(path)
    return sorted(files)


def degoog_spec(image: str) -> dict:
    require(re.fullmatch(r"ghcr[.]io/degoog-org/degoog@sha256:[0-9a-f]{64}", image)
            is not None, "Degoog image must be pinned to a digest")
    return {"image": image, "root_mode": "0o700", "data_mode": "0o700",
            "excluded": ["data/bus"], "recreate_directories": ["data/bus", "data/themes"],
            "docker_run": ["docker", "run", "-d", "--name", "ai-degoog",
                "--label", "ai-platform.scope=P4.1", "--restart", "unless-stopped",
                "--memory", "2g", "--cpus", "2", "--pids-limit", "256",
                "--cap-drop", "NET_RAW", "--security-opt", "no-new-privileges:true",
                "--publish", "127.0.0.1:18882:4444",
                "--mount", "type=bind,source=" + str(DEGOOG_DATA) + ",target=/app/data",
                "--env-file", str(DEGOOG_ENV),
                "-e", "DEGOOG_WIZARD=false", "-e", "DEGOOG_CACHE_TTL_MS=1",
                "-e", "DEGOOG_CACHE_SHORT_TTL_MS=1", image]}


def degoog_recipe() -> dict:
    # Inspect only the non-secret deployment parameters, not Config.Env.
    fields = {"image": ".Config.Image", "restart": ".HostConfig.RestartPolicy.Name",
              "memory": ".HostConfig.Memory", "cpus": ".HostConfig.NanoCpus",
              "pids": ".HostConfig.PidsLimit", "cap_drop": ".HostConfig.CapDrop",
              "security": ".HostConfig.SecurityOpt", "network": ".HostConfig.NetworkMode",
              "privileged": ".HostConfig.Privileged", "devices": ".HostConfig.Devices",
              "device_requests": ".HostConfig.DeviceRequests", "cap_add": ".HostConfig.CapAdd",
              "ports": ".HostConfig.PortBindings", "mounts": ".Mounts",
              "scope": '(index .Config.Labels "ai-platform.scope")'}
    fmt = "{" + ",".join(json.dumps(k) + ":{{json " + v + "}}" for k, v in fields.items()) + "}"
    info = json.loads(subprocess.check_output(
        ["docker", "inspect", "--format", fmt, "ai-degoog"], text=True, timeout=15))
    require(info["restart"] == "unless-stopped" and info["memory"] == 2*1024**3
            and info["cpus"] == 2000000000 and info["pids"] == 256
            and info["cap_drop"] == ["CAP_NET_RAW"] and info["security"] == ["no-new-privileges:true"]
            and info["network"] == "bridge" and not info["privileged"] and not info["devices"]
            and not info["device_requests"] and not info["cap_add"] and info["scope"] == "P4.1"
            and info["ports"] == {"4444/tcp": [{"HostIp": "127.0.0.1", "HostPort": "18882"}]},
            "Degoog runtime differs from accepted recovery recipe")
    mounts = info["mounts"]
    require(len(mounts) == 1 and mounts[0]["Type"] == "bind"
            and mounts[0]["Source"] == str(DEGOOG_DATA) and mounts[0]["Destination"] == "/app/data"
            and mounts[0]["RW"], "unexpected Degoog mount")
    # Go template emits only these three approved non-secret variables.
    env_fmt = '{{range .Config.Env}}{{ $p := split . "=" }}{{if or (eq (index $p 0) "DEGOOG_WIZARD") (eq (index $p 0) "DEGOOG_CACHE_TTL_MS") (eq (index $p 0) "DEGOOG_CACHE_SHORT_TTL_MS")}}{{println .}}{{end}}{{end}}'
    safe_env = subprocess.check_output(["docker", "inspect", "--format", env_fmt, "ai-degoog"],
                                       text=True, timeout=15).splitlines()
    require({x for x in safe_env if x} == {"DEGOOG_WIZARD=false", "DEGOOG_CACHE_TTL_MS=1",
                                           "DEGOOG_CACHE_SHORT_TTL_MS=1"},
            "Degoog environment differs from accepted recovery recipe")
    return degoog_spec(info["image"])


def validate_degoog(tree: Path, manifest: dict, web: sqlite3.Connection) -> dict | None:
    if "degoog_integration" not in manifest:
        return None  # Preserve older snapshot validation results.
    files = degoog_sources(tree / "rootfs")
    recipe = manifest["degoog_integration"]
    if recipe is None:
        require(not files, "unrecorded Degoog recovery scope")
        return None
    require(bool(files) and isinstance(recipe, dict) and isinstance(recipe.get("image"), str)
            and recipe == degoog_spec(recipe["image"]), "invalid Degoog recovery scope or recipe")
    rows = {r["path"]: r for r in manifest["files"]}
    env_rel = (Path("rootfs") / DEGOOG_ENV.relative_to("/")).as_posix()
    require(env_rel in rows and rows[env_rel]["mode"] == "0o600",
            "unsafe Degoog recovery environment mode")
    env = tree / env_rel
    env_rows = [line.partition("=") for line in env.read_text().splitlines()
                if line.strip() and not line.lstrip().startswith("#")]
    require(len(env_rows) == 1 and env_rows[0][0] == "DEGOOG_SETTINGS_PASSWORDS"
            and bool(env_rows[0][1] and env_rows[0][2].strip()),
            "invalid Degoog recovery environment")
    require(all(p.relative_to(tree).as_posix() in rows for p in files),
            "Degoog recovery file missing from manifest")
    data = tree / "rootfs" / DEGOOG_DATA.relative_to("/")
    settings = json.loads((data / "server-settings.json").read_text())["settings"]
    engines = json.loads((data / "default-engines.json").read_text())
    require(set(engines) == DEGOOG_ENGINES and all(v is True for v in engines.values()),
            "unexpected Degoog default engines")
    for name in DEGOOG_REQUIRED:
        require(isinstance(json.loads((data / name).read_text()), dict),
                "invalid Degoog recovery JSON")
    require(settings.get("searxApiEnabled") is True
            and settings.get("streamingAutoRetry") is False,
            "Degoog native compatibility or retry configuration changed")
    def cfg(key):
        row = web.execute("select value from config where key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None
    require(cfg("web.search.engine") == "searxng"
            and cfg("web.search.searxng_query_url") == "http://127.0.0.1:18882/api/search",
            "WebUI and Degoog recovery configuration mismatch")
    group = web.execute('select permissions from "group" where name=?', ("Warsztat",)).fetchone()
    group_permissions = json.loads(group[0] or "{}") if group else None
    permission_digest = (hashlib.sha256(json.dumps(group_permissions, sort_keys=True,
        separators=(",", ":"), ensure_ascii=False).encode()).hexdigest() if group else None)
    return {"status": "PASS", "files": len(files), "image": recipe["image"],
            "workshop_permission_sha256": permission_digest,
            "environment_in_encrypted_bundle": True, "recipe_validated": True,
            "searx_api_enabled": True, "auto_retry": False,
            "default_engines": sorted(DEGOOG_ENGINES), "webui_search_enabled": cfg("web.search.enable"),
            "webui_confirmation_enabled": cfg("web.search.confirmation.enable"),
            "disk_bus_excluded": True}


def ot_inventory(rootfs: Path) -> tuple[list[Path], dict, dict]:
    """Strict bounded inventory of both workspaces, including empty directories.

    Private directory metadata belongs only to the encrypted recovery manifest.
    The archived file data are restricted to ordinary files; do not silently
    skip links, special files, cross-filesystem mounts or oversized workspaces.
    """
    base = rootfs / OT_ROOT.relative_to("/")
    if not base.exists() and not base.is_symlink():
        return [], {}, {}
    require(base.is_dir() and not base.is_symlink(), "unsafe Open Terminal root")
    require({p.name for p in base.iterdir()} == {r[0] for r in OT_ROLES},
            "unexpected Open Terminal role directory")
    live = rootfs == Path("/")
    files, dirs, counts = [], {}, {}
    for role, _, _, _ in OT_ROLES:
        role_dir = base / role
        ws = role_dir / "workspace"
        env = role_dir / "terminal.env"
        for d in (role_dir, ws):
            st = d.lstat()
            require(stat.S_ISDIR(st.st_mode), "unsafe Open Terminal directory")
            if live:
                require(st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o700,
                        "unsafe Open Terminal private directory mode")
        require({p.name for p in role_dir.iterdir()} == {"workspace", "terminal.env"},
                "unclassified Open Terminal role state")
        st = regular(env)
        if live:
            require(st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o600,
                    "unsafe Open Terminal environment mode")
        require(0 < st.st_size <= 1024 and st.st_nlink == 1, "invalid Open Terminal environment file")
        files.append(env)
        dev = ws.lstat().st_dev
        dirs[role] = oct(stat.S_IMODE(role_dir.lstat().st_mode))
        total, number, ndirs = 0, 0, 0
        def walk_error(exc):
            raise exc
        for current, subdirs, names in os.walk(ws, followlinks=False, onerror=walk_error):
            d = Path(current)
            st = d.lstat()
            require(stat.S_ISDIR(st.st_mode) and st.st_dev == dev, "unsafe Open Terminal workspace directory")
            if live:
                require(st.st_uid == os.getuid(), "Open Terminal directory ownership mismatch")
            dirs[d.relative_to(base).as_posix()] = oct(stat.S_IMODE(st.st_mode))
            ndirs += 1
            require(ndirs + number <= OT_MAX_ENTRIES, "Open Terminal workspace entry limit exceeded")
            for name in subdirs:
                st = (d / name).lstat()
                require(stat.S_ISDIR(st.st_mode) and st.st_dev == dev, "Open Terminal symlink or mount refused")
            for name in names:
                f = d / name
                st = regular(f)
                require(st.st_dev == dev and st.st_nlink == 1, "Open Terminal hardlink or mount refused")
                if live:
                    require(st.st_uid == os.getuid(), "Open Terminal file ownership mismatch")
                total += st.st_size
                number += 1
                require(total <= OT_MAX_BYTES and ndirs + number <= OT_MAX_ENTRIES,
                        "Open Terminal workspace backup limit exceeded")
                files.append(f)
        counts[role] = {"workspace_files": number, "workspace_bytes": total,
                        "workspace_directories": ndirs}
    return sorted(files), dict(sorted(dirs.items())), counts


def ot_spec(admin_qemu: bool = False) -> dict:
    """Desired native Docker recreation recipe. Keys stay in the role env files."""
    instances = []
    for role, scope, port, machine in OT_ROLES:
        n = "ai-open-terminal-" + role
        role_root = OT_ROOT / role
        cmd = ["docker", "run", "-d", "--name", n, "--label", "ai-platform.scope=" + scope,
               "--restart", "unless-stopped", "--network", n,
               "--publish", f"127.0.0.1:{port}:8000", "--cpus", "2",
               "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256",
               "--cap-add", "NET_ADMIN", "--cap-drop", "NET_RAW",
               "--log-opt", "max-size=10m", "--log-opt", "max-file=3",
               "--mount", f"type=bind,source={role_root}/workspace,target=/home/user",
               "--env-file", str(role_root / "terminal.env")]
        for k, v in OT_ENV.items():
            cmd.extend(["-e", k + "=" + v])
        cmd.append(OT_QEMU_IMAGE if admin_qemu and role == "admin" else OT_IMAGE)
        instances.append({"role": role, "machine_id": machine, "name": n, "port": port,
                          "network_create": ["docker", "network", "create", "--driver", "bridge",
                              "--label", "ai-platform.scope=" + scope, "--opt",
                              "com.docker.network.bridge.host_binding_ipv4=127.0.0.1", n],
                          "docker_run": cmd})
    return {"image": OT_IMAGE, "instances": instances,
            **({"admin_image": OT_QEMU_IMAGE, "admin_image_archive": OT_QEMU_ARCHIVE.as_posix()}
               if admin_qemu else {}),
            "workspace_backup_max_bytes_each": OT_MAX_BYTES, "workspace_max_entries_each": OT_MAX_ENTRIES,
            "root_mode": "0o700", "workspace_mode": "0o700", "env_mode": "0o600",
            "retention": "inherit Stage K daily/weekly; no automatic workspace deletion",
            "restart_policy": "unless-stopped"}


def ot_inspect(name: str, field: str):
    return json.loads(subprocess.check_output(
        ["docker", "inspect", "--format", "{{json " + field + "}}", name], text=True, timeout=15))


def ot_recipe() -> dict:
    """Confirm accepted Docker scope and allowlisted, non-secret environment."""
    admin_qemu = ot_inspect("ai-open-terminal-admin", ".Config.Image") == OT_QEMU_IMAGE
    for role, scope, port, _ in OT_ROLES:
        n = "ai-open-terminal-" + role
        h = ot_inspect(n, ".HostConfig")
        image = OT_QEMU_IMAGE if admin_qemu and role == "admin" else OT_IMAGE
        require(ot_inspect(n, ".Config.Image") == image
                and (image != OT_QEMU_IMAGE or ot_inspect(n, ".Image") == OT_QEMU_IMAGE)
                and ot_inspect(n, ".Config.Labels").get("ai-platform.scope") == scope
                and h["RestartPolicy"]["Name"] in ("no", "unless-stopped")
                and h["Memory"] == h["MemorySwap"] == 2*1024**3 and h["NanoCpus"] == 2*10**9
                and h["PidsLimit"] == 256 and h["NetworkMode"] == n
                and h["CapAdd"] == ["CAP_NET_ADMIN"] and h["CapDrop"] == ["CAP_NET_RAW"]
                and not h["Privileged"] and not h["Devices"] and not h["DeviceRequests"]
                and not h["PidMode"] and h["IpcMode"] == "private" and not h["SecurityOpt"]
                and h["LogConfig"] == {"Type": "json-file", "Config": {"max-file": "3", "max-size": "10m"}}
                and h["PortBindings"] == {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(port)}]}
                and ot_inspect(n, ".AppArmorProfile") == "docker-default",
                "Open Terminal runtime differs from accepted recovery recipe")
        mounts = ot_inspect(n, ".Mounts")
        require(len(mounts) == 1 and mounts[0]["Type"] == "bind"
                and mounts[0]["Source"] == str(OT_ROOT / role / "workspace")
                and mounts[0]["Destination"] == "/home/user" and mounts[0]["RW"]
                and mounts[0]["Propagation"] == "rprivate",
                "unexpected Open Terminal bind mount")
        # No secret-bearing Config.Env output. The template permits only OT_ENV keys.
        conditions = " ".join('(eq (index $p 0) "' + k + '")' for k in OT_ENV)
        fmt = '{{range .Config.Env}}{{ $p := split . "=" }}{{if or ' + conditions + '}}{{println .}}{{end}}{{end}}'
        env = subprocess.check_output(["docker", "inspect", "--format", fmt, n],
                                      text=True, timeout=15).splitlines()
        require({v for v in env if v} == {k+"="+v for k,v in OT_ENV.items()},
                "Open Terminal environment differs from accepted recipe")
        fields = {"driver": ".Driver", "ipv6": ".EnableIPv6", "internal": ".Internal",
                  "options": ".Options", "labels": ".Labels", "containers": ".Containers"}
        fmt = "{" + ",".join(json.dumps(k)+":{{json "+v+"}}" for k,v in fields.items()) + "}"
        network = json.loads(subprocess.check_output(
            ["docker", "network", "inspect", "--format", fmt, n], text=True, timeout=15))
        require(network["driver"] == "bridge" and not network["ipv6"] and not network["internal"]
                and network["options"] == {"com.docker.network.bridge.host_binding_ipv4":"127.0.0.1"}
                and network["labels"].get("ai-platform.scope") == scope
                and all(c["Name"] == n for c in (network["containers"] or {}).values()),
                "Open Terminal bridge scope differs")
    return ot_spec(admin_qemu)


def ot_save_admin_image(tree: Path) -> None:
    """Archive only the accepted custom admin image, in the existing age bundle."""
    if not OT_ROOT.exists() and not OT_ROOT.is_symlink():
        return
    recipe = ot_recipe()
    if recipe == ot_spec():
        return
    require(recipe == ot_spec(True), "unexpected Open Terminal image recipe")
    ot_idle_gate()
    size = int(subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Size}}", OT_QEMU_IMAGE],
        text=True, timeout=15))
    require(size > 0 and shutil.disk_usage(RAM_ROOT).free > 3*size+64*1024**2,
            "insufficient private Open Terminal QEMU image staging space")
    path = tree / OT_QEMU_ARCHIVE
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.exists(), "unexpected Open Terminal image archive")
    subprocess.run(["docker", "image", "save", "--output", str(path), OT_QEMU_IMAGE],
                   check=True, stdout=subprocess.DEVNULL, timeout=180)
    os.chmod(path, 0o600)


def ot_idle_gate() -> None:
    u = runpy.run_path("/usr/local/lib/ai-ups-rm/coordinator.py")
    require(u["classify"](u["nut_snapshot"]()) == "ON_LINE"
            and not Path("/run/ai-ups-rm/power_failure").exists(), "Open Terminal backup UPS gate")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:11435/health", timeout=5) as response:
        h = json.load(response)
    s = h["scheduler"]
    require(h["resource_manager"]["state"] == "IDLE" and s["active_count"] == s["queued_count"] == 0
            and not s["admission_blocked"] and not h["gpu_residency"]["recovery_required"]
            and not h["maintenance"], "Open Terminal backup requires idle RM")
    # Refuse to interrupt native shell sessions or subprocesses.
    for role, _, _, _ in OT_ROLES:
        n = "ai-open-terminal-" + role
        if ot_inspect(n, ".State.Running"):
            names = subprocess.check_output(["docker", "top", n, "-eo", "pid,comm"],
                                            text=True, timeout=10).splitlines()[1:]
            require(sorted(x.split(None, 1)[-1].strip() for x in names) == ["open-terminal", "sudo", "tini"],
                    "Open Terminal busy; backup refused without stopping active shell/process")


@contextmanager
def ot_quiesced():
    """Use native Docker stop/start; restore only previously running instances."""
    if not OT_ROOT.exists() and not OT_ROOT.is_symlink():
        yield
        return
    ot_inventory(Path("/"))  # Check the size and file types before downtime.
    ot_recipe()
    ot_idle_gate()
    stopped = []
    try:
        for role, _, _, _ in OT_ROLES:
            n = "ai-open-terminal-" + role
            if ot_inspect(n, ".State.Running"):
                # Recheck both scopes before each stop. Never stop another service.
                ot_idle_gate()
                stopped.append((n, role))
                subprocess.run(["docker", "stop", "--timeout", "10", n], check=True,
                               stdout=subprocess.DEVNULL, timeout=25)
                require(not ot_inspect(n, ".State.Running"), "Open Terminal stop not confirmed")
        require(all(not ot_inspect("ai-open-terminal-"+r, ".State.Running") for r,_,_,_ in OT_ROLES),
                "Open Terminal source is not quiescent")
        yield
    finally:
        failures = []
        for n, role in stopped:
            try:
                if not ot_inspect(n, ".State.Running"):
                    subprocess.run(["docker", "start", n], check=True,
                                   stdout=subprocess.DEVNULL, timeout=30)
                port = next(p for r,_,p,_ in OT_ROLES if r == role)
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                for attempt in range(15):
                    try:
                        with opener.open(f"http://127.0.0.1:{port}/health", timeout=2) as res:
                            require(res.status == 200, "Open Terminal health")
                        break
                    except Exception:
                        if attempt == 14:
                            raise
                        time.sleep(1)
            except Exception:
                failures.append(n)
        require(not failures, "Open Terminal restart/health gate failed; check both native containers")


def validate_ot(tree: Path, manifest: dict, web: sqlite3.Connection) -> dict | None:
    """Offline validation of workspace, native ACL, recipe and credential pairs."""
    base = tree / "rootfs" / OT_ROOT.relative_to("/")
    record = manifest.get("open_terminal_integration")
    archive = tree / OT_QEMU_ARCHIVE
    if record is None:
        require(not base.exists() and not base.is_symlink()
                and not archive.exists() and not archive.is_symlink(),
                "unrecorded Open Terminal recovery scope")
        return None  # Older snapshots keep their exact validation result.
    require(isinstance(record, dict) and record.get("recipe") in (ot_spec(), ot_spec(True)),
            "invalid Open Terminal recovery recipe")
    admin_qemu = record["recipe"] == ot_spec(True)
    if admin_qemu:
        image_rows = [r for r in manifest["files"] if r["path"] == OT_QEMU_ARCHIVE.as_posix()]
        require(len(image_rows) == 1 and image_rows[0]["mode"] == "0o600",
                "Open Terminal QEMU archive absent or invalid mode")
        reva_validate_image(archive, expected_image=OT_QEMU_IMAGE)
    else:
        require(not archive.exists() and not archive.is_symlink(),
                "unrecorded Open Terminal QEMU image archive")
    dirs = record.get("directories")
    require(isinstance(dirs, dict) and len(dirs) <= 2*(OT_MAX_ENTRIES+1),
            "invalid Open Terminal directory manifest")
    # The existing archive format contains regular files only. Recreate empty
    # directories in the private recovery tree; original modes are metadata.
    for rel, mode in sorted(dirs.items()):
        path = PurePosixPath(rel)
        require(not path.is_absolute() and ".." not in path.parts and path.as_posix() == rel
                and bool(path.parts) and path.parts[0] in {r[0] for r in OT_ROLES}
                and (len(path.parts) == 1 or path.parts[1] == "workspace")
                and re.fullmatch(r"0o[0-7]{1,4}", mode) is not None
                and 0 <= int(mode, 8) <= 0o7777, "unsafe Open Terminal directory metadata")
        target = base / path
        require(not target.is_symlink(), "unsafe Open Terminal recovery directory")
        target.mkdir(parents=True, exist_ok=True)
    for role, _, _, _ in OT_ROLES:
        require(dirs.get(role) == dirs.get(role+"/workspace") == "0o700",
                "invalid private Open Terminal directory mode")
    files, found_dirs, counts = ot_inventory(tree / "rootfs")
    require(set(found_dirs) == set(dirs) and bool(files), "Open Terminal recovery directory set mismatch")
    rows = {r["path"]:r for r in manifest["files"]}
    require(all(p.relative_to(tree).as_posix() in rows for p in files),
            "Open Terminal files missing from manifest")
    def cfg(key):
        row = web.execute("select value from config where key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None
    machines = cfg("machines.connections")
    require(isinstance(machines,list) and len(machines)==2, "Open Terminal native machine count mismatch")
    group = web.execute('select id from "group" where name=?', ("Warsztat",)).fetchall()
    require(len(group)==1, "Open Terminal recovery group missing")
    keys = []
    for role, _, port, machine in OT_ROLES:
        env = base / role / "terminal.env"
        require(rows[env.relative_to(tree).as_posix()]["mode"] == "0o600", "invalid Open Terminal recovery env mode")
        # Read the key only to compare inside this private validation process.
        lines = env.read_text().splitlines()
        require(len(lines)==1 and lines[0].startswith("OPEN_TERMINAL_API_KEY="),
                "invalid Open Terminal recovery environment")
        key = lines[0].partition("=")[2]
        require(len(key)>=48, "invalid Open Terminal recovery key")
        keys.append(key)
        grants = [] if role=="admin" else [{"principal_type":"group","principal_id":group[0][0],"permission":"read"}]
        matching = [m for m in machines if m.get("id")==machine]
        require(len(matching)==1, "Open Terminal recovery machine absent")
        m=matching[0]
        expected={"id":machine,"name":"Open Terminal - "+("Administrator" if role=="admin" else "Warsztat"),
                  "enabled":True,"url":f"http://127.0.0.1:{port}","path":"/openapi.json",
                  "auth_type":"bearer","forward_cookies":False,"server_type":"terminal",
                  "config":{"chat_uploads":"filesystem","working_directory_context":True,
                            "user_shell_tools":"auto","access_grants":grants}}
        require({k:v for k,v in m.items() if k!="key"}==expected,
                "Open Terminal native configuration or ACL mismatch")
        require(hmac.compare_digest(str(m.get("key") or ""),key), "Open Terminal credential pair mismatch")
    require(not hmac.compare_digest(*keys), "Open Terminal keys are not distinct")
    require(cfg("code_interpreter.enable") is False and cfg("code_execution.enable") is False,
            "unexpected legacy interpreter configuration")
    return {"status":"PASS","recipe_validated":True,"image":OT_IMAGE,
            **({"admin_image": OT_QEMU_IMAGE, "admin_image_archive_validated": True}
               if admin_qemu else {}),
            "credential_pairs_match":True,"distinct_keys":True,"native_acl_validated":True,
            "workspace":counts,"workspace_backup_max_bytes_each":OT_MAX_BYTES,
            "workspace_max_entries_each":OT_MAX_ENTRIES,"recovery_restart_policy":"unless-stopped",
            "environment_in_encrypted_bundle":True}



def reva_spec():
    mounts = [("runtime", "/runtime", False), ("private/api-key", "/run/secrets/reva-api-key", False),
              ("workspace", "/work", True), ("state", "/home/node", True)]
    cmd = ["docker", "run", "-d", "--pull=never", "--name", REVA_NAME,
           "--label", "ai-platform.scope=P7.GHIDRA.4.1", "--restart", "unless-stopped",
           "--init", "--cpus", "2", "--memory", "4g", "--memory-swap", "4g",
           "--pids-limit", "256", "--user", "1000:1000", "--read-only",
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
           "--network", REVA_NETWORK, "--ip", "172.30.251.2",
           "--tmpfs", "/tmp:rw,nosuid,nodev,size=1073741824,mode=1777",
           "--log-driver", "json-file", "--log-opt", "max-size=5m", "--log-opt", "max-file=2",
           "--ipc", "private", "--shm-size", "64m",
           "--workdir", "/work", "--entrypoint", "python3", "-e", "JAVA_TOOL_OPTIONS=-Xmx2g"]
    for source, target, rw in mounts:
        cmd += ["--mount", f"type=bind,source={REVA_ROOT/source},target={target}" + ("" if rw else ",readonly")]
    return {"image": REVA_IMAGE, "image_archive": "recovery/image.tar",
            "network_create": ["docker", "network", "create", "--driver", "bridge", "--internal",
                               "--ipv6=false", "--subnet", "172.30.251.0/29", "--gateway", "172.30.251.1",
                               "--opt", "com.docker.network.bridge.name=br-reva-p731", REVA_NETWORK],
            "docker_run": cmd + [REVA_IMAGE, "-B", "/runtime/start-reva.py"],
            "restart_policy": "unless-stopped", "recreate_empty_state": True,
            "workspace_backup_max_bytes": REVA_MAX_BYTES, "max_entries": REVA_MAX_ENTRIES}


def reva_inventory(rootfs):
    """Only accepted synthetic workspace, runtime and private input; no logs/cache."""
    base = rootfs / REVA_ROOT.relative_to("/")
    if not base.exists() and not base.is_symlink():
        return [], {}, 0
    live = rootfs == Path("/")
    require(base.is_dir() and not base.is_symlink(), "unsafe ReVa root")
    allowed = {"runtime", "private", "workspace"} | ({"state", "evidence"} if live else {"recovery"})
    require({p.name for p in base.iterdir()} <= allowed, "unclassified ReVa state")
    for name in ("runtime", "private", "workspace"):
        require(stat.S_ISDIR((base/name).lstat().st_mode), "unsafe ReVa source directory")
    if live:
        require(base.lstat().st_uid == os.getuid() and stat.S_IMODE(base.lstat().st_mode) == 0o700,
                "unsafe ReVa root permissions")
    else:
        require(stat.S_ISDIR((base/"recovery").lstat().st_mode)
                and {p.name for p in (base/"recovery").iterdir()} == {"image.tar"},
                "unexpected ReVa recovery image scope")
    require({p.name for p in (base/"private").iterdir()} == {"api-key"}, "unexpected ReVa private scope")
    project = base / "workspace/project"
    require(stat.S_ISDIR(project.lstat().st_mode) and {p.name for p in (base/"workspace").iterdir()} == {"project"}
            and (project/"ReVaTriCoreProbe.gpr").is_file()
            and (project/"ReVaTriCoreProbe.rep").is_dir(), "ReVa synthetic project missing")
    require(not any(p.name.endswith((".lock", ".lock~")) for p in project.rglob("*")),
            "ReVa workspace not cleanly closed")
    for rel in ("runtime/start-reva.py", "runtime/image.lock", "runtime/reva.properties"):
        require((base/rel).is_file(), "ReVa runtime missing")
    if live:
        for name in ("runtime", "private", "workspace", "state"):
            st = (base/name).lstat()
            require(stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid()
                    and stat.S_IMODE(st.st_mode) == 0o700, "unsafe ReVa private directory")
    dirs, files, total = {}, [], 0
    for name in ("runtime", "workspace", "private"):
        top = base/name
        require(top.is_dir() and not top.is_symlink(), "unsafe ReVa source directory")
        dev = top.lstat().st_dev
        for current, subdirs, names in os.walk(top, followlinks=False, onerror=lambda e: (_ for _ in ()).throw(e)):
            d = Path(current)
            for x in [d] + [d/n for n in subdirs]:
                st = x.lstat()
                require(stat.S_ISDIR(st.st_mode) and st.st_dev == dev, "ReVa link or mount refused")
                if live:
                    require(st.st_uid == os.getuid(), "ReVa directory owner mismatch")
            dirs[d.relative_to(base).as_posix()] = oct(stat.S_IMODE(d.lstat().st_mode))
            for n in names:
                f = d/n
                st = regular(f)
                require(st.st_nlink == 1 and st.st_dev == dev, "ReVa hardlink or mount refused")
                if live:
                    require(st.st_uid == os.getuid(), "ReVa source owner mismatch")
                files.append(f)
                total += st.st_size
            require(len(files)+len(dirs) <= REVA_MAX_ENTRIES and total <= REVA_MAX_BYTES,
                    "ReVa backup admission bound exceeded")
    if live:
        require(stat.S_IMODE(regular(base/"private/api-key").st_mode) == 0o600, "unsafe ReVa private input mode")
    require((base/"runtime/image.lock").read_text().strip() == REVA_IMAGE, "ReVa image lock mismatch")
    return sorted(files), dict(sorted(dirs.items())), total


def reva_recipe():
    n = REVA_NAME
    h = ot_inspect(n, ".HostConfig")
    require(ot_inspect(n, ".Image") == REVA_IMAGE
            and h["RestartPolicy"]["Name"] == "unless-stopped"
            and h["NanoCpus"] == 2*10**9 and h["Memory"] == h["MemorySwap"] == 4*1024**3
            and h["PidsLimit"] == 256 and h["ShmSize"] == 64*1024**2
            and h["Init"] is True and h["ReadonlyRootfs"]
            and not h["Privileged"] and not h["Devices"] and not h["DeviceRequests"]
            and not h["CapAdd"] and h["CapDrop"] == ["ALL"]
            and h["SecurityOpt"] == ["no-new-privileges:true"] and not h["PortBindings"]
            and not h["PidMode"] and h["IpcMode"] == "private"
            and h["NetworkMode"] == REVA_NETWORK
            and h["Tmpfs"] == {"/tmp":"rw,nosuid,nodev,size=1073741824,mode=1777"}
            and h["LogConfig"] == {"Type":"json-file","Config":{"max-size":"5m","max-file":"2"}}
            and ot_inspect(n, ".AppArmorProfile") == "docker-default"
            and ot_inspect(n, ".Config.User") == "1000:1000"
            and ot_inspect(n, ".Config.WorkingDir") == "/work"
            and ot_inspect(n, ".Config.Entrypoint") == ["python3"]
            and ot_inspect(n, ".Config.Cmd") == ["-B", "/runtime/start-reva.py"],
            "ReVa runtime differs from recovery recipe")
    mounts = ot_inspect(n, ".Mounts")
    expected = {(str(REVA_ROOT/a), b, rw) for a,b,rw in
                [("runtime","/runtime",False),("private/api-key","/run/secrets/reva-api-key",False),
                 ("workspace","/work",True),("state","/home/node",True)]}
    require(len(mounts) == 4 and all(m["Type"] == "bind" and m["Propagation"] == "rprivate" for m in mounts)
            and {(m["Source"],m["Destination"],m["RW"]) for m in mounts} == expected,
            "unexpected ReVa mounts")
    networks = ot_inspect(n, ".NetworkSettings.Networks")
    require(set(networks) == {REVA_NETWORK} and
            (networks[REVA_NETWORK].get("IPAMConfig") or {}).get("IPv4Address") == "172.30.251.2",
            "ReVa static address mismatch")
    fields = {"driver":".Driver","ipv6":".EnableIPv6","internal":".Internal",
              "ipam":".IPAM.Config","options":".Options","containers":".Containers"}
    fmt = "{" + ",".join(json.dumps(k)+":{{json "+v+"}}" for k,v in fields.items()) + "}"
    net = json.loads(subprocess.check_output(["docker","network","inspect","--format",fmt,REVA_NETWORK],
                                              text=True, timeout=15))
    require(net["driver"] == "bridge" and not net["ipv6"] and net["internal"]
            and net["options"] == {"com.docker.network.bridge.name":"br-reva-p731"}
            and len(net["ipam"]) == 1 and net["ipam"][0]["Subnet"] == "172.30.251.0/29"
            and net["ipam"][0]["Gateway"] == "172.30.251.1"
            and all(c["Name"] == n for c in (net["containers"] or {}).values()), "ReVa network mismatch")
    fmt = '{{range .Config.Env}}{{ $p := split . "=" }}{{if eq (index $p 0) "JAVA_TOOL_OPTIONS"}}{{println .}}{{end}}{{end}}'
    require(subprocess.check_output(["docker","inspect","--format",fmt,n], text=True, timeout=15).strip()
            == "JAVA_TOOL_OPTIONS=-Xmx2g", "ReVa Java memory mismatch")
    return reva_spec()


def reva_image_path(tree):
    return tree/"rootfs"/REVA_ROOT.relative_to("/")/"recovery/image.tar"


def reva_save_image(tree):
    if not REVA_ROOT.exists() and not REVA_ROOT.is_symlink():
        return
    reva_recipe()
    ot_idle_gate()
    size = int(subprocess.check_output(["docker","image","inspect","--format","{{.Size}}",REVA_IMAGE],
                                        text=True, timeout=15))
    require(shutil.disk_usage(RAM_ROOT).free > 3*size+64*1024**2, "insufficient private ReVa image staging space")
    path = reva_image_path(tree)
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["docker","image","save","--output",str(path),REVA_IMAGE],
                   check=True, stdout=subprocess.DEVNULL, timeout=180)
    os.chmod(path,0o600)


def reva_validate_image(path, *, expected_image=None):
    """Validate an exact saved Docker image without loading or running it."""
    expected_image = REVA_IMAGE if expected_image is None else expected_image
    regular(path)
    with tarfile.open(path, "r:") as archive:
        members = archive.getmembers()
        names = {m.name for m in members}
        require(len(names) == len(members) and all(
            not PurePosixPath(m.name).is_absolute() and ".." not in PurePosixPath(m.name).parts
            and (m.isfile() or m.isdir()) for m in members), "unsafe ReVa image archive")
        def small_json(name):
            m = archive.getmember(name)
            require(m.isfile() and m.size <= 1024**2, "invalid ReVa image metadata")
            with archive.extractfile(m) as f:
                return f.read()
        # Docker 29 containerd image store uses the OCI manifest digest as ID,
        # not the config digest used by the classic image store.
        require(json.loads(small_json("oci-layout")) == {"imageLayoutVersion":"1.0.0"},
                "unsupported ReVa OCI layout")
        index = json.loads(small_json("index.json"))
        descriptors = index.get("manifests")
        require(index.get("schemaVersion")==2 and isinstance(descriptors,list) and len(descriptors)==1
                and descriptors[0].get("digest")==expected_image
                and descriptors[0].get("mediaType")=="application/vnd.oci.image.manifest.v1+json",
                "ReVa OCI image ID mismatch")
        def verify_blob(descriptor, metadata=False):
            digest=descriptor.get("digest")
            require(isinstance(digest,str) and re.fullmatch(r"sha256:[a-f0-9]{64}",digest),
                    "invalid ReVa OCI digest")
            name="blobs/sha256/"+digest.split(":",1)[1]
            m=archive.getmember(name)
            require(m.isfile() and m.size==descriptor.get("size") and m.size>0,
                    "invalid ReVa OCI blob size")
            if metadata:
                raw=small_json(name)
                actual=hashlib.sha256(raw).hexdigest()
            else:
                with archive.extractfile(m) as f:
                    actual=hashlib.file_digest(f,"sha256").hexdigest()
                raw=None
            require("sha256:"+actual==digest,"ReVa OCI blob digest mismatch")
            return name,raw
        _, raw=verify_blob(descriptors[0],metadata=True)
        oci=json.loads(raw)
        require(oci.get("schemaVersion")==2,"invalid ReVa OCI manifest")
        config_name,config=verify_blob(oci["config"],metadata=True)
        layers=oci["layers"]
        require(bool(layers) and len(layers)==len(json.loads(config)["rootfs"]["diff_ids"]),
                "ReVa image layer count mismatch")
        layer_names=[verify_blob(layer)[0] for layer in layers]
        manifest=json.loads(small_json("manifest.json"))
        require(isinstance(manifest,list) and len(manifest)==1
                and manifest[0]["Config"]==config_name and manifest[0]["Layers"]==layer_names,
                "ReVa Docker archive and OCI manifest disagree")


@contextmanager
def reva_quiesced():
    if not REVA_ROOT.exists() and not REVA_ROOT.is_symlink():
        yield
        return
    reva_recipe()
    ot_idle_gate()
    running = ot_inspect(REVA_NAME, ".State.Running")
    try:
        if running:
            subprocess.run(["docker","stop","--timeout","30",REVA_NAME], check=True,
                           stdout=subprocess.DEVNULL, timeout=45)
        require(not ot_inspect(REVA_NAME, ".State.Running")
                and ot_inspect(REVA_NAME, ".State.ExitCode") == 0
                and not ot_inspect(REVA_NAME, ".State.OOMKilled"), "ReVa clean stop not confirmed")
        reva_inventory(Path("/"))
        yield
    finally:
        if running:
            if not ot_inspect(REVA_NAME, ".State.Running"):
                subprocess.run(["docker","start",REVA_NAME], check=True, stdout=subprocess.DEVNULL, timeout=30)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for attempt in range(30):
                try:
                    opener.open(REVA_URL, timeout=2).close()
                except urllib.error.HTTPError as e:
                    if e.code == 401:
                        break
                except OSError:
                    pass
                if attempt == 29:
                    raise RuntimeError("ReVa restart readiness gate failed")
                time.sleep(1)


def validate_reva(tree, manifest, web):
    # Old snapshots must retain their exact prior validation semantics.
    if "reva_integration" not in manifest:
        return None
    rootfs = tree/"rootfs"
    base = rootfs/REVA_ROOT.relative_to("/")
    record = manifest["reva_integration"]
    matches = web.execute("select j.value from config c, json_each(c.value) j "
                          "where c.key='tool_server.connections' and json_extract(j.value,'$.info.id')='reva-ghidra'").fetchall()
    if record is None:
        require(not matches and not base.exists(), "unrecorded ReVa recovery scope")
        return None
    require(len(matches)==1 and record["recipe"] == reva_spec(), "ReVa recovery recipe or connector mismatch")
    dirs = record["directories"]
    require(isinstance(dirs,dict) and len(dirs) <= REVA_MAX_ENTRIES, "invalid ReVa directory manifest")
    for rel,mode in sorted(dirs.items()):
        p = PurePosixPath(rel)
        require(not p.is_absolute() and ".." not in p.parts and p.as_posix()==rel and p.parts
                and p.parts[0] in {"runtime","private","workspace"}
                and re.fullmatch(r"0o[0-7]{1,4}",mode), "unsafe ReVa recovery directory")
        (base/p).mkdir(parents=True,exist_ok=True)
    require(all(dirs.get(n)=="0o700" for n in ("runtime","private","workspace")), "invalid ReVa recovery directory modes")
    files, found, total = reva_inventory(rootfs)
    require(set(found)==set(dirs), "ReVa recovery directory mismatch")
    rows = {r["path"]:r for r in manifest["files"]}
    image = reva_image_path(tree)
    require(all(f.relative_to(tree).as_posix() in rows for f in files+[image]), "ReVa recovery files incomplete")
    key_path = base/"private/api-key"
    require(rows[key_path.relative_to(tree).as_posix()]["mode"] == "0o600", "ReVa private recovery mode")
    c = json.loads(matches[0][0])
    cfg = c.get("config") or {}
    filters = cfg.get("function_name_filter_list")
    if isinstance(filters,str):
        filters = [x.strip() for x in filters.split(",")]
    require(c.get("type") == "mcp" and c.get("url") == REVA_URL and c.get("auth_type") == "none"
            and not c.get("forward_cookies") and not c.get("key")
            and cfg.get("enable") is True and cfg.get("access_grants") == []
            and isinstance(filters,list) and len(filters)==6 and set(filters)==REVA_TOOLS,
            "ReVa native connector ACL/filter mismatch")
    # Compare only within the private encrypted snapshot/restore; never report values.
    headers = c.get("headers")
    require(isinstance(headers,dict) and len(headers)==1, "ReVa connector header mismatch")
    name,value = next(iter(headers.items()))
    key = key_path.read_text().strip()
    require(name.lower()=="x-api-key" and isinstance(value,str) and re.fullmatch(r"[a-f0-9]{64}",key)
            and hmac.compare_digest(key,value), "ReVa private credential pair mismatch")
    reva_validate_image(image)
    return {"status":"PASS", "image":REVA_IMAGE, "image_archive_validated":True,
            "recipe_validated":True, "native_acl_validated":True, "credential_pair_matches":True,
            "workspace_and_runtime_files":len(files), "durable_bytes_excluding_image":total,
            "directory_count":len(dirs), "restart_policy":"unless-stopped", "state_recreated_empty":True}


def sources() -> list[Path]:
    files = [ROOT / f for f in (*FIXED, *DBS)]
    for name in REQUIRED_TREES:
        files += walk(ROOT / name)
    require((ROOT / "context-gauge-v2/frontend").is_dir(), "active frontend missing")
    files.append(UNIT)
    dropins = UNIT.parent / (UNIT.name + ".d")
    if dropins.exists():
        files += walk(dropins)
    # Include any rotated native audit logs. Fail closed on new unclassified
    # top-level durable sources instead of silently leaving them out.
    allowed = {"uploads", "vector_db", "cache", "webui.db", "webui.db-wal", "webui.db-shm", "webui.db-journal", "audit.log"}
    for p in (ROOT / "data").iterdir():
        if p.name.startswith("audit.") and p.name.endswith(".zip"):
            regular(p)
            files.append(p)
        else:
            require(p.name in allowed, "unclassified WebUI data entry")
    for p in files:
        regular(p)
    for name in ("config/service.env", "runtime/.webui_secret_key", "data/webui.db", "data/audit.log"):
        st = regular(ROOT / name)
        require(stat.S_IMODE(st.st_mode) == 0o600 and st.st_uid == os.getuid(),
                "unsafe WebUI private source permissions")
    return sorted(set(files + magazyn_sources(Path("/")) + degoog_sources(Path("/")) + ot_inventory(Path("/"))[0] + reva_inventory(Path("/"))[0]))


def fingerprint(paths: list[Path]) -> dict[str, tuple[int, ...]]:
    result = {}
    for p in paths:
        s = regular(p)
        if p in [ROOT / n for n in DBS]:
            result[str(p)] = (s.st_dev, s.st_ino)
        else:
            result[str(p)] = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
    return result


def sqlite_copy(src: sqlite3.Connection, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    from contextlib import closing
    with closing(sqlite3.connect(dest, timeout=5)) as dst:
        deadline = time.monotonic() + 60
        def progress(status, remaining, total):
            if time.monotonic() > deadline:
                raise SnapshotChanged("SQLite snapshot timeout")
        src.backup(dst, pages=256, progress=progress, sleep=0.05)
        dst.execute("PRAGMA journal_mode=DELETE")
        require(dst.execute("PRAGMA quick_check").fetchone()[0] == "ok", "SQLite source copy integrity")
    os.chmod(dest, 0o600)


def selected_env(file: Path) -> dict[str, str]:
    # Only return approved non-secret values, never expose other entries.
    keys = {"DATA_DIR", "VECTOR_DB", "STORAGE_PROVIDER", "DATABASE_URL", "CHROMA_HTTP_HOST",
            "ENABLE_ADMIN_CHAT_ACCESS", "ENABLE_ADMIN_EXPORT", "AUDIT_LOG_LEVEL", "WEBUI_SECRET_KEY",
            "WEBUI_JWT_SECRET_KEY", "AUDIT_LOGS_FILE_PATH"}
    result = {}
    for line in file.read_text().splitlines():
        if line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in keys:
            require(key not in result, "duplicate WebUI configuration key")
            result[key] = value.strip().strip('"').strip("'")
    require(result.get("DATA_DIR") == str(ROOT / "data") and result.get("VECTOR_DB") == "chroma",
            "unsupported WebUI backend; extend backup scope before proceeding")
    require(result.get("STORAGE_PROVIDER", "local") == "local" and not result.get("DATABASE_URL")
            and not result.get("CHROMA_HTTP_HOST"), "external WebUI storage/backend not covered")
    require(not result.get("AUDIT_LOGS_FILE_PATH") or result["AUDIT_LOGS_FILE_PATH"] == str(ROOT / "data/audit.log"),
            "external WebUI audit path not covered")
    return {k: result.get(k) for k in ("ENABLE_ADMIN_CHAT_ACCESS", "ENABLE_ADMIN_EXPORT", "AUDIT_LOG_LEVEL")}


def capture(tree: Path) -> dict:
    reva_save_image(tree)
    ot_save_admin_image(tree)
    with ot_quiesced(), reva_quiesced():
        return capture_quiesced(tree)


def capture_quiesced(tree: Path) -> dict:
    paths = sources()
    recipe = degoog_recipe() if DEGOOG_ENV in paths else None
    ot_files, ot_dirs, ot_counts = ot_inventory(Path("/"))
    ot = {"recipe": ot_recipe(), "directories": ot_dirs} if ot_files else None
    require((tree / OT_QEMU_ARCHIVE).is_file() == bool(ot and ot["recipe"] == ot_spec(True)),
            "Open Terminal QEMU image archive/recipe mismatch during capture")
    reva_files, reva_dirs, reva_bytes = reva_inventory(Path("/"))
    reva = {"recipe": reva_spec(), "directories": reva_dirs} if reva_files else None
    versions = fingerprint(paths)
    need = sum(p.stat().st_size for p in paths)
    require(shutil.disk_usage(RAM_ROOT).free > need * 2 + 64 * 1024**2, "insufficient private staging space")
    with ExitStack() as stack:
        connections = {}
        for name in DBS:
            c = sqlite3.connect(f"file:{ROOT / name}?mode=ro", uri=True, timeout=5)
            stack.callback(c.close)
            connections[ROOT / name] = (c, c.execute("PRAGMA data_version").fetchone()[0])
        for p in paths:
            rel = p.relative_to(Path("/"))
            target = tree / "rootfs" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if p in connections:
                sqlite_copy(connections[p][0], target)
            else:
                shutil.copy2(p, target, follow_symlinks=False)
        if sources() != paths or fingerprint(paths) != versions or (recipe is not None and degoog_recipe() != recipe):
            raise SnapshotChanged("durable file set changed during capture")
        if ot is not None:
            current_files, current_dirs, current_counts = ot_inventory(Path("/"))
            if current_files != ot_files or current_dirs != ot_dirs or current_counts != ot_counts or ot_recipe() != ot["recipe"]:
                raise SnapshotChanged("Open Terminal workspace changed during capture")
            require(all(not ot_inspect("ai-open-terminal-"+r, ".State.Running") for r,_,_,_ in OT_ROLES),
                    "Open Terminal restarted during capture")
        if reva is not None:
            require(not ot_inspect(REVA_NAME, ".State.Running"), "ReVa restarted during capture")
            if reva_inventory(Path("/")) != (reva_files, reva_dirs, reva_bytes):
                raise SnapshotChanged("ReVa workspace changed during capture")
        for c, version in connections.values():
            if c.execute("PRAGMA data_version").fetchone()[0] != version:
                raise SnapshotChanged("SQLite source changed during capture")
    # Record installed package versions, not package-index credentials or URLs.
    packages = subprocess.check_output(
        [str(PYTHON), "-I", "-B", "-c",
         "import importlib.metadata as m,json;print(json.dumps({d.metadata['Name']:d.version for d in m.distributions()},sort_keys=True))"],
        text=True, timeout=30, env=native_env(),
    )
    versions = json.loads(packages)
    require("open-webui" in {k.lower() for k in versions}, "Open WebUI version missing")
    (tree / "packages.json").write_text(json.dumps(versions, sort_keys=True) + "\n")
    items = []
    for f in sorted(tree.rglob("*")):
        if f.is_file():
            st = regular(f)
            items.append({"path": f.relative_to(tree).as_posix(), "bytes": st.st_size,
                          "sha256": file_sha256(f), "mode": oct(stat.S_IMODE(st.st_mode))})
    manifest = {"schema": 1, "created_at": datetime.now(timezone.utc).isoformat(),
                "webui_root": str(ROOT), "files": items,
                "magazyn_integration": MAG_VERIFIER in paths, "degoog_integration": recipe,
                "open_terminal_integration": ot, "reva_integration": reva}
    (tree / "recovery.json").write_text(json.dumps(manifest, sort_keys=True) + "\n")
    return manifest


def checked_rel(name: str) -> Path:
    p = PurePosixPath(name)
    require(not p.is_absolute() and ".." not in p.parts and name == p.as_posix()
            and (name in {"recovery.json", "packages.json"} or name.startswith("rootfs/")),
            "unsafe WebUI recovery path")
    return Path(*p.parts)


def validate_magazyn(tree: Path, manifest: dict, web: sqlite3.Connection) -> dict | None:
    # Old bundles retain their original validation result. Only new captures
    # declare this scope; never represent a legacy bundle as covering it.
    if "magazyn_integration" not in manifest:
        return None
    rootfs = tree / "rootfs"
    files = magazyn_sources(rootfs)
    rows = web.execute(
        "select j.key, json_remove(j.value, '$.key') from config c, json_each(c.value) j "
        "where c.key='tool_server.connections' and json_extract(j.value,'$.info.id')=?",
        (MAG_ID,),
    ).fetchall()
    require(bool(files) == manifest["magazyn_integration"] == bool(rows),
            "Magazyn connection/recovery files inconsistent")
    if not files:
        return None
    require(len(rows) == 1, "duplicate Magazyn connection")
    index, safe_connection = rows[0]
    c = json.loads(safe_connection)
    require(c.get("auth_type") == "bearer" and c.get("url") == "http://127.0.0.1:18765"
            and not c.get("forward_cookies") and not c.get("headers"),
            "unexpected Magazyn connection auth")
    file_rows = {r["path"]: r for r in manifest["files"]}
    require(all(p.relative_to(tree).as_posix() in file_rows for p in files),
            "Magazyn recovery file set incomplete")
    vpath = rootfs / MAG_VERIFIER.relative_to("/")
    require(file_rows[vpath.relative_to(tree).as_posix()]["mode"] == "0o600",
            "unsafe Magazyn verifier recovery mode")
    raw = vpath.read_bytes()
    require(re.fullmatch(rb"MAGAZYN_OPENWEBUI_READ_TOKEN_SHA256=[0-9a-f]{64}\n", raw) is not None,
            "invalid Magazyn verifier format")
    verifier = raw.split(b"=", 1)[1].strip()
    # Check the credential pair only within the private snapshot/recovery
    # process. Neither the credential nor its verifier enters the report.
    def matches(value):
        return int(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
                   and hmac.compare_digest(hashlib.sha256(value.encode("ascii")).hexdigest().encode(), verifier))
    web.create_function("stage_k_magazyn_pair_matches", 1, matches)
    try:
        ok = web.execute(
            "select stage_k_magazyn_pair_matches(json_extract(j.value,'$.key')) "
            "from config c, json_each(c.value) j where c.key='tool_server.connections' and j.key=?",
            (index,),
        ).fetchone()[0]
        require(ok == 1, "Magazyn credential pair mismatch")
    finally:
        web.create_function("stage_k_magazyn_pair_matches", 1, None)
    # This digest explicitly omits the Magazyn key. No credential values are
    # returned in source_validation or in the hardware recovery evidence.
    safe = json.loads(web.execute("select json_remove(value, ?) from config where key='tool_server.connections'",
                                 (f'$[{index}].key',)).fetchone()[0])
    # Preserve the legacy field name and omit ReVa custom headers for new captures.
    if manifest.get("reva_integration") is not None:
        for connection in safe:
            if (connection.get("info") or {}).get("id") == "reva-ghidra":
                connection.pop("headers", None)
    digest = hashlib.sha256(json.dumps(safe, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    release = rootfs / (MAG_ROOT / "releases").relative_to("/")
    return {"status": "PASS", "credential_pair_matches": True, "connector_config_sha256_without_magazyn_key": digest,
            "files": len(files), "release_files": sum(p.is_relative_to(release) for p in files)}


def validate_tree(tree: Path, *, native_chroma: bool = True) -> dict:
    manifest = json.loads((tree / "recovery.json").read_text())
    require(manifest["schema"] == 1 and manifest["webui_root"] == str(ROOT), "unsupported WebUI recovery manifest")
    rows = manifest["files"]
    require(len({r["path"] for r in rows}) == len(rows), "duplicate recovery path")
    actual = {f.relative_to(tree).as_posix() for f in tree.rglob("*") if f.is_file()} - {"recovery.json"}
    require(actual == {r["path"] for r in rows}, "restored WebUI file set mismatch")
    for r in rows:
        path = tree / checked_rel(r["path"])
        require(regular(path).st_size == r["bytes"] and file_sha256(path) == r["sha256"],
                "restored WebUI file digest mismatch")
    restored = tree / "rootfs" / ROOT.relative_to("/")
    for rel in (*FIXED, *DBS):
        require((restored / rel).is_file(), "required WebUI recovery file missing")
    require((tree / "rootfs" / UNIT.relative_to("/")).is_file(), "WebUI service unit missing")
    require((restored / "context-gauge-v2/frontend/index.html").is_file(), "frontend recovery incomplete")
    flags = selected_env(restored / "config/service.env")
    pkg = json.loads((tree / "packages.json").read_text())
    ver = {k.lower(): v for k, v in pkg.items()}
    require(bool(ver.get("open-webui")) and bool(ver.get("chromadb")), "runtime versions missing")
    for name in ("config/service.env", "runtime/.webui_secret_key", "data/webui.db", "data/audit.log"):
        key = (Path("rootfs") / ROOT.relative_to("/") / name).as_posix()
        require(next(r for r in rows if r["path"] == key)["mode"] == "0o600", "private recovery mode invalid")
    with ExitStack() as stack:
        dbs = []
        for name in DBS:
            db = sqlite3.connect(f"file:{restored / name}?mode=ro", uri=True)
            stack.callback(db.close)
            require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "restored SQLite integrity failed")
            dbs.append(db)
        web, chroma = dbs
        magazyn = validate_magazyn(tree, manifest, web)
        degoog = validate_degoog(tree, manifest, web)
        ot = validate_ot(tree, manifest, web)
        reva = validate_reva(tree, manifest, web)
        roles = dict(web.execute("select role,count(*) from user group by role"))
        counts = {t: web.execute('select count(*) from "' + t + '"').fetchone()[0]
                  for t in ("chat", "chat_message", "group", "group_member", "access_grant", "model", "file")}
        uploads = 0
        indexed = 0
        for fid, path, data, meta in web.execute("select id,path,data,meta from file"):
            if path:
                p = Path(path)
                require(p.is_absolute() and p.is_relative_to(ROOT / "data/uploads")
                        and (tree / "rootfs" / p.relative_to("/")).is_file(), "restored upload missing or outside local store")
                uploads += 1
            md = json.loads(meta or "{}")
            coll = md.get("collection_name")
            if json.loads(data or "{}").get("status") == "completed" and coll == "file-" + fid:
                require(chroma.execute("select count(*) from collections where name=?", (coll,)).fetchone()[0] == 1,
                        "restored file vector collection missing")
                indexed += 1
        vectors = chroma.execute("select count(*) from embeddings").fetchone()[0]
        collections = chroma.execute("select count(*) from collections").fetchone()[0]
    smoke = None
    if native_chroma:
        installed_versions = json.loads(subprocess.check_output(
            [str(PYTHON), "-I", "-B", "-c",
             "import importlib.metadata as m,json;print(json.dumps({n:m.version(n) for n in ('open-webui','chromadb')}))"],
            text=True, timeout=20, env=native_env(),
        ))
        require(installed_versions == {n: ver[n] for n in ("open-webui", "chromadb")},
                "restore validation requires recorded WebUI/Chroma runtime versions")
        # Chroma may mutate its own recovery copy when replaying its journal.
        # Never open the production index or mutate the staged archive payload.
        with tempfile.TemporaryDirectory(prefix="stage-k-webui-chroma-", dir=RAM_ROOT) as tmp:
            scratch = Path(tmp) / "vector_db"
            shutil.copytree(restored / "data/vector_db", scratch)
            proc = subprocess.run([str(PYTHON), "-I", "-B", "-c", CHROMA_SMOKE, str(scratch)],
                                  capture_output=True, text=True, timeout=120, env=native_env())
            require(proc.returncode == 0, "native restored Chroma query failed")
            smoke = json.loads(proc.stdout.strip().splitlines()[-1])
            require(smoke["collections"] == collections and smoke["query_pass"] == smoke["nonempty_collections"],
                    "native restored Chroma collection/query mismatch")
    return {**({"magazyn_integration": magazyn} if magazyn is not None else {}),
            **({"degoog_integration": degoog} if degoog is not None else {}),
            **({"open_terminal_integration": ot} if ot is not None else {}),
            **({"reva_integration": reva} if reva is not None else {}),
            "status": "PASS", "file_count": len(rows), "source_bytes": sum(r["bytes"] for r in rows),
            "sqlite_integrity": {"webui": "ok", "chroma": "ok"}, "roles": roles,
            "table_counts": counts, "uploads": uploads, "indexed_uploads": indexed,
            "chroma_collections": collections, "chroma_sql_embeddings": vectors,
            "chroma_native": smoke, "webui_version": ver["open-webui"], "chroma_version": ver["chromadb"],
            "privacy_flags": flags}


def stream_encrypt(tree: Path, bundle: Path, recipients: Path) -> None:
    env = native_env()
    # No plaintext tar file. age receives gzip/tar bytes through stdin.
    with subprocess.Popen([str(AGE_DIR / "age"), "-R", str(recipients), "-o", str(bundle)],
                          stdin=subprocess.PIPE, env=env) as proc:
        try:
            require(proc.stdin is not None, "age stdin unavailable")
            with tarfile.open(fileobj=proc.stdin, mode="w|gz") as tar:
                for f in sorted(tree.rglob("*")):
                    if f.is_file():
                        regular(f)
                        tar.add(f, arcname=f.relative_to(tree).as_posix(), recursive=False)
            proc.stdin.close()
            require(proc.wait(timeout=180) == 0, "age encryption failed")
        except BaseException:
            proc.kill()
            proc.wait()
            raise


def make_bundle(directory: Path) -> dict:
    require(directory.is_dir() and not (directory / BUNDLE).exists(), "WebUI staging destination invalid")
    require(os.access(AGE_DIR / "age", os.X_OK) and os.access(AGE_DIR / "age-plugin-yubikey", os.X_OK),
            "Stage K age tools unavailable")
    encryption = yubikey_metadata(RECIPIENTS, require_active=True)
    # Freeze the validated public recipient file for this exact bundle.
    public = directory / PUBLIC
    shutil.copyfile(RECIPIENTS, public)
    require(yubikey_metadata(public, require_active=True) == encryption, "recipient policy changed")
    for attempt in range(3):
        try:
            with tempfile.TemporaryDirectory(prefix="stage-k-webui-", dir=RAM_ROOT) as tmp:
                tree = Path(tmp)
                capture(tree)
                validation = validate_tree(tree)
                stream_encrypt(tree, directory / BUNDLE, public)
            break
        except (SnapshotChanged, FileNotFoundError) as e:
            if attempt == 2:
                raise RuntimeError("WebUI changed during all capture attempts") from None
            require(not (directory / BUNDLE).exists(), "unexpected partial encrypted bundle")
            time.sleep(2)
    bundle = directory / BUNDLE
    meta = {"schema": 1, "encryption": {"format": "age", **encryption},
            "bundle": {"name": BUNDLE, "bytes": bundle.stat().st_size, "sha256": file_sha256(bundle)},
            "public_recipients": {"name": PUBLIC, "sha256": file_sha256(public)},
            "plaintext_written_to_nas": False, "plaintext_tar_created": False,
            "source_validation": validation, "external_decrypt_required": True}
    verify_bundle(directory, meta)
    return meta


def verify_bundle(directory: Path, meta: dict) -> dict:
    require(meta.get("schema") == 1 and meta.get("plaintext_written_to_nas") is False
            and meta.get("plaintext_tar_created") is False and meta.get("external_decrypt_required") is True,
            "invalid WebUI encrypted manifest")
    b = meta["bundle"]
    p = meta["public_recipients"]
    require(b["name"] == BUNDLE and p["name"] == PUBLIC, "unexpected WebUI backup filenames")
    bundle = directory / BUNDLE
    public = directory / PUBLIC
    require(regular(bundle).st_size == b["bytes"] and b["bytes"] > 0 and file_sha256(bundle) == b["sha256"],
            "WebUI encrypted bundle integrity mismatch")
    regular(public)
    require(file_sha256(public) == p["sha256"], "WebUI recipient file hash mismatch")
    require(meta["encryption"] == {"format": "age", **yubikey_metadata(public)}, "WebUI recipient policy mismatch")
    with bundle.open("rb") as f:
        require(f.readline(128) == b"age-encryption.org/v1\n", "invalid WebUI age header")
    require({x.name for x in directory.iterdir()} == {"config.tar.gz", BUNDLE, PUBLIC},
            "unexpected files in Platform snapshot with encrypted WebUI data")
    require(meta["source_validation"]["status"] == "PASS", "WebUI source validation absent")
    return {"status": "PASS", "ciphertext_verified": True, "bundle_sha256": b["sha256"],
            "bundle_bytes": b["bytes"], "external_decrypt_required": True,
            "source_validation": meta["source_validation"]}


def extract_stream(stream, tree: Path) -> None:
    seen = set()
    with tarfile.open(fileobj=stream, mode="r|gz") as tar:
        for member in tar:
            rel = checked_rel(member.name)
            require(member.isfile() and member.name not in seen, "unsafe/duplicate WebUI archive member")
            seen.add(member.name)
            path = tree / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as source, path.open("xb") as target:
                shutil.copyfileobj(source, target, 1024 * 1024)
            os.chmod(path, 0o600)


def restore_validate(directory: Path, meta: dict, identity: Path) -> dict:
    envelope = verify_bundle(directory, meta)
    require(shutil.disk_usage(RAM_ROOT).free > meta["source_validation"]["source_bytes"] * 2 + 64 * 1024**2,
            "insufficient private recovery space")
    with tempfile.TemporaryDirectory(prefix="stage-k-webui-restore-", dir=RAM_ROOT) as tmp:
        tree = Path(tmp)
        # Actual encrypted NAS bundle, not the pre-encryption source copy.
        # PIN is handled by the existing hardware plugin on the local terminal.
        with subprocess.Popen([str(AGE_DIR / "age"), "-d", "-i", str(identity), str(directory / BUNDLE)],
                              stdout=subprocess.PIPE, env=native_env()) as proc:
            try:
                require(proc.stdout is not None, "age stdout unavailable")
                extract_stream(proc.stdout, tree)
                # Consume the complete stream so age verifies authentication to EOF.
                while proc.stdout.read(1024 * 1024):
                    pass
                require(proc.wait(timeout=180) == 0, "age decryption failed")
            except BaseException:
                proc.kill()
                proc.wait()
                raise
        restored = validate_tree(tree)
        require(restored == meta["source_validation"], "restored WebUI validation differs from captured snapshot")
    return {"status": "PASS", "ciphertext_verified": envelope["ciphertext_verified"],
            "bundle_sha256": envelope["bundle_sha256"], "external_decrypt_completed": True,
            "restored": restored, "production_modified": False, "temporary_plaintext_removed": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform_manifest", type=Path)
    key = parser.add_mutually_exclusive_group(required=True)
    key.add_argument("--identity", type=Path)
    key.add_argument("--yubikey", action="store_true", help="read the existing slot 1 hardware identity")
    args = parser.parse_args()
    from k3_domains import load_verified_manifest, resolve_ref
    os.umask(0o077)
    m = load_verified_manifest(args.platform_manifest)
    require(m["domain"] == "PlatformConfig" and "open_webui" in m, "WebUI bundle absent")
    directory = resolve_ref(args.platform_manifest, m["snapshot"]["archive_path"]).parent
    if args.yubikey:
        with tempfile.TemporaryDirectory(prefix="stage-k-webui-identity-", dir=RAM_ROOT) as tmp:
            identity = Path(tmp) / "yubikey-identity.txt"
            with identity.open("xb") as f:
                # Read only; never generate or overwrite a hardware key.
                subprocess.run([str(AGE_DIR / "age-plugin-yubikey"), "--identity", "--slot", "1"],
                               stdout=f, check=True, env=native_env(), timeout=30)
            require(identity.stat().st_size > 0, "hardware identity unavailable")
            result = restore_validate(directory, m["open_webui"], identity)
    else:
        result = restore_validate(directory, m["open_webui"], args.identity)
    result["backup_id"] = m["backup_id"]
    result["manifest_sha256"] = file_sha256(args.platform_manifest / "manifest.json")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    evidence = EVIDENCE_ROOT / f"{m['backup_id']}-webui-{stamp}-{os.getpid()}"
    evidence.mkdir(parents=True, mode=0o700)
    result["evidence_dir"] = str(evidence)
    atomic_text(evidence / "result.json", json.dumps(result, indent=2, sort_keys=True) + "\n")
    atomic_text(evidence / "source-backup.txt", str(args.platform_manifest.resolve()) + "\n")
    atomic_text(evidence / "PASS", m["backup_id"] + "\n")
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
