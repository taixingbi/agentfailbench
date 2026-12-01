"""G3 criterion "no reference leakage on real tasks" (docs/p3_design.md §3), evaluated on recorded
E0 traces. Reads references only to search for them (evaluator-side audit; agents never run here).

For every agent_invocation in the main namespace and every replay set:
  1. system message == AgentSpec.system_prompt(task) of the recorded prompt version (frozen,
     hashed template; no task- or reference-specific content);
  2. the first user section == "TASK:\\n" + task.input, byte for byte;
  3. every further user section is an "UPSTREAM ..." block (model-generated content only);
  4. canary search: long reference strings (>= 20 chars: GSM8K rationales, HumanEval tests,
     any other string field of the reference record not contained in the task input) never
     appear in any recorded context.
Checks 1-3 make leakage impossible by construction; 4 is an independent string search.

    uv run python scripts/e0_leakage_audit.py -c configs/experiments/e0_pilot.yaml --out DIR
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from multiagentfailbench.agents.base import PROMPT_SETS
from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.runner import status_dirs
from multiagentfailbench.schemas.task import Task

MIN_CANARY = 20


def _strings(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in _strings(v)]
    if isinstance(x, list):
        return [s for v in x for s in _strings(v)]
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    exp = load_experiment(a.config)
    tasks = {}
    for line in Path(exp.config.tasks.tasks_path).read_text(encoding="utf-8").splitlines():
        t = Task.model_validate_json(line)
        tasks[t.task_id] = t
    by_ref = {t.reference_id: tid for tid, t in tasks.items()}
    canaries: dict[str, list[str]] = {}
    for line in Path(exp.config.tasks.references_path).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        tid = by_ref.get(r["reference_id"])
        if tid is None:
            continue
        inp = tasks[tid].input
        canaries[tid] = sorted(
            {
                s.strip()
                for k, v in r.items()
                if k not in ("reference_id", "schema_version")
                for s in _strings(v)
                if len(s.strip()) >= MIN_CANARY and s.strip() not in inp
            }
        )
    specs = {spec.prompt_name: spec for ps in PROMPT_SETS.values() for spec in ps.specs.values()}
    c = Counter()
    failures: list[dict] = []
    for d in status_dirs(exp):
        for f in sorted((d / "traces").glob("*.jsonl")):
            task_id = None
            for line in f.read_text(encoding="utf-8").splitlines():
                e = json.loads(line)
                task_id = task_id or e.get("task_id")
                if e["event_type"] != "agent_invocation":
                    continue
                c["invocations"] += 1
                p = e["payload"]
                task = tasks[task_id]
                ctx = p["context"]
                sys_msgs = [m["content"] for m in ctx if m["role"] == "system"]
                user_msgs = [m["content"] for m in ctx if m["role"] == "user"]
                spec = specs[p["prompt_version"]]
                ok_sys = sys_msgs == [spec.system_prompt(task)]
                parts = user_msgs[0].split("\n\nUPSTREAM ") if len(user_msgs) == 1 else []
                ok_task = bool(parts) and parts[0] == f"TASK:\n{task.input}"
                ok_up = len(parts) - 1 == len(p["input_message_ids"])
                blob = json.dumps(ctx, ensure_ascii=False)
                raw = "\n".join(m["content"] for m in ctx)
                hits = [s[:60] for s in canaries.get(task_id, []) if s in raw or s in blob]
                c["system_ok"] += ok_sys
                c["task_section_ok"] += ok_task
                c["upstream_sections_ok"] += ok_up
                c["canary_hits"] += len(hits)
                if not (ok_sys and ok_task and ok_up) or hits:
                    failures.append(
                        {
                            "trace": f.name,
                            "request_id": p["request_id"],
                            "system_ok": ok_sys,
                            "task_ok": ok_task,
                            "upstream_ok": ok_up,
                            "canary_hits": hits,
                        }
                    )
    report = {
        "config_hash": exp.config_hash,
        "tasks": len(canaries),
        "canary_strings": sum(len(v) for v in canaries.values()),
        "canary_min_len": MIN_CANARY,
        "counts": dict(c),
        "failures": failures[:50],
        "ok": not failures and c["invocations"] > 0,
    }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "e0_leakage_audit.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: report[k] for k in ("ok", "tasks", "canary_strings", "counts")}))


if __name__ == "__main__":
    main()
