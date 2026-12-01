"""Output-format assessment (P3 item 3.2, D-028): per-call parse outcomes, read from the traces.

Every model call recorded in a namespace (main runs and replay sets) is re-parsed with the exact
prompt spec that produced it (`prompt_version` in its `agent_invocation` event). Strict parsing is
deterministic, so this reproduces the parse result the run saw. No response is ever repaired.

Per call, the outcome is exactly one of:
  - `ok`               parsed into the role's output schema
  - `empty`            the response text is empty or whitespace
  - `no_json_object`   non-empty, but no JSON object could be extracted
  - `schema_violation` a JSON object that does not match the role's schema
  - `model_error`      no response (transport/HTTP/server error; e.g. unsupported response_format)
Independently, `truncated` = finish_reason == "length" (the max_tokens cap was hit).

Rates use all calls in the group as the denominator. `repair` reports the extra inference spent on
repairing malformed output, which is 0 by construction: no policy here re-asks the model (D-009).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict

from multiagentfailbench.agents.base import PROMPT_SETS, AgentSpec, ParseFailure
from multiagentfailbench.config import ResolvedExperiment
from multiagentfailbench.experiments.runner import load_status, status_dirs
from multiagentfailbench.tracing.reader import read_trace

OUTPUT_FORMAT_VERSION = "1.0.0"
OUTCOMES = ("ok", "empty", "no_json_object", "schema_violation", "model_error")
# Pre-registered decision rule (p3_design 3.2). Applied only to real-model pilot measurements.
INVALID_RATE_THRESHOLD = 0.05


def _spec_by_prompt_version() -> dict[str, AgentSpec]:
    return {s.prompt_name: s for ps in PROMPT_SETS.values() for s in ps.specs.values()}


def classify_call(spec: AgentSpec, text: str | None) -> str:
    if text is None:
        return "model_error"
    if not text.strip():
        return "empty"
    parsed = spec.parse(text)
    return parsed.reason if isinstance(parsed, ParseFailure) else "ok"


def _summarize(calls: list[dict]) -> dict:
    n = len(calls)
    outcomes = Counter(c["outcome"] for c in calls)
    truncated = sum(c["truncated"] for c in calls)

    def rate(k: int) -> float | None:
        return k / n if n else None

    return {
        "calls": n,
        "counts": {o: outcomes.get(o, 0) for o in OUTCOMES},
        "parse_failure_rate": rate(outcomes["no_json_object"]),
        "schema_violation_rate": rate(outcomes["schema_violation"]),
        "empty_response_rate": rate(outcomes["empty"]),
        "model_error_rate": rate(outcomes["model_error"]),
        "invalid_output_rate": rate(n - outcomes["ok"]) if n else None,
        "truncation_rate": rate(truncated),
        "truncated_and_invalid": sum(c["truncated"] and c["outcome"] != "ok" for c in calls),
    }


def collect_calls(exp: ResolvedExperiment) -> list[dict]:
    specs = _spec_by_prompt_version()
    domain_of = {t.task_id: t.domain for t in exp.tasks}
    calls: list[dict] = []
    for d in status_dirs(exp):
        source = "main" if d == exp.namespace_dir else f"replay:{d.name}"
        cond_of = {r.run_id: r.condition_id for r in load_status(d)}
        for path in sorted((d / "traces").glob("*.jsonl")) if (d / "traces").exists() else []:
            trace = read_trace(path)
            responses = {e.payload["request_id"]: e for e in trace.of_type("model_response")}
            for inv in trace.of_type("agent_invocation"):
                rid = inv.payload["request_id"]
                spec = specs[inv.payload["prompt_version"]]
                resp = responses.get(rid)
                text = resp.payload["text"] if resp else None
                calls.append(
                    {
                        "source": source,
                        "condition": cond_of.get(trace.run_id, "unknown"),
                        "domain": domain_of.get(trace.task_id, "unknown"),
                        "role": inv.agent_role,
                        "prompt_version": spec.prompt_name,
                        "outcome": classify_call(spec, text),
                        "truncated": bool(resp and resp.payload["finish_reason"] == "length"),
                    }
                )
    return calls


def output_format_report(exp: ResolvedExperiment, *, write: bool = True) -> dict:
    calls = collect_calls(exp)
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in calls:
        groups["all"].append(c)
        groups[f"role/{c['role']}"].append(c)
        groups[f"domain/{c['domain']}"].append(c)
        groups[f"condition/{c['condition']}"].append(c)
        groups[f"condition_role/{c['condition']}/{c['role']}"].append(c)
    overall = _summarize(calls)
    report = {
        "output_format_version": OUTPUT_FORMAT_VERSION,
        "experiment": exp.config.name,
        "config_hash": exp.config_hash,
        "backend": exp.model.backend,
        "output_policy": exp.config.output_policy,
        "prompt_set": exp.config.prompt_set,
        "definitions": "see multiagentfailbench/experiments/output_format.py docstring (D-028)",
        "repair": {"policy": "none", "additional_calls": 0, "additional_tokens": 0},
        "decision_rule": {
            "threshold_invalid_output_rate": INVALID_RATE_THRESHOLD,
            "applies_to": "real-model pilot measurements only; mock output is not evidence",
            "exceeds_threshold": (
                None
                if exp.model.backend == "mock" or overall["invalid_output_rate"] is None
                else overall["invalid_output_rate"] > INVALID_RATE_THRESHOLD
            ),
        },
        "groups": {k: _summarize(v) for k, v in sorted(groups.items())},
    }
    if write and exp.namespace_dir.exists():
        (exp.namespace_dir / "output_format.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
    return report
