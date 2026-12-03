"""Non-rewriting strong verifiers for AMTV (P11, D-062). Selection only; never emit an answer.

SV1 discrete pairwise (JSON selection 1/2/abstain), SV2 continuous pairwise (expected 1-9 digit
score from first-token logprobs, per target candidate), SV3 multi-criteria (prompted integers).
Every comparison is run in both candidate orders (position counterbalancing). Requests use
temperature 0. The endpoint comes from the environment and is never written to disk.
"""

from __future__ import annotations

import math
from pathlib import Path

from multiagentfailbench.canonical import canonical_json, sha256_hex

PROMPTS = Path(__file__).resolve().parents[1] / "agents" / "prompts"
VARIANTS = ("SV1", "SV2", "SV3")
SV1_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "sv1_output",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "evidence": {"type": "string"},
                "selection": {"type": "string", "enum": ["1", "2", "abstain"]},
            },
            "required": ["evidence", "selection"],
            "additionalProperties": False,
        },
    },
}
_CRIT = ("task_requirements", "reasoning_consistency", "evidence_consistency", "answer_validity")
_CAND = {
    "type": "object",
    "properties": {k: {"type": "integer", "minimum": 1, "maximum": 5} for k in _CRIT},
    "required": list(_CRIT),
    "additionalProperties": False,
}
SV3_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "sv3_output",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"candidate_1": _CAND, "candidate_2": _CAND},
            "required": ["candidate_1", "candidate_2"],
            "additionalProperties": False,
        },
    },
}


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")


def prompt_hashes() -> dict[str, str]:
    return {
        n: "sha256:" + sha256_hex(prompt(n))
        for n in ("sv1_pairwise_p11", "sv2_score_p11", "sv3_criteria_p11")
    }


def user_text(task_input: str, v1: dict, v2: dict, target: int | None = None) -> str:
    s = (
        f"TASK:\n{task_input}\n\nCANDIDATE 1:\n{canonical_json(v1)}\n\n"
        f"CANDIDATE 2:\n{canonical_json(v2)}"
    )
    if target is not None:
        s += f"\n\nTARGET: rate CANDIDATE {target}."
    return s


def expected_digit(top: list[dict]) -> tuple[float | None, float]:
    """E[d] over digits 1-9 from first-token top logprobs, and the digit probability mass."""
    mass = {}
    for t in top:
        tok = t["token"].replace("▁", " ").strip()
        if len(tok) == 1 and tok in "123456789":
            mass[int(tok)] = mass.get(int(tok), 0.0) + math.exp(t["logprob"])
    tot = sum(mass.values())
    if tot <= 0:
        return None, 0.0
    return sum(d * p for d, p in mass.items()) / tot, tot


def requests_for(variant: str, model_id: str, task_input: str, v1: dict, v2: dict) -> list[dict]:
    """Request bodies for ONE order (candidate 1 = v1). SV2 returns two bodies (targets 1, 2)."""
    base = {"model": model_id, "temperature": 0.0, "seed": 0}
    if variant == "SV1":
        return [
            {
                **base,
                "max_tokens": 512,
                "response_format": SV1_SCHEMA,
                "messages": [
                    {"role": "system", "content": prompt("sv1_pairwise_p11")},
                    {"role": "user", "content": user_text(task_input, v1, v2)},
                ],
            }
        ]
    if variant == "SV2":
        return [
            {
                **base,
                "max_tokens": 1,
                "logprobs": True,
                "top_logprobs": 20,
                "messages": [
                    {"role": "system", "content": prompt("sv2_score_p11")},
                    {"role": "user", "content": user_text(task_input, v1, v2, target=k)},
                ],
            }
            for k in (1, 2)
        ]
    if variant == "SV3":
        return [
            {
                **base,
                "max_tokens": 256,
                "response_format": SV3_SCHEMA,
                "messages": [
                    {"role": "system", "content": prompt("sv3_criteria_p11")},
                    {"role": "user", "content": user_text(task_input, v1, v2)},
                ],
            }
        ]
    raise ValueError(variant)


def parse_order(variant: str, responses: list[dict]) -> dict:
    """Per-order result: preference for candidate 1 vs 2 in this order."""
    import json

    if variant == "SV1":
        txt = responses[0]["choices"][0]["message"]["content"]
        try:
            sel = json.loads(txt).get("selection")
        except json.JSONDecodeError:
            sel = None
        return {"selection": sel if sel in ("1", "2", "abstain") else "invalid", "raw": txt[:600]}
    if variant == "SV2":
        out = {}
        for k, r in zip((1, 2), responses, strict=True):
            c0 = (r["choices"][0].get("logprobs") or {}).get("content") or []
            top = c0[0]["top_logprobs"] if c0 else []
            e, m = expected_digit(top)
            out[f"e{k}"] = e
            out[f"mass{k}"] = round(m, 4)
            out[f"text{k}"] = r["choices"][0]["message"]["content"]
        out["delta"] = None if out["e1"] is None or out["e2"] is None else out["e1"] - out["e2"]
        return out
    txt = responses[0]["choices"][0]["message"]["content"]
    try:
        d = json.loads(txt)
        s1, s2 = sum(d["candidate_1"][k] for k in _CRIT), sum(d["candidate_2"][k] for k in _CRIT)
        return {"s1": s1, "s2": s2, "crit": d}
    except (json.JSONDecodeError, KeyError, TypeError):
        return {"s1": None, "s2": None, "raw": txt[:600]}


def aggregate(variant: str, fwd: dict, rev: dict) -> dict:
    """Combine order AB (fwd: 1=A, 2=B) and BA (rev: 1=B, 2=A). Returns selection of A/B."""
    if variant == "SV1":
        f = {"1": "A", "2": "B"}.get(fwd["selection"], fwd["selection"])
        r = {"1": "B", "2": "A"}.get(rev["selection"], rev["selection"])
        if f == r and f in ("A", "B"):
            sel = f
        elif f == r == "abstain":
            sel = "abstain"
        else:
            sel = "unresolved"
        return {
            "selection": sel,
            "delta": None,
            "order_consistent": f == r,
            "first_position_chosen": [fwd["selection"] == "1", rev["selection"] == "1"],
        }
    if variant == "SV2":
        if fwd["delta"] is None or rev["delta"] is None:
            return {"selection": "unresolved", "delta": None}
        delta = (fwd["delta"] - rev["delta"]) / 2  # A minus B, averaged over positions
        pos_bias = (fwd["delta"] + rev["delta"]) / 2  # first-slot advantage
        sel = "A" if delta > 0 else ("B" if delta < 0 else "abstain")
        return {
            "selection": sel,
            "delta": delta,
            "position_bias": pos_bias,
            "eA": ((fwd["e1"] or 0) + (rev["e2"] or 0)) / 2,
            "eB": ((fwd["e2"] or 0) + (rev["e1"] or 0)) / 2,
            "min_digit_mass": min(fwd["mass1"], fwd["mass2"], rev["mass1"], rev["mass2"]),
        }
    if None in (fwd.get("s1"), fwd.get("s2"), rev.get("s1"), rev.get("s2")):
        return {"selection": "unresolved", "delta": None}
    a = fwd["s1"] + rev["s2"]
    b = fwd["s2"] + rev["s1"]
    return {
        "selection": "A" if a > b else ("B" if b > a else "abstain"),
        "delta": float(a - b),
        "position_bias": float((fwd["s1"] - fwd["s2"]) + (rev["s1"] - rev["s2"])) / 2,
    }


CALLS = {"SV1": 2, "SV2": 4, "SV3": 2}
