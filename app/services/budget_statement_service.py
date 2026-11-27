"""Build the Excel billing statement exclusively from an integrity-checked report snapshot."""
import io
import re
import textwrap
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal

import xlsxwriter


REFERENCES = (
    ("Generation ID", "Chapter draft this call belongs to", "Generation"),
    ("Escalation ID", "Validation review these requests belong to", "Escalation"),
    ("Usage event ID", "Italus entry for this individual charge", "Usage event"),
    ("Provider request ID", "Provider reference for tracing this request", "Provider request"),
    ("Pricing version", "Saved rate schedule used for this charge", "Pricing version"),
    ("Provider status", "Provider’s recorded request status", "Provider status"),
    ("Stop reason", "Provider’s recorded reason for ending the response", "Stop reason"),
)


def _legacy_fields(lines):
    """Read the two historical report layouts; absent values stay blank."""
    fields = {}
    for s in lines:
        stamp = re.fullmatch(r"(\S+) · (.+?) / (.+)", s)
        if stamp:
            fields.update(zip(("Recorded at", "Provider", "Model"), stamp.groups()))
        charge = re.fullmatch(r"This call cost (\w+) ([\d.]+)\. It brought recorded spending across the project to \1 ([\d.]+) in this currency\.", s)
        if charge:
            fields.update(zip(("Currency", "Call cost", "Running project cost"), charge.groups()))
        metric = re.fullmatch(r"([A-Z]{3}) ([\d.]+)", s)
        if metric:
            fields["Currency"], fields["Call cost"] = metric.groups()
        balance = re.fullmatch(r"Running project cost in \w+ · ([\d.]+)", s)
        if balance:
            fields["Running project cost"] = balance[1]
        usage = re.match(r"The provider counted ([\d,]+) input tokens for the request and ([\d,]+) output tokens", s)
        cache = re.match(r"The provider recorded ([\d,]+) tokens read from its prompt cache and ([\d,]+) written", s)
        if usage:
            fields["Input tokens"], fields["Output tokens"] = [int(x.replace(",", "")) for x in usage.groups()]
        if cache:
            fields["Cache read tokens"], fields["Cache write tokens"] = [int(x.replace(",", "")) for x in cache.groups()]
        if s == "The provider recorded no prompt-cache reads or writes for this call.":
            fields.update({"Cache read tokens": 0, "Cache write tokens": 0})
        old = re.fullmatch(r"Tokens · (\d+) input · (\d+) output · (\d+) cache read · (\d+) cache write", s)
        if old:
            fields.update(zip(("Input tokens", "Output tokens", "Cache read tokens", "Cache write tokens"), map(int, old.groups())))
    return fields


def _read_statement(report):
    blocks, pending, notes = [], [], []
    current = None
    in_pending = False
    project = report["project_id"]
    for kind, value in report["rows"]:
        if kind == "title":
            project = value
        if kind == "heading":
            current = None
            in_pending = value in {"Pending or unresolved operations", "Operations needing confirmation"}
            match = re.fullmatch(r"\d+\. (.+)", value)
            if match:
                current = (match[1], [])
                blocks.append(current)
        elif kind == "meta" and in_pending and value.count(" · ") == 2:
            pending.append(value.split(" · "))
        elif isinstance(value, str) and "have no chapter assignment" in value:
            notes.append(value)
        elif current is not None:
            current[1].append((kind, value))
    records = []
    stored = report.get("call_fields")
    if len(blocks) != report["call_count"] or (stored is not None and len(stored) != len(blocks)):
        raise ValueError("The saved call count does not match the report detail.")
    for index, (heading, entries) in enumerate(blocks):
        lines = [v for _, v in entries]
        f = dict(stored[index]) if stored is not None else _legacy_fields(lines)
        parts = re.fullmatch(r"(Book \d+, Chapter \d+|Chapter unassigned) · (.+)", heading)
        operation = parts[2] if parts else heading
        stamp = f.get("Recorded at")
        try:
            when = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
        except (ValueError, AttributeError):
            when = None
        refs = dict(line.split(" · ", 1) for k, line in entries if k == "meta" and " · " in line)
        reference_values = [refs.get(label) or refs.get(old) for _, label, old in REFERENCES]
        known = {label for _, label, _ in REFERENCES} | {old for _, _, old in REFERENCES}
        extra = [s for k, s in entries if k == "meta" and s.split(" · ", 1)[0] not in known
                 and s != f"{stamp} · {f.get('Provider')} / {f.get('Model')}"]
        body = [v for k, v in entries if k in ("text", "metric")]
        records.append(dict(f, when=when, original=stamp, operation=operation,
                            location=f.get("Chapter") or (parts[1] if parts else "Chapter unassigned"),
                            activity="Validation" if operation.startswith("Escalated validation") else "Drafting",
                            refs=reference_values, body=body, extra=extra))
    records.sort(key=lambda r: r["when"] or datetime.min, reverse=True)
    return project, records, pending, notes


def build_statement(report, key):
    project, calls, pending, notes = _read_statement(report)
    stream = io.BytesIO()
    with xlsxwriter.Workbook(stream, {"in_memory": True, "strings_to_formulas": False,
                                      "strings_to_urls": False}) as wb:
        summary, register, receipts, open_items = [wb.add_worksheet(name) for name in
            ("Billing summary", "Call register", "Receipt details", "Open items")]
        def fmt(**props):
            return wb.add_format(dict({"font_name":"Calibri", "font_size":11, "font_color":"#173532",
                                       "valign":"vcenter"}, **props))
        title = fmt(bg_color="#163A39", font_color="white", font_size=16, bold=True, align="left")
        sub = fmt(bg_color="#E8F0EC")
        band = fmt(bg_color="#21625C", font_color="white", bold=True, font_size=12)
        head = fmt(bg_color="#E1F0EB", bold=True, text_wrap=True)
        centered_head = fmt(bg_color="#E1F0EB", bold=True, text_wrap=True, align="center")
        centered_band = fmt(bg_color="#21625C", font_color="white", bold=True, font_size=12, align="center")
        wrap = fmt(text_wrap=True, valign="top")
        centered = fmt(align="center")
        centered_top = fmt(align="center", valign="top")
        date_style = fmt(num_format="mmm d, yyyy", align="center")
        time_style = fmt(num_format="mmm d, yyyy hh:mm:ss", align="center")
        cost = fmt(num_format="#,##0.000000", align="center")
        pct = fmt(num_format="0.0%", align="center")
        total_label = fmt(bg_color="#163A39", font_color="white", bold=True, align="left")
        total_styles = [fmt(bg_color="#163A39", font_color="white", bold=True, num_format=n, align="center")
                        for n in ("General", "#,##0.000000", "0.0%")]
        scope = report.get("scope", "Entire project")
        currencies = sorted(report.get("totals", {}))
        days = sorted({c["when"].date() for c in calls if c["when"]})
        subtitle = "    •    ".join(filter(None, [scope, f"{days[0]} to {days[-1]} UTC" if days else "",
                                                   ", ".join(currencies)]))
        def setup(sheet, widths, name, detail):
            sheet.hide_gridlines(2)
            for i, width in enumerate(widths):
                sheet.set_column(i, i, width)
            sheet.merge_range(0, 0, 0, len(widths)-1, name, title)
            sheet.merge_range(1, 0, 1, len(widths)-1, detail, sub)
            sheet.set_row(0, 33)
            sheet.set_row(1, 25)
            sheet.set_landscape()
            sheet.fit_to_pages(1, 0)

        def table(sheet, name, headers, count, centered_columns=()):
            sheet.freeze_panes(5, 0)
            sheet.repeat_rows(4)
            sheet.set_row(4, 32)
            if count:
                sheet.add_table(4, 0, 4+count, len(headers)-1, {"name":name, "style":"Table Style Light 9",
                                "columns":[{"header":h, "header_format":centered_band if j in centered_columns else band}
                                           for j, h in enumerate(headers)]})
            else:
                for j, h in enumerate(headers):
                    sheet.write(4, j, h, centered_head if j in centered_columns else head)
                sheet.write(5, 0, "No entries.")

        setup(register, [9,26,24,17,39,31,19,23,16,16,18,16,16,12], "Billable call register",
              "Newest charge first   /   Match the call number to its supporting receipt.")
        setup(receipts, [9,33,53,61,54,50,49,58,47,33,23,23,49], "Receipt details",
              "Original ledger explanations and provider references for each call.")
        receipts.merge_range(2, 0, 2, 11, f"Saved {report['created']}   /   Snapshot SHA-256 {key}")
        register_styles = {0:centered, 1:time_style, 6:cost, 7:cost, 8:centered, 9:centered,
                           11:centered, 12:centered, 13:centered}
        table(register, "BillableCalls", ["Call","Recorded (UTC)","Book / chapter","Activity","Operation / batch",
              "Model","Charge","Project balance","Input tokens","Output tokens","Provider","Cache reads","Cache writes","Currency"],
              len(calls), register_styles)
        table(receipts, "ProviderReceipts", ["Call","Original timestamp","Purpose","Usage and charge explanation",
              "Completion and invoice status", *[r[0] for r in REFERENCES],"Other saved details"], len(calls), (0,))
        by_model, by_day = defaultdict(list), defaultdict(list)
        for i, c in enumerate(calls):
            row, number = 5+i, len(calls)-i
            money = Decimal(str(c["Call cost"])) if c.get("Call cost") is not None else None
            balance = c.get("Running project cost")
            vals = [number,c["when"],c["location"],c["activity"],c["operation"],c.get("Model"),money,
                    Decimal(str(balance)) if balance is not None else None,c.get("Input tokens"),c.get("Output tokens"),
                    c.get("Provider"),c.get("Cache read tokens"),c.get("Cache write tokens"),c.get("Currency")]
            for j, v in enumerate(vals):
                register.write(row, j, v, register_styles.get(j))
            body = c["body"]
            detail = [number,c["original"],next(iter(body),""),"\n".join(body[1:4]),"\n".join(body[4:]),*c["refs"],"\n".join(c["extra"])]
            receipts.write(row, 0, number, centered_top)
            receipts.write_row(row, 1, detail[1:], wrap)
            heights = [sum(max(1,len(textwrap.wrap(line, width))) for line in str(v or "").split("\n"))
                       for v, width in zip(detail[2:5], (47,54,48))]
            receipts.set_row(row, min(409, max(heights)*17+20))
            by_model[c.get("Currency"),c.get("Provider"),c.get("Model")].append(c)
            by_day[c.get("Currency"),c["when"].date() if c["when"] else None].append(c)

        setup(open_items, [23,58,63], "Open billing items", f"{scope}   •   Status when the report was saved")
        open_items.merge_range(2,0,2,2,"Recorded charges for these operations are included in the summary.")
        table(open_items,"PendingItems",["Operation","Operation ID","Recorded status"],len(pending))
        for i, item in enumerate(pending,5):
            open_items.write_row(i,0,item)
            open_items.write(i,2,item[2],wrap)
            open_items.set_row(i, max(24, 17*len(textwrap.wrap(item[2], 55))+6))
        setup(summary,[37,19,21,21,20,21,20],f"{project}  /  Provider billing statement",subtitle)
        last = max(6,5+len(calls))
        def col(letter):
            return f"'Call register'!${letter}$6:${letter}${last}"
        def formula(row, j, expr, value, style=cost):
            summary.write_formula(row,j,"="+expr,style,float(value))
        def section(row, label):
            summary.merge_range(row,0,row,6,label,band)
            summary.set_row(row,24)
        def header(row, labels, text_columns=()):
            for j, label in enumerate(labels):
                summary.write(row,j,label,head if j in text_columns else centered_head)
            summary.set_row(row,29)
        r=3
        for currency in currencies:
            saved_total = Decimal(report["totals"][currency])
            eligible = [c for c in calls if c.get("Currency")==currency]
            section(r,"Cost breakdown by model  /  "+currency)
            header(r+1,["Provider model","Provider","Calls","Recorded cost","Avg. per call","Share of cost","Output tokens"], (0, 1))
            r+=2
            first=r
            def amount(group):
                return sum((Decimal(str(c["Call cost"])) for c in group if c.get("Call cost") is not None), Decimal(0))
            grouped = sorted(((p,m,v) for (code,p,m),v in by_model.items() if code==currency),
                             key=lambda item:(-amount(item[2]),str(item[0]),str(item[1])))
            sumrow=r+len(grouped)
            # Currency and provider/model criteria use cell references, including user-supplied names.
            for provider,model,group in grouped:
                n=r+1
                summary.write(r,0,model or "")
                summary.write(r,1,provider or "")
                # Escape wildcard characters so a model ID is always matched literally.
                def criterion(cell):
                    return f'"="&SUBSTITUTE(SUBSTITUTE(SUBSTITUTE({cell},"~","~~"),"*","~*"),"?","~?")'
                criteria=f'{col("N")},"{currency.replace(chr(34), chr(34)*2)}",{col("F")},{criterion("A"+str(n))},{col("K")},{criterion("B"+str(n))}'
                val=amount(group)
                formula(r,2,f"COUNTIFS({criteria})",len(group),centered)
                formula(r,3,f'SUMIFS({col("G")},{criteria})',val)
                formula(r,4,f"IFERROR(D{n}/C{n},0)",val/len(group))
                denom=amount(eligible)
                formula(r,5,f"IFERROR(D{n}/D${sumrow+1},0)",val/denom if denom else 0,pct)
                formula(r,6,f'SUMIFS({col("J")},{criteria})',sum(c.get("Output tokens") or 0 for c in group),centered)
                r+=1
            subtotal=amount(eligible)
            summary.write(r,0,"Total recorded",total_label)
            for j,v in ((2,len(eligible)),(3,subtotal),(5,1 if subtotal else 0),(6,sum(c.get("Output tokens") or 0 for c in eligible))):
                letter=chr(65+j)
                formula(r,j,f"SUM({letter}{first+1}:{letter}{r})" if r>first else "0",v,total_styles[1 if j==3 else 2 if j==5 else 0])
            formula(r,4,f"IFERROR(D{r+1}/C{r+1},0)",subtotal/len(eligible) if eligible else 0,total_styles[1])
            r+=2
            section(r,"Daily billing activity  /  "+currency)
            header(r+1,["Billing day (UTC)","Calls","Drafting","Validation","Daily charge","Closing balance"])
            r+=2
            start=r
            running=Decimal(0)
            for day, group in sorted(((d,g) for (code,d),g in by_day.items() if code==currency),key=lambda item:(item[0] is None,item[0])):
                n=r+1
                summary.write(r,0,day or "Unrecorded date",date_style if day else centered)
                match=(f'{col("B")},">="&A{n},{col("B")},"<"&(A{n}+1)' if day else f'{col("B")},""')
                match+=f',{col("N")},"{currency.replace(chr(34), chr(34)*2)}"'
                formula(r,1,f"COUNTIFS({match})",len(group),centered)
                for j,activity in ((2,"Drafting"),(3,"Validation")):
                    formula(r,j,f'SUMIFS({col("G")},{match},{col("D")},"{activity}")',amount([c for c in group if c["activity"]==activity]))
                charge=amount(group)
                running+=charge
                formula(r,4,f"SUM(C{n}:D{n})",charge)
                formula(r,5,f"F{n-1}+E{n}" if r>start else f"E{n}",running)
                r+=1
            summary.write(r,0,"Period total",total_label)
            for j,v in ((1,len(eligible)),(2,amount([c for c in eligible if c["activity"]=="Drafting"])),
                        (3,amount([c for c in eligible if c["activity"]=="Validation"])),(4,running),(5,running)):
                letter=chr(65+j)
                expr=f"F{r}" if j==5 else f"SUM({letter}{start+1}:{letter}{r})"
                formula(r,j,expr if r>start else "0",v,total_styles[int(j!=1)])
            r+=2
            summary.write(r,0,"Saved report total")
            summary.write_number(r,2,float(saved_total),cost)
            summary.write(r,3,"Difference")
            formula(r,5,f"ROUND(E{r-1}-C{r+1},12)",running-saved_total)
            r+=2
        if not currencies:
            summary.write(r,0,"No recorded charges.")
            r+=2
        section(r,"Accounting basis")
        messages=["Charges use final provider usage and the rates saved for each request. Invoice adjustments may differ.",
                  "Closing balance accumulates charges in the selected scope. The Call register also shows the project balance at posting.",
                  f"Open items lists {len(pending)} operations awaiting resolution.", *notes]
        if any(c.get("Call cost") is None or not c.get("Currency") for c in calls):
            messages.append("Some historical charges lack numeric detail. Compare the available charges with the saved report total.")
        for offset,message in enumerate(messages,1):
            summary.merge_range(r+offset,0,r+offset,6,message,wrap)
            summary.set_row(r+offset,28)
    return stream.getvalue()
