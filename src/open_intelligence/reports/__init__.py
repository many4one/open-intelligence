"""Reports: answer a research question from stored documents in a cited, checked report.

search (authorized passages) -> findings with verbatim quotations (model) -> quotation
check (deterministic) -> semantic-support check (model, labeled) -> report text from
the usable findings only (model) -> citation and number checks (deterministic) ->
Markdown / HTML / JSON with every source, its location and its check results.
"""
