"""Disposable demo server used only by capture.py."""
import hashlib
import json
import socket
import sys
from pathlib import Path

import uvicorn
from fastapi.responses import JSONResponse
from app.api.main import app
from app.services import project_service

root = Path(__file__).resolve().parent
if not root.name.startswith("italus-manual-") or (root/"data/projects").exists():
    raise RuntimeError("Run capture.py to create an empty temporary studio")
def offline(event, args):
    if event == "socket.connect" and args[1][0] not in ("127.0.0.1", "::1"):
        raise PermissionError("The documentation server cannot initiate network connections")
sys.addaudithook(offline)

project = "lantern-atlas"
title = "The Lantern Atlas"
generation = "demo-lantern-01"
stamp = "2026-05-08T12:00:00Z"
model = "claude-haiku-4-5-20251001"
text = ("Mara raised the brass lantern above the chart. Where the surveyor had drawn a bridge, "
        "the river ran unbroken. She folded the paper along its oldest crease.\n\n"
        "At the landing, a ferryman was taking down the winter rope. “Which bank kept the records?” "
        "she asked. He pointed upstream, toward the windows of the shuttered mill.")
digest = hashlib.sha256(text.encode()).hexdigest()
for pid, name, phase in [(project,title,"READY_FOR_WORKSPACE"),("winter-crossing","Winter Crossing","ARCHIVED")]:
    info = project_service.create_project(dict(project_id=pid,project_name=name,genre="mystery",
        template_id="mystery",chapters_per_book=8,token_budget_total=800000),continue_to_canon=True)
    directory = root/"data/projects"/pid
    for filename,changes in [
        ("project_manifest.json",dict(lifecycle_state=phase)),
        ("wizard_state.json",dict(lifecycle_state=phase,can_enter_workspace=True,resume_target="workspace",
                                 canon_setup_completed=True,current_phase="WORKSPACE_GATE"))]:
        f=directory/filename
        f.write_text(json.dumps({**json.loads(f.read_text(encoding="utf8")),**changes}),encoding="utf8")

checks=[dict(rule_id="chapter.pov",label="POV Contract",status="REVIEW",evaluation_mode="SEMANTIC",
             message="Review whether the viewpoint stays with Mara at the landing."),
        dict(rule_id="prose.ellipses",label="Ellipses",status="PASS",evaluation_mode="DETERMINISTIC",
             message="No ellipses appear in the saved passage.")]
draft = dict(id=generation,created=stamp,provider="anthropic",model=model,state="Working draft",
             chapter=1,words=len(text.split()),origin={"provider":len(text.split())},events=[],
             version="demo-v1",sha=digest)
event = dict(generation_id=generation,operation_kind="generation",provider_id="anthropic",model_id=model,recorded_at=stamp)
draft["events"]=[dict(time=stamp,title="Generated Chapter 1",model=model,version="demo-v1",
    passes=[dict(role=role,returned_model_id=model,actual_input_tokens=800,actual_output_tokens=320,
        currency="USD",actual_cost="0.002400",stop_reason="end_turn") for role in ("Composition","Editorial")]),
    dict(time=stamp,title="Saved author revision",version="demo-v2",diff=dict(removed=1,added=1,
        passages=[dict(before="the winter line",after="the winter rope")]))]
titles=["The Missing Crossing","The Ferry Register","A Seal in Wax"]
library=dict(genre="mystery",universal=dict(
    books=dict(expected_count=1,planned_count=1,chapters_per_book=8,items=[dict(book_number=1,title=title,
        target_chapters=8,planned_chapters=3,planning_percent=38,approval_status="approved")]),
    chapters=dict(expected_count=8,planned_count=3,items=[dict(book_number=1,chapter_number=i,title=t,
        status="approved" if i==1 else "draft",revision=1,canon_count=2,event_count=1,
        kickoff=k) for i,(t,k) in enumerate(zip(titles,["Mara reaches the river.","Follow the ferry ledger upstream.","Examine the broken seal."]),1)]),
    scenes=dict(items=[dict(chapter_id="Chapter 1",title="At the landing",status="planned",event_name="A missing crossing")],
        planning_context=dict(scene_types=["discovery","interview"]))))
calls=[dict(location="Book 1, Chapter 1",operation=role,provider_id="anthropic",model_id=model,
     currency="USD",actual_cost="0.002400",running_cost=total,recorded_at=stamp,
     explanation=["This pass contributed to the chapter draft."],references=[["Status","Completed"]])
     for role,total in [("Composition pass","0.002400"),("Editorial pass","0.004800")]]
example = {
    "/workspace/library":library,
    "/chapter-knowledge-pack/1/1/status":dict(compiler_ready=True,status="ready",blockers=[]),
    "/provider/config":dict(config=dict(provider_id="anthropic",model_id=model,service_tier="standard",inference_scope="global"),
        credential=dict(status="configured",source="windows_dpapi",managed_by_application=True,interactive_management_available=True),
        model_validation=dict(accepted=True)),
    "/provider/profiles":dict(profiles=[dict(provider_id="anthropic",model_id=model,associated_projects=[],credential={})]),
    "/book-ledger/reports":[dict(key="demo-disclosure",created=stamp,chapter=1,recipient="General")],
    "/budget-ledger/reports":[dict(key="demo-budget",created=stamp,scope="Entire project",totals={"USD":"0.004800"},call_count=2)],
    "/budget-ledger":dict(project=title,scope="Entire project",books=1,chapters=8,calls=calls,pending=[],basis="Provider usage at recorded rates.",
        breakdown=[[["Model","Calls","Total cost (USD)","Average per call"],[model,"2","0.004800","0.002400"]]]),
    "/usage/events":{"events":[event]},
    "/generation/"+generation+"/validation":dict(generation_id=generation,candidate={"text":text},reviewable=True,
        validator_context=dict(book_number=1,chapter_number=1,current_content_version_id="demo-v1",candidate_content_sha256=digest),
        checks=checks,ready_for_author_review=True,manual_resolution_required=[]),
    "/generation/"+generation+"/review":dict(generation_id=generation,review_state="pending",current_content=text,
        current_version_id="demo-v1",current_content_sha256=digest),
    "/generation/"+generation+"/provenance-classification":{}, "/generation/"+generation+"/approved-continuity":{},
    "/semantic-validation/plan":dict(provider_ready=True,execution_contract_id="bounded_semantic_segments_v1",
        provider_id="anthropic",model_id=model,unresolved_rule_count=1,planned_call_count=1,currency="USD",
        estimated_maximum_cost=.012,rates_per_mtok={"input_per_mtok":1,"output_per_mtok":5}),
    "/book-ledger":dict(book_title=title,books=1,chapters=8,drafts=[draft],warnings=[],attempts=[],texts={}),
    "/engine/local-semantic/status":dict(configured=True,model="gemma3:4b",startup_readiness={"ready":True,"model_installed":True,"service_reachable":True}),
}
@app.middleware("http")
async def demo_reads(req, call_next):
    path=req.url.path
    if req.method=="GET":
        for suffix,payload in example.items():
            if path.endswith(suffix): return JSONResponse(payload)
    if req.method not in ("GET","HEAD") and not path.endswith(("/canon/initialize","/canon/confirm-template")) and path not in ("/api/project/estimate-budget","/api/project/new","/api/planning/chapter-capacity"):
        return JSONResponse({"detail":"Read-only documentation example"},status_code=403)
    return await call_next(req)

if __name__ == "__main__":
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    (root/"port").write_text(str(sock.getsockname()[1]))
    uvicorn.Server(uvicorn.Config(app,log_level="error")).run(sockets=[sock])

