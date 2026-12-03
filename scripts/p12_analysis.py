"""P12 analysis (docs/p12_protocol.md, frozen v1; D-073, D-075). No model calls.

  uv run python scripts/p12_analysis.py --stage freeze   # DEV ONLY -> results/tables/p12/frozen_p12.json
  uv run python scripts/p12_analysis.py --stage eval     # -> results/tables/p12/p12_analysis.json

Reuses the P11 definitions verbatim (scripts/p11_analysis.py: sv_qual, amtv, asc, fixed_sc,
ok_of, ratio, boot_mean, paired_test, holm), so metrics are identical to P11. The only swapped
component is the strong-verifier backend. Ground truth is used only to score outcomes.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

T11 = Path("results/tables/p11")
T12 = Path("results/tables/p12")
RAW12 = Path("results/raw/p12_sv")
FROZEN = T12 / "frozen_p12.json"
CFG = Path("configs/p12/bedrock_models.yaml")
BEDROCK = ["qwen3_32b", "gemma3_27b", "gpt_oss_120b", "mistral_large_3", "deepseek_v32"]
TIER = {
    "qwen3_32b": "medium",
    "gemma3_27b": "medium",
    "gpt_oss_120b": "strong",
    "mistral_large_3": "strong",
    "deepseek_v32": "strong",
}
STRONG_GEN = ["gpt_oss_120b", "mistral_large_3", "deepseek_v32"]
FREEZE_METRIC = "selection_accuracy_one_correct(unresolved->first)"  # P11 freeze metric (D-075)
STRICT_METRIC = "selection_accuracy_one_correct(unresolved=wrong)"
SV_CALLS = 2  # SV1/SV3: one call per candidate order

_spec = importlib.util.spec_from_file_location("p11a", Path("scripts/p11_analysis.py"))
p11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p11)


# ----------------------------------------------------------------------------- loading
def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def load_bedrock_sv(mk: str, stages=("dev", "eval", "inj")) -> dict:
    out = {}
    for st in stages:
        for x in read_jsonl(RAW12 / f"{mk}_{st}" / "live" / "sv.jsonl"):
            out[x["job_id"]] = x
    return out


def ledger_by_prefix() -> dict[str, dict]:
    """Bedrock attempt ledger (SV) indexed by job id (request id minus the order suffix)."""
    agg: dict[str, dict] = defaultdict(
        lambda: {"usd": 0.0, "attempts": 0, "in": 0, "out": 0, "lat": 0.0}
    )
    for r in read_jsonl(T12 / "ledger.jsonl"):
        jid = r["request_id"].rsplit("|", 1)[0]
        a = agg[jid]
        a["usd"] += float(r["charged_usd"])
        a["attempts"] += 1
        a["in"] += r.get("input_tokens") or 0
        a["out"] += r.get("output_tokens") or 0
        a["lat"] += float(r.get("wall_ms") or 0)  # request time after the concurrency slot
    return agg


def verifiers(rows) -> dict:
    """name -> (sv dict, svname prefix, frozen-or-None variant, backend)."""
    V = {
        "local_qwen7b": (p11.load_sv("sv_qwen_on_qwen"), "qwen", "local"),
        "local_mistral7b": (p11.load_sv("p12_mistral_on_qwen"), "mistral", "local"),
    }
    for mk in BEDROCK:
        V[mk] = (load_bedrock_sv(mk), mk, "bedrock")
    return V


def dev_complete(sv: dict, svname: str, rows) -> tuple[bool, int, int]:
    want = [
        f"{svname}|qwen|sep|{tid}|{v}"
        for (m, tid), r in rows.items()
        if m == "qwen" and r["split"] == "dev"
        for v in ("SV1", "SV3")
    ]
    want = [w for w in want if w.split("|")[3] in DEV_PAIRS]
    have = sum(w in sv for w in want)
    return have == len(want), have, len(want)


DEV_PAIRS = {j["task_id"] for j in read_jsonl(T12 / "jobs_dev.jsonl")}
EVAL_PAIRS = {j["task_id"] for j in read_jsonl(T12 / "jobs_eval.jsonl")}


def strict_acc(rows, sv, svname, split, v) -> dict:
    items = []
    for (m, tid), r in rows.items():
        if m != "qwen" or r["split"] != split:
            continue
        job = sv.get(f"{svname}|qwen|sep|{tid}|{v}")
        if job is None or bool(r["A"]["ok"]) == bool(r["S"][0]["ok"]):
            continue
        sel = job["agg"]["selection"]
        ok = (sel == "A" and r["A"]["ok"]) or (sel == "B" and r["S"][0]["ok"])
        items.append({"task_id": tid, "ok": bool(ok)})
    return p11.ratio(items, lambda x: x["ok"], lambda x: 1)


def parse_modes(sv: dict, v: str, split_pairs: set) -> dict:
    c = Counter()
    for j in sv.values():
        if j.get("variant") != v or j["task_id"] not in split_pairs or "order_meta" not in j:
            continue
        for om in j["order_meta"].values():
            c[om["parse_mode"]] += 1
    return dict(c)


# ----------------------------------------------------------------------------- freeze
def freeze(rows) -> None:
    if FROZEN.exists():
        raise SystemExit(f"{FROZEN} exists: write-once (D-073)")
    V = verifiers(rows)
    out = {
        "rule": "docs/p12_protocol.md §4; dev only; metric = P11 freeze metric "
        f"'{FREEZE_METRIC}' on the 62 sep dev pairs (D-075); ties -> SV1",
        "models": {},
    }
    for name in ["local_mistral7b", *BEDROCK]:
        sv, svname, backend = V[name]
        ok, have, want = dev_complete(sv, svname, rows)
        if not ok:
            raise SystemExit(f"{name}: dev logs incomplete ({have}/{want}); not freezing")
        q = p11.sv_qual(rows, sv, "qwen", svname, "dev")
        acc = {v: q[f"sep/{v}"][FREEZE_METRIC]["est"] for v in ("SV1", "SV3")}
        best = sorted(acc, key=lambda v: (-(acc[v] if acc[v] is not None else -1), v))[0]
        out["models"][name] = {
            "backend": backend,
            "tier": TIER.get(name, "local"),
            "dev_one_correct_accuracy": acc,
            "frozen_variant": best,
            "dev_qualification": {v: q[f"sep/{v}"] for v in ("SV1", "SV3")},
            "dev_strict_accuracy": {
                v: strict_acc(rows, sv, svname, "dev", v) for v in ("SV1", "SV3")
            },
        }
    import yaml

    cfg = yaml.safe_load(CFG.read_text())

    def worst_cost(mk):  # tie-break: lower worst-case $ (price-based)
        p = cfg["models"][mk]["price"]
        return p["input_per_m"] + p["output_per_m"]

    def pick(tier):
        c = [m for m in BEDROCK if TIER[m] == tier]
        return sorted(
            c,
            key=lambda m: (
                -out["models"][m]["dev_one_correct_accuracy"][out["models"][m]["frozen_variant"]],
                worst_cost(m),
            ),
        )[0]

    out["primary_strong"] = pick("strong")
    out["primary_medium"] = pick("medium")
    out["local_qwen7b"] = {"frozen_variant": "SV3", "source": "P11 frozen_thresholds.json"}
    from datetime import UTC, datetime

    out["frozen_at_utc"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = json.dumps(out, sort_keys=True)
    out["sha256"] = hashlib.sha256(body.encode()).hexdigest()
    FROZEN.write_text(json.dumps(out, indent=1, sort_keys=True))
    print(
        json.dumps(
            {
                "primary_strong": out["primary_strong"],
                "primary_medium": out["primary_medium"],
                "variants": {k: v["frozen_variant"] for k, v in out["models"].items()},
                "dev_acc": {k: v["dev_one_correct_accuracy"] for k, v in out["models"].items()},
            },
            indent=1,
        )
    )


# ----------------------------------------------------------------------------- generation
def gen_rows() -> dict:
    """(model, task_id) -> list of 3 samples {ok, key, calls, in, out, lat, usd, valid}."""
    from multiagentfailbench.config import load_experiment
    from multiagentfailbench.evaluators.answer_keys import answer_key_for
    from multiagentfailbench.evaluators.reference_store import ReferenceStore
    from multiagentfailbench.evaluators.registry import evaluate
    from multiagentfailbench.experiments.metrics import _success
    from multiagentfailbench.experiments.runner import effective_results

    out = {}
    for mk in STRONG_GEN:
        e = load_experiment(Path(f"configs/experiments/p12_{mk}_gen.yaml"))
        if not (e.namespace_dir / "run_status.jsonl").exists():
            continue
        led: dict[str, dict] = defaultdict(lambda: {"usd": 0.0, "attempts": 0, "lat": 0.0})
        for r in read_jsonl(T12 / f"ledger_gen_{mk}.jsonl"):
            a = led[r["request_id"].split("/")[0]]
            a["usd"] += float(r["charged_usd"])
            a["attempts"] += 1
            a["lat"] += float(r.get("wall_ms") or 0)
        tasks = {t.task_id: t for t in e.tasks}
        store = ReferenceStore.load(e.config.tasks.references_path)
        for r in effective_results(e.namespace_dir):
            key = answer_key_for(tasks[r.task_id].evaluator_type)
            L = led[r.run_id]
            ok_l, key_l = bool(_success(r)), None if r.final_answer is None else key(r.final_answer)
            if r.final_answer is None:  # D-077 sensitivity: control characters inside JSON strings
                ans = lenient_answer(e.namespace_dir / "traces" / f"{r.run_id}.jsonl")
                if ans is not None:
                    ok_l = bool(evaluate(tasks[r.task_id], ans, store).success)
                    key_l = key(ans)
            out.setdefault((mk, r.task_id), [None, None, None])[r.repetition] = {
                "ok": bool(_success(r)),
                "key": None if r.final_answer is None else key(r.final_answer),
                "ok_lenient": ok_l,
                "key_lenient": key_l,
                "valid": r.final_answer is not None,
                "term": r.termination_reason,
                "calls": r.agent_calls,
                "attempts": L["attempts"],
                "in": r.usage.server_reported_input,
                "out": r.usage.server_reported_output,
                "usd": L["usd"],
                "lat": L["lat"],
            }
    return out


def lenient_answer(trace: Path) -> str | None:
    """D-077: re-parse the last model reply with json.loads(strict=False) (tolerates raw control
    characters inside strings; invents nothing). Returns the 'answer' string or None."""
    text = None
    for x in read_jsonl(trace):
        if x.get("event_type") == "model_response":
            text = x["payload"].get("text")
    if not text:
        return None
    try:
        obj = json.loads(text.strip(), strict=False)
    except json.JSONDecodeError:
        return None
    a = obj.get("answer") if isinstance(obj, dict) else None
    return a if isinstance(a, str) and a.strip() else None


def lenient(samples):
    return [
        None if x is None else dict(x, ok=x["ok_lenient"], key=x["key_lenient"]) for x in samples
    ]


def vote(samples, kmax=None, stop=None):
    """Majority (ties -> earliest) or ASC (stop when a key has `stop` votes)."""
    seen = []
    for s in samples[: kmax or len(samples)]:
        if s is None:
            break
        seen.append(s)
        if stop:
            cnt = Counter(x["key"] for x in seen if x["key"] is not None)
            if cnt and cnt.most_common(1)[0][1] >= stop:
                break
    cnt = Counter(x["key"] for x in seen if x["key"] is not None)
    if not cnt:
        win = seen[0] if seen else None
    else:
        top = cnt.most_common(1)[0][1]
        win = next(x for x in seen if x["key"] is not None and cnt[x["key"]] == top)
    cost = {k: sum(x[k] for x in seen) for k in ("calls", "attempts", "in", "out", "usd", "lat")}
    return (bool(win["ok"]) if win else False), cost


# ----------------------------------------------------------------------------- eval
def eval_policies(rows, V, fz, led) -> tuple[dict, dict]:
    """Per task: policy -> dict(ok, local_calls, cloud_calls, local_tok, cloud_tok, usd, lat_ms)."""
    gens = gen_rows()
    res: dict[str, dict] = defaultdict(dict)
    for (m, tid), r in rows.items():
        if m != "qwen" or r["split"] != "eval" or not r.get("A") or None in r["S"][:5]:
            continue
        A, S = r["A"], r["S"]
        P = res[tid]

        def loc(ok, calls, tok):  # lat_ms is Bedrock latency only; local latency not mixed in
            return {
                "ok": bool(ok),
                "local_calls": calls,
                "cloud_calls": 0,
                "local_tok": tok,
                "cloud_tok": 0,
                "usd": 0.0,
                "lat_ms": 0.0,
            }

        P["single"] = loc(S[0]["ok"], 1, p11.tok(S[0]))
        P["executor_alone"] = loc(A["ok"], 2, p11.tok(A))
        for k in (3, 5):
            ok, c, t = p11.fixed_sc(r, k)
            P[f"fixed_SC_k{k}"] = loc(ok, c, t)
        ok, c, t = p11.asc(r, 5)
        P["ASC_kmax5_frozen"] = loc(ok, c, t)
        d, _ = p11.amtv(r, "sep", {}, "none", None, 0.0, 9)
        P["resample_no_SV(B6)"] = loc(
            p11.ok_of(r, d.final), 2 + d.extra_calls, p11.tok(A) + d.in_tokens + d.out_tokens
        )
        P["oracle(A,S1,S2)"] = loc(A["ok"] or S[0]["ok"] or S[1]["ok"], 4, 0)
        for name, (sv, svname, backend) in V.items():
            variant = (
                "SV3"
                if name == "local_qwen7b"
                else fz["models"].get(name, {}).get("frozen_variant")
            )
            if variant is None:
                continue
            d, _ = p11.amtv(r, "sep", sv, svname, variant, 0.0, 9)
            used = "ESCALATE_TO_STRONG_VERIFIER" in d.action_path
            job = sv.get(f"{svname}|qwen|sep|{tid}|{variant}") if used else None
            sv_tok = (job or {}).get("in_tokens", 0) + (job or {}).get("out_tokens", 0)
            local_calls = 2 + d.extra_calls - (SV_CALLS if used else 0)
            tot_tok = p11.tok(A) + d.in_tokens + d.out_tokens
            rec = {
                "ok": p11.ok_of(r, d.final),
                "local_calls": local_calls + (SV_CALLS if used and backend == "local" else 0),
                "cloud_calls": SV_CALLS if used and backend == "bedrock" else 0,
                "local_tok": tot_tok - (sv_tok if backend == "bedrock" else 0),
                "cloud_tok": sv_tok if backend == "bedrock" else 0,
                "usd": (
                    led.get(f"{svname}|qwen|sep|{tid}|{variant}", {}).get("usd", 0.0)
                    if used and backend == "bedrock"
                    else 0.0
                ),
                "lat_ms": (
                    led.get(f"{svname}|qwen|sep|{tid}|{variant}", {}).get("lat", 0.0)
                    if used and backend == "bedrock"
                    else 0.0
                ),
                "escalated": d.escalated,
                "sv_missing": used and job is None,
            }
            P[f"AMTV[{name}]"] = rec
        for mk in STRONG_GEN:
            g = gens.get((mk, tid))
            if not g or None in g:
                continue
            gl = lenient(g)
            for lab, (ok, cost) in {
                "direct": vote(g, kmax=1),
                "SC3_majority": vote(g, kmax=3),
                "ASC_kmax3": vote(g, kmax=3, stop=2),
                "direct_lenient": vote(gl, kmax=1),
                "SC3_majority_lenient": vote(gl, kmax=3),
                "ASC_kmax3_lenient": vote(gl, kmax=3, stop=2),
            }.items():
                P[f"strong_{lab}[{mk}]"] = {
                    "ok": ok,
                    "local_calls": 0,
                    "cloud_calls": cost["calls"],
                    "local_tok": 0,
                    "cloud_tok": cost["in"] + cost["out"],
                    "usd": cost["usd"],
                    "lat_ms": cost["lat"],
                    "cloud_attempts": cost["attempts"],
                }
    return res, gens


def summarize(res) -> dict:
    names = sorted({k for P in res.values() for k in P})
    out = {}
    for n in names:
        vals = {t: P[n] for t, P in res.items() if n in P}
        k = len(vals)
        out[n] = {
            "accuracy": p11.boot_mean({t: float(v["ok"]) for t, v in vals.items()}),
            **{
                f"mean_{f}": round(sum(v[f] for v in vals.values()) / k, 6 if f == "usd" else 4)
                for f in ("local_calls", "cloud_calls", "local_tok", "cloud_tok", "usd", "lat_ms")
            },
            "total_usd": round(sum(v["usd"] for v in vals.values()), 4),
        }
        esc = [v["escalated"] for v in vals.values() if "escalated" in v]
        if esc:
            out[n]["escalation_rate"] = round(sum(esc) / len(esc), 4)
            out[n]["sv_missing"] = sum(v.get("sv_missing", False) for v in vals.values())
    return out


def pareto(summary, xkey) -> list[str]:
    pts = sorted(
        (
            (v[xkey], v["accuracy"]["est"], n)
            for n, v in summary.items()
            # deployable policies only: no evaluation-only oracle, no sensitivity (_lenient) rows
            if v["accuracy"]["est"] and not n.startswith("oracle") and "_lenient" not in n
        ),
        key=lambda p: (p[0], -p[1]),
    )
    front, best = [], -1.0
    for x, y, n in pts:
        if y > best:
            front.append(n)
            best = y
    return front


def diff(res, a, b) -> dict:
    return {t: float(P[a]["ok"]) - float(P[b]["ok"]) for t, P in res.items() if a in P and b in P}


def injection(rows, V, fz) -> dict:
    """B05: placebo-controlled fault robustness per verifier on the frozen outcome-independent
    task sample. Every priority-cell branch of a sampled task is scored; escalated branches use
    that verifier's logged decision on the identical faulted pair."""
    meta = json.loads((T12 / "inj_meta.json").read_text())
    tasks = {m["task_id"] for m in meta.values()}
    cells = {(m["loc"], m["kind"], m["sev"]) for m in meta.values()}
    recs = json.loads((T11 / "inj_records_qwen_eval.json").read_text())["rows"]
    svi_local = p11.load_sv("sv_inj_qwen")
    out = {"n_tasks": len(tasks), "cells": sorted("|".join(c) for c in cells), "by_verifier": {}}
    per_v = {}
    for name, (_sv, svname, backend) in V.items():
        if name == "local_mistral7b":
            continue  # not run on injected pairs (approval covers matched clean pairs only)
        if name == "local_qwen7b":
            variant, src = "SV3", svi_local
        else:
            variant = fz["models"][name]["frozen_variant"]
            src = load_bedrock_sv(name, stages=("inj",))
        per = []
        for b in recs:
            sev = b["sev"] or "S0"
            if b["task_id"] not in tasks or (b["loc"], b["kind"], sev) not in cells:
                continue
            r = rows.get(("qwen", b["task_id"]))
            if r is None or None in r["S"][:2] or b["a_view"] is None:
                continue
            a2 = p11.Candidate(
                cid="A",
                source="executor",
                answer=b["a_answer"],
                key=b["a_key"],
                view=b["a_view"],
                calls=2,
            )
            k = f"inj|{b['branch_id']}|{variant}"
            ovr = {b["task_id"]: src[k]} if k in src else None
            d, _ = p11.amtv(
                r, "sep", {}, "none", variant, 0.0, 9, a_override=a2, sv_override=ovr or {}
            )
            fin = d.final
            ok = bool(b["a_ok"]) if fin is not None and fin.cid == "A" else p11.ok_of(r, fin)
            per.append(
                {
                    "task_id": b["task_id"],
                    "loc": b["loc"],
                    "kind": b["kind"],
                    "sev": sev,
                    "a_ok": bool(b["a_ok"]),
                    "b4_ok": bool(b["b4_ok"]),
                    "amtv_ok": bool(ok),
                    "escalated": d.escalated,
                    "sv_missing": d.escalated and ovr is None,
                }
            )
        per_v[name] = per
        C = {}
        for c in sorted(cells):
            xs = [x for x in per if (x["loc"], x["kind"], x["sev"]) == c]
            C["/".join(c)] = {
                "n": len(xs),
                "A_prime_correct": p11.ratio(xs, lambda x: x["a_ok"], lambda x: 1),
                "AMTV_success": p11.ratio(xs, lambda x: x["amtv_ok"], lambda x: 1),
                "B4_success": p11.ratio(xs, lambda x: x["b4_ok"], lambda x: 1),
                "recovery_given_A_wrong": p11.ratio(
                    xs, lambda x: x["amtv_ok"], lambda x: not x["a_ok"]
                ),
                "harm_given_A_correct": p11.ratio(
                    xs, lambda x: not x["amtv_ok"], lambda x: x["a_ok"]
                ),
                "escalation_rate": p11.ratio(xs, lambda x: x["escalated"], lambda x: 1),
                "sv_missing": sum(x["sv_missing"] for x in xs),
            }
        out["by_verifier"][name] = {"backend": backend, "variant": variant, "cells": C}

    def D(per, key, locs=("L1", "L2")):
        byt = defaultdict(list)
        plac = {(x["task_id"], x["loc"]): x for x in per if x["kind"] == "P0"}
        for x in per:
            if x["kind"] == "F2" and x["loc"] in locs and (x["task_id"], x["loc"]) in plac:
                byt[x["task_id"]].append(float(plac[(x["task_id"], x["loc"])][key]) - float(x[key]))
        return {t: sum(v) / len(v) for t, v in byt.items()}

    base = D(per_v["local_qwen7b"], "amtv_ok")
    b4 = D(per_v["local_qwen7b"], "b4_ok")
    for name, per in per_v.items():
        dv = D(per, "amtv_ok")
        out["by_verifier"][name]["placebo_controlled_degradation_pooled"] = p11.boot_mean(dv)
        for loc in ("L1", "L2"):
            out["by_verifier"][name][f"placebo_controlled_degradation_{loc}"] = p11.boot_mean(
                D(per, "amtv_ok", (loc,))
            )
        out["by_verifier"][name]["DID_B4_minus_this"] = p11.boot_mean(
            {t: b4[t] - dv[t] for t in b4 if t in dv}
        )
        if name != "local_qwen7b":
            out["by_verifier"][name]["DID_localQwen_minus_this"] = p11.paired_test(
                {t: base[t] - dv[t] for t in base if t in dv}
            )
        # L2 reasoning-value (S1) vs final-answer (S2) corruption
        for sev in ("S1", "S2"):
            xs = [x for x in per if x["loc"] == "L2" and x["kind"] == "F2" and x["sev"] == sev]
            out["by_verifier"][name][f"L2_F2_{sev}_success"] = p11.ratio(
                xs, lambda x: x["amtv_ok"], lambda x: 1
            )
    out["B4_placebo_controlled_degradation_pooled"] = p11.boot_mean(b4)
    return out


def evaluate(rows, out_path: Path = T12 / "p12_analysis.json") -> None:
    if not FROZEN.exists():
        raise SystemExit("frozen_p12.json missing: run --stage freeze first")
    fz = json.loads(FROZEN.read_text())
    V = verifiers(rows)
    led = ledger_by_prefix()
    R: dict = {"frozen_sha256": fz["sha256"], "primary_strong": fz["primary_strong"]}
    R["primary_medium"] = fz["primary_medium"]

    # qualification on eval (all verifiers, both variants where logged)
    Q = {}
    for name, (sv, svname, backend) in V.items():
        q = p11.sv_qual(rows, sv, "qwen", svname, "eval")
        fv = "SV3" if name == "local_qwen7b" else fz["models"][name]["frozen_variant"]
        Q[name] = {
            "backend": backend,
            "frozen_variant": fv,
            "eval": {v: q[f"sep/{v}"] for v in ("SV1", "SV3") if q[f"sep/{v}"]["n_pairs"]},
            "eval_strict_accuracy": {
                v: strict_acc(rows, sv, svname, "eval", v) for v in ("SV1", "SV3")
            },
            "parse_modes_eval": {v: parse_modes(sv, v, EVAL_PAIRS) for v in ("SV1", "SV3")},
        }
    R["qualification"] = Q

    # H12-1: per one-correct eval pair, Bedrock frozen SV minus local Qwen7B (SV3)
    def sel_ok(sv, svname, v, r, tid):
        j = sv.get(f"{svname}|qwen|sep|{tid}|{v}")
        if j is None:
            # D-076: a planned job with no valid decision (e.g. reasoning-only reply at the frozen
            # maxTokens) is a verifier failure -> unresolved -> first, never dropped.
            return float(r["A"]["ok"]) if tid in EVAL_PAIRS else None
        s = j["agg"]["selection"]
        return float(r["S"][0]["ok"]) if s == "B" else float(r["A"]["ok"])  # unresolved->first

    h1, p1 = {}, {}
    lq, lqn, _ = V["local_qwen7b"]
    for name in BEDROCK + ["local_mistral7b"]:
        sv, svname, _ = V[name]
        v = fz["models"][name]["frozen_variant"]
        dd = {}
        for (m, tid), r in rows.items():
            if m != "qwen" or r["split"] != "eval" or tid not in EVAL_PAIRS:
                continue
            if bool(r["A"]["ok"]) == bool(r["S"][0]["ok"]):
                continue
            a, b = sel_ok(sv, svname, v, r, tid), sel_ok(lq, lqn, "SV3", r, tid)
            if a is not None and b is not None:
                dd[tid] = a - b
        t = p11.paired_test(dd)
        key = f"H12_1[{name}]" if name in BEDROCK else f"explore_selection[{name}]"
        h1[key] = t
        if name in BEDROCK:
            p1[key] = t["p_two_sided"]
    R["H12_1"] = h1
    R["H12_1_holm"] = p11.holm(p1)

    res, gens = eval_policies(rows, V, fz, led)
    S = summarize(res)
    R["policies_eval"] = S
    R["n_eval_tasks"] = len(res)
    ps = fz["primary_strong"]
    A_ps = f"AMTV[{ps}]"
    H = {
        "H12_2_AMTVstrong_minus_ASC": p11.paired_test(diff(res, A_ps, "ASC_kmax5_frozen")),
        "H12_3_AMTVstrong_minus_AMTVlocalQwen": p11.paired_test(
            diff(res, A_ps, "AMTV[local_qwen7b]")
        ),
        "H12_4_AMTVstrong_minus_strongDirect": p11.paired_test(
            diff(res, A_ps, f"strong_direct[{ps}]")
        ),
    }
    inj = injection(rows, V, fz)
    R["injection"] = inj
    H["H12_5_DID_localQwen_minus_strong"] = inj["by_verifier"][ps]["DID_localQwen_minus_this"]
    R["primary"] = H
    R["primary_holm"] = p11.holm({k: v["p_two_sided"] for k, v in H.items()})

    # exploratory contrasts (uncorrected), labelled
    X = {}
    for name in V:
        if f"AMTV[{name}]" in S:
            X[f"AMTV[{name}]_minus_ASC"] = p11.boot_mean(
                diff(res, f"AMTV[{name}]", "ASC_kmax5_frozen")
            )
            X[f"AMTV[{name}]_minus_B6_resample_no_SV"] = p11.boot_mean(
                diff(res, f"AMTV[{name}]", "resample_no_SV(B6)")
            )
    for mk in STRONG_GEN:
        for lab in (
            "direct",
            "SC3_majority",
            "ASC_kmax3",
            "direct_lenient",
            "SC3_majority_lenient",
            "ASC_kmax3_lenient",
        ):
            n = f"strong_{lab}[{mk}]"
            if n in S:
                X[f"{n}_minus_ASC"] = p11.boot_mean(diff(res, n, "ASC_kmax5_frozen"))
                X[f"AMTV[{mk}]_minus_{n}"] = p11.boot_mean(diff(res, f"AMTV[{mk}]", n))
    R["exploratory_contrasts"] = X
    R["pareto"] = {
        "usd": pareto(S, "mean_usd"),
        "cloud_calls": pareto(S, "mean_cloud_calls"),
        "cloud_tokens": pareto(S, "mean_cloud_tok"),
        "latency": pareto(S, "mean_lat_ms"),
    }
    # decision rules (protocol §6)
    h2 = H["H12_2_AMTVstrong_minus_ASC"]
    rule_persist = not (
        h2["est"] is not None
        and h2["est"] > 0
        and R["primary_holm"]["H12_2_AMTVstrong_minus_ASC"] < 0.05
    )
    acc_ps = S[A_ps]["accuracy"]["est"]
    dominated_by = [
        n
        for n in S
        if n.startswith("strong_")
        and "_lenient" not in n
        and n.endswith(f"[{ps}]")
        and S[n]["accuracy"]["est"] >= acc_ps
        and S[n]["mean_usd"] <= S[A_ps]["mean_usd"]
    ]
    R["decision"] = {
        "P11_negative_persists": rule_persist,
        "AMTVstrong_dominated_by_strong_generation": dominated_by,
        "efficient_improvement_claimable": (not rule_persist) and not dominated_by,
    }
    # generation validity
    R["generation_validity"] = {
        mk: {
            "runs": sum(1 for (m, _), g in gens.items() if m == mk for s in g if s),
            "invalid_output": sum(
                1 for (m, _), g in gens.items() if m == mk for s in g if s and not s["valid"]
            ),
            "recovered_by_lenient_parse": sum(
                1
                for (m, _), g in gens.items()
                if m == mk
                for s in g
                if s and not s["valid"] and s["key_lenient"] is not None
            ),
            "terminations": dict(
                Counter(s["term"] for (m, _), g in gens.items() if m == mk for s in g if s)
            ),
        }
        for mk in STRONG_GEN
    }
    # cost totals from ledgers (all attempts)
    cost = {}
    for f in sorted(T12.glob("ledger*.jsonl")):
        for r in read_jsonl(f):
            c = cost.setdefault(
                r["model_id"],
                {"attempts": 0, "failed": 0, "in": 0, "out": 0, "usd": 0.0, "lat": []},
            )
            c["attempts"] += 1
            c["failed"] += not r["ok"]
            c["in"] += r.get("input_tokens") or 0
            c["out"] += r.get("output_tokens") or 0
            c["usd"] += float(r["charged_usd"])
            c["lat"].append(r.get("wall_ms") or 0)
            c["price_status"] = r["price_status"]
    for c in cost.values():
        lat = c.pop("lat")
        c["usd"] = round(c["usd"], 4)
        c["latency_ms_median"] = round(statistics.median(lat), 1) if lat else None
        c["latency_ms_p95"] = round(sorted(lat)[int(0.95 * (len(lat) - 1))], 1) if lat else None
    R["bedrock_cost_totals"] = cost
    out_path.write_text(json.dumps(R, indent=1, sort_keys=True))
    print(
        json.dumps({"primary": H, "holm": R["primary_holm"], "decision": R["decision"]}, indent=1)
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["freeze", "eval"])
    ap.add_argument("--out", default=str(T12 / "p12_analysis.json"))
    a = ap.parse_args()
    rows = p11.load_rows()
    freeze(rows) if a.stage == "freeze" else evaluate(rows, Path(a.out))


if __name__ == "__main__":
    main()
