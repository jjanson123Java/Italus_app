"""Compact layered Author Voice storage derived from Approved Continuity."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
import hashlib, json, sqlite3
from pathlib import Path
from typing import Any

from app.projects import project_loader
from app.registry import DATA_DIR
from app.services import (approved_continuity_service, author_profile_service,
    author_voice_provenance_gate_service, author_voice_signature_service)

AUTHOR_VOICE_STORE_MARKER = "layered-author-voice-store-v2"
AUTHOR_VOICE_STORE_SCHEMA_VERSION = "layered_author_voice_store_v2"
AUTHOR_VOICE_DB_PATH = DATA_DIR / "author_voice.sqlite3"

class AuthorVoiceStoreError(RuntimeError):
    def __init__(self, code: str, message: str, *, details: dict[str, Any] | None=None):
        super().__init__(message); self.code=code; self.details=deepcopy(details or {})
    def to_detail(self): return {"code":self.code,"message":str(self),"details":deepcopy(self.details)}

def get_author_voice_store_contract():
    return {"status":"ok","service":AUTHOR_VOICE_STORE_MARKER,"schema_version":AUTHOR_VOICE_STORE_SCHEMA_VERSION,
        "scope":"author_core_plus_project_book_layers","storage":{"engine":"sqlite3","path":str(AUTHOR_VOICE_DB_PATH),
        "raw_prose_stored":False,"prose_authority":"approved_continuity_only"},
        "authority":{"requires_approved_continuity":True,"mutates_approved_continuity":False,"calls_provider":False}}

def ensure_author_voice_store():
    p=AUTHOR_VOICE_DB_PATH; p.parent.mkdir(parents=True,exist_ok=True); created=not p.exists()
    try:
        with closing(_connect(p)) as c:
            if created: _create_schema(c)
            elif _stored_schema_version(c)=="primary37b_author_voice_store_v1": _migrate_v1_to_v2(c)
            else: _ensure_v2_extensions(c); _validate_schema(c)
            row=c.execute("PRAGMA integrity_check").fetchone()
            if not row or str(row[0]).lower()!="ok": raise AuthorVoiceStoreError("AUTHOR_VOICE_STORE_INTEGRITY_FAILED","SQLite integrity check failed.")
            c.commit()
    except AuthorVoiceStoreError:
        if created: p.unlink(missing_ok=True)
        raise
    except (OSError,sqlite3.DatabaseError) as e:
        if created: p.unlink(missing_ok=True)
        raise AuthorVoiceStoreError("AUTHOR_VOICE_STORE_OPEN_FAILED","Author Voice database could not be created or validated.",details={"error":str(e)}) from e
    return {"status":"ok","service":AUTHOR_VOICE_STORE_MARKER,"schema_version":AUTHOR_VOICE_STORE_SCHEMA_VERSION,"path":str(p),"created":created}

def sync_project_from_approved_continuity(project_id: str):
    project=_required(project_id,"project_id"); profile=_profile(None); manifest=project_loader.load_manifest(project)
    commits=approved_continuity_service.read_approved_continuity_document(project).get("document",{}).get("commits",[])
    active_commit_ids={str(item.get("commit_id") or "") for item in commits if str(item.get("commit_id") or "")}
    ensure_author_voice_store(); written=idempotent=superseded=0; now=_now()
    with closing(_connect(AUTHOR_VOICE_DB_PATH)) as c:
        _validate_schema(c); _upsert_profile(c,profile,now)
        active_rows=c.execute("SELECT signature_id,approved_continuity_commit_id FROM author_voice_signatures WHERE project_id=? AND active=1",(project,)).fetchall()
        for row in active_rows:
            if str(row["approved_continuity_commit_id"] or "") not in active_commit_ids:
                c.execute("UPDATE author_voice_signatures SET active=0 WHERE signature_id=?",(row["signature_id"],)); superseded+=1
        for commit in commits:
            generation=_required(commit.get("generation_id"),"generation_id")
            try: gate=author_voice_provenance_gate_service.evaluate_generation_for_author_voice(project,generation)
            except author_voice_provenance_gate_service.AuthorVoiceProvenanceGateError as e:
                raise AuthorVoiceStoreError("AUTHOR_VOICE_GATE_FAILED","Approved Continuity eligibility could not be established.",details=e.to_detail()) from e
            if gate.get("eligible_for_author_voice_learning") is not True: continue
            sig=author_voice_signature_service.extract_signature(project_id=project,generation_id=generation,continuity_commit=commit)
            old=c.execute("SELECT * FROM author_voice_signatures WHERE project_id=? AND generation_id=?",(project,generation)).fetchone()
            if old:
                if old["signature_sha256"]==sig["signature_sha256"]:
                    if not bool(old["active"]): c.execute("UPDATE author_voice_signatures SET active=1,superseded_by_signature_id=NULL WHERE signature_id=?",(old["signature_id"],))
                    idempotent+=1; continue
                c.execute("""INSERT OR IGNORE INTO author_voice_signature_history(history_id,signature_id,project_id,generation_id,approved_continuity_commit_id,signature_sha256,accepted_version_id,accepted_content_sha256,metrics_json,guidance_json,superseded_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",("avh_"+hashlib.sha256(f"{old['signature_id']}\0{old['signature_sha256']}".encode()).hexdigest()[:40],old["signature_id"],project,generation,old["approved_continuity_commit_id"],old["signature_sha256"],old["accepted_version_id"],old["accepted_content_sha256"],old["metrics_json"],old["guidance_json"],now))
                c.execute("""UPDATE author_voice_signatures SET accepted_version_id=?,accepted_content_sha256=?,approved_continuity_commit_id=?,signature_sha256=?,metrics_json=?,guidance_json=?,active=1,superseded_by_signature_id=NULL,ingested_at=? WHERE signature_id=?""",(sig["accepted_version_id"],sig["accepted_content_sha256"],sig["approved_continuity_commit_id"],sig["signature_sha256"],_json(sig["metrics"]),_json(sig["guidance"]),now,old["signature_id"])); written+=1; superseded+=1; continue
            sid="avs_"+sig["signature_sha256"][:40]
            prior=c.execute("SELECT signature_id FROM author_voice_signatures WHERE project_id=? AND book_number=? AND chapter_number=? AND active=1",(project,sig["book_number"],sig["chapter_number"])).fetchone()
            if prior:
                c.execute("UPDATE author_voice_signatures SET active=0,superseded_by_signature_id=? WHERE signature_id=?",(sid,prior[0])); superseded+=1
            c.execute("""INSERT INTO author_voice_signatures(signature_id,author_profile_id,project_id,generation_id,book_number,chapter_number,
                accepted_version_id,accepted_content_sha256,approved_continuity_commit_id,signature_sha256,metrics_json,guidance_json,active,superseded_by_signature_id,ingested_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1,NULL,?)""",(sid,profile,project,generation,sig["book_number"],sig["chapter_number"],sig["accepted_version_id"],
                sig["accepted_content_sha256"],sig["approved_continuity_commit_id"],sig["signature_sha256"],_json(sig["metrics"]),_json(sig["guidance"]),now)); written+=1
        c.commit(); books=_progress(c,project,manifest.book_count,manifest.chapters_per_book); baseline=_baseline(c,project)
        complete=[item for item in books if item["voice_complete"]]
        if baseline is None and complete:
            baseline=_write_baseline(c,profile,project,int(complete[0]["book_number"]),int(manifest.chapters_per_book)); c.commit()
        active=int(c.execute("SELECT COUNT(*) FROM author_voice_signatures WHERE project_id=? AND active=1",(project,)).fetchone()[0])
    return {"status":"ok","service":AUTHOR_VOICE_STORE_MARKER,"schema_version":AUTHOR_VOICE_STORE_SCHEMA_VERSION,"project_id":project,
        "author_profile_id":profile,"active_signature_count":active,"written_signature_count":written,"idempotent_signature_count":idempotent,
        "superseded_signature_count":superseded,"books":books,"designated_baseline":baseline}

def ingest_generation_for_author_voice(project_id: str,generation_id: str):
    project=_required(project_id,"project_id"); generation=_required(generation_id,"generation_id")
    result=sync_project_from_approved_continuity(project); sample=next((x for x in list_author_voice_samples(project_id=project,active_only=False) if x["generation_id"]==generation),None)
    return {**result,"generation_id":generation,"eligible_for_author_voice_learning":sample is not None,"sample_written":sample is not None and result["written_signature_count"]>0,"sample":sample}

def list_author_voice_samples(author_profile_id: str|None=None,*,project_id: str|None=None,book_number: int|None=None,active_only: bool=True,limit: int=1000):
    profile=_profile(author_profile_id)
    if not AUTHOR_VOICE_DB_PATH.exists(): return []
    where=["author_profile_id=?"]; vals:list[Any]=[profile]
    if project_id is not None: where.append("project_id=?"); vals.append(_required(project_id,"project_id"))
    if book_number is not None: where.append("book_number=?"); vals.append(_pos(book_number,"book_number"))
    if active_only: where.append("active=1")
    vals.append(max(1,min(int(limit),10000)))
    with closing(_connect(AUTHOR_VOICE_DB_PATH)) as c:
        _validate_schema(c); rows=c.execute(f"SELECT * FROM author_voice_signatures WHERE {' AND '.join(where)} ORDER BY project_id,book_number,chapter_number,ingested_at LIMIT ?",vals).fetchall()
    return [_row(x) for x in rows]

def get_author_voice_store_status(author_profile_id: str|None=None,*,project_id: str|None=None):
    profile=_profile(author_profile_id)
    base={"status":"ok","service":AUTHOR_VOICE_STORE_MARKER,"schema_version":AUTHOR_VOICE_STORE_SCHEMA_VERSION,"author_profile_id":profile,"raw_prose_stored":False,"path":str(AUTHOR_VOICE_DB_PATH)}
    if not AUTHOR_VOICE_DB_PATH.exists(): return {**base,"present":False,"active_signature_count":0,"sample_count":0,"project_count":0,"designated_baseline":None}
    where=["author_profile_id=?","active=1"]; vals:list[Any]=[profile]; project=None
    if project_id is not None: project=_required(project_id,"project_id"); where.append("project_id=?"); vals.append(project)
    with closing(_connect(AUTHOR_VOICE_DB_PATH)) as c:
        _validate_schema(c); n=int(c.execute(f"SELECT COUNT(*) FROM author_voice_signatures WHERE {' AND '.join(where)}",vals).fetchone()[0])
        projects=int(c.execute("SELECT COUNT(DISTINCT project_id) FROM author_voice_signatures WHERE author_profile_id=? AND active=1",(profile,)).fetchone()[0]); baseline=_baseline(c,project)
    return {**base,"present":True,"active_signature_count":n,"sample_count":n,"project_count":projects,"designated_baseline":baseline}

def promote_completed_book_baseline(project_id: str,book_number: int):
    project=_required(project_id,"project_id"); book=_pos(book_number,"book_number"); sync_project_from_approved_continuity(project)
    manifest=project_loader.load_manifest(project); profile=_profile(None)
    with closing(_connect(AUTHOR_VOICE_DB_PATH)) as c:
        result=_write_baseline(c,profile,project,book,int(manifest.chapters_per_book)); c.commit()
    return {"status":"ok","designated_baseline":result}

def list_completed_book_baselines(author_profile_id: str|None=None):
    profile=_profile(author_profile_id)
    if not AUTHOR_VOICE_DB_PATH.exists(): return []
    with closing(_connect(AUTHOR_VOICE_DB_PATH)) as c:
        _validate_schema(c); rows=c.execute("SELECT * FROM author_voice_book_baselines WHERE author_profile_id=? AND status='completed' ORDER BY completed_at",(profile,)).fetchall()
    return [{"baseline_id":x["baseline_id"],"project_id":x["project_id"],"book_number":int(x["book_number"]),"metrics":json.loads(x["metrics_json"]),"guidance":json.loads(x["guidance_json"]),"signature_sha256":x["signature_sha256"]} for x in rows]

def _write_baseline(c,profile,project,book,expected):
    rows=c.execute("SELECT * FROM author_voice_signatures WHERE project_id=? AND book_number=? AND active=1 ORDER BY chapter_number",(project,book)).fetchall(); chapters={int(x["chapter_number"]) for x in rows}
    if len(chapters)!=expected: raise AuthorVoiceStoreError("AUTHOR_VOICE_BOOK_INCOMPLETE","Only a completed book can become the project Author Voice baseline.",details={"committed_chapters":len(chapters),"expected_chapters":expected})
    metrics=_avg([json.loads(x["metrics_json"]) for x in rows]); guidance=_guidance([json.loads(x["guidance_json"]) for x in rows]); source=[{"signature_id":x["signature_id"],"signature_sha256":x["signature_sha256"]} for x in rows]
    source_sha=_sha(source); bid="avb_"+hashlib.sha256(f"{project}\0{book}\0{source_sha}".encode()).hexdigest()[:40]; now=_now()
    c.execute("""INSERT OR IGNORE INTO author_voice_book_baselines(baseline_id,author_profile_id,project_id,book_number,status,signature_sha256,metrics_json,guidance_json,source_manifest_json,source_manifest_sha256,completed_at,designated_at,active)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1)""",(bid,profile,project,book,"completed",_sha({"metrics":metrics,"guidance":guidance}),_json(metrics),_json(guidance),_json(source),source_sha,now,now))
    c.execute("UPDATE author_voice_book_baselines SET active=0 WHERE project_id=? AND baseline_id<>?",(project,bid))
    c.execute("""INSERT INTO author_voice_project_settings(project_id,author_profile_id,designated_baseline_id,updated_at) VALUES(?,?,?,?) ON CONFLICT(project_id) DO UPDATE SET author_profile_id=excluded.author_profile_id,designated_baseline_id=excluded.designated_baseline_id,updated_at=excluded.updated_at""",(project,profile,bid,now))
    return _baseline(c,project)

def _create_schema(c):
    c.executescript("""CREATE TABLE author_voice_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    CREATE TABLE author_voice_profiles(profile_id TEXT PRIMARY KEY,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
    CREATE TABLE author_voice_signatures(signature_id TEXT PRIMARY KEY,author_profile_id TEXT NOT NULL,project_id TEXT NOT NULL,generation_id TEXT NOT NULL,
      book_number INTEGER NOT NULL,chapter_number INTEGER NOT NULL,accepted_version_id TEXT NOT NULL,accepted_content_sha256 TEXT NOT NULL,
      approved_continuity_commit_id TEXT NOT NULL,signature_sha256 TEXT NOT NULL,metrics_json TEXT NOT NULL,guidance_json TEXT NOT NULL,
      active INTEGER NOT NULL,superseded_by_signature_id TEXT,ingested_at TEXT NOT NULL,UNIQUE(project_id,generation_id));
    CREATE INDEX idx_author_voice_signature_chapter ON author_voice_signatures(project_id,book_number,chapter_number,active);
    CREATE TABLE author_voice_book_baselines(baseline_id TEXT PRIMARY KEY,author_profile_id TEXT NOT NULL,project_id TEXT NOT NULL,book_number INTEGER NOT NULL,
      status TEXT NOT NULL,signature_sha256 TEXT NOT NULL,metrics_json TEXT NOT NULL,guidance_json TEXT NOT NULL,source_manifest_json TEXT NOT NULL,
      source_manifest_sha256 TEXT NOT NULL,completed_at TEXT NOT NULL,designated_at TEXT NOT NULL,active INTEGER NOT NULL,UNIQUE(project_id,book_number,source_manifest_sha256));
    CREATE TABLE author_voice_project_settings(project_id TEXT PRIMARY KEY,author_profile_id TEXT NOT NULL,designated_baseline_id TEXT,updated_at TEXT NOT NULL);""")
    _ensure_v2_extensions(c)
    c.executemany("INSERT INTO author_voice_meta(key,value) VALUES(?,?)",[("schema_version",AUTHOR_VOICE_STORE_SCHEMA_VERSION),("service",AUTHOR_VOICE_STORE_MARKER)])

def _validate_schema(c):
    if not _table(c,"author_voice_meta"): raise AuthorVoiceStoreError("AUTHOR_VOICE_STORE_SCHEMA_MISSING","Author Voice schema marker is missing.")
    meta={str(x[0]):str(x[1]) for x in c.execute("SELECT key,value FROM author_voice_meta")}
    if meta.get("schema_version")!=AUTHOR_VOICE_STORE_SCHEMA_VERSION: raise AuthorVoiceStoreError("AUTHOR_VOICE_STORE_SCHEMA_MISMATCH","Author Voice database schema version is unsupported.",details={"actual":meta.get("schema_version")})
    required={"author_voice_profiles","author_voice_signatures","author_voice_signature_history","author_voice_book_baselines","author_voice_project_settings"}; missing=sorted(x for x in required if not _table(c,x))
    if missing: raise AuthorVoiceStoreError("AUTHOR_VOICE_STORE_TABLE_MISSING","Author Voice tables are missing.",details={"missing":missing})
    if "accepted_content" in {x[1] for x in c.execute("PRAGMA table_info(author_voice_signatures)")}: raise AuthorVoiceStoreError("AUTHOR_VOICE_RAW_PROSE_FORBIDDEN","The v2 Author Voice store must not contain prose.")

def _stored_schema_version(c):
    if not _table(c,"author_voice_meta"): return ""
    row=c.execute("SELECT value FROM author_voice_meta WHERE key='schema_version'").fetchone(); return str(row[0]) if row else ""
def _ensure_v2_extensions(c):
    c.execute("""CREATE TABLE IF NOT EXISTS author_voice_signature_history(history_id TEXT PRIMARY KEY,signature_id TEXT NOT NULL,project_id TEXT NOT NULL,generation_id TEXT NOT NULL,approved_continuity_commit_id TEXT NOT NULL,signature_sha256 TEXT NOT NULL,accepted_version_id TEXT NOT NULL,accepted_content_sha256 TEXT NOT NULL,metrics_json TEXT NOT NULL,guidance_json TEXT NOT NULL,superseded_at TEXT NOT NULL)""")
def _migrate_v1_to_v2(c):
    c.executescript("""DROP TABLE IF EXISTS author_voice_samples; DROP TABLE IF EXISTS author_voice_project_settings;
      DROP TABLE IF EXISTS author_voice_book_baselines; DROP TABLE IF EXISTS author_voice_signatures;
      DROP TABLE IF EXISTS author_voice_profiles; DROP TABLE IF EXISTS author_voice_meta;""")
    _create_schema(c)

def _progress(c,project,book_count,expected):
    counts={int(x[0]):int(x[1]) for x in c.execute("SELECT book_number,COUNT(DISTINCT chapter_number) FROM author_voice_signatures WHERE project_id=? AND active=1 GROUP BY book_number",(project,))}
    return [{"book_number":b,"committed_chapters":counts.get(b,0),"expected_chapters":int(expected),"voice_complete":counts.get(b,0)==int(expected)} for b in range(1,int(book_count)+1)]
def _baseline(c,project):
    if not project:return None
    x=c.execute("SELECT b.* FROM author_voice_project_settings s JOIN author_voice_book_baselines b ON b.baseline_id=s.designated_baseline_id WHERE s.project_id=? AND b.active=1",(project,)).fetchone()
    return None if not x else {"baseline_id":x["baseline_id"],"project_id":x["project_id"],"book_number":int(x["book_number"]),"signature_sha256":x["signature_sha256"],"metrics":json.loads(x["metrics_json"]),"guidance":json.loads(x["guidance_json"]),"completed_at":x["completed_at"],"designated_at":x["designated_at"]}
def _row(x): return {"sample_id":x["signature_id"],"signature_id":x["signature_id"],"author_profile_id":x["author_profile_id"],"project_id":x["project_id"],"generation_id":x["generation_id"],"book_number":int(x["book_number"]),"chapter_number":int(x["chapter_number"]),"accepted_version_id":x["accepted_version_id"],"accepted_content_sha256":x["accepted_content_sha256"],"approved_continuity_commit_id":x["approved_continuity_commit_id"],"signature_sha256":x["signature_sha256"],"metrics":json.loads(x["metrics_json"]),"guidance":json.loads(x["guidance_json"]),"active":bool(x["active"]),"ingested_at":x["ingested_at"]}
def _avg(items):
    keys=sorted({k for x in items for k,v in x.items() if isinstance(v,(int,float))}); return {k:round(sum(float(x.get(k,0)) for x in items)/len(items),4) for k in keys} if items else {}
def _guidance(items):
    count={}
    for lines in items:
        for line in lines: count[str(line)]=count.get(str(line),0)+1
    return [x for x,_ in sorted(count.items(),key=lambda p:(-p[1],p[0]))[:8]]
def _profile(value):
    if value is not None:return _required(value,"author_profile_id")
    try:return _required(author_profile_service.get_author_profile().get("active_profile_id"),"active_author_profile_id")
    except Exception as e: raise AuthorVoiceStoreError("AUTHOR_VOICE_PROFILE_UNAVAILABLE","Active Author Profile identity could not be loaded.",details={"error":str(e)}) from e
def _upsert_profile(c,p,now): c.execute("INSERT INTO author_voice_profiles(profile_id,created_at,updated_at) VALUES(?,?,?) ON CONFLICT(profile_id) DO UPDATE SET updated_at=excluded.updated_at",(p,now,now))
def _required(v,f):
    x=str(v or "").strip()
    if not x: raise AuthorVoiceStoreError("AUTHOR_VOICE_IDENTIFIER_REQUIRED",f"{f} is required.")
    return x
def _pos(v,f):
    try:x=int(v)
    except (TypeError,ValueError) as e: raise AuthorVoiceStoreError("AUTHOR_VOICE_POSITION_INVALID",f"{f} must be positive.") from e
    if x<1: raise AuthorVoiceStoreError("AUTHOR_VOICE_POSITION_INVALID",f"{f} must be positive.")
    return x
def _connect(p:Path):
    c=sqlite3.connect(p,timeout=5); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA busy_timeout=5000"); return c
def _table(c,n): return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(n,)).fetchone() is not None
def _json(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def _sha(v): return hashlib.sha256(_json(v).encode()).hexdigest()
def _now(): return datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
