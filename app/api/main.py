from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.services.legacy_production_isolation_service import assert_production_isolation
from app.services import local_semantic_model_adapter


# Primary 41 fail-closed retirement gate: verify that retired runner/provider
# executables are absent and cannot re-enter the production import surface
# before importing FastAPI route modules.
assert_production_isolation()

from app.api.book_ledger import router as book_ledger_router
from app.api.budget_ledger import router as budget_ledger_router
from app.api.routes.health import router as health_router
from app.api.routes.project import router as project_router
from app.api.routes.books import router as books_router


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"
WORKSPACE_NO_STORE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}

app = FastAPI(title="Narrative Studio API", version="0.1.0")


@app.on_event("startup")
def check_local_semantic_readiness() -> None:
    # Local validation never blocks the application from starting, but the
    # author should not have to start Ollama separately after launching Italus.
    # The adapter remains loopback-only and verifies the configured model.
    local_semantic_model_adapter.initialize_readiness(force_start=True)

app.include_router(health_router)
app.include_router(project_router)
app.include_router(books_router)
app.include_router(book_ledger_router)
app.include_router(budget_ledger_router)

app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")
app.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="frontend-js")


@app.get("/", include_in_schema=False)
def landing_page():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/styles.css", include_in_schema=False)
def styles():
    return FileResponse(FRONTEND_DIR / "styles.css")


@app.get("/script.js", include_in_schema=False)
def script():
    return FileResponse(FRONTEND_DIR / "script.js")


@app.get("/workspace", include_in_schema=False)
def workspace_page():
    return FileResponse(FRONTEND_DIR / "workspace.html", headers=WORKSPACE_NO_STORE_HEADERS)
    

@app.get("/help", include_in_schema=False)
def help_page():
    return FileResponse(FRONTEND_DIR / "pages" / "help.html")



@app.get("/workspace.css", include_in_schema=False)
def workspace_styles():
    return FileResponse(FRONTEND_DIR / "workspace.css", headers=WORKSPACE_NO_STORE_HEADERS)


@app.get("/workspace.js", include_in_schema=False)
def workspace_script():
    return FileResponse(FRONTEND_DIR / "workspace.js", headers=WORKSPACE_NO_STORE_HEADERS)
