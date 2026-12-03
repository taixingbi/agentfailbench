"""P11 strong-verifier batch runner (both orders per pair; resumable; traffic-monitored).

    AFB_*_BASE_URL=... uv run python scripts/p11_sv_run.py --jobs JOBS.jsonl --model {qwen,mistral} \
        --name NAME [--mock]

Each job: {job_id, task_id, task_input, variant, a_view, b_view, meta}. Output:
results/raw/p11_sv/<name>/<hash12>/sv.jsonl with per-order raw results, aggregated selection
(A/B/abstain/unresolved), usage and latency. The endpoint is read from the environment only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from multiagentfailbench.amtv.strong import (
    CALLS,
    aggregate,
    parse_order,
    prompt_hashes,
    requests_for,
)
from multiagentfailbench.canonical import content_hash, sha256_hex
from multiagentfailbench.config import load_model_config
from multiagentfailbench.experiments.traffic import TrafficMonitor, vllm_fetch

MODELS = {
    "qwen": "configs/models/qwen2.5-7b-vllm-node1-e0.yaml",
    "mistral": "configs/models/mistral-7b-vllm-node2.yaml",
}


async def main_async(a) -> dict:
    model = load_model_config(Path(MODELS[a.model]))
    jobs = [json.loads(x) for x in Path(a.jobs).read_text().splitlines() if x.strip()]
    ident = {
        "name": a.name,
        "model": model.model_id,
        "revision": model.model_revision,
        "prompts": prompt_hashes(),
        "jobs_sha256": sha256_hex(Path(a.jobs).read_text()),
        "mock": a.mock,
    }
    h = content_hash(ident)
    ns = Path("results/raw/p11_sv") / a.name / h.split(":")[1][:12]
    ns.mkdir(parents=True, exist_ok=True)
    (ns / "config.json").write_text(json.dumps(ident, indent=1, sort_keys=True) + "\n")
    out = ns / "sv.jsonl"
    done = (
        {json.loads(x)["job_id"] for x in out.read_text().splitlines() if x.strip()}
        if out.exists()
        else set()
    )
    todo = [j for j in jobs if j["job_id"] not in done]
    url = None if a.mock else os.environ.get(model.base_url_env or "")
    if not a.mock and not url:
        raise SystemExit(f"{model.base_url_env} not set")
    mon = None
    if not a.mock:
        mon = TrafficMonitor(
            vllm_fetch(url), ns / f"traffic_{datetime.now(UTC):%Y%m%dT%H%M%SZ}.jsonl", 15.0
        )
        mon.start()
    sem = asyncio.Semaphore(a.conc)
    lock = asyncio.Lock()
    calls = 0
    http = httpx.AsyncClient(base_url=url or "http://mock", timeout=180)

    async def post(body):
        nonlocal calls
        if a.mock:
            hv = int(sha256_hex(json.dumps(body, sort_keys=True))[:6], 16)
            if body.get("logprobs"):
                d = str(1 + hv % 9)
                return {
                    "choices": [
                        {
                            "message": {"content": d},
                            "logprobs": {
                                "content": [
                                    {
                                        "top_logprobs": [
                                            {"token": d, "logprob": -0.1},
                                            {"token": "5", "logprob": -2.5},
                                        ]
                                    }
                                ]
                            },
                        }
                    ],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                }
            if "sv3" in body["response_format"]["json_schema"]["name"]:
                c = {
                    k: 1 + hv % 5
                    for k in (
                        "task_requirements",
                        "reasoning_consistency",
                        "evidence_consistency",
                        "answer_validity",
                    )
                }
                txt = json.dumps({"candidate_1": c, "candidate_2": {k: 3 for k in c}})
            else:
                txt = json.dumps({"evidence": "mock", "selection": ["1", "2", "abstain"][hv % 3]})
            return {
                "choices": [{"message": {"content": txt}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
            }
        r = await http.post("/chat/completions", json=body)
        calls += 1
        r.raise_for_status()
        return r.json()

    async def one(j):
        async with sem:
            t0 = time.perf_counter()
            res, usage = {}, [0, 0]
            for order, (v1, v2) in (
                ("AB", (j["a_view"], j["b_view"])),
                ("BA", (j["b_view"], j["a_view"])),
            ):
                bodies = requests_for(j["variant"], model.model_id, j["task_input"], v1, v2)
                resp = [await post(b) for b in bodies]
                for r in resp:
                    u = r.get("usage") or {}
                    usage[0] += u.get("prompt_tokens") or 0
                    usage[1] += u.get("completion_tokens") or 0
                res[order] = parse_order(j["variant"], resp)
            agg = aggregate(j["variant"], res["AB"], res["BA"])
            row = {
                "job_id": j["job_id"],
                "task_id": j["task_id"],
                "variant": j["variant"],
                "meta": j.get("meta", {}),
                "orders": res,
                "agg": agg,
                "calls": CALLS[j["variant"]],
                "in_tokens": usage[0],
                "out_tokens": usage[1],
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            }
            async with lock:
                with open(out, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, sort_keys=True) + "\n")

    traffic = None
    try:
        async with asyncio.TaskGroup() as tg:
            for j in todo:
                tg.create_task(one(j))
    finally:
        await http.aclose()
        if mon is not None:
            traffic = mon.stop(calls)
            with open(ns / "sessions.jsonl", "a") as f:
                f.write(
                    json.dumps({"executed": len(todo), "calls": calls, "traffic": traffic}) + "\n"
                )
    return {"namespace": str(ns), "jobs": len(todo), "calls": calls, "traffic": traffic}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--model", required=True, choices=list(MODELS))
    ap.add_argument("--name", required=True)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--conc", type=int, default=8)
    a = ap.parse_args()
    print(json.dumps(asyncio.run(main_async(a)), indent=1, default=str))


if __name__ == "__main__":
    main()
