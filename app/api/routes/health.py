from fastapi import APIRouter
from app.services import local_semantic_entailment_adapter, local_semantic_model_adapter

router = APIRouter(tags=["Health"])


@router.get("/health")
def health():
    return {
        "status": "ok",
        "application": "Narrative Studio",
        "version": "0.1.0",
        "local_semantic_validation": local_semantic_model_adapter.get_status(),
        "local_semantic_entailment": local_semantic_entailment_adapter.get_status(),
    }


@router.get("/api/health")
def api_health():
    return health()


@router.get("/api/engine/local-semantic/status")
def local_semantic_engine_status():
    return local_semantic_model_adapter.get_status()


@router.post("/api/engine/local-semantic/recheck")
def recheck_local_semantic_engine():
    return local_semantic_model_adapter.initialize_readiness()


@router.post("/api/engine/local-semantic/start")
def start_local_semantic_engine():
    return local_semantic_model_adapter.initialize_readiness(force_start=True)
