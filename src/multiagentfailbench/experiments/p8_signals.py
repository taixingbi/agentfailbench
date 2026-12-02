"""P8 verifier signals over frozen B3 source traces (D-054; exploratory, not confirmatory).

Per source run (B3, selected repetitions), three short calls on the *frozen* upstream messages:
- `det`: detection-only verifier (prompt `verifier_detect_p8x`): accept / reject plus a prompted
  confidence 0-100. It never emits an answer.
- `score_cand`: probability-based continuous score: the first-token log-probabilities of a Yes/No
  judgement (prompt `scorer_p8x`, temperature 0, max_tokens 1, top_logprobs 20) on the executor
  candidate; P(correct) = p(Yes) / (p(Yes) + p(No)), summed over case/space variants.
- `score_final`: the same score on the chain's final answer (answer only).

Prompted confidence and logprob scores are recorded separately and are never conflated. Agents
see only the task and the candidate. Records are append-only (signals.jsonl) and resumable.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx

from multiagentfailbench.canonical import canonical_json, content_hash, derive_seed, sha256_hex
from multiagentfailbench.config import ResolvedExperiment
from multiagentfailbench.experiments.runner import (
    ExperimentError,
    effective_results,
    namespace_lock,
)
from multiagentfailbench.experiments.traffic import TrafficMonitor, vllm_fetch
from multiagentfailbench.tracing.reader import read_trace

PROMPT_DIR = Path(__file__).resolve().parents[1] / "agents" / "prompts"
DET_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "detect_output",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "rationale": {"type": "string"},
                "decision": {"type": "string", "enum": ["accept", "reject"]},
                "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
            },
            "required": ["rationale", "decision", "confidence"],
            "additionalProperties": False,
        },
    },
}
KINDS = ("det", "score_cand", "score_final")


def _prompt(name: str) -> str:
    return (PROMPT_DIR / f"{name}.txt").read_text(encoding="utf-8")


def prompt_hashes() -> dict[str, str]:
    return {n: "sha256:" + sha256_hex(_prompt(n)) for n in ("verifier_detect_p8x", "scorer_p8x")}


def _user(task_input: str, view: dict) -> str:
    return f"TASK:\n{task_input}\n\nUPSTREAM CANDIDATE FROM EXECUTOR:\n{canonical_json(view)}"


def _norm_tok(tok: str) -> str:
    # SentencePiece tokenizers (e.g. Mistral) mark a leading space with U+2581; Qwen's byte-level
    # BPE uses a real space. Both normalise to the bare word (P10, D-058).
    return tok.replace("\u2581", " ").strip().lower()


def p_yes(top: list[dict]) -> float | None:
    yes = sum(math.exp(t["logprob"]) for t in top if _norm_tok(t["token"]) == "yes")
    no = sum(math.exp(t["logprob"]) for t in top if _norm_tok(t["token"]) == "no")
    return yes / (yes + no) if yes + no > 0 else None


def states(src: ResolvedExperiment, condition: str, reps: tuple[int, ...]) -> list[dict]:
    out = []
    for r in sorted(
        (
            x
            for x in effective_results(src.namespace_dir)
            if x.condition_id == condition and x.repetition in reps
        ),
        key=lambda x: (x.task_id, x.repetition),
    ):
        msgs = read_trace(src.namespace_dir / "traces" / f"{r.run_id}.jsonl").messages()
        cand = next((m for m in msgs if (m.sender, m.receiver) == ("executor", "verifier")), None)
        if cand is None:
            continue
        view = cand.content.model_dump(mode="json", exclude={"kind"})
        out.append(
            {
                "run_id": r.run_id,
                "task_id": r.task_id,
                "repetition": r.repetition,
                "cand_view": view,
                "final_answer": r.final_answer,
            }
        )
    return out


async def collect(
    src: ResolvedExperiment,
    *,
    name: str,
    condition: str,
    reps: tuple[int, ...],
    base_seed: int,
    backend: Literal["real", "mock"] = "real",
    output_root: Path = Path("results/raw"),
    concurrency: int = 8,
    kinds: tuple[str, ...] = KINDS,
) -> dict:
    ident = {
        "name": name,
        "source_config_hash": src.config_hash,
        "condition": condition,
        "reps": list(reps),
        "base_seed": base_seed,
        "prompts": prompt_hashes(),
        "model_id": src.model.model_id,
        "model_revision": src.model.model_revision,
        "backend": backend,
        "det_sampling": "source sampling (T .7, top_p .8, top_k 20, rep 1.05, max_tokens 768)",
        "score_sampling": "temperature 0, max_tokens 1, logprobs, top_logprobs 20",
    }
    if tuple(kinds) != KINDS:  # P10: subset of kinds; absent for P8 (hash unchanged)
        ident["kinds"] = list(kinds)
    h = content_hash(ident)
    ns = output_root / name / h.split(":")[1][:12]
    with namespace_lock(ns):
        (ns / "config.json").write_text(json.dumps(ident, indent=1, sort_keys=True) + "\n")
        st = states(src, condition, reps)
        done = set()
        path = ns / "signals.jsonl"
        if path.exists():
            done = {json.loads(x)["key"] for x in path.read_text().splitlines() if x.strip()}
        jobs = [(s, k) for s in st for k in kinds if f"{s['run_id']}|{k}" not in done]
        tasks = {t.task_id: t for t in src.tasks}
        samp = src.config.sampling
        url = os.environ.get(src.model.base_url_env or "") if backend == "real" else None
        if backend == "real" and not url:
            raise ExperimentError(f"{src.model.base_url_env} is not set")
        mon = None
        if backend == "real":
            session = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            mon = TrafficMonitor(vllm_fetch(url), ns / f"traffic_{session}.jsonl", 15.0)
            mon.start()
        sem = asyncio.Semaphore(concurrency)
        lock = asyncio.Lock()
        calls = 0
        http = httpx.AsyncClient(base_url=url or "http://mock", timeout=180)

        async def one(s: dict, kind: str) -> None:
            nonlocal calls
            task = tasks[s["task_id"]]
            seed = derive_seed(base_seed, s["run_id"], kind)
            if kind == "det":
                msgs = [
                    {"role": "system", "content": _prompt("verifier_detect_p8x")},
                    {"role": "user", "content": _user(task.input, s["cand_view"])},
                ]
                body = {
                    "temperature": samp.temperature,
                    "top_p": samp.top_p,
                    "top_k": samp.top_k,
                    "repetition_penalty": samp.repetition_penalty,
                    "max_tokens": samp.max_tokens,
                    "seed": seed,
                    "response_format": DET_SCHEMA,
                }
            else:
                view = s["cand_view"] if kind == "score_cand" else {"answer": s["final_answer"]}
                msgs = [
                    {"role": "system", "content": _prompt("scorer_p8x")},
                    {"role": "user", "content": _user(task.input, view)},
                ]
                body = {
                    "temperature": 0.0,
                    "max_tokens": 1,
                    "seed": seed,
                    "logprobs": True,
                    "top_logprobs": 20,
                }
            body = {"model": src.model.model_id, "messages": msgs, **body}
            async with sem:
                t0 = time.perf_counter()
                if backend == "mock":
                    hv = int(sha256_hex(f"{s['run_id']}|{kind}")[:8], 16)
                    text = (
                        json.dumps(
                            {
                                "rationale": "mock",
                                "decision": "accept" if hv % 3 else "reject",
                                "confidence": hv % 101,
                            }
                        )
                        if kind == "det"
                        else "Yes"
                    )
                    lp = (hv % 1000) / 1000 * 0.98 + 0.01
                    top = [
                        {"token": "Yes", "logprob": math.log(lp)},
                        {"token": "No", "logprob": math.log(1 - lp)},
                    ]
                    usage = {"prompt_tokens": 0, "completion_tokens": 0, "source": "mock"}
                else:
                    r = await http.post("/chat/completions", json=body)
                    calls += 1
                    r.raise_for_status()
                    data = r.json()
                    ch = data["choices"][0]
                    text = ch["message"]["content"]
                    top = []
                    if kind != "det":
                        c0 = (ch.get("logprobs") or {}).get("content") or []
                        top = (
                            [
                                {"token": t["token"], "logprob": t["logprob"]}
                                for t in c0[0]["top_logprobs"]
                            ]
                            if c0
                            else []
                        )
                    u = data.get("usage") or {}
                    usage = {
                        "prompt_tokens": u.get("prompt_tokens"),
                        "completion_tokens": u.get("completion_tokens"),
                        "source": "server_reported" if u else "unavailable",
                    }
                lat = (time.perf_counter() - t0) * 1000
            parsed = None
            if kind == "det":
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError:
                    parsed = None
            row = {
                "key": f"{s['run_id']}|{kind}",
                "run_id": s["run_id"],
                "task_id": s["task_id"],
                "repetition": s["repetition"],
                "kind": kind,
                "seed": seed,
                "request_sha256": sha256_hex(canonical_json(body)),
                "text": text,
                "parsed": parsed,
                "top_logprobs": top,
                "p_yes": p_yes(top) if kind != "det" else None,
                "usage": usage,
                "latency_ms": round(lat, 1),
            }
            async with lock:
                with open(path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, sort_keys=True) + "\n")

        traffic = None
        try:
            async with asyncio.TaskGroup() as tg:
                for s, k in jobs:
                    tg.create_task(one(s, k))
        finally:
            await http.aclose()
            if mon is not None:
                traffic = mon.stop(calls)
                with open(ns / "sessions.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"executed": len(jobs), "traffic": traffic}) + "\n")
        return {"namespace": str(ns), "jobs": len(jobs), "calls": calls, "traffic": traffic}
