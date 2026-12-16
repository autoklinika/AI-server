#!/usr/bin/env python3
"""Fail-closed retention for Stage K automatic backup tiers."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil

from common import require

DEFAULT_ROOT = Path("/mnt/AI_Platform")
K2_DOMAINS = (
    ("Knowledge", "manifests"),
    ("WVC", "manifests"),
)
K3_DOMAINS = (
    ("ERS", "manifests"),
    ("Hermes", "manifests"),
    ("Platform", "manifests"),
)


def complete_ids(path: Path, tier: str) -> list[str]:
    root = path / tier
    if not root.is_dir():
        return []
    result: list[str] = []
    for item in root.iterdir():
        if not item.is_dir():
            continue
        manifest = item / "manifest.json"
        complete = item / "COMPLETE"
        if not manifest.is_file() or not complete.is_file():
            continue
        data = json.loads(manifest.read_text())
        require(data.get("status") == "COMPLETE", f"invalid manifest status: {item}")
        require(data.get("backup_id") == item.name, f"backup id/path mismatch: {item}")
        require(complete.read_text().strip() == item.name, f"COMPLETE mismatch: {item}")
        result.append(item.name)
    return sorted(result, reverse=True)


def remove_checked(path: Path, backup_id: str) -> None:
    if not path.exists():
        return
    require(path.is_dir(), f"retention target is not directory: {path}")
    shutil.rmtree(path)


def prune_k2(root: Path, tier: str, keep: int) -> list[str]:
    knowledge = root / "Knowledge" / "manifests"
    ids = complete_ids(knowledge, tier)
    expired = ids[keep:]
    for backup_id in expired:
        knowledge_manifest = json.loads(
            (knowledge / tier / backup_id / "manifest.json").read_text()
        )
        wvc_required = knowledge_manifest["postgres"].get("schema_version") != "0006_wvc_retired"
        pairs = K2_DOMAINS if wvc_required else K2_DOMAINS[:1]
        for domain, manifests in pairs:
            mdir = root / domain / manifests / tier / backup_id
            require(mdir.is_dir(), f"missing paired K2 manifest: {mdir}")
            require((mdir / "COMPLETE").read_text().strip() == backup_id,
                    f"paired K2 COMPLETE mismatch: {mdir}")
        dbdir = root / "_Shared" / "PostgreSQL" / "ai_bridge" / tier / backup_id
        require((dbdir / "ai_bridge.dump").is_file(),
                f"paired K2 PostgreSQL dump missing: {backup_id}")

        ers_required = any(
            str(name).startswith("ers_")
            for name in knowledge_manifest["postgres"]["table_counts"]
        )
        ers_case_store = (
            root / "ERS" / "case-store" / "manifests" / tier / backup_id
        )
        if ers_required:
            require(ers_case_store.is_dir(),
                    f"paired ERS Case Store manifest missing: {backup_id}")
        if ers_case_store.exists():
            require(ers_case_store.is_dir(),
                    f"ERS Case Store manifest target is not directory: {backup_id}")
            require((ers_case_store / "COMPLETE").read_text().strip() == backup_id,
                    f"ERS Case Store COMPLETE mismatch: {backup_id}")

        for domain, manifests in pairs:
            remove_checked(root / domain / manifests / tier / backup_id, backup_id)
        if ers_case_store.exists():
            remove_checked(ers_case_store, backup_id)
        remove_checked(dbdir, backup_id)
    return expired
def prune_k3(root: Path, tier: str, keep: int) -> list[str]:
    ers = root / "ERS" / "manifests"
    ids = complete_ids(ers, tier)
    expired = ids[keep:]
    for backup_id in expired:
        for domain, manifests in K3_DOMAINS:
            mdir = root / domain / manifests / tier / backup_id
            require(mdir.is_dir(), f"missing paired K3 manifest: {mdir}")
            require((mdir / "COMPLETE").read_text().strip() == backup_id,
                    f"paired K3 COMPLETE mismatch: {mdir}")

        pairs = (
            root / "ERS" / "snapshots" / tier / backup_id,
            root / "Hermes" / "snapshots" / tier / backup_id,
            root / "Platform" / "config" / "snapshots" / tier / backup_id,
        )
        for snapshot in pairs:
            require(snapshot.is_dir(), f"paired K3 snapshot missing: {snapshot}")

        for domain, manifests in K3_DOMAINS:
            remove_checked(root / domain / manifests / tier / backup_id, backup_id)
        for snapshot in pairs:
            remove_checked(snapshot, backup_id)
    return expired


def prune_adapters(root: Path, tier: str, keep: int) -> list[str]:
    manifests = root / "Adapters" / "manifests"
    ids = complete_ids(manifests, tier)
    expired = ids[keep:]
    for backup_id in expired:
        manifest_dir = manifests / tier / backup_id
        snapshot = root / "Adapters" / "snapshots" / tier / backup_id
        require(snapshot.is_dir(), f"paired adapter snapshot missing: {snapshot}")
        require((manifest_dir / "COMPLETE").read_text().strip() == backup_id,
                f"adapter COMPLETE mismatch: {backup_id}")
        remove_checked(manifest_dir, backup_id)
        remove_checked(snapshot, backup_id)
    return expired


def _unwritable_dirs(path: Path) -> list[Path]:
    """Inspect before deletion; never partially erase a known blocked tree."""
    blocked = []
    def onerror(exc: OSError) -> None:
        raise exc
    for current, dirs, files in os.walk(path, onerror=onerror, followlinks=False):
        if (dirs or files) and not os.access(current, os.W_OK | os.X_OK):
            blocked.append(Path(current))
    return blocked


def _prune_restore_evidence_root(root: Path, keep_weekly: int) -> tuple[list[str], list[str]]:
    if not root.is_dir():
        return [], []
    candidates: list[Path] = []
    for item in root.iterdir():
        if item.is_symlink() or not item.is_dir() or not (item / "PASS").is_file():
            continue
        source = item / "source-backup.txt"
        if not source.is_file():
            continue
        if "/weekly/" in source.read_text(errors="replace"):
            candidates.append(item)
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    removed, quarantined = [], []
    for item in candidates[keep_weekly:]:
        blocked = _unwritable_dirs(item)
        if blocked:
            # Only known legacy Qdrant root-owned test artifacts qualify.
            # Preserve the entire evidence directory, including PASS/manifest.
            storage = item / "qdrant-storage"
            require(root.name == "restore-validation" and storage.is_dir()
                    and not storage.is_symlink()
                    and all(p.is_relative_to(storage) and p.stat().st_uid == 0
                            for p in blocked),
                    f"unexpected evidence permissions: {item}")
            quarantine = root.parent / "retention-quarantine"
            quarantine.mkdir(mode=0o700, exist_ok=True)
            require(not quarantine.is_symlink() and quarantine.stat().st_uid == os.getuid()
                    and quarantine.stat().st_dev == item.stat().st_dev,
                    "invalid evidence quarantine")
            destination = quarantine / item.name
            require(not destination.exists() and not destination.is_symlink(),
                    f"quarantine already exists: {destination}")
            item.rename(destination)
            quarantined.append(str(destination))
            continue
        shutil.rmtree(item)
        removed.append(item.name)
    return removed, quarantined


def prune_restore_evidence(keep_weekly: int) -> tuple[list[str], list[str]]:
    roots = (
        Path("/srv/ai-data/backups/stage-k/restore-validation"),
        Path("/srv/ai-data/backups/stage-k/adapter-restore-validation"),
    )
    removed, quarantined = [], []
    for root in roots:
        deleted, archived = _prune_restore_evidence_root(root, keep_weekly)
        removed.extend(deleted)
        quarantined.extend(archived)
    return removed, quarantined


def apply(root: Path, tier: str, keep: int, evidence_keep: int) -> dict[str, object]:
    require(root.name == "AI_Platform", "target root must be AI_Platform")
    require(tier in {"daily", "weekly"}, "retention only applies to automatic tiers")
    k2 = prune_k2(root, tier, keep)
    k3 = prune_k3(root, tier, keep)
    adapters = prune_adapters(root, tier, keep)
    removed, quarantined = prune_restore_evidence(evidence_keep) if tier == "weekly" else ([], [])
    return {
        "status": "PASS",
        "tier": tier,
        "keep": keep,
        "removed_k2": k2,
        "removed_k3": k3,
        "removed_adapters": adapters,
        "removed_restore_evidence": removed,
        "quarantined_restore_evidence": quarantined,
        "physical_cleanup": "DEFERRED" if quarantined else "PASS",
        "canonical_pool_gc": "disabled",
        "manual_sets_touched": False,
        "secrets_sets_touched": False,
    }
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--tier", choices=("daily", "weekly"), required=True)
    parser.add_argument("--keep", type=int, required=True)
    parser.add_argument("--restore-evidence-keep", type=int, default=12)
    args = parser.parse_args()
    require(args.keep > 0, "keep must be positive")
    require(args.restore_evidence_keep > 0, "restore evidence keep must be positive")
    print(json.dumps(
        apply(args.target_root.resolve(), args.tier, args.keep, args.restore_evidence_keep),
        sort_keys=True,
    ))


if __name__ == "__main__":
    main()
