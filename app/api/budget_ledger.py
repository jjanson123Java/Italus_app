"""Project spending and immutable, independently removable report snapshots."""
import csv
import io
import re
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.api.book_ledger import read_snapshot, remove_snapshot, render_download, write_snapshot
from app.projects import project_loader
from app.services import provider_generation_receipt_service as generations
from app.services import provider_usage_service as usage
from app.services.ledger_outcome_service import OUTPUT_LIMITS, attempt_outcome, output_limit_message


router = APIRouter(prefix="/api/project/{project_id}/budget-ledger", tags=["Budget Ledger"])
BASIS = ("Recorded costs use the provider's final token usage and the prices in effect for each call. "
         "Totals include archived drafts and calls with recorded usage even when the draft or validation failed. "
         "Calls awaiting usage are excluded. These calculated costs have not yet been compared with a provider invoice; "
         "invoice discounts, credits, taxes, and rounding may differ.")

CSV_CALL_FIELDS = {
    "Recorded at": "recorded_at", "Chapter": "location", "Provider": "provider_id", "Model": "model_id",
    "Currency": "currency", "Call cost": "actual_cost", "Running project cost": "running_cost",
    "Input tokens": "actual_input_tokens", "Output tokens": "actual_output_tokens",
    "Cache read tokens": "cache_read_tokens", "Cache write tokens": "cache_write_tokens",
    "Usage event": "usage_event_id",
}


def manifest_for(project_id):
    try:
        return project_loader.load_manifest(project_id)
    except (project_loader.ProjectNotFoundError, project_loader.InvalidProjectIdError) as exc:
        raise HTTPException(404, "Project not found.") from exc


def directory(project_id):
    manifest_for(project_id)
    return project_loader.project_dir(project_id) / "budget_ledger_reports"


@router.get("")
def get_ledger(project_id: str, book: int = 0, chapter: int = 0):
    manifest = manifest_for(project_id)
    if not (0 <= book <= manifest.book_count and 0 <= chapter <= manifest.chapters_per_book) or (chapter and not book):
        raise HTTPException(422, "Choose a book before selecting a chapter within this project.")
    try:
        chapter_plan = project_loader.read_json(project_loader.project_dir(project_id) / "chapter_plan.json", {})
        chapter_titles = {
            (int(book_row.get("book_number", 0)), int(chapter_row.get("chapter_number", 0))):
                str(chapter_row.get("chapter_title") or chapter_row.get("title") or "").strip()
            for book_row in chapter_plan.get("books", [])
            for chapter_row in book_row.get("chapters", [])
        }
        data = usage.read_budget_ledger(project_id)
        pending = []
        by_operation = defaultdict(list)
        explanations = {}
        for call in data["calls"]:
            semantic_id = call.get("semantic_validation_id")
            if semantic_id:
                by_operation["Validation",semantic_id].append(call)
            elif not call["operation"].startswith("Escalated validation"):
                by_operation["Generation",call["generation_id"]].append(call)
        usage_dir = project_loader.project_dir(project_id) / "usage"
        locations = {}
        wanted = {row["generation_id"] for row in data["calls"]}
        for file in (usage_dir / "provider_generation_receipts").glob("*.json"):
            if file.stem in wanted:
                receipt = generations.get_receipt(project_id, file.stem)
                if receipt:
                    locations[file.stem] = (receipt["book_number"], receipt["chapter_number"])
        for folder, field, title in (("provider_execution_intents", "generation_id", "Generation"),
                                     ("semantic_validation_intents", "semantic_validation_id", "Validation")):
            for file in (usage_dir / folder).glob("*.json"):
                try:
                    intent = project_loader.read_json(file)
                except FileNotFoundError:
                    continue
                identity = intent.get("identity") or {}
                gid = intent.get("generation_id") or identity.get("generation_id")
                if (field == "generation_id" and intent.get("project_id") == project_id and gid
                        and identity.get("book_number") and identity.get("chapter_number")):
                    location = (identity["book_number"], identity["chapter_number"])
                    if locations.setdefault(gid, location) != location:
                        raise ValueError("The generation records disagree about the chapter.")
                if intent.get("status") in ("reconciliation_required", "provider_call_pending"):
                    if identity.get("provider_id") == "ollama_local":
                        continue
                    message, charge_id = attempt_outcome(intent, by_operation[title,intent[field]])
                    if charge_id:
                        explanations[charge_id] = message
                    else:
                        pending.append({"operation": title, "id": intent[field], "status": intent["status"],
                                        "generation_id": gid, "explanation": message + " Provider usage for this attempt still needs confirmation."})
        def in_scope(gid):
            number, ch = locations.get(gid, (None, None))
            return (not book or number == book) and (not chapter or ch == chapter)

        calls = []
        totals = {}
        models = {}
        for row in data["calls"]:
            gid = row["generation_id"]
            if not in_scope(gid):
                continue
            number, ch = locations.get(gid, (None, None))
            row["book_number"] = number
            row["chapter_number"] = ch
            row["chapter_title"] = chapter_titles.get((number, ch), "") if number and ch else ""
            row["location"] = (f"Book {number}, Chapter {ch}" + (f" — {row['chapter_title']}" if row["chapter_title"] else "")) if number and ch else "Chapter unassigned"
            row["explanation"], row["references"] = explain_call(row, explanations.get(row["usage_event_id"]))
            calls.append(row)
            code = row["currency"]
            amount = Decimal(row["actual_cost"])
            totals[code] = totals.get(code, Decimal(0)) + amount
            key = (row["provider_id"], row["model_id"])
            groups = models.setdefault(code, {})
            count, cost = groups.get(key, (0, Decimal(0)))
            groups[key] = count + 1, cost + amount
        scope_title = chapter_titles.get((book, chapter), "") if chapter else ""
        scope = (f"Book {book}, Chapter {chapter}" + (f" — {scope_title}" if scope_title else "")) if chapter else f"Book {book}" if book else "Entire project"
        return {"project": manifest.project_name, "basis": BASIS, "scope": scope, "books": manifest.book_count,
                "chapters": manifest.chapters_per_book, "calls": calls, "breakdown": model_tables(models),
                "chapter_titles": {str(ch): title for (book_number, ch), title in chapter_titles.items()
                                   if book and book_number == book},
                "totals": {k: format(v, "f") for k, v in totals.items()},
                "pending": [item for item in pending if in_scope(item["generation_id"])],
                "unassigned": sum(row["generation_id"] not in locations for row in data["calls"])}
    except (ValueError, OSError, generations.ProviderGenerationReceiptError) as exc:
        raise HTTPException(409, "The recorded project costs could not be verified. " + str(exc)) from exc


def model_tables(models):
    tables = []
    for currency, groups in sorted(models.items()):
        prefix = "$" if currency == "USD" else currency + " "
        def money(value):
            return prefix + format(value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP), "f")
        table = [["Model", "Calls", f"Total Cost ({currency})", "Avg. Cost per Call"]]
        count_total = 0
        cost_total = Decimal(0)
        names = [model for _, model in groups]
        for (provider, model), (count, cost) in sorted(groups.items(), key=lambda item: (-item[1][1], item[0])):
            label = f"{provider} / {model}" if names.count(model) > 1 else model
            table.append([label, str(count), money(cost), money(cost / count)])
            cost_total += cost
            count_total += count
        table.append(["Total", str(count_total), money(cost_total), money(cost_total / count_total)])
        tables.append(table)
    return tables


def explain_call(call, recorded_outcome=None):
    operation = call["operation"]
    if operation.startswith("Escalated validation"):
        purpose = ("Italus automatically identified unresolved items in Validation Results for this saved draft "
                   "and asked the provider to review them. The review added no manuscript words.")
        if " · Batch " in operation:
            part, count = operation.split(" · Batch ")[1].split(" of ")
            if count == "1":
                purpose += " This review used one billable request."
            else:
                purpose += (f" Italus divided the review into {count} planned requests so each response could "
                            f"fit within its output token limit. This entry records the charge for request {part} of {count}.")
    elif operation.endswith("Composition pass"):
        purpose = "Italus asked the provider to write the first draft from the chapter plan and writing rules."
    elif operation.endswith("Editorial pass"):
        purpose = "Italus sent the first draft back to the provider to revise it against the writing requirements."
    elif "replacement" in operation.lower() or "repair" in operation.lower():
        purpose = "Italus asked the provider for a revised chapter draft."
    elif operation == "Generation":
        purpose = "Italus asked the provider to generate chapter prose."
    else:
        purpose = f"Italus recorded a provider call for {operation.lower()}."
    output = "review" if operation.startswith("Escalated validation") else "response"
    currency = call["currency"]
    explanation = [purpose, f"This call cost {currency} {call['actual_cost']}. It brought recorded spending "
                   f"across the project to {currency} {call['running_cost']} in this currency."]
    if call["actual_input_tokens"] is not None and call["actual_output_tokens"] is not None:
        explanation.append(f"The provider counted {int(call['actual_input_tokens']):,} input tokens for the request and "
                           f"{int(call['actual_output_tokens']):,} output tokens for its {output}. Tokens are units of text used for billing.")
    else:
        explanation.append("A complete input and output token breakdown is unavailable for this entry.")
    reads, writes = call["cache_read_tokens"] or 0, call["cache_write_tokens"] or 0
    explanation.append(f"The provider recorded {reads:,} tokens read from its prompt cache and {writes:,} written to it."
                       if reads or writes else "The provider recorded no prompt-cache reads or writes for this call.")
    stop = call["provider_stop_reason"]
    if recorded_outcome:
        explanation.append(recorded_outcome)
    elif stop == "end_turn":
        explanation.append("The provider finished its response normally.")
    elif stop in OUTPUT_LIMITS:
        explanation.append(output_limit_message(call))
    elif call["provider_status"] == "completed":
        explanation.append("The provider marked this request complete.")
    explanation.append("The charge has been matched to a provider invoice." if call["provider_invoice_reconciled"]
                       else "Italus calculated this charge from provider-reported usage and the saved rates. It has not yet been compared with a provider invoice.")
    references = [(label, call[key]) for label, key in (
        ("Chapter draft this call belongs to", "generation_id"), ("Validation review these requests belong to", "semantic_validation_id"),
        ("Italus entry for this individual charge", "usage_event_id"), ("Provider reference for tracing this request", "provider_request_id"),
        ("Saved rate schedule used for this charge", "pricing_version_id"), ("Provider’s recorded request status", "provider_status"),
        ("Provider’s recorded reason for ending the response", "provider_stop_reason")) if call[key]]
    return explanation, references


@router.post("/reports", status_code=201)
def save_report(project_id: str, book: int = 0, chapter: int = 0):
    data = get_ledger(project_id, book, chapter)
    stamp = datetime.now(timezone.utc).isoformat()
    rows = [("label", "Budget Ledger"), ("title", data["project"]),
            ("meta", data["scope"] + " · Prepared " + stamp), ("heading", "Cost Breakdown by Model")]
    rows.extend(("table", table) for table in data["breakdown"])
    if not data["calls"]:
        rows.append(("text", "No recorded charges."))
    rows.extend([("meta", BASIS), ("heading", "Individual calls · Newest first")])
    newest = sorted(reversed(data["calls"]), key=lambda call: datetime.fromisoformat(
        call["recorded_at"].replace("Z", "+00:00")).timestamp() if call["recorded_at"] else float("-inf"), reverse=True)
    for n, call in enumerate(newest, 1):
        rows.extend([("heading", f"{n}. {call['location']} · {call['operation']}"),
                     ("meta", f"{call['recorded_at']} · {call['provider_id']} / {call['model_id']}")])
        rows.extend(("text", sentence) for sentence in call["explanation"])
        rows.extend(("meta", label + " · " + value) for label, value in call["references"])
    if data["pending"]:
        rows.extend([("heading", "Operations needing confirmation"),
                     ("text", "Any recorded charges for these operations are already included above.")])
        for intent in data["pending"]:
            rows.append(("meta", f"{intent['operation']} · {intent['id']} · {intent['explanation']}"))
    if book and data["unassigned"]:
        rows.append(("meta", f"{data['unassigned']} project calls have no chapter assignment and appear only in the project report."))
    record = {"project_id": project_id, "created": stamp, "rows": rows, "scope": data["scope"],
              "call_fields": [{label: call[field] for label, field in CSV_CALL_FIELDS.items()} for call in newest],
              "call_count": len(data["calls"]), "totals": data["totals"]}
    return {"key": write_snapshot(directory(project_id), record), "created": stamp}


@router.get("/reports")
def list_reports(project_id: str):
    root = directory(project_id)
    reports = []
    for path in root.glob("*.json"):
        try:
            report = read_snapshot(root, path.stem)
        except HTTPException as exc:
            if exc.status_code == 404:
                continue
            raise
        reports.append({"key": path.stem, "created": report["created"], "call_count": report["call_count"],
                        "totals": report["totals"], "scope": report.get("scope", "Entire project")})
    return sorted(reports, key=lambda report: report["created"], reverse=True)


@router.get("/reports/{key}/{fmt}")
def download(project_id: str, key: str, fmt: str):
    report = read_snapshot(directory(project_id), key)
    if fmt == "xlsx":
        from app.services.budget_statement_service import build_statement
        return Response(build_statement(report, key),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Cache-Control": "no-store",
                                 "Content-Disposition": f'attachment; filename="Budget-Statement-{key[:10]}.xlsx"'})
    if fmt == "csv":
        return budget_csv(report, key)
    return render_download(report, fmt, "Budget-Ledger-" + key[:10])


def budget_csv(report, key):
    """Export the verified snapshot, including reports saved before structured call fields existed."""
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["Record type", "Description", *CSV_CALL_FIELDS,
                                                "Calls", "Total cost", "Avg. cost per call", "Saved detail"])
    writer.writeheader()

    def write(values):
        # Spreadsheet programs can evaluate formulas even inside a quoted CSV field.
        for field, value in values.items():
            if isinstance(value, str) and (value.startswith(("\t", "\r", "\n"))
                                          or value.lstrip().startswith(("=", "+", "-", "@"))):
                values[field] = "'" + value
        writer.writerow(values)

    structured = report.get("call_fields", [])
    rows = report["rows"]
    i = 0
    while i < len(rows):
        kind, value = rows[i]
        i += 1
        if kind == "table":
            currency = value[0][2].removeprefix("Total Cost (").removesuffix(")")
            prefix = "$" if currency == "USD" else currency + " "
            for n, (model, calls, total, average) in enumerate(value[1:], 1):
                write({"Record type": "Total" if n == len(value)-1 else "Model subtotal",
                       "Model": model, "Calls": calls, "Currency": currency,
                       "Total cost": total.removeprefix(prefix), "Avg. cost per call": average.removeprefix(prefix)})
            continue
        number = re.match(r"^(\d+)\. ", value) if kind == "heading" else None
        if number:
            index = int(number[1]) - 1
            detail = []
            while i < len(rows) and rows[i][0] in ("text", "meta", "metric"):
                detail.append(rows[i][1])
                i += 1
            fields = structured[index] if 0 <= index < len(structured) else {}
            write({"Record type": "Call", "Description": value, **fields, "Saved detail": "\n".join(detail)})
        else:
            write({"Record type": "Report", "Description": value})
    return Response(stream.getvalue().encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control": "no-store",
                             "Content-Disposition": f'attachment; filename="Budget-Ledger-{key[:10]}.csv"'})


@router.delete("/reports/{key}")
def delete_report(project_id: str, key: str):
    return remove_snapshot(directory(project_id), key)
