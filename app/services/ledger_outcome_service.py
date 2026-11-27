"""Author-facing explanations derived from the saved attempt and its own usage records."""
import re


OUTPUT_LIMITS = {"max_tokens", "length", "max_output_tokens", "token_limit"}


def output_limit_message(call):
    ceiling = call.get("requested_output_token_ceiling")
    count = call.get("actual_output_tokens")
    if isinstance(ceiling, int) and ceiling > 0:
        count_text = f" The provider reported {count:,} output tokens." if isinstance(count, int) else ""
        return (f"The provider stopped before finishing its response. This request allowed up to "
                f"{ceiling:,} output tokens (pieces of text).{count_text}")
    return "The provider stopped before finishing because the response reached its output limit."


def attempt_outcome(intent, calls):
    """Return the known failure and matching charge, or explain the missing evidence."""
    failure = intent.get("reconciliation") or intent.get("failure") or {}
    code = failure.get("code")
    request_id = failure.get("provider_request_id")
    if code == "H5_COMPOSITION_TRUNCATED":
        message = "Drafting stopped before the chapter was complete. The editorial pass did not run."
        matches = [c for c in calls if c.get("provider_pass_role") == "composition"
                   and (not request_id or request_id == c.get("provider_request_id"))]
    elif code in {"SEMANTIC_PROVIDER_OUTPUT_TRUNCATED","SEMANTIC_PROVIDER_OUTPUT_INVALID","SEMANTIC_EVIDENCE_NOT_EXACT"}:
        message = {
            "SEMANTIC_PROVIDER_OUTPUT_TRUNCATED":"The validation response ended early. No completed validation result was saved.",
            "SEMANTIC_PROVIDER_OUTPUT_INVALID":"Italus could not read a complete set of results from the provider response.",
            "SEMANTIC_EVIDENCE_NOT_EXACT":"Italus could not match the provider’s quoted evidence to the saved draft."
        }[code]
        segment = re.search(r"\bsegment (\d+)\b", failure.get("message", ""), re.I)
        matches = ([c for c in calls if c.get("semantic_validation_batch_index") == int(segment[1])]
                   if segment else [c for c in calls if c.get("semantic_validation_batch_count") in (None,1)])
    else:
        return ("No final outcome is recorded for this request." if intent.get("status")=="provider_call_pending"
                else "The outcome of this request needs confirmation."), None
    if len(matches) == 1:
        call = matches[0]
        if call.get("provider_stop_reason") in OUTPUT_LIMITS:
            message += " " + output_limit_message(call)
        if call.get("actual_cost") is not None and call.get("currency") and call.get("usage_event_id"):
            return message, call["usage_event_id"]
    return message, None
