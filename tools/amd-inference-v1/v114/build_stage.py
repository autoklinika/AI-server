"""Tworzy nową kopię czterech modułów w pustym katalogu. Nigdy nie zapisuje do źródła."""
import hashlib
import sys
from pathlib import Path
import textwrap

HASHES={
'k3_openwebui':{'480c893e78f27f1878d992ae77bea0d2fce592c16bf2c4b68a24934f5cbaf74b','00fe94035f9fda6c93377a07145cd88141331db6c4299d2ffdf4e0a5412148ea'},
'k5_run':{'58d5d4d604709f55bf51b1ba706b9ea5e92317cc28c49421047f05ac7867e7c2'},
'k5_monitor':{'d3e4d686e521b0db4e636255a623f0caabcea637276c3533384e83ecba353cbd'},
'restore_validate':{'fac61e87156e1fbecc17252ce9a91a812b54dd77d3d65fac49ef4d63fc2bf6b5'}}
def one(src,old,new):
    if src.count(old)!=1:raise ValueError(old)
    return src.replace(old,new)

def transform(name,raw):
    if hashlib.sha256(raw).hexdigest() not in HASHES[name]:
        raise ValueError('Niezgodna rewizja '+name)
    src=raw.decode()
    if name=='k3_openwebui':
        i=src.index('    opener = ',src.index('def ot_idle_gate()'))
        j=src.index('    # Refuse to interrupt',i)
        src=src[:i]+'''    import ai_mode
    if ai_mode.mode()=="lab":
        ai_mode.offline_gate()
    else:
'''+textwrap.indent(src[i:j],'    ')+src[j:]
    if name=='restore_validate':
        src=one(src,'    prod_qdrant_before = production_qdrant_points()', '''    import ai_mode
    offline_lab = ai_mode.mode()=="lab"
    if offline_lab:
        ai_mode.offline_gate()
    prod_qdrant_before = None if offline_lab else production_qdrant_points()''')
        mark='        qdrant_name, qdrant_url = start_qdrant(evidence)'
        src=one(src,mark,'''        if offline_lab:
            ai_mode.offline_gate()
            result = dict(status="OFFLINE_VERIFIED", backup_id=manifest["backup_id"],
                evidence=str(evidence), offline_verification=offline,
                postgres=restored, isolated=True, canonical_restored=True,
                ers_restore=ers_restore, reindex="NOT_RUN", rag="NOT_RUN",
                full_restore="DEFERRED_AI")
            atomic_text(evidence/"result.json",json.dumps(result,sort_keys=True)+"\\n")
            atomic_text(evidence/"OFFLINE_VERIFIED",manifest["backup_id"]+"\\n")
            print(json.dumps(result,sort_keys=True))
            return evidence

'''+mark)
    if name=='k5_run':
        src=one(src,'def run_json(label: str, args: list[str], timeout: int)', 'def run_json(label: str, args: list[str], timeout: int, *, expected="PASS")')
        src=one(src,'require(value.get("status") == "PASS", f"{label} did not return PASS")','require(value.get("status") == expected, f"{label} returned unexpected status")')
        src=one(src,'            phase = "knowledge_backup"', '''            import ai_mode
            lab = ai_mode.mode()=="lab"
            partial = lab and tier=="weekly"
            if lab:
                ai_mode.offline_gate()
            phase = "knowledge_backup"''')
        src=one(src,'                    restore_args,\n                    timeout=7200,','''                    restore_args, timeout=7200,
                    expected="OFFLINE_VERIFIED" if partial else "PASS",''')
        src=one(src,'                phase = "restore_domains"', '''                if partial:
                    require(restore["knowledge"]["backup_id"] == latest_id(str(k2["knowledge_set"])),
                            "Niespójny identyfikator odtworzenia")
                    require(restore["knowledge"]["full_restore"]=="DEFERRED_AI", "Brak statusu odroczenia")
                phase = "restore_domains"''')
        src=one(src,'            if tier == "weekly":\n                write_status("weekly-restore", {','''            if lab:
                ai_mode.offline_gate()
            if partial:
                # Nie nadpisywać dowodu pełnego odtworzenia ani nie usuwać ostatniej dobrej kopii.
                result = dict(status="DEFERRED_AI", tier=tier, started_at=started_at,
                    completed_at=now_iso(), backup_id=restore["knowledge"]["backup_id"],
                    backup="PASS", restore_offline="OFFLINE_VERIFIED",
                    restore_validation=restore, retention="DEFERRED", reindex="NOT_RUN", rag="NOT_RUN")
                write_status("weekly-offline",result)
                write_status(tier,result)
                notify("BLOCKED","LAB. Kopia tygodniowa zweryfikowana. Pełne odtworzenie AI i retencja tygodniowa odroczone.")
                return result
            if tier == "weekly":
                write_status("weekly-restore", {''')
    if name=='k5_monitor':
        src=one(src,'    retention_failed = False','''    partial = bool(weekly and weekly.get("status")=="DEFERRED_AI")
    if partial:
        issues.append("LAB: pełna walidacja AI i retencja tygodniowa oczekują")
    retention_failed = False''')
        src=one(src,'    free_bytes: int | None = None','''    if partial and not retention_failed:
        retention_state = "DEFERRED"
    free_bytes: int | None = None''')
        src=one(src,'        "status": "PASS" if not issues else "FAIL",','''        "status": ("DEFERRED_AI" if partial and all(
            item.startswith(("LAB: pełna walidacja","weekly restore validation stale:",
                             "weekly restore validation has no PASS")) for item in issues)
            else ("PASS" if not issues else "FAIL")),''')
        src=one(src,'"restore": "PASS" if restore_ok else "FAIL"', '"restore": "DEFERRED_AI" if partial else ("PASS" if restore_ok else "FAIL")')
    compile(src,name,'exec')
    return src

def build(source,out):
    inputs={k:transform(k,(source/(k+'.py')).read_bytes()) for k in HASHES}
    out.mkdir(mode=0o700,exist_ok=False)
    for k,data in inputs.items():
        (out/(k+'.py')).write_text(data)
    (out/'ai_mode.py').write_bytes(Path(__file__).with_name('ai_mode.py').read_bytes())

if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]))
