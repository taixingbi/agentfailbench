"""P12 G12 audit (no model calls) -> results/tables/p12/p12_audit.json

Checks: Bedrock SV completeness per model/stage, ledger reconciliation (every attempt ledgered,
failures classified), generation namespaces (`multiagentfailbench audit`), local Mistral-7B
matched-pair run (572 calls, clean traffic), agent-visible-only job inputs, secret/identifier
scan of P12 files to be committed, and historical integrity (P6-P11 checksums, frozen namespace
digests, no diff vs p11-g11-pass, tags).

    uv run --extra bedrock python scripts/p12_audit.py
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
from pathlib import Path

T = Path("results/tables/p12")
MODELS = ["qwen3_32b", "gemma3_27b", "gpt_oss_120b", "mistral_large_3", "deepseek_v32"]
GEN = ["gpt_oss_120b", "mistral_large_3", "deepseek_v32"]
STAGE_JOBS = {
    "dev": ("jobs_dev.jsonl", ("SV1", "SV3")),
    "eval": ("jobs_eval.jsonl", ("SV1",)),
    "inj": ("jobs_inj.jsonl", ("SV1",)),
}
SECRET_PATTERNS = {
    "aws_access_key": re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    "aws_arn_account": re.compile(r"arn:aws:(iam|sts)::\d{12}:"),
    "aws_secret_kv": re.compile(r"aws_secret_access_key\s*[=:]\s*\S{20,}", re.I),
    "private_ip_url": re.compile(
        r"https?://(10|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d+\.\d+(:\d+)?"
    ),
}


def rj(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def sh(cmd: list[str]) -> tuple[int, str]:
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def main() -> None:
    rep: dict = {"bedrock_sv": {}, "generation": {}, "ledgers": {}}
    fz = json.loads((T / "frozen_p12.json").read_text())
    for mk in MODELS:
        for st, (jf, _variants) in STAGE_JOBS.items():
            variants = (fz["models"][mk]["frozen_variant"],) if st != "dev" else ("SV1", "SV3")
            jobs = rj(T / jf)
            want = set()
            for j in jobs:
                base = j["job_id"] if j["job_id"].startswith("inj|") else f"{mk}|{j['job_id']}"
                want |= {f"{base}|{v}" for v in variants}
            got = {x["job_id"] for x in rj(Path(f"results/raw/p12_sv/{mk}_{st}/live/sv.jsonl"))}
            errs = rj(Path(f"results/raw/p12_sv/{mk}_{st}/live/errors.jsonl"))
            rep["bedrock_sv"][f"{mk}/{st}"] = {
                "jobs": len(want),
                "logged": len(want & got),
                "complete": want <= got,
                # D-076: a planned job is accounted for if logged OR a classified failure record
                "accounted": want <= (got | {e["job_id"] for e in errs}),
                "verifier_failures": len({e["job_id"] for e in errs} - got),
                "extra": len(got - want),
                "error_records": len(errs),
            }
    led_files = sorted(T.glob("ledger*.jsonl"))
    for f in led_files:
        L = rj(f)
        rep["ledgers"][f.name] = {
            "attempts": len(L),
            "ok": sum(x["ok"] for x in L),
            "failed": sum(not x["ok"] for x in L),
            "failed_by_kind": {
                k: sum(1 for x in L if not x["ok"] and x.get("error_kind") == k)
                for k in sorted({x.get("error_kind") for x in L if not x["ok"]})
            },
            "usage_missing_on_ok": sum(1 for x in L if x["ok"] and x.get("input_tokens") is None),
            "usd": round(sum(float(x["charged_usd"]) for x in L), 4),
        }
    for mk in GEN:
        rc, out = sh(
            [
                "uv",
                "run",
                "multiagentfailbench",
                "audit",
                "-c",
                f"configs/experiments/p12_{mk}_gen.yaml",
            ]
        )
        try:
            j = json.loads(out[out.index("{") :])
        except ValueError:
            j = {"raw": out[-500:]}
        rep["generation"][mk] = {
            "rc": rc,
            "ok": rc == 0 and j.get("ok", True) is not False,
            "audit": {k: j[k] for k in list(j)[:12]},
        }
    # local Mistral-7B matched-pair verifier
    ns = next(Path("results/raw/p11_sv/p12_mistral_on_qwen").glob("*"))
    ses = rj(ns / "sessions.jsonl")
    sv = rj(ns / "sv.jsonl")
    rep["local_mistral7b"] = {
        "jobs_logged": len({x["job_id"] for x in sv}),
        "calls": sum(x["calls"] for x in sv),
        "approved_calls": 572,
        "within_approval": sum(x["calls"] for x in sv) <= 572,
        "traffic": [s.get("traffic") for s in ses],
        "traffic_clean": all((s.get("traffic") or {}).get("clean") for s in ses) and bool(ses),
    }
    # agent-visible job inputs
    allowed = {"job_id", "stage", "task_id", "task_input", "a_view", "b_view"}
    leak = 0
    for jf in ("jobs_dev.jsonl", "jobs_eval.jsonl", "jobs_inj.jsonl"):
        for j in rj(T / jf):
            leak += not set(j) <= allowed
    rep["job_inputs_agent_visible_only"] = leak == 0
    # secret / identifier scan over files that will be committed
    rc, files = sh(["git", "ls-files", "--others", "--modified", "--exclude-standard"])
    hits = []
    for f in files.split():
        p = Path(f)
        if not p.is_file() or p.stat().st_size > 5_000_000 or p.suffix in (".png", ".pdf"):
            continue
        txt = p.read_text(errors="ignore")
        for k, rx in SECRET_PATTERNS.items():
            if rx.search(txt):
                hits.append({"file": f, "pattern": k})
    rep["secret_scan"] = {"files_scanned": len(files.split()), "hits": hits, "clean": not hits}
    # historical integrity
    hist = {}
    rc, out = sh(
        [
            "bash",
            "-c",
            "shasum -a 256 -c data/manifests/main_study_v1.sha256 2>/dev/null | grep -c ': OK$'; wc -l < data/manifests/main_study_v1.sha256",
        ]
    )
    a, b = out.split()[:2]
    hist["p6"] = f"{a}/{b}"
    for ph in ("p7", "p8", "p10", "p11"):
        rc, out = sh(
            [
                "bash",
                "-c",
                f"cd results/tables/{ph} && shasum -a 256 -c {ph}_checksums.sha256 2>/dev/null | grep -c ': OK$'; wc -l < {ph}_checksums.sha256",
            ]
        )
        a, b = out.split()[:2]
        hist[ph] = f"{a}/{b}"
    spec = importlib.util.spec_from_file_location("b", "scripts/p6_build_freeze.py")
    bmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bmod)
    frozen = json.loads(Path("data/manifests/main_study_v1_historical_digests.json").read_text())[
        "namespaces"
    ]
    now = bmod.historical_digests()["namespaces"]
    changed = [k for k, v in frozen.items() if now.get(k) != v]
    hist["frozen_namespaces"] = f"{len(frozen) - len(changed)}/{len(frozen)}"
    rc, out = sh(
        [
            "git",
            "diff",
            "--name-only",
            "p11-g11-pass",
            "--",
            "results/tables/p6",
            "results/tables/p7",
            "results/tables/p8",
            "results/tables/p9",
            "results/tables/p10",
            "results/tables/p11",
            "data/manifests",
            "configs/analysis",
            "configs/p11",
            "docs/p11_protocol.md",
            "docs/p6_preregistration.md",
        ]
    )
    hist["historical_diff_files"] = [x for x in out.split() if x]
    rc, out = sh(["git", "tag", "-l", "p*-g*-pass"])
    hist["tags"] = len(out.split())
    full = lambda s: s.split("/")[0] == s.split("/")[1]  # noqa: E731
    hist["ok"] = (
        all(full(hist[k]) for k in ("p6", "p7", "p8", "p10", "p11", "frozen_namespaces"))
        and not hist["historical_diff_files"]
        and hist["tags"] >= 11
    )
    rep["historical"] = hist
    rep["ok"] = (
        all(v["accounted"] and v["extra"] == 0 for v in rep["bedrock_sv"].values())
        and all(v["usage_missing_on_ok"] == 0 for v in rep["ledgers"].values())
        and all(v["ok"] for v in rep["generation"].values())
        and rep["local_mistral7b"]["within_approval"]
        and rep["local_mistral7b"]["traffic_clean"]
        and rep["job_inputs_agent_visible_only"]
        and rep["secret_scan"]["clean"]
        and hist["ok"]
    )
    (T / "p12_audit.json").write_text(json.dumps(rep, indent=1, sort_keys=True))
    print(
        json.dumps(
            {"ok": rep["ok"], "historical": hist, "secret_scan": rep["secret_scan"]}, indent=1
        )
    )


if __name__ == "__main__":
    main()
