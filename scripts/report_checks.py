"""Print the checks of a report record (report.json) per statement, plus withheld text,
diagnostics and replaced headings. Used by the report workflows for the PR comment.

    python3 scripts/report_checks.py work/reports/NAME/report.json
"""
import json
import sys

try:
    record = json.load(open(sys.argv[1]))
except OSError:
    sys.exit(0)
for f in record["findings"]:
    s = f["semantic_support"]
    print(f'{f["id"]} {f["passage"]}: quote {f["evidence"]["status"]}; support {s["status"]}'
          f' ({s.get("reason") or "; ".join(c["reason"] for c in s.get("components", []))[:80]})')
    if (f.get("term_check") or {}).get("missing"):
        print(f'   terms not in the passage or source label: {", ".join(f["term_check"]["missing"])}')
    print(f'   statement: {f["content"]["statement"][:160]}')
    print(f'   quote:     {f["quote"][:160]}')
print(f'used statements: {", ".join(record.get("used_findings", [])) or "none"}; '
      f'published: {record.get("published")}')
for d in record.get("diagnostics", []):
    print(f'{d["step"]} {",".join(d["items"])}: {d["error"]}; reply starts: {d["reply_start"][:300]!r}')
for q in record.get("quarantine", []):
    print(f'withheld {q["where"]}: {"; ".join(q["reasons"])[:120]}')
    print(f'   text: {q["text"][:200]}')
for s in record["report"].get("sections", []):
    if s.get("proposed_heading") and s["proposed_heading"] != s["heading"]:
        print(f'heading replaced: {s["proposed_heading"][:120]} -> {s["heading"]}')
