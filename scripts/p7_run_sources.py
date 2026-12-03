"""P7-B03: run the frozen clean-source config with serving preflight and a traffic monitor.

The source runner (`experiment run`) has no built-in traffic monitor; the injection engine does.
This wrapper adds the same guarantees for the source phase:
1. serving preflight: /version, /v1/models id and max_model_len match the pinned model config;
2. positive start-up: the engine must be idle and the counter readable (TrafficMonitor.start);
3. counter-delta reconciliation against the calls this session recorded.

The endpoint is read from AFB_QWEN_BASE_URL at run time and never written anywhere.
Session summaries go to results/tables/p7/source_sessions.jsonl.

    AFB_QWEN_BASE_URL=... uv run python scripts/p7_run_sources.py -c CFG [--preflight-only]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.runner import load_status, run_experiment
from multiagentfailbench.experiments.traffic import TrafficMonitor, vllm_fetch


def preflight(base_url: str, model) -> dict:
    root = base_url.rstrip("/").rsplit("/v1", 1)[0]
    v = httpx.get(f"{root}/version", timeout=20).json()["version"]
    models = httpx.get(f"{root}/v1/models", timeout=20).json()["data"]
    m = next((x for x in models if x["id"] == model.model_id), None)
    serving = model.serving or {}
    checks = {
        "engine_version": v == serving.get("engine_version"),
        "model_served": m is not None,
        "max_model_len": m is not None and m.get("max_model_len") == serving.get("max_model_len"),
    }
    return {"ok": all(checks.values()), "checks": checks, "engine_version": v}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--config", required=True)
    ap.add_argument("--preflight-only", action="store_true")
    a = ap.parse_args()
    exp = load_experiment(Path(a.config))
    url = os.environ.get(exp.model.base_url_env or "")
    if not url:
        sys.exit(f"{exp.model.base_url_env} is not set")
    pf = preflight(url, exp.model)
    print(json.dumps({"preflight": pf}))
    if not pf["ok"]:
        sys.exit("preflight failed: serving does not match the pinned model config")
    if a.preflight_only:
        return
    prefix = exp.config.name.split("_")[0]
    out = Path(f"results/tables/{prefix}" if prefix in ("p8", "p10", "p11") else "results/tables/p7")
    ns = exp.namespace_dir
    before = {r.run_id for r in load_status(ns)} if (ns / "run_status.jsonl").exists() else set()
    session = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    mon = TrafficMonitor(vllm_fetch(url), out / f"traffic_sources_{exp.config.name}_{session}.jsonl", 15.0)
    mon.start()  # raises unless readable and idle
    err = None
    try:
        summary = asyncio.run(run_experiment(exp))
    except BaseException as e:  # noqa: BLE001 - always reconcile the counter
        err = repr(e)
        summary = None
    after = load_status(ns)
    new = [r for r in after if r.run_id not in before]
    own = sum(r.agent_calls for r in new)
    traffic = mon.stop(own)
    row = {
        "session": session,
        "config_hash": exp.config_hash,
        "executed": len(new),
        "own_calls": own,
        "input_tokens_server_reported": sum(r.usage.server_reported_input for r in new),
        "output_tokens_server_reported": sum(r.usage.server_reported_output for r in new),
        "calls_server_reported": sum(r.usage.server_reported_calls for r in new),
        "calls_usage_unavailable": sum(r.usage.unavailable_calls for r in new),
        "traffic": traffic,
        "error": err,
        "summary": None if summary is None else summary.__dict__ | {"namespace_dir": str(ns)},
    }
    with open(out / "source_sessions.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True, default=str) + "\n")
    print(json.dumps(row, indent=1, default=str))
    if err or not traffic["clean"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
