#!/usr/bin/env bash
set -Eeuo pipefail

TARGET_ROOT="${1:-/mnt/AI_Platform}"
TIER="${2:-manual}"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
AGE_BIN="/srv/ai-data/tools/age/usr/bin/age"
AGE_PLUGIN_BIN="/srv/ai-data/tools/age/usr/bin/age-plugin-yubikey"
RECIPIENTS="${STAGE_K_AGE_RECIPIENTS:-/srv/ai-data/platform/recovery/stage-k/age-recipients.txt}"
RECIPIENT_HELPER="$SCRIPT_DIR/k3_recipients.py"
MARKER="$TARGET_ROOT/.ai-platform-backup-target.json"

fail() {
  echo "STAGE_K_K3_SECRETS_FAIL=$*" >&2
  exit 1
}

[[ $EUID -eq 0 ]] || fail "run with sudo"
[[ "$TIER" =~ ^(daily|weekly|manual)$ ]] || fail "invalid tier"
[[ -d "$TARGET_ROOT" ]] || fail "target root missing"
[[ "$(basename "$TARGET_ROOT")" == "AI_Platform" ]] || fail "target root must be AI_Platform"
[[ -f "$MARKER" ]] || fail "Stage K target marker missing"
[[ -x "$AGE_BIN" ]] || fail "age binary missing"
[[ -x "$AGE_PLUGIN_BIN" ]] || fail "age-plugin-yubikey binary missing"
[[ -f "$RECIPIENT_HELPER" ]] || fail "recipient policy helper missing"
[[ -s "$RECIPIENTS" ]] || fail "age recipients missing"

RECIPIENT_META_JSON=""
if ! RECIPIENT_META_JSON="$(python3 "$RECIPIENT_HELPER" validate-active "$RECIPIENTS" 2>&1)"; then
  fail "$RECIPIENT_META_JSON"
fi
export PATH="$(dirname "$AGE_BIN"):$PATH"

python3 - "$MARKER" <<'PY'
import json, sys
d=json.load(open(sys.argv[1]))
assert d.get("purpose")=="ai-platform-stage-k"
assert d.get("nas")=="GlobalNAS"
assert d.get("share")=="AI_Platform"
PY
# systemd automount can report both autofs and its backing CIFS layer.
FS_TYPES="$(findmnt -T "$TARGET_ROOT" -n -o FSTYPE)"
[[ "$FS_TYPES" == "cifs" || "$FS_TYPES" == $'autofs\ncifs' ]] || fail "target is not CIFS"


mapfile -t SOURCES <<'EOF'
etc/ai-bridge/ai-bridge.env
etc/ai-gateway/ai-gateway.env
etc/ai-gateway/direct-v2.env
etc/ai-platform/llama/native-api-key
srv/ai-data/hermes/.env
srv/ai-data/hermes/auth.json
etc/ai-platform/stage-k/globalnas.credentials
EOF

for rel in "${SOURCES[@]}"; do
  [[ -f "/$rel" ]] || fail "required secret missing: /$rel"
done
# These two files must stay private; never include them in config.tar.gz.
for rel in etc/ai-gateway/direct-v2.env etc/ai-platform/llama/native-api-key; do
  [[ ! -L "/$rel" && "$(stat -c '%u:%a' "/$rel")" == "0:600" ]] || fail "unsafe native secret permissions: /$rel"
done


if [[ -d /srv/ai-data/hermes/pairing ]]; then
  SOURCES+=("srv/ai-data/hermes/pairing")
fi

BACKUP_ID="$(date -u +%Y%m%dT%H%M%SZ)"
STAGING="$TARGET_ROOT/.incomplete/k3-secrets-$BACKUP_ID.$$"
FINAL="$TARGET_ROOT/Platform/secrets/$TIER/$BACKUP_ID"
BUNDLE="$STAGING/secrets.tar.gz.age"
mkdir -p "$STAGING"
chmod 0700 "$STAGING"
[[ ! -e "$FINAL" ]] || fail "backup ID collision"
umask 077
echo "Encrypting secrets directly to age bundle..."
tar --numeric-owner -C / -czf - "${SOURCES[@]}" | \
  "$AGE_BIN" -R "$RECIPIENTS" -o "$BUNDLE"

[[ -s "$BUNDLE" ]] || fail "encrypted bundle is empty"
[[ "$(head -1 "$BUNDLE")" == "age-encryption.org/v1" ]] || fail "invalid age bundle header"

cp "$RECIPIENTS" "$STAGING/recipients.txt"
chmod 0600 "$STAGING/recipients.txt"

export STAGE_K_SECRET_BACKUP_ID="$BACKUP_ID"
export STAGE_K_SECRET_TIER="$TIER"
export STAGE_K_SECRET_BUNDLE="$BUNDLE"
export STAGE_K_SECRET_RECIPIENTS="$RECIPIENTS"
export STAGE_K_SECRET_RECIPIENT_META="$RECIPIENT_META_JSON"
export STAGE_K_SECRET_STAGING="$STAGING"
python3 - "${SOURCES[@]}" <<'PY'
import hashlib, json, os, pathlib, stat, sys
backup_id=os.environ["STAGE_K_SECRET_BACKUP_ID"]
tier=os.environ["STAGE_K_SECRET_TIER"]
bundle=pathlib.Path(os.environ["STAGE_K_SECRET_BUNDLE"])
recipients=pathlib.Path(os.environ["STAGE_K_SECRET_RECIPIENTS"])
staging=pathlib.Path(os.environ["STAGE_K_SECRET_STAGING"])
recipient_meta=json.loads(os.environ["STAGE_K_SECRET_RECIPIENT_META"])
sources=[pathlib.Path("/"+rel) for rel in sys.argv[1:]]

def sha256(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

entries=[]
for p in sources:
    st=p.stat()
    entries.append({
        "path": str(p),
        "type": "directory" if p.is_dir() else "file",
        "bytes": st.st_size if p.is_file() else None,
        "mode": oct(stat.S_IMODE(st.st_mode)),
    })
manifest={
    "manifest_schema_version": 3,
    "status": "COMPLETE",
    "domain": "PlatformSecrets",
    "backup_id": backup_id,
    "tier": tier,
    "encryption": {
        "format": "age",
        **recipient_meta,
        "private_key_stored_on_ai_server": False,
        "private_key_stored_on_nas": False,
    },
    "bundle": {
        "path": "secrets.tar.gz.age",
        "bytes": bundle.stat().st_size,
        "sha256": sha256(bundle),
    },
    "sources": entries,
    "plaintext_written_to_nas": False,
    "plaintext_temp_bundle_created": False,
}
text=json.dumps(manifest,indent=2,sort_keys=True)+"\n"
mp=staging/"manifest.json"
mp.write_text(text)
os.chmod(mp,0o600)
(staging/"manifest.sha256").write_text(
    sha256(mp)+"  manifest.json\n"
)
os.chmod(staging/"manifest.sha256",0o600)
(staging/"COMPLETE").write_text(backup_id+"\n")
os.chmod(staging/"COMPLETE",0o600)
PY
mkdir -p "$(dirname "$FINAL")"
mv "$STAGING" "$FINAL"

echo "STAGE_K_K3_SECRETS_PASS=1"
echo "BACKUP_ID=$BACKUP_ID"
echo "BUNDLE=$FINAL/secrets.tar.gz.age"
echo "MANIFEST=$FINAL/manifest.json"
