"""Pre-project planning with the same output policy used by chapter generation."""
from datetime import datetime, timezone

from app.services import generation_service, provider_credential_service, provider_model_catalog_service
from app.services.provider_preflight_service import _provider_model_probe


# Published output limits checked 2026-11-27. Only exact model IDs inherit a limit.
PUBLISHED_OUTPUT = {
    "anthropic": {"claude-haiku-4-5-20251001": 64000, "claude-sonnet-5": 128000,
                  "claude-opus-5": 128000, "claude-fable-5-2": 128000},
    "openai": {"gpt-5.6-sol": 128000, "gpt-5.6-terra": 128000, "gpt-5.6-luna": 128000},
}


def models():
    result = []
    for provider in PUBLISHED_OUTPUT:
        accepted = provider_model_catalog_service.accepted_model_ids(provider)
        for model in dict.fromkeys((*accepted, *PUBLISHED_OUTPUT[provider])):
            entry = provider_model_catalog_service.get_model(provider, model) or {}
            name = entry.get("display_name") or ("Claude Fable 5.2" if model == "claude-fable-5-2" else model)
            result.append({"provider":provider,"model":model,"name":name,"selectable":model in accepted})
    return result


def check(provider, model, words, live):
    choice = next((m for m in models() if (m["provider"],m["model"])==(provider,model)),None)
    if choice is None:
        raise ValueError("Select an exact model from the planning list.")
    contract = generation_service.derive_output_length_contract(words,words)
    ceiling = contract["requested_output_token_ceiling"]
    maximum = PUBLISHED_OUTPUT[provider].get(model)
    basis = "Published specification · checked Nov 27, 2026" if maximum else "Output limit unavailable"
    url = ("https://platform.claude.com/docs/en/models/overview" if provider=="anthropic"
           else "https://developers.openai.com/api/docs/models/" + model)
    access = "Account access has not been tested."
    if live:
        try:
            secret = provider_credential_service.resolve_api_key(provider)
        except provider_credential_service.ProviderCredentialError:
            secret = None
        if secret:
            probe = _provider_model_probe(provider, model, secret, timeout_seconds=12)
            if probe.get("status")=="pass" and probe.get("returned_model_id")==model:
                access = "Your provider account can access this exact model."
                reported = probe.get("model",{}).get("max_tokens")
                if type(reported) is int and reported > 0:
                    maximum = reported
                    basis = "Provider returned this output limit during your account check"
            else:
                access = {
                    "AUTHENTICATION_FAILED":"The provider rejected this account’s credentials or permissions.",
                    "MODEL_NOT_AVAILABLE":"The provider could not find this exact model for this account.",
                    "MODEL_IDENTITY_MISMATCH":"The provider returned a different model ID.",
                    "PROVIDER_RATE_LIMITED":"The provider rate-limited the account check. Try again later.",
                }.get(probe.get("code"),"The provider could not confirm access to this exact model.")
        else:
            access = "To check account access, configure a key in Provider Settings and try again."
    if maximum is None:
        outcome = "Output capacity unverified"
    elif ceiling <= maximum:
        outcome = "Planned output allowance fits"
    elif contract["estimated_tokens_at_hard_maximum"] <= maximum:
        outcome = "Current request exceeds the model limit; only the prose estimate fits"
    else:
        outcome = "Chapter estimate exceeds the model limit"
    return {**choice, "words":words,"requested":ceiling,"maximum":maximum,"basis":basis,"source":url,
            "access":access,"outcome":outcome,"checked_at":datetime.now(timezone.utc).isoformat()}
