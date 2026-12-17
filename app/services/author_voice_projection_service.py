"""Compact layered Author Voice projection for generation and validation."""
from __future__ import annotations
from copy import deepcopy
import hashlib, json
from typing import Any

from app.projects import project_loader
from app.services import author_voice_store_service

AUTHOR_VOICE_PROJECTION_MARKER="layered-author-voice-projection-v2"
AUTHOR_VOICE_PROJECTION_SCHEMA_VERSION="layered_author_voice_projection_v2"
AUTHOR_VOICE_PROJECTION_POLICY_VERSION="accepted_continuity_layered_voice_v2"

class AuthorVoiceProjectionError(RuntimeError):
    def __init__(self,code,message,*,details=None): super().__init__(message); self.code=code; self.details=deepcopy(details or {})
    def to_detail(self): return {"code":self.code,"message":str(self),"details":deepcopy(self.details)}

def get_author_voice_projection_contract():
    return {"status":"ok","service":AUTHOR_VOICE_PROJECTION_MARKER,"schema_version":AUTHOR_VOICE_PROJECTION_SCHEMA_VERSION,
      "policy_version":AUTHOR_VOICE_PROJECTION_POLICY_VERSION,"raw_prose_in_prompt":False,
      "layers":["cross_project_core","declared_genre","project_book_baseline","current_book_tendency"],
      "precedence":["hard_canon_story_legality","story_control_required_facts_and_prohibitions","chapter_narrative_intent","character_voice","author_voice_style"]}

def build_author_voice_projection(author_profile_id: str|None=None,*,project_id: str|None=None,book_number: int|None=None,chapter_number: int|None=None):
    try:
        status=author_voice_store_service.get_author_voice_store_status(author_profile_id,project_id=project_id)
    except author_voice_store_service.AuthorVoiceStoreError as e:
        raise AuthorVoiceProjectionError("AUTHOR_VOICE_STORE_FAILED","Author Voice store could not be projected.",details=e.to_detail()) from e
    profile=str(status.get("author_profile_id") or "")
    declared={"genre":"","subgenre":"","template_id":"","source":"none"}
    if project_id:
        manifest=project_loader.load_manifest(project_id)
        declared={"genre":str(manifest.genre or ""),"subgenre":str(manifest.subgenre or ""),"template_id":str(manifest.template_id or ""),"source":"project_manifest"}
    baseline=status.get("designated_baseline")
    samples=[]
    if project_id and book_number:
        samples=author_voice_store_service.list_author_voice_samples(author_profile_id,project_id=project_id,book_number=book_number)
        if chapter_number: samples=[x for x in samples if int(x["chapter_number"])<int(chapter_number)]
    tendency=_tendency(samples,chapter_number)
    completed=author_voice_store_service.list_completed_book_baselines(author_profile_id)
    core_guidance=[]
    for item in completed:
        core_guidance.extend(item.get("guidance") or [])
    core_guidance=list(dict.fromkeys(core_guidance))[:8]
    core={"available":bool(completed),"completed_book_count":len(completed),"guidance":core_guidance,
          "source":"completed_project_book_baselines","raw_prose_included":False}
    guidance=list(core_guidance)
    if baseline: guidance.extend(baseline.get("guidance") or [])
    guidance.extend(tendency.get("guidance") or [])
    guidance=list(dict.fromkeys(str(x) for x in guidance if str(x).strip()))[:8]
    available=bool(guidance)
    result={"service":AUTHOR_VOICE_PROJECTION_MARKER,"schema_version":AUTHOR_VOICE_PROJECTION_SCHEMA_VERSION,
      "policy_version":AUTHOR_VOICE_PROJECTION_POLICY_VERSION,"author_profile_id":profile,"project_id":str(project_id or ""),
      "book_number":int(book_number or 0),"chapter_number":int(chapter_number or 0),"available":available,
      "cross_project_core":core,"declared_genre":declared,"project_book_baseline":baseline,
      "current_book_tendency":tendency,"prompt_guidance":guidance,"raw_prose_included":False,
      "precedence":get_author_voice_projection_contract()["precedence"]}
    result["projection_sha256"]=_sha(result); return result

def prompt_safe_author_voice_style_context(projection: dict[str,Any]|None):
    p=projection if isinstance(projection,dict) else {}
    baseline=p.get("project_book_baseline") or {}; tendency=p.get("current_book_tendency") or {}
    reference=(baseline.get("metrics") or {}) if baseline else (tendency.get("metrics") or {})
    metric_targets={}
    for key,tolerance in (("average_sentence_words",.35),("sentence_length_variation",.50),("average_paragraph_words",.60)):
        target=float(reference.get(key) or 0)
        if target>0:
            metric_targets[key]={"target":round(target,4),"preferred_minimum":round(target*(1-tolerance),4),
              "preferred_maximum":round(target*(1+tolerance),4),"authority":"soft_author_voice_range"}
    return {"authority":"soft_style_preference_only","available":p.get("available") is True,
      "author_profile_id":str(p.get("author_profile_id") or ""),"projection_schema_version":str(p.get("schema_version") or ""),
      "projection_sha256":str(p.get("projection_sha256") or ""),"declared_genre":deepcopy(p.get("declared_genre") or {}),
      "layers":{"cross_project_core":deepcopy(p.get("cross_project_core")),"project_book_baseline":deepcopy(p.get("project_book_baseline")),
                "current_book_tendency":deepcopy(p.get("current_book_tendency"))},
      "metric_targets":metric_targets,
      "guidance":[str(x) for x in (p.get("prompt_guidance") or [])[:8]],"raw_author_prose_included":False,
      "precedence":get_author_voice_projection_contract()["precedence"]}

def _tendency(samples,chapter_number):
    if not samples:return {"available":False,"chapter_count":0,"through_chapter":0,"metrics":{},"guidance":[]}
    metrics=[x.get("metrics") or {} for x in samples]; keys=sorted({k for x in metrics for k,v in x.items() if isinstance(v,(int,float))})
    avg={k:round(sum(float(x.get(k,0)) for x in metrics)/len(metrics),4) for k in keys}
    count={}
    for sample in samples:
        for line in sample.get("guidance") or []: count[str(line)]=count.get(str(line),0)+1
    guidance=[x for x,_ in sorted(count.items(),key=lambda item:(-item[1],item[0]))[:8]]
    return {"available":True,"chapter_count":len(samples),"through_chapter":max(int(x["chapter_number"]) for x in samples),"metrics":avg,"guidance":guidance}

def _sha(value): return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
