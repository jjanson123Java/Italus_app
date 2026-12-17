"""Loopback-only Ollama transport for non-billable candidate validation."""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

MARKER = "candidate-local-semantic-ollama-v1"
DEFAULT_ENDPOINT = "http://127.0.0.1:11434/api/generate"
DEFAULT_TIMEOUT_SECONDS = 60.0
DEFAULT_CONTEXT_TOKENS = 8192
MAX_CONTEXT_TOKENS = 131072
# Compound chapter-plan rules can require several bounded clause verdicts plus
# exact evidence identifiers.  Gemma 3 4B was reproducibly reaching the former
# 2,000-token ceiling before closing otherwise valid JSON, which converted a
# completed local assessment into NOT_EVALUATED.  The context planner subtracts
# this reserve from the available input budget, so increasing it does not allow
# the request to exceed the model context window.
RESERVED_OUTPUT_TOKENS = 4096
CONTEXT_SAFETY_TOKENS = 512
ENV_MODEL = "ITALUS_SEMANTIC_VALIDATION_MODEL"
ENV_EMBEDDING_MODEL = "ITALUS_SEMANTIC_EMBEDDING_MODEL"
ENV_ENDPOINT = "ITALUS_SEMANTIC_VALIDATION_ENDPOINT"
ENV_TIMEOUT = "ITALUS_SEMANTIC_VALIDATION_TIMEOUT_SECONDS"
ENV_CONTEXT = "ITALUS_SEMANTIC_VALIDATION_CONTEXT_TOKENS"
ENV_AUTOSTART = "ITALUS_SEMANTIC_VALIDATION_AUTOSTART"
ENV_STARTUP_WAIT = "ITALUS_SEMANTIC_VALIDATION_STARTUP_WAIT_SECONDS"
ENV_OLLAMA_MODELS = "OLLAMA_MODELS"
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
_STARTUP_READINESS: dict[str, Any] = {"checked": False, "ready": False, "reason": "not_checked"}


class LocalSemanticModelError(RuntimeError):
    def __init__(self, message: str, *, code: str = "LOCAL_SEMANTIC_MODEL_ERROR", details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.details = dict(details or {})


def ollama_launch_environment() -> dict[str, str]:
    """Preserve the configured model store when starting the Ollama server."""
    environment = dict(os.environ)
    configured = str(environment.get(ENV_OLLAMA_MODELS) or "").strip()
    if configured:
        return environment
    default_models = os.path.join(os.path.expanduser("~"), ".ollama", "models")
    resolved_models = os.path.realpath(default_models)
    if (
        os.path.normcase(resolved_models) != os.path.normcase(default_models)
        and os.path.isdir(resolved_models)
    ):
        # Ollama 0.40.x rejects a Windows junction in OLLAMA_MODELS while the
        # resolved target itself is valid. Pass the target to the child process
        # without changing the author's persistent filesystem layout.
        environment[ENV_OLLAMA_MODELS] = resolved_models
    return environment


def _timeout() -> float:
    configured = os.getenv(ENV_TIMEOUT)
    if configured is None or not str(configured).strip():
        model = str(os.getenv(ENV_MODEL, "") or "").strip().casefold()
        if "gemma3:" in model or "italus-gemma3" in model:
            return 180.0
        return DEFAULT_TIMEOUT_SECONDS
    try:
        return min(max(float(configured), 1.0), 180.0)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def get_status() -> dict[str, Any]:
    model = str(os.getenv(ENV_MODEL, "") or "").strip()
    endpoint = str(os.getenv(ENV_ENDPOINT, DEFAULT_ENDPOINT) or DEFAULT_ENDPOINT).strip()
    try:
        parsed = urlparse(endpoint)
        local = parsed.scheme in {"http", "https"} and parsed.hostname in _LOOPBACK
    except ValueError:
        local = False
    return {
        "adapter": MARKER,
        "provider": "ollama_local",
        "model": model,
        "endpoint": endpoint,
        "timeout_seconds": _timeout(),
        "context_tokens": _context_tokens(),
        "configured": bool(model) and local,
        "endpoint_is_local": local,
        "billable": False,
        "cloud_fallback_configured": False,
        "autostart_enabled": str(os.getenv(ENV_AUTOSTART, "false") or "false").strip().casefold() in {"1", "true", "yes", "on"},
        "startup_readiness": dict(_STARTUP_READINESS),
    }


def _tags_endpoint(endpoint: str) -> str:
    parsed = urlparse(endpoint)
    return f"{parsed.scheme}://{parsed.netloc}/api/tags"


def _embed_endpoint(endpoint: str) -> str:
    parsed = urlparse(endpoint)
    return f"{parsed.scheme}://{parsed.netloc}/api/embed"


def embed_texts(texts: list[str], *, opener=None) -> dict[str, Any]:
    """Return local semantic-recall vectors without producing a verdict.

    Embeddings select exact sentence candidates for the assertion matrix. They
    never determine PASS, FAIL, or REVIEW.
    """
    status = get_status()
    if not status["endpoint_is_local"]:
        raise LocalSemanticModelError("Local semantic embedding endpoint must use localhost/loopback.")
    values = [str(value or "").strip() for value in texts]
    if not values or any(not value for value in values):
        raise LocalSemanticModelError("Semantic embedding input must contain nonempty text.")
    model = str(os.getenv(ENV_EMBEDDING_MODEL, "nomic-embed-text") or "nomic-embed-text").strip()
    request = Request(
        _embed_endpoint(status["endpoint"]),
        data=json.dumps({"model": model, "input": values}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    transport = opener or urlopen
    try:
        with transport(request, timeout=max(status["timeout_seconds"], 180.0)) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise LocalSemanticModelError(
            f"Local semantic candidate embedding failed: {exc}",
            code="LOCAL_SEMANTIC_EMBEDDING_FAILED",
        ) from exc
    embeddings = payload.get("embeddings")
    if (
        not isinstance(embeddings, list)
        or len(embeddings) != len(values)
        or any(not isinstance(row, list) or not row for row in embeddings)
    ):
        raise LocalSemanticModelError(
            "Local semantic embedding response did not cover every input.",
            code="LOCAL_SEMANTIC_EMBEDDING_INVALID",
        )
    return {
        "model": str(payload.get("model") or model),
        "embeddings": embeddings,
        "prompt_eval_count": payload.get("prompt_eval_count"),
        "load_duration": payload.get("load_duration"),
        "total_duration": payload.get("total_duration"),
    }


def probe_readiness(*, opener=urlopen, timeout_seconds: float = 3.0) -> dict[str, Any]:
    status = get_status()
    checked_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    base = {
        "checked": True, "checked_at": checked_at, "provider": "ollama_local",
        "model": status["model"], "endpoint": status["endpoint"], "billable": False,
        "service_reachable": False, "model_installed": False, "ready": False,
    }
    if not status["configured"]:
        return {**base, "reason": "local_model_not_configured"}
    request = Request(_tags_endpoint(status["endpoint"]), headers={"Accept": "application/json"}, method="GET")
    try:
        with opener(request, timeout=min(max(float(timeout_seconds), 0.5), 10.0)) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        return {**base, "reason": "ollama_service_unreachable", "error": str(exc)}
    model_items = [item for item in payload.get("models", []) if isinstance(item, dict)]
    models = [str(item.get("name") or item.get("model") or "").strip() for item in model_items]
    installed_item = next((item for item in model_items if str(item.get("name") or item.get("model") or "").strip() == status["model"]), None)
    installed = installed_item is not None
    digest = str((installed_item or {}).get("digest") or "").strip() or None
    context_capacity = None
    capability_error = None
    if installed:
        show_request = Request(
            f"{urlparse(status['endpoint']).scheme}://{urlparse(status['endpoint']).netloc}/api/show",
            data=json.dumps({"model": status["model"]}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"}, method="POST",
        )
        try:
            with opener(show_request, timeout=min(max(float(timeout_seconds), 0.5), 10.0)) as response:
                show_payload = json.loads(response.read().decode("utf-8"))
            values = [int(value) for key, value in dict(show_payload.get("model_info") or {}).items()
                      if str(key).endswith("context_length") and str(value).isdigit()]
            context_capacity = max(values) if values else None
        except Exception as exc:
            capability_error = str(exc)
    return {
        **base, "service_reachable": True, "model_installed": installed,
        "ready": installed and bool(context_capacity),
        "reason": "ready" if installed and context_capacity else (
            "model_capability_unavailable" if installed else "configured_model_not_installed"
        ),
        "installed_models": models,
        "model_digest": digest,
        "model_context_capacity": context_capacity,
        "capability_error": capability_error,
    }


def initialize_readiness(
    *, opener=urlopen, timeout_seconds: float = 3.0,
    launcher=subprocess.Popen, sleeper=time.sleep, force_start: bool = False,
) -> dict[str, Any]:
    global _STARTUP_READINESS
    result = probe_readiness(opener=opener, timeout_seconds=timeout_seconds)
    result["autostart_enabled"] = get_status()["autostart_enabled"]
    result["autostart_attempted"] = False
    result["autostart_succeeded"] = False
    result["manual_start_requested"] = bool(force_start)
    if result.get("reason") == "ollama_service_unreachable" and (result["autostart_enabled"] or force_start):
        result["autostart_attempted"] = True
        try:
            launch_options: dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if os.name == "nt":
                launch_options["creationflags"] = int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
            launch_options["env"] = ollama_launch_environment()
            launcher(["ollama", "serve"], **launch_options)
            try:
                wait_seconds = min(max(float(os.getenv(ENV_STARTUP_WAIT, "15") or "15"), 1.0), 60.0)
            except ValueError:
                wait_seconds = 15.0
            deadline = time.monotonic() + wait_seconds
            while True:
                sleeper(min(0.5, wait_seconds))
                recovered = probe_readiness(opener=opener, timeout_seconds=timeout_seconds)
                if recovered.get("ready") is True:
                    result = recovered
                    result.update({"autostart_enabled": get_status()["autostart_enabled"], "autostart_attempted": True, "autostart_succeeded": True, "manual_start_requested": bool(force_start)})
                    break
                if time.monotonic() >= deadline:
                    result = recovered
                    result.update({"autostart_enabled": get_status()["autostart_enabled"], "autostart_attempted": True, "autostart_succeeded": False, "manual_start_requested": bool(force_start)})
                    break
        except Exception as exc:
            result["autostart_error"] = str(exc)
    _STARTUP_READINESS = result
    return dict(_STARTUP_READINESS)


def require_readiness(
    *, opener=urlopen, timeout_seconds: float = 3.0,
    launcher=subprocess.Popen, sleeper=time.sleep,
) -> dict[str, Any]:
    global _STARTUP_READINESS
    result = initialize_readiness(
        opener=opener, timeout_seconds=timeout_seconds,
        launcher=launcher, sleeper=sleeper,
    )
    if result.get("ready") is True:
        return result
    if result.get("reason") == "configured_model_not_installed":
        raise LocalSemanticModelError(
            f"Configured Ollama model is not installed: {result.get('model')}",
            code="LOCAL_SEMANTIC_MODEL_NOT_INSTALLED", details=result,
        )
    raise LocalSemanticModelError(
        f"Local Ollama semantic validator preflight failed: {result.get('reason')}: {result.get('error') or result.get('autostart_error') or 'not ready'}",
        code="LOCAL_SEMANTIC_PREFLIGHT_FAILED", details=result,
    )


def _context_tokens() -> int:
    try:
        value = int(str(os.getenv(ENV_CONTEXT, DEFAULT_CONTEXT_TOKENS) or DEFAULT_CONTEXT_TOKENS))
    except ValueError:
        value = DEFAULT_CONTEXT_TOKENS
    return min(max(value, 4096), MAX_CONTEXT_TOKENS)


def plan_context_window(
    *, system_text: str, prompt_text: str,
    reserved_output_tokens: int = RESERVED_OUTPUT_TOKENS,
    maximum_context_tokens: int = MAX_CONTEXT_TOKENS,
) -> dict[str, int]:
    # UTF-8 bytes / 3 is deliberately more conservative than the former / 4
    # estimate for prose and JSON punctuation. The safety reserve covers the
    # Ollama template and tokenizer variance.
    input_bytes = len(str(system_text or "").encode("utf-8")) + len(str(prompt_text or "").encode("utf-8"))
    estimated_input = (input_bytes + 2) // 3
    output_reserve = max(int(reserved_output_tokens), 256)
    required = estimated_input + output_reserve + CONTEXT_SAFETY_TOKENS
    maximum = min(max(int(maximum_context_tokens), 4096), MAX_CONTEXT_TOKENS)
    if required > maximum:
        raise LocalSemanticModelError(
            f"Local semantic request exceeds safe context capacity: required={required}, maximum={maximum}.",
            code="LOCAL_SEMANTIC_CONTEXT_CAPACITY_EXCEEDED",
        )
    requested = max(_context_tokens(), ((required + 1023) // 1024) * 1024)
    return {
        "estimated_input_tokens": estimated_input,
        "reserved_output_tokens": output_reserve,
        "safety_tokens": CONTEXT_SAFETY_TOKENS,
        "required_context_tokens": required,
        "requested_context_tokens": min(requested, maximum),
        "maximum_context_tokens": maximum,
    }


def _ollama_compatible_schema(value: Any) -> Any:
    """Project the canonical contract to Ollama's stable structured-output subset."""
    unsupported = {"const"}
    if isinstance(value, dict):
        return {
            key: _ollama_compatible_schema(item)
            for key, item in value.items()
            if key not in unsupported
        }
    if isinstance(value, list):
        return [_ollama_compatible_schema(item) for item in value]
    return value


def generate_json(
    *, system_text: str, prompt_text: str, response_schema: dict[str, Any], opener=None,
) -> dict[str, Any]:
    status = get_status()
    if not status["model"]:
        raise LocalSemanticModelError(f"Set {ENV_MODEL} to an installed local Ollama model.")
    if not status["endpoint_is_local"]:
        raise LocalSemanticModelError("Local semantic validation endpoint must use localhost/loopback.")
    context_plan = plan_context_window(
        system_text=system_text, prompt_text=prompt_text,
        reserved_output_tokens=RESERVED_OUTPUT_TOKENS,
        maximum_context_tokens=int(((status.get("startup_readiness") or {}).get("model_context_capacity") or MAX_CONTEXT_TOKENS)),
    )
    context_plan["requested_context_tokens"] = min(
        max(context_plan["requested_context_tokens"], int(status.get("context_tokens") or DEFAULT_CONTEXT_TOKENS)),
        context_plan["maximum_context_tokens"],
    )
    body = json.dumps({
        "model": status["model"], "system": system_text, "prompt": prompt_text,
        "stream": False, "format": _ollama_compatible_schema(response_schema),
        "keep_alive": "10m",
        "options": {
            "temperature": 0,
            "num_ctx": context_plan["requested_context_tokens"],
            "num_predict": context_plan["reserved_output_tokens"],
        },
    }, ensure_ascii=False).encode("utf-8")
    request = Request(status["endpoint"], data=body, headers={
        "Content-Type": "application/json", "Accept": "application/json",
    }, method="POST")
    transport = opener or urlopen
    attempts: list[dict[str, Any]] = []
    payload = None
    for attempt in (1, 2):
        try:
            with transport(request, timeout=status["timeout_seconds"]) as response:
                payload = json.loads(response.read().decode("utf-8"))
            attempts.append({"attempt": attempt, "status": "completed"})
            break
        except HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:2000]
            except Exception:
                detail = ""
            attempts.append({"attempt": attempt, "status": "failed", "http_status": exc.code, "detail": detail})
            if attempt == 1 and exc.code in {500, 502, 503, 504}:
                continue
            raise LocalSemanticModelError(
                f"Local Ollama semantic validator returned HTTP {exc.code}" + (f"; response={detail}" if detail else ""),
                code="LOCAL_SEMANTIC_TRANSIENT_FAILURE" if exc.code >= 500 else "LOCAL_SEMANTIC_HTTP_FAILURE",
                details={"attempts": attempts},
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            attempts.append({"attempt": attempt, "status": "failed", "error": str(exc)})
            if attempt == 1:
                continue
            raise LocalSemanticModelError(
                f"Local Ollama semantic validator is unavailable after retry: {exc}",
                code="LOCAL_SEMANTIC_TRANSIENT_FAILURE", details={"attempts": attempts},
            ) from exc
        except json.JSONDecodeError as exc:
            raise LocalSemanticModelError(
                f"Local Ollama response envelope is not JSON: {exc}",
                code="LOCAL_SEMANTIC_RESPONSE_ENVELOPE_INVALID", details={"attempts": attempts},
            ) from exc
    if not isinstance(payload, dict):
        raise LocalSemanticModelError("Local Ollama response envelope is missing.")
    returned_model = str(payload.get("model") or "").strip()
    if returned_model and returned_model != str(status["model"]):
        raise LocalSemanticModelError(
            f"Local Ollama returned model {returned_model!r}, expected {status['model']!r}.",
            code="LOCAL_SEMANTIC_MODEL_MISMATCH",
            details={"requested_model": status["model"], "returned_model": returned_model},
        )
    if payload.get("done") is False:
        raise LocalSemanticModelError(
            "Local Ollama returned an incomplete semantic response.",
            code="LOCAL_SEMANTIC_RESPONSE_INCOMPLETE",
            details={"done_reason": payload.get("done_reason")},
        )
    output = payload.get("response")
    if output is None and isinstance(payload.get("message"), dict):
        output = payload["message"].get("content")
    if not isinstance(output, str) or not output.strip():
        raise LocalSemanticModelError("Local Ollama response did not contain validator output.")
    return {
        "output_text": output.strip(), "model": returned_model or status["model"],
        "provider": "ollama_local", "context_plan": context_plan,
        "transport_attempts": len(attempts), "attempts": attempts,
        "done": payload.get("done"), "done_reason": payload.get("done_reason"),
        "prompt_eval_count": payload.get("prompt_eval_count"),
        "eval_count": payload.get("eval_count"),
    }
