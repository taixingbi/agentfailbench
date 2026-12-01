"""Reference-solution validation for evaluators (positive and negative controls)."""

from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from multiagentfailbench.evaluators.code import HumanEvalExecution
from multiagentfailbench.evaluators.sandbox import SandboxConfig
from multiagentfailbench.schemas.task import Reference

NEGATIVE_STUB = "    pass\n"


def validate_humaneval(
    references_path: Path = Path("data/normalized/humaneval/references.jsonl"),
    workers: int = 4,
    sandbox: SandboxConfig | None = None,
) -> dict:
    refs = [
        Reference.model_validate(json.loads(ln))
        for ln in references_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    ev = HumanEvalExecution(sandbox)

    def run(ref: Reference) -> dict:
        pos = ev(ref.extra["canonical_solution"], ref)
        neg = ev(NEGATIVE_STUB, ref)
        return {
            "reference_id": ref.reference_id,
            "canonical": pos.detail["status"],
            "stub": neg.detail["status"],
            "canonical_ms": pos.detail["duration_ms"],
        }

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(run, refs))
    canon = Counter(r["canonical"] for r in rows)
    stub = Counter(r["stub"] for r in rows)
    return {
        "n_tasks": len(rows),
        "image": ev.sandbox.image,
        "canonical": {"passed": canon.get("passed", 0), "statuses": dict(canon)},
        "negative_stub": {
            "passed": stub.get("passed", 0),
            "statuses": dict(stub),
            "stub_passes": sorted(r["reference_id"] for r in rows if r["stub"] == "passed"),
        },
        "per_task": rows,
    }
