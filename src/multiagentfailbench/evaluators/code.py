"""HumanEval functional-correctness evaluation (pass@1 for one completion), sandbox only.

Program assembly follows the official harness (human-eval `check_program`):
    prompt + completion + "\n" + test + "\n" + f"check({entry_point})"
with one documented addition: if the answer contains a fenced code block, only the first fenced
block is used. A full function definition works as well as a body, because a later `def` of the
same name overrides the docstring-only stub from the prompt.
"""

from __future__ import annotations

import re

from multiagentfailbench.evaluators.sandbox import (
    SandboxConfig,
    SandboxUnavailable,
    run_program,
)
from multiagentfailbench.schemas.result import EvaluationResult
from multiagentfailbench.schemas.task import Reference

EVALUATOR_VERSION = "1.0.0"
_FENCE = re.compile(r"```[ \t]*(?:python|py|python3)?[ \t]*\n(.*?)```", re.S | re.I)


def extract_code(answer: str) -> str:
    m = _FENCE.search(answer)
    return m.group(1) if m else answer


def build_program(answer: str, ref: Reference) -> str:
    prompt = ref.extra["prompt"]
    entry_point = ref.extra["entry_point"]
    if not ref.tests:
        raise ValueError(f"reference {ref.reference_id} has no tests")
    completion = extract_code(answer)
    return f"{prompt}{completion}\n\n{ref.tests}\n\ncheck({entry_point})\n"


class HumanEvalExecution:
    def __init__(self, sandbox: SandboxConfig | None = None) -> None:
        self.sandbox = sandbox or SandboxConfig()

    def __call__(self, answer: str, ref: Reference) -> EvaluationResult:
        res = run_program(build_program(answer, ref), self.sandbox)
        if res.status == "sandbox_error":
            raise SandboxUnavailable(res.detail)
        return EvaluationResult(
            evaluator="humaneval_exec",
            evaluator_version=EVALUATOR_VERSION,
            success=res.status == "passed",
            detail={
                "status": res.status,
                "detail": res.detail[:500],
                "duration_ms": round(res.duration_ms, 1),
                "image": self.sandbox.image,
            },
        )
