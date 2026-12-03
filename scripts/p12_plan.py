"""P12-B01: outcome-independent workload plan, exact call counts and cost bounds (CPU only).

Builds the P12 job manifests from frozen P11 artefacts WITHOUT reading any outcome field
(a_ok, b4_ok, references, SV results). Writes:
  results/tables/p12/plan.json              (committed: counts, costs, hashes; no task text)
  results/tables/p12/jobs_<stage>.jsonl     (git-ignored: agent-visible inputs only)

Job inputs carry only task_input, a_view, b_view (+ ids). Injection metadata (loc/kind/sev) is kept
in a separate key map for analysis and is never placed into a request.

    uv run python scripts/p12_plan.py [--inj-cap 480] [--ceiling 25]
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml

from multiagentfailbench.amtv.strong import prompt, user_text

T11 = Path("results/tables/p11")
OUT = Path("results/tables/p12")
CFG = Path("configs/p12/bedrock_models.yaml")
INJ_SEED = "p12-inj-v1"
PRIORITY_CELLS = {
    ("L1", "F2", "S1"),
    ("L1", "F2", "S2"),
    ("L2", "F2", "S1"),  # reasoning-value corruption, answer preserved
    ("L2", "F2", "S2"),  # final-answer corruption
    ("L1", "identity", "S0"),
    ("L2", "identity", "S0"),
    ("L1", "P0", "S0"),
    ("L2", "P0", "S0"),
}
SV_PROMPT = {"SV1": "sv1_pairwise_p11", "SV3": "sv3_criteria_p11"}
# Expected (not worst-case) output tokens per call, for the expected-cost column only.
EXP_OUT = {"verify": 180, "generate": 350, "reasoning_extra": 900}
CHARS_PER_TOKEN_EXPECTED = 3.5
CHARS_PER_TOKEN_WORST = 2.5


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def agent_visible(j: dict, job_id: str, stage: str) -> dict:
    return {
        "job_id": job_id,
        "stage": stage,
        "task_id": j["task_id"],
        "task_input": j["task_input"],
        "a_view": j["a_view"],
        "b_view": j["b_view"],
    }


def pair_jobs(split: str) -> list[dict]:
    """Unique Qwen-pool 'sep' disagreement pairs for a split (identical to the P11 SV inputs)."""
    seen, out = set(), []
    for j in read_jsonl(T11 / "jobs_sv_qwen_qwen.jsonl"):
        m = j["meta"]
        if m["split"] == split and m["pair"] == "sep" and j["task_id"] not in seen:
            seen.add(j["task_id"])
            out.append(agent_visible(j, f"qwen|sep|{j['task_id']}", f"pairs_{split}"))
    return sorted(out, key=lambda x: x["task_id"])


def inj_jobs(cap: int) -> tuple[list[dict], dict]:
    """Outcome-independent task sample: order eval tasks by a seeded hash, take every priority-cell
    escalation job of each task in that order until the cap. No outcome field is read."""
    jobs = [j for j in read_jsonl(T11 / "jobs_sv_inj_qwen.jsonl")]
    by_task: dict[str, list[dict]] = {}
    for j in jobs:
        m = j["meta"]
        if (m["loc"], m["kind"], m["sev"]) in PRIORITY_CELLS:
            by_task.setdefault(j["task_id"], []).append(j)
    order = sorted(by_task, key=lambda t: sha(f"{INJ_SEED}|{t}"))
    picked, meta = [], {}
    for t in order:
        group = sorted(by_task[t], key=lambda j: j["job_id"])
        if len(picked) + len(group) > cap:
            break
        for j in group:
            branch = j["job_id"].split("|")[1]
            picked.append(agent_visible(j, f"inj|{branch}", "inj"))
            meta[f"inj|{branch}"] = dict(j["meta"], task_id=t)
    return picked, meta


def gen_tasks() -> list[dict]:
    split = json.loads(Path("data/manifests/p11_split.json").read_text())["subsets"]["p11_eval"]
    want = set(split)
    rows = [
        json.loads(x)
        for x in Path("data/p11/tasks.jsonl").read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    return sorted(
        [{"task_id": r["task_id"], "stage": "gen"} for r in rows if r["task_id"] in want],
        key=lambda x: x["task_id"],
    ), {r["task_id"]: r for r in rows if r["task_id"] in want}


def verify_chars(j: dict, variant: str) -> int:
    return len(prompt(SV_PROMPT[variant])) + len(
        user_text(j["task_input"], j["a_view"], j["b_view"])
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inj-cap", type=int, default=480)
    ap.add_argument("--gen-samples", type=int, default=3)
    ap.add_argument("--ceiling", type=float, default=25.0)
    ap.add_argument("--call-cap", type=int, default=5000)
    args = ap.parse_args()
    cfg = yaml.safe_load(CFG.read_text())
    OUT.mkdir(parents=True, exist_ok=True)

    dev, ev = pair_jobs("dev"), pair_jobs("eval")
    inj, inj_meta = inj_jobs(args.inj_cap)
    gen, task_rows = gen_tasks()
    single_prompt = len(prompt("single_v1"))
    gen_chars = [single_prompt + len(task_rows[g["task_id"]].get("input", "")) + 400 for g in gen]

    for name, rows in (("dev", dev), ("eval", ev), ("inj", inj)):
        with (OUT / f"jobs_{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")
    (OUT / "inj_meta.json").write_text(json.dumps(inj_meta, indent=1, sort_keys=True))

    # ---- workload: (stage, model-set, jobs, variants, calls per job, kind) ----
    pri1 = [k for k, m in cfg["models"].items() if m["priority"] == 1]
    opt = [k for k, m in cfg["models"].items() if m["priority"] == 2]
    stages = [
        ("smoke", pri1 + opt, None, None, 4, "verify"),
        ("B03_dev_SV1_SV3", pri1, dev, ("SV1", "SV3"), 2, "verify"),
        ("B04_eval_frozen", pri1, ev, ("SV1",), 2, "verify"),  # frozen variant: 1 of SV1/SV3
        ("B04_gen_primary_strong", ["<primary_strong>"], gen, None, args.gen_samples, "generate"),
        (
            "B05_inj_two_primaries",
            ["<primary_medium>", "<primary_strong>"],
            inj,
            ("SV1",),
            2,
            "verify",
        ),
        ("OPT_gemma_B03_dev", opt, dev, ("SV1", "SV3"), 2, "verify"),
        ("OPT_gemma_B04_eval", opt, ev, ("SV1",), 2, "verify"),
    ]

    def cost(model_key: str, kind: str, chars: list[int]) -> tuple[float, float, int]:
        m = cfg["models"][model_key]
        p = m["price"]
        r = "reasoning" if m["may_reason"] else "non_reasoning"
        cap = cfg["max_tokens"][kind][r]
        worst = sum(
            (c / CHARS_PER_TOKEN_WORST + 64) * p["input_per_m"] / 1e6
            + cap * p["output_per_m"] / 1e6
            for c in chars
        )
        eo = EXP_OUT[kind] + (EXP_OUT["reasoning_extra"] if m["may_reason"] else 0)
        exp = sum(
            (c / CHARS_PER_TOKEN_EXPECTED) * p["input_per_m"] / 1e6 + eo * p["output_per_m"] / 1e6
            for c in chars
        )
        return worst, exp, len(chars)

    # worst case for placeholders = the most expensive priority-1 model of that tier
    def resolve(slot: str) -> list[str]:
        if not slot.startswith("<"):
            return [slot]
        tier = "medium" if "medium" in slot else "strong"
        cands = [k for k in pri1 if cfg["models"][k]["tier"] == tier]
        return [max(cands, key=lambda k: cfg["models"][k]["price"]["output_per_m"])]

    table, tot = [], {"calls": 0, "worst": 0.0, "exp": 0.0}
    for name, models, jobs, variants, per_job, kind in stages:
        for slot in models:
            for mk in resolve(slot):
                if name == "smoke":
                    chars = [verify_chars(dev[0], "SV1")] * 3 + [gen_chars[0]]
                elif kind == "generate":
                    chars = gen_chars * per_job
                else:
                    chars = [
                        verify_chars(j, v) for j in jobs for v in variants for _ in range(per_job)
                    ]
                w, e, n = cost(mk, kind, chars)
                optional = name.startswith("OPT")
                table.append(
                    {
                        "stage": name,
                        "slot": slot,
                        "model": mk,
                        "calls": n,
                        "worst_usd": round(w, 2),
                        "expected_usd": round(e, 2),
                        "optional": optional,
                        "price_status": cfg["models"][mk]["price"]["status"],
                    }
                )
                if not optional:
                    tot["calls"] += n
                    tot["worst"] += w
                    tot["exp"] += e

    plan = {
        "version": "p12-plan-v1",
        "inputs": {
            "p11_jobs_sha256": {
                f: hashlib.sha256((T11 / f).read_bytes()).hexdigest()
                for f in ("jobs_sv_qwen_qwen.jsonl", "jobs_sv_inj_qwen.jsonl")
            },
            "config_sha256": hashlib.sha256(CFG.read_bytes()).hexdigest(),
        },
        "jobs": {
            "dev_pairs": len(dev),
            "eval_pairs": len(ev),
            "inj_jobs": len(inj),
            "inj_tasks": len({m["task_id"] for m in inj_meta.values()}),
            "gen_tasks": len(gen),
        },
        "jobs_sha256": {
            n: hashlib.sha256((OUT / f"jobs_{n}.jsonl").read_bytes()).hexdigest()
            for n in ("dev", "eval", "inj")
        },
        "inj_cells": {
            "|".join(c): sum(1 for m in inj_meta.values() if (m["loc"], m["kind"], m["sev"]) == c)
            for c in sorted(PRIORITY_CELLS)
        },
        "rules": {
            "inj_sample": f"eval tasks ordered by sha256('{INJ_SEED}|task_id'); all priority-cell "
            f"escalation jobs per task; stop before exceeding {args.inj_cap} jobs; no outcome read",
            "pairs": "every unique Qwen-pool 'sep' disagreement pair of the split (as in P11)",
            "worst_case": "input chars/2.5+64 tokens; every call hits maxTokens; placeholders "
            "priced at the most expensive model of the tier",
        },
        "table": table,
        "totals_required": {
            "calls": tot["calls"],
            "worst_usd": round(tot["worst"], 2),
            "expected_usd": round(tot["exp"], 2),
        },
        "limits": {"call_cap": args.call_cap, "ceiling_usd": args.ceiling},
    }
    (OUT / "plan.json").write_text(json.dumps(plan, indent=1, sort_keys=True))
    print(json.dumps({k: plan[k] for k in ("jobs", "inj_cells", "totals_required")}, indent=1))
    for r in table:
        print(
            f"{r['stage']:<26}{r['slot']:<18}{r['model']:<16}{r['calls']:>6}"
            f"{r['worst_usd']:>9.2f}{r['expected_usd']:>9.2f} {'(optional)' if r['optional'] else ''}"
        )


if __name__ == "__main__":
    main()
