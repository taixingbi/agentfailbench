"""P11 G11.2 audit: every P11 namespace, traffic sessions, and the call ceiling (no model calls).

uv run python scripts/p11_audit.py   -> results/tables/p11/p11_audit.json
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from multiagentfailbench.config import load_experiment
from multiagentfailbench.experiments.injection_v2 import load_injection_v2

T = Path("results/tables/p11")
EXPS = [
    "configs/experiments/p11_qwen_single.yaml",
    "configs/experiments/p11_qwen_chain.yaml",
    "configs/experiments/p11_qwen_strong_single.yaml",
    "configs/experiments/p11_mistral_single.yaml",
    "configs/experiments/p11_mistral_chain.yaml",
]
INJ = [
    "configs/p11/inj_qwen_pilot.yaml",
    "configs/p11/inj_qwen_eval.yaml",
    "configs/p11/inj_mistral_eval.yaml",
]
BR = ["results/raw/p11_b5_qwen", "results/raw/p11_b5_mistral"]
SV = {
    "sv_qwen_on_qwen": "jobs_sv_qwen_qwen.jsonl",
    "sv_mistral_on_mistral": "jobs_sv_mistral_mistral.jsonl",
    "sv_qwen_on_mistral": "jobs_sv_qwen_mistral.jsonl",
    "sv_inj_qwen": "jobs_sv_inj_qwen.jsonl",
    "sv_l3_qwen": "jobs_sv_l3_qwen.jsonl",
    "sv_inj_mistral": "jobs_sv_inj_mistral.jsonl",
    "sv_l3_mistral": "jobs_sv_l3_mistral.jsonl",
}
LABEL_KEYS = {
    "fault_type",
    "severity",
    "mutation_seed",
    "injection",
    "reference",
    "gold",
    "is_correct",
}


def cli(args):
    r = subprocess.run(["uv", "run", "multiagentfailbench", *args], capture_output=True, text=True)
    out = r.stdout.strip()
    try:
        j = json.loads(out[out.index("{") :])
    except ValueError:
        j = {"raw": out[-500:]}
    return r.returncode, j


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def label_hits(trace: Path) -> int:
    n = 0
    for ln in trace.read_text().splitlines():
        e = json.loads(ln)
        if e.get("event_type") in ("message_created", "message_delivered", "model_request"):
            s = json.dumps(e.get("payload", {}))
            n += sum(f'"{k}"' in s for k in LABEL_KEYS)
    return n


def main() -> None:
    rep = {
        "experiments": {},
        "injections": {},
        "branches": {},
        "strong_verifier": {},
        "pilot_live": {},
    }
    calls = 0
    sessions = []
    for c in EXPS:
        rc, j = cli(["audit", "-c", c])
        e = load_experiment(Path(c))
        st = [
            json.loads(x)
            for x in (e.namespace_dir / "run_status.jsonl").read_text().splitlines()
            if x.strip()
        ]
        calls += sum(x["agent_calls"] for x in st)
        rep["experiments"][c] = {
            "rc": rc,
            "ok": rc == 0 and j.get("ok", True) is not False,
            "runs": len(st),
            "audit": {k: j[k] for k in list(j)[:12]},
        }
    for c in INJ:
        rc, j = cli(["experiment", "inject-audit", "-c", c])
        ns = load_injection_v2(Path(c))[0].namespace_dir
        st = [
            json.loads(x) for x in (ns / "run_status.jsonl").read_text().splitlines() if x.strip()
        ]
        calls += sum(x["agent_calls"] for x in st)
        rep["injections"][c] = {
            "rc": rc,
            "ok": rc == 0 and j.get("ok", True) is not False,
            "branches_run": len(st),
            "audit": {k: j[k] for k in list(j)[:14]},
        }
        for s in ns.glob("sessions.jsonl"):
            sessions += [
                json.loads(x) | {"ns": str(ns)} for x in s.read_text().splitlines() if x.strip()
            ]
    for b in BR:
        ns = next(Path(b).glob("*"))
        man = json.loads((ns / "branch_manifest.json").read_text())
        planned = man.get("branches", man) if isinstance(man, dict) else man
        st = [
            json.loads(x) for x in (ns / "run_status.jsonl").read_text().splitlines() if x.strip()
        ]
        calls += sum(x["agent_calls"] for x in st)
        mism = sum(
            1
            for x in st
            if x.get("trace_sha256")
            and sha(ns / "traces" / f"{x['run_id']}.jsonl") != x["trace_sha256"].split(":")[-1]
        )
        hits = sum(label_hits(ns / "traces" / f"{x['run_id']}.jsonl") for x in st)
        rep["branches"][str(ns)] = {
            "planned": len(planned) if isinstance(planned, list) else None,
            "executed": len(st),
            "unique_run_ids": len({x["run_id"] for x in st}),
            "trace_hash_mismatches": mism,
            "label_key_hits_in_agent_messages": hits,
        }
        sessions += [
            json.loads(x) | {"ns": str(ns)}
            for x in (ns / "sessions.jsonl").read_text().splitlines()
            if x.strip()
        ]
    for name, jobs in SV.items():
        jf = T / jobs
        dirs = sorted(Path("results/raw/p11_sv", name).glob("*"))
        if not jf.exists() or not dirs:
            rep["strong_verifier"][name] = {"present": False}
            continue
        want = {json.loads(x)["job_id"] for x in jf.read_text().splitlines() if x.strip()}
        got = {}
        for d in dirs:
            for x in (d / "sv.jsonl").read_text().splitlines():
                if x.strip():
                    j = json.loads(x)
                    got[j["job_id"]] = j
        calls += sum(j["calls"] for j in got.values())
        rep["strong_verifier"][name] = {
            "jobs": len(want),
            "logged": len(got),
            "complete": want <= set(got),
            "extra": len(set(got) - want),
        }
        for d in dirs:
            if (d / "sessions.jsonl").exists():
                sessions += [
                    json.loads(x) | {"ns": str(d)}
                    for x in (d / "sessions.jsonl").read_text().splitlines()
                    if x.strip()
                ]
    pl = Path("results/raw/p11_qwen_pilot_live/923e380642fe")
    rc_ = json.loads((pl / "reconciliation.json").read_text())
    calls += rc_["own_calls"]["total"] + 14  # + aborted attempt (D-068)
    rep["pilot_live"] = {
        k: rc_[k]
        for k in (
            "tasks",
            "own_calls",
            "extra_calls_equal_own_calls",
            "budget_respected",
            "offline_replay_mismatches",
            "traffic",
        )
    }
    # pool sessions (source runner) are summarised in results/tables/p11/source_sessions.jsonl
    src = [
        json.loads(x) for x in (T / "source_sessions.jsonl").read_text().splitlines() if x.strip()
    ]
    sessions += [x | {"ns": "source"} for x in src]
    tr = []
    for s in sessions:
        t = s.get("traffic") or {}
        tr.append(
            {
                "ns": s["ns"],
                "clean": t.get("clean"),
                "residual": t.get("unexplained_requests"),
                "delta": t.get("counter_delta"),
                "own": t.get("own_calls"),
            }
        )
    rep["traffic_sessions"] = tr
    rep["traffic_unclean"] = [x for x in tr if x["clean"] is False]
    rep["traffic_positive_residual"] = [x for x in tr if (x["residual"] or 0) > 0]
    rep["total_model_calls"] = calls
    rep["call_ceiling"] = 40000
    rep["within_ceiling"] = calls <= 40000
    (T / "p11_audit.json").write_text(json.dumps(rep, indent=1, sort_keys=True, default=str) + "\n")
    print(
        json.dumps(
            {
                k: rep[k]
                for k in (
                    "total_model_calls",
                    "within_ceiling",
                    "traffic_unclean",
                    "traffic_positive_residual",
                )
            },
            indent=1,
            default=str,
        )
    )
    print({c: v["ok"] for c, v in {**rep["experiments"], **rep["injections"]}.items()})
    print(rep["branches"])
    print({k: v.get("complete") for k, v in rep["strong_verifier"].items()})


if __name__ == "__main__":
    main()
