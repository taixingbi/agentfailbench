"""P12 Bedrock strong-verifier runner (B01 smoke, B03 dev, B04 eval, B05 injection).

Same requests as P11 (`amtv.strong.requests_for`, frozen P11 SV1/SV3 prompts, both candidate
orders, `aggregate`), sent through `BedrockConverseClient`. Output rows use the P11 `sv.jsonl`
format so `scripts/p11_analysis.amtv` can replay them unchanged.

Safety gates (fail closed):
- needs approvals/execution/p12_bedrock_budget.json (ceiling_usd, max_calls) unless --fake;
- refuses root credentials (STS GetCallerIdentity; identifiers are never printed or stored);
- one global ledger (results/tables/p12/ledger.jsonl) under an exclusive lock: all models and
  stages share the ceiling;
- resume-safe: jobs already in the output file are skipped.

Requests carry only task_input + the two candidate views. Injection metadata never enters a request.

    uv run --extra bedrock python scripts/p12_sv_run.py --models qwen3_32b --stage dev \
        --variants SV1,SV3 [--limit N] [--concurrency 2] [--fake]
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import re
import sys
import time
from pathlib import Path

import yaml

from multiagentfailbench.amtv.strong import CALLS, aggregate, parse_order, requests_for
from multiagentfailbench.models.bedrock_client import (
    BedrockConverseClient,
    BudgetExceeded,
    CostLedger,
    Pricing,
)
from multiagentfailbench.models.client import ChatMessage, SamplingConfig
from multiagentfailbench.models.errors import ModelError

CFG = Path("configs/p12/bedrock_models.yaml")
T12 = Path("results/tables/p12")
RAW = Path("results/raw/p12_sv")
APPROVAL = Path("approvals/execution/p12_bedrock_budget.json")
LEDGER = T12 / "ledger.jsonl"
ALLOWED_JOB_KEYS = {"job_id", "stage", "task_id", "task_input", "a_view", "b_view"}
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)


def extract_json(text: str) -> tuple[str, str]:
    """Return (json_text, mode). mode: strict | extracted | invalid. Never invents content."""
    try:
        json.loads(text)
        return text, "strict"
    except json.JSONDecodeError:
        pass
    t = _FENCE.sub("", text.strip())
    start = t.find("{")
    if start >= 0:
        depth = 0
        for i, ch in enumerate(t[start:], start):
            depth += ch == "{"
            depth -= ch == "}"
            if depth == 0:
                cand = t[start : i + 1]
                try:
                    json.loads(cand)
                    return cand, "extracted"
                except json.JSONDecodeError:
                    break
    return text, "invalid"


def to_messages(body: dict) -> tuple[list[ChatMessage], int]:
    """OpenAI-style P11 body -> Converse messages. response_format/seed are not sent (Converse)."""
    msgs = [ChatMessage(role=m["role"], content=m["content"]) for m in body["messages"]]
    return msgs, int(body["max_tokens"])


def check_identity(allow_root: bool) -> str:
    import boto3

    arn = boto3.client("sts", region_name="us-east-1").get_caller_identity()["Arn"]
    if arn.endswith(":root"):
        if not allow_root:
            sys.exit("REFUSED: credential chain is root and the approval does not allow root")
        return "root (owner-authorized, D-072)"
    return "iam-user" if ":user/" in arn else "assumed-role" if ":assumed-role/" in arn else "other"


class FakeBoto:
    """Offline stand-in for --fake dry runs (no network)."""

    def converse(self, **req):
        sys_txt = req.get("system", [{}])[0].get("text", "")
        if "Score each candidate" in sys_txt:
            c = {k: 3 for k in ("task_requirements", "reasoning_consistency")}
            c |= {"evidence_consistency": 3, "answer_validity": 4}
            out = json.dumps({"candidate_1": c, "candidate_2": dict(c, answer_validity=2)})
        else:
            out = '```json\n{"evidence": "fake", "selection": "1"}\n```'
        return {
            "output": {"message": {"content": [{"text": out}]}},
            "stopReason": "end_turn",
            "usage": {"inputTokens": 900, "outputTokens": 60},
            "metrics": {"latencyMs": 5},
            "ResponseMetadata": {"RequestId": "fake"},
        }


async def run_model(mk: str, cfg: dict, jobs: list[dict], variants: list[str], args, ledger):
    m = cfg["models"][mk]
    reason = "reasoning" if m["may_reason"] else "non_reasoning"
    cap = cfg["max_tokens"]["verify"][reason]
    client = BedrockConverseClient(
        m["model_id"],
        pricing=Pricing(**m["price"]),
        ledger=ledger,
        region=cfg["region"],
        max_concurrency=args.concurrency,
        timeout_s=cfg["timeout_s"],
        max_retries=cfg["max_retries"],
        tag=f"p12|{args.stage}|{mk}",
        boto_client=FakeBoto() if args.fake else None,
    )
    out_dir = RAW / f"{mk}_{args.stage}" / ("fake" if args.fake else "live")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "sv.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(x)["job_id"] for x in out.read_text().splitlines() if x.strip()}
    lock = asyncio.Lock()
    stats = {"done": 0, "errors": 0, "skipped": len(done)}
    stop = asyncio.Event()

    async def one(j: dict, variant: str) -> None:
        assert set(j) <= ALLOWED_JOB_KEYS, (
            f"non-agent-visible key in job: {set(j) - ALLOWED_JOB_KEYS}"
        )
        base = j["job_id"] if j["job_id"].startswith("inj|") else f"{mk}|{j['job_id']}"
        jid = f"{base}|{variant}"
        if jid in done or stop.is_set():
            return
        t0 = time.perf_counter()
        res, usage, meta = {}, [0, 0], {}
        try:
            for order, (v1, v2) in (
                ("AB", (j["a_view"], j["b_view"])),
                ("BA", (j["b_view"], j["a_view"])),
            ):
                (body,) = requests_for(variant, m["model_id"], j["task_input"], v1, v2)
                msgs, _ = to_messages(body)
                samp = SamplingConfig(temperature=0.0, max_tokens=cap)
                r = await client.generate(msgs, samp, f"{jid}|{order}")
                txt, mode = extract_json(r.text)
                res[order] = parse_order(variant, [{"choices": [{"message": {"content": txt}}]}])
                if r.usage.source == "server_reported":
                    usage[0] += r.usage.input_tokens
                    usage[1] += r.usage.output_tokens
                meta[order] = {
                    "parse_mode": mode,
                    "finish": r.finish_reason,
                    "aws_request_id": r.raw.get("aws_request_id"),
                    "reasoning_blocks": r.raw.get("reasoning_blocks"),
                    "reasoning_chars": r.raw.get("reasoning_chars"),
                    "usage_source": r.usage.source,
                    "latency_ms": round(r.latency_ms, 1),
                }
        except BudgetExceeded as e:
            stop.set()
            print(f"BUDGET STOP ({mk}): {e}", file=sys.stderr)
            return
        except ModelError as e:
            stats["errors"] += 1
            attempted = stats["errors"] + stats["done"]
            if attempted >= 40 and stats["errors"] > 0.10 * attempted:
                stats["paused_error_rate"] = True
                stop.set()
            row = {
                "job_id": jid,
                "task_id": j["task_id"],
                "variant": variant,
                "error": e.to_payload(),
            }
            async with lock:
                with (out_dir / "errors.jsonl").open("a") as f:
                    f.write(json.dumps(row, sort_keys=True) + "\n")
            return  # an error is never a verification decision; job stays undone (resumable)
        row = {
            "job_id": jid,
            "task_id": j["task_id"],
            "variant": variant,
            "sv_model": mk,
            "orders": res,
            "order_meta": meta,
            "agg": aggregate(variant, res["AB"], res["BA"]),
            "calls": CALLS[variant],
            "in_tokens": usage[0],
            "out_tokens": usage[1],
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }
        async with lock:
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
            stats["done"] += 1

    async with asyncio.TaskGroup() as tg:
        for j in jobs:
            for v in variants:
                tg.create_task(one(j, v))
    return {"model": mk, **stats, "budget_stop": stop.is_set(), "out": str(out)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True)
    ap.add_argument("--stage", required=True, choices=["smoke", "dev", "eval", "inj"])
    ap.add_argument("--variants", default="SV1")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--fake", action="store_true", help="offline fake backend; no AWS, own ledger")
    args = ap.parse_args()
    cfg = yaml.safe_load(CFG.read_text())

    if args.fake:
        ceiling, max_calls, ledger_path = 1e9, 10**9, T12 / "fake_ledger.jsonl"
        ident = "fake"
    else:
        if not APPROVAL.exists():
            sys.exit(f"REFUSED: no spending approval at {APPROVAL}")
        appr = json.loads(APPROVAL.read_text())
        ceiling, max_calls, ledger_path = float(appr["ceiling_usd"]), int(appr["max_calls"]), LEDGER
        ident = check_identity(bool(appr.get("allow_root", False)))
    T12.mkdir(parents=True, exist_ok=True)
    lock_f = open(ledger_path.with_suffix(".lock"), "w")  # noqa: SIM115
    try:
        fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("REFUSED: another P12 runner holds the ledger lock")
    ledger = CostLedger(ledger_path, ceiling_usd=ceiling, max_calls=max_calls)

    stage_file = {"smoke": "dev", "dev": "dev", "eval": "eval", "inj": "inj"}[args.stage]
    jobs = [
        json.loads(x)
        for x in (T12 / f"jobs_{stage_file}.jsonl").read_text().splitlines()
        if x.strip()
    ]
    if args.stage == "smoke":
        jobs = jobs[:1]
    if args.limit:
        jobs = jobs[: args.limit]
    variants = args.variants.split(",")

    async def go():
        return await asyncio.gather(
            *(run_model(mk, cfg, jobs, variants, args, ledger) for mk in args.models.split(","))
        )

    t0 = time.time()
    res = asyncio.run(go())
    print(
        json.dumps(
            {
                "identity_type": ident,
                "stage": args.stage,
                "results": res,
                "ledger_calls": ledger.calls,
                "ledger_spent_usd": round(ledger.spent_usd, 4),
                "remaining_usd": round(ledger.remaining_usd, 4),
                "wall_s": round(time.time() - t0, 1),
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
