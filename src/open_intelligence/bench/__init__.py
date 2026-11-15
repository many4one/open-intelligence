"""Model comparison bench: the same documents, prompts, output schema, quotation checks and
metrics for local models (Ollama, llama.cpp, MLX) and API models.

Isolated from production: it reads a versioned text corpus (``corpus``), talks to a model
through one adapter interface (``adapters``), runs whole-document analysis or question
answering (``pipeline``), checks every quotation against the corpus text and resolves it to
byte offsets (``validate``), and scores runs against a reference set (``metrics``). It
changes no stored originals, no index and no gold data.

Model output is a proposal. A verified quotation shows that the source contains the text; it
does not show that the statement follows from it or that it is true (AGENTS.md).
"""
