"""P10: build state tables from audited namespaces (no model calls).

Table `hetero` (P8 split; task x rep 0-1): Qwen and Mistral chains, cross-model verifiers on the
identical frozen candidates, independent single-agent solutions of both models, Qwen P8 signals.
Table `pilot` (P10 split; p10_qwen_b3 reps 0-1): executor candidate, verifier final, recovery
actions (fresh seeds), REPLAN (reps 2-3), Mistral independent solve, Mistral verifier, Qwen logprob
scores. Fields: `obs_*` observable at decision time; `y_*` evaluator outcomes (labels only);
`key_*` reference-free answer keys (observable); `cost_*` realized calls/tokens/latency.

    uv run python scripts/p10_records.py --out results/tables/p10/p10_records.json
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


def usage(ns: Path, r) -> dict:
    tr = read_trace(ns / "traces" / f"{r.run_id}.jsonl")
    i = o = 0
    lat = 0.0
    for e in tr.events:
        if e.event_type == "model_response":
            i += e.payload["usage"].get("input_tokens") or 0
            o += e.payload["usage"].get("output_tokens") or 0
            lat += e.payload.get("latency_ms") or 0.0
    return {"calls": r.agent_calls, "in": i, "out": o, "lat": round(lat, 1)}


def runs(cfg: str, cond: str | None = None) -> tuple[dict, Path, object] | None:
    e = load_experiment(Path(cfg))
    if not (e.namespace_dir / "run_status.jsonl").exists():
        return None
    out = {}
    for r in effective_results(e.namespace_dir):
        if cond is None or r.condition_id == cond:
            out[(r.task_id, r.repetition)] = r
    return out, e.namespace_dir, e


def branches(cfg: str) -> tuple[dict, Path] | None:
    p8, _, _ = load_p8_branches(Path(cfg))
    ns = p8.namespace_dir
    if not (ns / "run_status.jsonl").exists():
        return None
    man = json.loads((ns / "branch_manifest.json").read_text())["branches"]
    st = {r.run_id: r for r in effective_results(ns)}
    out = defaultdict(dict)
    for b in man:
        if b["branch_id"] in st:
            out[b["source_run_id"]][b["cell"]] = st[b["branch_id"]]
    return out, ns


def signals(source_hash: str, name: str) -> dict:
    out = defaultdict(dict)
    for ns in sorted(Path("results/raw", name).glob("*")):
        cfg = json.loads((ns / "config.json").read_text())
        if cfg["source_config_hash"] != source_hash:
            continue
        for ln in (ns / "signals.jsonl").read_text().splitlines():
            if ln.strip():
                x = json.loads(ln)
                out[x["run_id"]][x["kind"]] = x
    return out


def key(task, ans):
    if ans is None:
        return None
    return answer_key_for(task.evaluator_type)(ans)


def hetero(split: dict) -> list[dict]:
    q = runs("configs/experiments/p8_b3.yaml")
    m = runs("configs/experiments/p10_mistral_p8_b3.yaml")
    sq = runs("configs/experiments/p8_topology.yaml", "b0_single")
    sm = runs("configs/experiments/p10_mistral_p8_single.yaml")
    m2 = branches("configs/p10/xverify_m2.yaml")
    m3 = branches("configs/p10/xverify_m3.yaml")
    if not all((q, m, sq, sm, m2, m3)):
        return []
    qr, qns, qe = q
    tasks = {t.task_id: t for t in qe.tasks}
    p8sig = json.loads(Path("results/tables/p8/p8_records.json").read_text())["states"]
    p8sig = {s["run_id"]: s for s in p8sig}
    rows = []
    for (tid, rep), rq in sorted(qr.items()):
        if rep not in (0, 1):
            continue
        rm = m[0].get((tid, rep))
        if rm is None:
            continue
        t = tasks[tid]
        bq = m2[0].get(rq.run_id, {}).get("xverify")
        bm = m3[0].get(rm.run_id, {}).get("xverify")
        iq, im = sq[0].get((tid, rep)), sm[0].get((tid, rep))
        sg = p8sig.get(rq.run_id, {})
        row = {
            "task_id": tid,
            "rep": rep,
            "split": split[tid],
            "domain": t.domain,
            # Qwen executor candidate + verifiers
            "q_cand": rq.candidate_answer,
            "y_q_cand": _candidate_success(rq),
            "q_final_qv": rq.final_answer,
            "y_q_final_qv": _success(rq),
            "q_dec_qv": rq.verifier_decision,
            "q_final_mv": None if bq is None else bq.final_answer,
            "y_q_final_mv": None if bq is None else _success(bq),
            "q_dec_mv": None if bq is None else bq.verifier_decision,
            # Mistral executor candidate + verifiers
            "m_cand": rm.candidate_answer,
            "y_m_cand": _candidate_success(rm),
            "m_final_mv": rm.final_answer,
            "y_m_final_mv": _success(rm),
            "m_dec_mv": rm.verifier_decision,
            "m_final_qv": None if bm is None else bm.final_answer,
            "y_m_final_qv": None if bm is None else _success(bm),
            "m_dec_qv": None if bm is None else bm.verifier_decision,
            # independent solving
            "ind_q": None if iq is None else iq.final_answer,
            "y_ind_q": None if iq is None else _success(iq),
            "ind_m": None if im is None else im.final_answer,
            "y_ind_m": None if im is None else _success(im),
            # Qwen P8 signals (logprob, detection-only) for the Qwen state
            "obs_p_cand": sg.get("obs_p_cand"),
            "obs_p_final": sg.get("obs_p_final"),
            "obs_det_confidence": sg.get("obs_det_confidence"),
            "cost_q_chain": usage(qns, rq),
            "cost_m_chain": usage(m[1], rm),
            "cost_q_mv": None if bq is None else usage(m2[1], bq),
            "cost_m_qv": None if bm is None else usage(m3[1], bm),
            "cost_ind_q": None if iq is None else usage(sq[1], iq),
            "cost_ind_m": None if im is None else usage(sm[1], im),
        }
        for k in (
            "q_cand",
            "q_final_qv",
            "q_final_mv",
            "m_cand",
            "m_final_mv",
            "m_final_qv",
            "ind_q",
            "ind_m",
        ):
            row["key_" + k] = key(t, row[k])
        rows.append(row)
    return rows


def pilot(split: dict) -> list[dict]:
    q = runs("configs/experiments/p10_qwen_b3.yaml")
    if not q:
        return []
    qr, qns, qe = q
    tasks = {t.task_id: t for t in qe.tasks}
    act = branches("configs/p10/pilot_actions.yaml")
    xv = branches("configs/p10/pilot_xverify.yaml")
    sm = runs("configs/experiments/p10_mistral_p10_single.yaml")
    # same-model independent resample (added after the B05 feasibility review, D-060):
    # p10_single covers eval tasks, p10_single_dev covers dev tasks
    sq: dict = {}
    sq_ns = {}
    for c in ("configs/experiments/p10_single.yaml", "configs/experiments/p10_single_dev.yaml"):
        rr = runs(c)
        if rr:
            for k, v in rr[0].items():
                sq[k] = v
                sq_ns[k] = rr[1]
    sig = signals(qe.config_hash, "p10_signals")
    rows = []
    for (tid, rep), r in sorted(qr.items()):
        if rep not in (0, 1):
            continue
        t = tasks[tid]
        a = act[0].get(r.run_id, {}) if act else {}
        x = (xv[0].get(r.run_id, {}) if xv else {}).get("xverify")
        rp = qr.get((tid, rep + 2))
        im = sm[0].get((tid, rep)) if sm else None
        s = sig.get(r.run_id, {})
        tr = read_trace(qns / "traces" / f"{r.run_id}.jsonl")
        cand = next((mm.content for mm in tr.messages() if mm.sender == "executor"), None)
        verd = next((mm.content for mm in tr.messages() if mm.sender == "verifier"), None)
        row = {
            "run_id": r.run_id,
            "task_id": tid,
            "rep": rep,
            "split": split[tid],
            "domain": t.domain,
            "cand": r.candidate_answer,
            "final": r.final_answer,
            "y_cand": _candidate_success(r),
            "y_final": _success(r),
            "obs_decision": r.verifier_decision,
            "obs_answer_changed": int(
                r.final_answer is not None and r.final_answer != r.candidate_answer
            ),
            "obs_cand_reasoning_chars": len(cand.reasoning) if cand else 0,
            "obs_cand_intermediate_n": len(cand.intermediate) if cand else 0,
            "obs_final_in_cand_intermediate": int(
                bool(cand)
                and r.final_answer is not None
                and any(key(t, r.final_answer) == key(t, x2) for x2 in cand.intermediate)
            ),
            "obs_verifier_rationale_chars": len(verd.rationale) if verd else 0,
            "obs_p_cand": (s.get("score_cand") or {}).get("p_yes"),
            "obs_p_final": (s.get("score_final") or {}).get("p_yes"),
            "y_reverify": None if "act_reverify" not in a else _success(a["act_reverify"]),
            "y_retry": None if "act_retry_executor" not in a else _success(a["act_retry_executor"]),
            "retry_final": None
            if "act_retry_executor" not in a
            else a["act_retry_executor"].final_answer,
            "y_replan": None if rp is None else _success(rp),
            "replan_final": None if rp is None else rp.final_answer,
            "ind_q": None if (tid, rep) not in sq else sq[(tid, rep)].final_answer,
            "y_ind_q": None if (tid, rep) not in sq else _success(sq[(tid, rep)]),
            "cost_ind_q": None if (tid, rep) not in sq else usage(sq_ns[(tid, rep)], sq[(tid, rep)]),
            "ind_m": None if im is None else im.final_answer,
            "y_ind_m": None if im is None else _success(im),
            "mv_final": None if x is None else x.final_answer,
            "y_mv_final": None if x is None else _success(x),
            "mv_dec": None if x is None else x.verifier_decision,
            "cost_chain": usage(qns, r),
            "cost_reverify": None if "act_reverify" not in a else usage(act[1], a["act_reverify"]),
            "cost_retry": None
            if "act_retry_executor" not in a
            else usage(act[1], a["act_retry_executor"]),
            "cost_replan": None if rp is None else usage(qns, rp),
            "cost_ind_m": None if im is None else usage(sm[1], im),
            "cost_mv": None if x is None else usage(xv[1], x),
            "cost_signals": {
                k: (s.get(k) or {}).get("usage") for k in ("score_cand", "score_final")
            },
        }
        for k in ("cand", "final", "retry_final", "replan_final", "ind_m", "ind_q", "mv_final"):
            row["key_" + k] = key(t, row[k])
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    s8 = json.loads(Path("data/manifests/p8_split.json").read_text())["subsets"]
    s10 = json.loads(Path("data/manifests/p10_split.json").read_text())["subsets"]
    sp8 = {t: "dev" for t in s8["p8_dev"]} | {t: "eval" for t in s8["p8_eval"]}
    sp10 = {t: "dev" for t in s10["p10_dev"]} | {t: "eval" for t in s10["p10_eval"]}
    out = {"label": "P10 records (EXPLORATORY)", "hetero": hetero(sp8), "pilot": pilot(sp10)}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1, sort_keys=True, default=str) + "\n")
    print({k: len(v) for k, v in out.items() if isinstance(v, list)})


if __name__ == "__main__":
    main()
