"""P11 pool records (no model calls): one row per (model, task) with every logged candidate.

Fields: `key_*`/`view_*`/`cost_*` are runtime-observable; `ok_*` are evaluator labels (analysis
only, never controller inputs).

    uv run python scripts/p11_records.py --out results/tables/p11/p11_pool_records.json
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.experiments.metrics import _candidate_success, _success
from multiagentfailbench.experiments.p8_branches import load_p8_branches
from multiagentfailbench.experiments.runner import effective_results
from multiagentfailbench.tracing.reader import read_trace


def role_costs(trace) -> dict:
    out = defaultdict(lambda: {"calls": 0, "in": 0, "out": 0, "lat": 0.0})
    for e in trace.events:
        if e.event_type == "model_response" and e.agent_role:
            d = out[e.agent_role]
            d["calls"] += 1
            d["in"] += e.payload["usage"].get("input_tokens") or 0
            d["out"] += e.payload["usage"].get("output_tokens") or 0
            d["lat"] += e.payload.get("latency_ms") or 0.0
    return {k: dict(v) for k, v in out.items()}


def view_of(trace, sender):
    m = next((m for m in trace.messages() if m.sender == sender), None)
    return None if m is None else m.content.model_dump(mode="json", exclude={"kind"})


def load(cfg):
    e = load_experiment(Path(cfg))
    if not (e.namespace_dir / "run_status.jsonl").exists():
        return None, e
    return {(r.task_id, r.repetition): r for r in effective_results(e.namespace_dir)}, e


def model_rows(m: str, split: dict) -> list[dict]:
    singles, es = load(f"configs/experiments/p11_{m}_single.yaml")
    chain, ec = load(f"configs/experiments/p11_{m}_chain.yaml")
    if singles is None or chain is None:
        return []
    tasks = {t.task_id: t for t in ec.tasks}
    b5 = {}
    p8, _, _ = load_p8_branches(Path(f"configs/p11/b5_{m}.yaml"))
    if (p8.namespace_dir / "run_status.jsonl").exists():
        man = {
            b["branch_id"]: b
            for b in json.loads((p8.namespace_dir / "branch_manifest.json").read_text())["branches"]
        }
        for r in effective_results(p8.namespace_dir):
            b5[man[r.run_id]["source_run_id"]] = (
                r,
                read_trace(p8.namespace_dir / "traces" / f"{r.run_id}.jsonl"),
            )
    b1 = None
    if m == "qwen":
        b1, eb = load("configs/experiments/p11_qwen_strong_single.yaml")
    rows = []
    for tid, t in sorted(tasks.items()):
        key = answer_key_for(t.evaluator_type)
        row = {"model": m, "task_id": tid, "split": split[tid], "domain": t.domain, "S": []}
        for k in range(5):
            r = singles.get((tid, k))
            if r is None:
                row["S"].append(None)
                continue
            tr = read_trace(es.namespace_dir / "traces" / f"{r.run_id}.jsonl")
            c = role_costs(tr).get(
                "single", {"calls": r.agent_calls, "in": 0, "out": 0, "lat": 0.0}
            )
            row["S"].append(
                {
                    "answer": r.final_answer,
                    "key": None if r.final_answer is None else key(r.final_answer),
                    "ok": _success(r),
                    "view": view_of(tr, "single"),
                    "cost": c,
                    "term": r.termination_reason,
                }
            )
        r = chain.get((tid, 0))
        if r is not None:
            tr = read_trace(ec.namespace_dir / "traces" / f"{r.run_id}.jsonl")
            rc = role_costs(tr)
            row["A"] = {
                "answer": r.candidate_answer,
                "key": None if r.candidate_answer is None else key(r.candidate_answer),
                "ok": _candidate_success(r),
                "view": view_of(tr, "executor"),
                "cost": {
                    k: sum(rc.get(x, {}).get(k, 0) for x in ("planner", "executor"))
                    for k in ("calls", "in", "out", "lat")
                },
                "run_id": r.run_id,
            }
            row["B4"] = {
                "answer": r.final_answer,
                "key": None if r.final_answer is None else key(r.final_answer),
                "ok": _success(r),
                "decision": r.verifier_decision,
                "cost": rc.get("verifier", {"calls": 0, "in": 0, "out": 0, "lat": 0.0}),
                "term": r.termination_reason,
            }
            if r.run_id in b5:
                br, btr = b5[r.run_id]
                row["B5"] = {
                    "answer": br.final_answer,
                    "key": None if br.final_answer is None else key(br.final_answer),
                    "ok": _success(br),
                    "decision": br.verifier_decision,
                    "cost": role_costs(btr).get(
                        "verifier", {"calls": br.agent_calls, "in": 0, "out": 0, "lat": 0.0}
                    ),
                }
        if b1 is not None and (tid, 0) in b1:
            r1 = b1[(tid, 0)]
            row["B1"] = {
                "answer": r1.final_answer,
                "ok": _success(r1),
                "cost": {
                    "calls": r1.agent_calls,
                    "in": r1.usage.server_reported_input,
                    "out": r1.usage.server_reported_output,
                },
            }
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    s = json.loads(Path("data/manifests/p11_split.json").read_text())["subsets"]
    split = {t: "dev" for t in s["p11_dev"]} | {t: "eval" for t in s["p11_eval"]}
    rows = model_rows("qwen", split) + model_rows("mistral", split)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(
        json.dumps({"label": "P11 pool records", "rows": rows}, sort_keys=True) + "\n"
    )
    from collections import Counter

    print(Counter((r["model"], r["split"], "A" in r, "B5" in r) for r in rows))


if __name__ == "__main__":
    main()
