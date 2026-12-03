"""P11-B06 LIVE controller pilot (pilot40 dev tasks, Qwen, frozen SV variant and tau).

Unlike the pool replay used for B08, here the deterministic RecoveryController drives real model
calls on demand:
  * candidate A   = the executor candidate of the logged p11_qwen_chain run (preserved, read-only);
  * resample:k    = a NEW independent single-agent run (p11_qwen_pilot_live, rep k-1) executed only
                    when the controller asks for it; the generator never sees A;
  * strong SV     = live, both orders, frozen variant (amtv.strong request builders).
The controller receives Candidates built from answer/key/view only. Runs are scored by the
evaluator AFTER the controller has decided (finish_run), and the score is never passed back.

Outputs in the pilot namespace: controller.jsonl (one row per task), controller_trace.jsonl
(hash-chained controller events), reconciliation.json (traffic delta vs own calls, offline replay
equality, budget cap, isolation).

    AFB_QWEN_BASE_URL=... uv run python scripts/p11_pilot_live.py [--budget 9] [--conc 6]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

from multiagentfailbench.amtv import (
    BudgetManager,
    Candidate,
    DisagreementDetector,
    RecoveryController,
    SVResult,
    TraceRecorder,
)
from multiagentfailbench.amtv.strong import CALLS, aggregate, parse_order, requests_for
from multiagentfailbench.config import load_experiment
from multiagentfailbench.evaluators import ReferenceStore
from multiagentfailbench.evaluators.answer_keys import answer_key_for
from multiagentfailbench.experiments.manifest import plan_runs
from multiagentfailbench.experiments.runner import (
    Scorer,
    build_client,
    finish_run,
    load_status,
    namespace_lock,
    write_or_verify_json,
)
from multiagentfailbench.experiments.traffic import TrafficMonitor, vllm_fetch
from multiagentfailbench.orchestration.chain import RunContext
from multiagentfailbench.tracing.reader import read_trace
from multiagentfailbench.tracing.writer import TraceRecorder as RunRecorder

T = Path("results/tables/p11")
CFG = Path("configs/experiments/p11_qwen_pilot_live.yaml")


def view_of(trace_path: Path) -> dict | None:
    """Agent-visible content of the single agent's message (same as p11_records.view_of)."""
    m = [x for x in read_trace(trace_path).messages() if x.sender == "single"]
    return None if not m else m[0].content.model_dump(mode="json", exclude={"kind"})


class LiveGen:
    """On-demand independent single-agent candidates (never shown candidate A)."""

    def __init__(self, exp, loop, client, scorer, status_lock, planned, sem):
        self.exp, self.loop, self.client, self.scorer = exp, loop, client, scorer
        self.status_lock, self.planned, self.sem = status_lock, planned, sem
        self.calls = 0
        self.log: list[dict] = []

    async def _run(self, task_id: str, rep: int) -> Candidate:
        p = self.planned[(task_id, rep)]
        task = self.exp.task(task_id)
        rec = RunRecorder(p.run_id, task_id, self.exp.config_hash)
        ctx = RunContext(
            run_id=p.run_id,
            task=task,
            condition_id=p.condition_id,
            repetition=rep,
            config_hash=self.exp.config_hash,
            client=self.client,
            sampling=self.exp.config.sampling.model_copy(update={"seed": p.run_seed}),
            limits=self.exp.config.limits,
            recorder=rec,
            answer_key=answer_key_for(task.evaluator_type),
            output_policy=self.exp.config.output_policy,
        )
        async with self.sem:
            out = await self.exp.workflows[p.condition_id].run(ctx)
        ans = out.final_answer
        key = None if ans is None else answer_key_for(task.evaluator_type)(ans)
        trace_path = self.exp.namespace_dir / "traces" / f"{p.run_id}.jsonl"
        # Score + commit the trace (status file only); the evaluation is never returned to the
        # controller: the Candidate below carries answer / key / message view / cost only.
        await finish_run(
            self.exp,
            self.scorer,
            task,
            out,
            rec,
            trace_path,
            self.exp.namespace_dir / "run_status.jsonl",
            self.status_lock,
            condition_id=p.condition_id,
            repetition=rep,
        )
        self.calls += out.agent_calls
        u = out.usage
        return Candidate(
            cid=f"R{rep + 1}",
            source=f"resample:{rep + 1}",
            answer=ans,
            key=key,
            view=view_of(trace_path) or {"answer": ans},
            calls=out.agent_calls,
            in_tokens=u.server_reported_input or 0,
            out_tokens=u.server_reported_output or 0,
            latency_ms=out.latency_ms or 0.0,
        )

    def generate(self, task_id: str, slot: str) -> Candidate:
        rep = int(slot.split(":")[1]) - 1
        c = asyncio.run_coroutine_threadsafe(self._run(task_id, rep), self.loop).result()
        self.log.append(
            {"task_id": task_id, "slot": slot, "cid": c.cid, "key": c.key, "calls": c.calls}
        )
        return c


class LiveSV:
    """Live strong verifier; sub-tau SV2 deltas become 'unresolved' exactly as in the frozen
    replay (p11_analysis.LogSV), so the controller runs with tau = 0."""

    def __init__(self, variant: str, model_id: str, url: str, tasks: dict, tau: float):
        self.variant, self.model_id, self.tasks, self.tau = variant, model_id, tasks, tau
        self.calls_per_compare = CALLS[variant]
        self.http = httpx.Client(base_url=url, timeout=180)
        self.calls = 0
        self.log: list[dict] = []

    def compare(self, task_id: str, first: Candidate, second: Candidate) -> SVResult:
        t0 = time.perf_counter()
        res, usage = {}, [0, 0]
        for order, (v1, v2) in (
            ("AB", (first.view, second.view)),
            ("BA", (second.view, first.view)),
        ):
            resp = []
            for body in requests_for(
                self.variant, self.model_id, self.tasks[task_id].input, v1, v2
            ):
                r = self.http.post("/chat/completions", json=body)
                self.calls += 1
                r.raise_for_status()
                resp.append(r.json())
            for x in resp:
                usage[0] += (x.get("usage") or {}).get("prompt_tokens") or 0
                usage[1] += (x.get("usage") or {}).get("completion_tokens") or 0
            res[order] = parse_order(self.variant, resp)
        ag = aggregate(self.variant, res["AB"], res["BA"])
        sel = {"A": "first", "B": "second"}.get(
            ag["selection"], "abstain" if ag["selection"] == "abstain" else "unresolved"
        )
        delta = ag.get("delta") if self.variant == "SV2" else None
        if self.variant == "SV2" and delta is not None and abs(delta) < self.tau:
            sel = "unresolved"
        self.log.append(
            {"task_id": task_id, "first": first.cid, "second": second.cid, "agg": ag, "sel": sel}
        )
        return SVResult(
            self.variant,
            sel,
            None,
            self.calls_per_compare,
            usage[0],
            usage[1],
            round((time.perf_counter() - t0) * 1000, 1),
            {"agg": ag},
        )


class LockedRecorder(TraceRecorder):
    """Thread-safe hash chain (controllers for different tasks run in worker threads)."""

    def __init__(self, path):
        super().__init__(path)
        self._lock = threading.Lock()

    def emit(self, kind, **payload):
        with self._lock:
            super().emit(kind, **payload)


class ReplayGen:
    def __init__(self, cands: dict):
        self.c = cands

    def generate(self, task_id, slot):
        return self.c[(task_id, slot)]


class ReplaySV:
    def __init__(self, variant, rows: dict):
        self.variant, self.rows = variant, rows
        self.calls_per_compare = CALLS[variant]

    def compare(self, task_id, first, second):
        r = self.rows[task_id]
        return SVResult(self.variant, r["selection"], r["delta"], self.calls_per_compare)


def a_candidate(row) -> Candidate:
    A = row["A"]
    cost = A.get("cost") or {}
    return Candidate(
        cid="A",
        source="executor",
        answer=A.get("answer"),
        key=A.get("key"),
        view=A.get("view") or {},
        calls=2,
        in_tokens=int(cost.get("in", 0)),
        out_tokens=int(cost.get("out", 0)),
    )


async def main_async(a) -> dict:
    exp = load_experiment(CFG)
    F = json.loads((T / "frozen_thresholds.json").read_text())["models"]["qwen"]
    variant, tau = F["frozen_sv_variant"], F["tau_SV2"]
    pool = {
        r["task_id"]: r
        for r in json.loads((T / "p11_pool_records.json").read_text())["rows"]
        if r["model"] == "qwen"
    }
    url = os.environ.get(exp.model.base_url_env or "")
    if not url:
        sys.exit(f"{exp.model.base_url_env} not set")
    ns = exp.namespace_dir
    ns.mkdir(parents=True, exist_ok=True)
    (ns / "traces").mkdir(exist_ok=True)
    out = ns / "controller.jsonl"
    if out.exists():
        sys.exit("controller.jsonl exists: the live pilot is single-shot (no silent re-run)")
    manifest = plan_runs(exp)
    planned = {(p.task_id, p.repetition): p for p in manifest.planned}
    loop = asyncio.get_running_loop()
    client = build_client(exp.model)
    store = ReferenceStore.load(exp.config.tasks.references_path)
    scorer = Scorer(store, asyncio.Semaphore(exp.config.sandbox_concurrency))
    gen = LiveGen(exp, loop, client, scorer, asyncio.Lock(), planned, asyncio.Semaphore(a.conc))
    tasks = {t.task_id: t for t in exp.tasks}
    sv = LiveSV(variant, exp.model.model_id, url, tasks, tau)
    rec = LockedRecorder(ns / "controller_trace.jsonl")
    mon = TrafficMonitor(
        vllm_fetch(url), ns / f"traffic_{datetime.now(UTC):%Y%m%dT%H%M%SZ}.jsonl", 15.0
    )
    rows, err = [], None
    with namespace_lock(ns):
        write_or_verify_json(ns / "run_manifest.json", manifest)
        write_or_verify_json(ns / "config.json", exp.resolved)
        mon.start()
        try:

            def one(tid):
                row = pool[tid]
                ctl_t = RecoveryController(
                    DisagreementDetector(row["domain"]), gen, sv, tau=0.0, recorder=rec
                )
                A = a_candidate(row)
                d = ctl_t.run(tid, A, BudgetManager(a.budget))
                return {
                    "task_id": tid,
                    "domain": row["domain"],
                    "final_cid": None if d.final is None else d.final.cid,
                    "final_key": None if d.final is None else d.final.key,
                    "final_answer": None if d.final is None else d.final.answer,
                    "path": d.action_path,
                    "extra_calls": d.extra_calls,
                    "escalated": d.escalated,
                    "unresolved": d.unresolved,
                    "in_tokens": d.in_tokens,
                    "out_tokens": d.out_tokens,
                    "latency_ms": round(d.latency_ms, 1),
                    "a_key": A.key,
                }

            t0 = time.perf_counter()
            # Controllers (sync) run in a DEDICATED pool: the default executor must stay free for
            # the scorer's asyncio.to_thread, or blocked controller threads deadlock it (B06 #1).
            with ThreadPoolExecutor(max_workers=a.conc, thread_name_prefix="ctl") as ctl_pool:
                results = await asyncio.gather(
                    *[loop.run_in_executor(ctl_pool, one, tid) for tid in sorted(tasks)]
                )
            wall = time.perf_counter() - t0
            rows = list(results)
        except BaseException as e:  # noqa: BLE001 - always reconcile the counter
            err = repr(e)
            wall = None
        finally:
            await client.aclose()
            own = gen.calls + sv.calls
            traffic = mon.stop(own)
    if err is not None:
        (ns / f"controller_failed_{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json").write_text(
            json.dumps({"error": err, "own_calls": own, "traffic": traffic}, default=str)
        )
        sys.exit(f"live pilot failed: {err}")
    with open(out, "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    (ns / "generation_log.json").write_text(json.dumps(gen.log, sort_keys=True, indent=1))
    (ns / "sv_log.json").write_text(json.dumps(sv.log, sort_keys=True, indent=1, default=str))

    # --- reconciliation -------------------------------------------------------------------
    status = {(r.task_id, r.repetition): r for r in load_status(ns)}
    cands = {}
    for g in gen.log:
        rep = int(g["slot"].split(":")[1]) - 1
        r = status[(g["task_id"], rep)]
        cands[(g["task_id"], g["slot"])] = Candidate(
            cid=g["cid"],
            source=g["slot"],
            answer=r.final_answer,
            key=g["key"],
            view={},
            calls=g["calls"],
        )
    svrows = {}
    for s in sv.log:
        svrows[s["task_id"]] = {"selection": s["sel"], "delta": None}
    mismatch = []
    for r in rows:
        row = pool[r["task_id"]]
        c = RecoveryController(
            DisagreementDetector(row["domain"]),
            ReplayGen(cands),
            ReplaySV(variant, svrows),
            tau=0.0,
        )
        d = c.run(r["task_id"], a_candidate(row), BudgetManager(a.budget))
        if (
            d.action_path != r["path"]
            or (None if d.final is None else d.final.cid) != r["final_cid"]
        ):
            mismatch.append(r["task_id"])
    rc = {
        "utc": datetime.now(UTC).isoformat(),
        "frozen_variant": variant,
        "tau": tau,
        "budget_cap": a.budget,
        "tasks": len(rows),
        "error": err,
        "wall_s": None if wall is None else round(wall, 1),
        "own_calls": {"generation": gen.calls, "strong_verifier": sv.calls, "total": own},
        "traffic": traffic,
        "controller_extra_calls_sum": sum(r["extra_calls"] for r in rows),
        "extra_calls_equal_own_calls": sum(r["extra_calls"] for r in rows) == own,
        "max_extra_calls": max((r["extra_calls"] for r in rows), default=0),
        "budget_respected": all(r["extra_calls"] <= a.budget for r in rows),
        "offline_replay_mismatches": mismatch,
        "trace_events": len(rec.events),
        "trace_head": rec.head,
        "calls_per_s": None if not wall else round(own / wall, 3),
    }
    (ns / "reconciliation.json").write_text(json.dumps(rc, indent=1, sort_keys=True, default=str))
    return rc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=9)
    ap.add_argument("--conc", type=int, default=6)
    a = ap.parse_args()
    print(json.dumps(asyncio.run(main_async(a)), indent=1, default=str))


if __name__ == "__main__":
    main()
