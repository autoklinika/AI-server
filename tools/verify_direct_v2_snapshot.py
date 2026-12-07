"""Read-only verification of the dated DIRECT-V2 source snapshot."""
from pathlib import Path
import configparser
import hashlib
import json

root = Path(__file__).resolve().parents[1]
release = root / "deploy/direct-v2"
manifest = json.loads((release / "source-manifest.json").read_text())
assert manifest["schema_version"] == 1
rows = manifest["files"]
assert len({r["path"] for r in rows}) == len(rows)
for item in rows:
    file = (root / item["path"]).resolve()
    assert file.is_relative_to(root) and file.is_file()
    assert hashlib.sha256(file.read_bytes()).hexdigest() == item["sha256"], item["path"]
source = root / "src/ai_bridge"
expected = {r["path"] for r in rows if r["kind"] == "captured" and r["path"].startswith("src/ai_bridge/")}
actual = {str(f.relative_to(root)) for f in source.rglob("*")
          if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".pyc", ".pyo")}
assert actual == expected, sorted(actual ^ expected)
registry = json.loads((release / "models.json").read_text())
ini = configparser.ConfigParser(interpolation=None)
ini.read(release / "models.ini.example")
profiles = [p for model in registry["models"].values() for p in (model, *model.get("profiles", {}).values())]
assert len(profiles) == len({p["native_id"] for p in profiles})
assert set(ini.sections()) == {"*", *(p["native_id"] for p in profiles)}
for profile in profiles:
    assert ini[profile["native_id"]].getint("ctx-size") == profile["num_ctx"]
    assert ini[profile["native_id"]]["split-mode"] == "none"
assert ini["*"].getint("parallel") == 1
assert not (source / "providers/comfyui.py").exists()
assert not (source / "gateway/comfy_process.py").exists()
assert not (source / "providers/media_admission.py").exists()
print(f"DIRECT_V2_SNAPSHOT_PASS: {len(rows)} files, {len(actual)} active source files, {len(profiles)} profiles")
