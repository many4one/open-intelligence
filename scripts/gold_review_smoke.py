"""Browser smoke test of the gold review page (workflow gold-review.yml): the codespace start
path on 127.0.0.1:8501. SMOKE_PHASE=first saves a decision for G66, loads the optional
sources and backs up to the (local) review branch; SMOKE_PHASE=restart checks after a
server restart that the decision is still shown; SMOKE_PHASE=proxy saves behind a proxy that
rewrites the Origin. SMOKE_PHASE=final opens the FINAL gold files with the owner's decisions
the finalization adopted: every span adopted, nothing open or stale, the decisions shown as
taken over. Writes screenshots to shots/ and reports every step as a GitHub annotation."""

from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

URL = os.environ.get("SMOKE_URL", "http://127.0.0.1:8501")
PHASE = os.environ.get("SMOKE_PHASE", "first")


PASSED: list[str] = []


def note(kind: str, text: str):
    if kind == "notice":            # GitHub keeps at most 10 notices per step: one summary per phase
        PASSED.append(text)
        return
    print(f"::{kind} title=smoke {PHASE}::{text}", flush=True)


def radio_group(page, label: str):
    return page.locator('[data-testid="stRadio"]').filter(has_text=label)


def jump(page, span_id: str):
    field = page.get_by_label("Gehe zu")
    field.fill(span_id)
    field.press("Enter")
    page.get_by_text(span_id + " · fact_id").first.wait_for(timeout=30000)
    page.wait_for_timeout(1500)


def main() -> int:
    step = "open"
    with sync_playwright() as p:
        page = p.chromium.launch().new_page(viewport={"width": 1400, "height": 1100})
        try:
            page.goto(URL)
            page.get_by_text("Gold-Standard prüfen").first.wait_for(timeout=60000)
            page.wait_for_timeout(2000)
            page.screenshot(path=f"shots/{PHASE}-1-start.png", full_page=True)
            if PHASE == "first":
                step = "progress"
                page.get_by_text("40 Zeilen zu 38 Stellen").first.wait_for(timeout=10000)
                note("notice", "page open, progress with owner field decisions counted apart")
                step = "DIP texts"
                page.get_by_role("button", name="DIP-Texte laden (8 Dokumente)").click()
                page.get_by_text("DIP-Texte: 8 von 8 geladen").first.wait_for(timeout=180000)
                note("notice", "8 DIP texts loaded and checked")
                step = "PDF verification"
                page.get_by_role("button", name="PDF-Prüfergebnisse aus GitHub laden").click()
                page.get_by_text("PDF-Prüfergebnisse aus Lauf").first.wait_for(state="attached", timeout=120000)
                note("notice", "PDF verification of the latest gold evaluation loaded")
                step = "G17 page break"
                jump(page, "G17")
                page.get_by_text("Seitenwechsel im PDF: Ende Seite 1 · Beginn Seite 2").first.wait_for(timeout=10000)
                page.get_by_text("Seitenfuß S. 1, nicht als Seitenartefakt nachgewiesen").first.wait_for(
                    state="attached", timeout=10000)
                page.get_by_text("Exakter Treffer (L0–L2, nichts weggelassen)").first.wait_for(state="attached",
                                                                                               timeout=10000)
                page.screenshot(path="shots/first-2-g17.png", full_page=True)
                note("notice", "G17: page break of the PDF and the footnote of page 1 marked in the DIP text")
                step = "G66 ambiguous"
                jump(page, "G66")
                page.get_by_text("MEHRDEUTIG: 2 Fundstellen im PDF").first.wait_for(timeout=10000)
                page.get_by_text("MEHRDEUTIG: 2 Fundstellen im DIP-Text").first.wait_for(timeout=10000)
                page.get_by_text("keine Fundstelle gewählt").first.wait_for(state="attached", timeout=10000)
                if page.get_by_text("eindeutig, Seite").count():
                    raise AssertionError("G66 shown with a unique location in the PDF")
                page.screenshot(path="shots/first-3-g66.png", full_page=True)
                note("notice", "G66 shown as ambiguous in the PDF and the DIP text, no PDF location chosen")
                step = "save"
                radio_group(page, "Status").get_by_text("Bestätigen", exact=True).click()
                radio_group(page, "Relevanz für die Frage").get_by_text("2 – beantwortet die Frage direkt", exact=True).click()
                page.get_by_label("Kommentar (optional)").fill("Smoke-Test: Kopfzeile beider Tabellen")
                page.get_by_role("button", name="Entscheidung speichern").click()
                page.get_by_text("nur im Codespace, noch nicht in GitHub gesichert").first.wait_for(timeout=20000)
                page.screenshot(path="shots/first-4-saved.png", full_page=True)
                note("notice", "decision saved")
                step = "backup"
                page.get_by_role("button", name="In GitHub sichern").click()
                page.get_by_text("In GitHub gesichert: Commit").first.wait_for(timeout=60000)
                page.screenshot(path="shots/first-5-backup.png", full_page=True)
                note("notice", "backed up to the review branch of the local origin")
            elif PHASE == "final":
                step = "checks"
                if page.get_by_text("Gold-Dateien sind ungültig").count():
                    raise AssertionError("the final gold files are shown as invalid")
                step = "progress"
                metrics = {}
                for metric in page.locator('[data-testid="stMetric"]').all():
                    label = metric.locator('[data-testid="stMetricLabel"]').inner_text().strip()
                    metrics[label] = metric.locator('[data-testid="stMetricValue"]').inner_text().strip()
                expected = {"Gesamt": "102", "Übernommen (final)": "102", "Offen": "0", "Erneut prüfen": "0",
                            "Bestätigt (Entwurf)": "0", "Abgelehnt (Entwurf)": "0", "Zurückgestellt": "0"}
                if any(metrics.get(k) != v for k, v in expected.items()):
                    raise AssertionError(f"progress of the final gold: {metrics}")
                note("notice", "final gold: 102 of 102 decisions adopted, none open or stale")
                for span_id, status in (("G9", "Bestätigen"), ("G66", "Ablehnen")):
                    step = f"{span_id} adopted"
                    jump(page, span_id)
                    page.get_by_text("Übernommen in den Gold-Standard: relevance, status").first.wait_for(timeout=10000)
                    checked = radio_group(page, "Status").locator("label:has(input:checked)").inner_text()
                    if status not in checked:
                        raise AssertionError(f"status of {span_id} in the final gold: {checked!r}")
                    page.screenshot(path=f"shots/final-{span_id}.png", full_page=True)
                    note("notice", f"{span_id}: the owner's decision ({status}) shown as adopted")
            elif PHASE == "proxy":
                # through a proxy that, like the Codespaces port forwarding, replaces the browser's Origin
                step = "connection"
                page.get_by_text("Herkunft https://localhost:8501 ist die konfigurierte Codespaces-Weiterleitung") \
                    .first.wait_for(state="attached", timeout=20000)
                if page.get_by_text("fremder Herkunft").count() or page.get_by_text("Gold-Dateien sind ungültig").count():
                    raise AssertionError("writing blocked behind the proxy")
                step = "save behind the proxy"
                jump(page, "G5")
                radio_group(page, "Status").get_by_text("Zur Nachprüfung", exact=True).click()
                page.get_by_role("button", name="Entscheidung speichern").click()
                page.get_by_text("nur im Codespace, noch nicht in GitHub gesichert").first.wait_for(timeout=20000)
                page.screenshot(path="shots/proxy-1-saved.png", full_page=True)
                note("notice", "saved through the proxy that rewrites the Origin to https://localhost:8501")
            else:
                step = "after restart"
                page.get_by_text("In GitHub gesichert").first.wait_for(timeout=30000)
                jump(page, "G66")
                checked = radio_group(page, "Status").locator("label:has(input:checked)").inner_text()
                if "Bestätigen" not in checked:
                    raise AssertionError(f"status of G66 after the restart: {checked!r}")
                # the history is a data grid (canvas): its cells exist in the DOM but are not "visible"
                page.get_by_text("Smoke-Test: Kopfzeile beider Tabellen").first.wait_for(state="attached", timeout=10000)
                page.screenshot(path="shots/restart-1-g66.png", full_page=True)
                note("notice", "decision of G66 shown again after the restart; backup state 'In GitHub gesichert'")
        except Exception as error:   # noqa: BLE001 - report the failing step with a screenshot
            page.screenshot(path=f"shots/{PHASE}-failed-{step.replace(' ', '-')}.png", full_page=True)
            body = page.inner_text("body")
            alerts = [a.inner_text() for a in page.locator('[data-testid="stAlert"]').all()]
            text = f"step '{step}' failed: {type(error).__name__}: {str(error)[:300]}\n\nalerts: {alerts}\n\n{body[:2500]}"
            note("error", text.replace("%", "%25").replace("\r", "").replace("\n", "%0A"))
            return 1
    print(f"::notice title=smoke {PHASE}::" + "; ".join(PASSED), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
