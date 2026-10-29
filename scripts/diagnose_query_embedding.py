"""Why do semantic rankings recomputed from a frozen baseline differ? (review of #56)

    python scripts/diagnose_query_embedding.py --index INDEX --rankings FROZEN_SEMANTIC.json \
        --questions QUESTIONS.json --model-dir MODEL [--threads N] [--out REPORT.json]

Embeds the questions again with the local model, exactly as the search does, and compares
the cosine scores with the frozen document vectors against the frozen scores of the same
chunks. Reports the environment (CPU model and instruction sets, library versions,
threads), the SHA-256 and norm of each query vector (canonical float32 bytes), and the
score and order differences. Diagnostic only: nothing is written into the index.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
import sqlite3
import sys

from open_intelligence.documents.embeddings import Encoder, pack, similarities


def cpu() -> dict:
    info = {"machine": platform.machine()}
    try:
        text = Path("/proc/cpuinfo").read_text()
        info["model"] = next((line.split(":", 1)[1].strip() for line in text.splitlines()
                              if line.startswith("model name")), None)
        flags = next((line.split(":", 1)[1].split() for line in text.splitlines() if line.startswith("flags")), [])
        info["flags"] = sorted(f for f in flags if f.startswith(("avx", "amx", "fma", "f16c")) or f in ("sse4_2",))
    except OSError:
        pass
    return info


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", required=True)
    parser.add_argument("--rankings", required=True)
    parser.add_argument("--questions", required=True)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--threads", type=int)
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    import torch
    if args.threads:
        torch.set_num_threads(args.threads)
    encoder = Encoder(args.model_dir, device="cpu")
    frozen = json.loads(Path(args.rankings).read_text(encoding="utf-8"))
    questions = {q["id"]: q["question"] for q in json.loads(Path(args.questions).read_text(encoding="utf-8"))["questions"]}
    db = sqlite3.connect(f"file:{Path(args.index).resolve()}?mode=ro", uri=True)
    report = {"environment": {"cpu": cpu(), "threads": torch.get_num_threads(), "torch": torch.__version__,
                              "transformers": version("transformers"),
                              "sentence_transformers": version("sentence-transformers"),
                              "mkldnn": bool(torch.backends.mkldnn.is_available()), "python": sys.version.split()[0]},
              "questions": {}}
    for qid, text in questions.items():
        vector = encoder.encode_query(text)
        packed = pack(vector)
        entries = frozen["rankings"][qid]["semantic"]
        blobs = [db.execute("SELECT e.vector FROM embeddings e JOIN chunks c ON c.id = e.chunk WHERE c.chunk_id = ?",
                            (e["chunk_id"],)).fetchone()[0] for e in entries]
        scores = similarities(vector, blobs)
        deltas = [abs(round(s, 6) - e["scores"]["cosine"]) for s, e in zip(scores, entries)]
        order = [e["chunk_id"] for _, e in sorted(zip(scores, entries), key=lambda x: (-x[0], x[1]["sha256"],
                                                                                        x[1]["chunk_id"]))]
        frozen_order = [e["chunk_id"] for e in entries]
        report["questions"][qid] = {
            "query_sha256": sha256(packed).hexdigest(), "query_norm_before_pack": math.sqrt(sum(float(x) ** 2
                                                                                                  for x in vector)),
            "max_score_difference": max(deltas), "mean_score_difference": sum(deltas) / len(deltas),
            "scores_differing_over_1e-6": sum(d > 1e-6 for d in deltas),
            "order_of_frozen_top50_identical": order == frozen_order,
            "first_order_difference": next((i + 1 for i, (x, y) in enumerate(zip(order, frozen_order)) if x != y), None)}
    text = json.dumps(report, indent=1)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    env = report["environment"]
    summary = "; ".join(f"{qid} q={v['query_sha256'][:12]} maxΔ={v['max_score_difference']:.6f} "
                        f"order={'same' if v['order_of_frozen_top50_identical'] else 'differs@' + str(v['first_order_difference'])}"
                        for qid, v in report["questions"].items())
    print(f"::notice title=query embedding {env['cpu'].get('model')} threads={env['threads']}::"
          f"{' '.join(env['cpu'].get('flags', []))} | {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
