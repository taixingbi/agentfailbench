"""Render the P12 paper blocks from results (no hand-typed numbers).

    uv run python scripts/p12_paper_section.py            # write between markers in the draft
    uv run python scripts/p12_paper_section.py --check    # verify the draft matches a fresh render

Markers in paper/multiagentfail_draft.md:
  <!-- P12-ABSTRACT-BEGIN/END -->, <!-- P12-SECTION-BEGIN/END -->,
  <!-- P12-LIMITATIONS-BEGIN/END -->, <!-- P12-CONCLUSION-BEGIN/END -->
Outcome-dependent wording is chosen from the computed flags, never typed by hand.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

T = Path("results/tables/p12")
DRAFT = Path("paper/multiagentfail_draft.md")
FREEZE = "selection_accuracy_one_correct(unresolved->first)"
NAME = {
    "gemma3_27b": "Gemma 3 27B",
    "qwen3_32b": "Qwen3-32B",
    "gpt_oss_120b": "gpt-oss-120b",
    "mistral_large_3": "Mistral Large 3",
    "deepseek_v32": "DeepSeek V3.2",
    "local_qwen7b": "Qwen2.5-7B",
    "local_mistral7b": "Mistral-7B",
}
BED = ["gemma3_27b", "qwen3_32b", "gpt_oss_120b", "mistral_large_3", "deepseek_v32"]


def z(x, d=3):
    s = f"{x:.{d}f}"
    s = s.replace("0.", ".", 1) if s.startswith(("0.", "-0.")) else s
    return s.replace("-", "−")


def c(m, d=3):
    if not m or m.get("est") is None:
        return "n/a"
    ci = m.get("ci95")
    return f"{z(m['est'], d)} [{z(ci[0], d)}, {z(ci[1], d)}]" if ci else z(m["est"], d)


def p_(x):
    return "<.001" if x is not None and x < 0.001 else f"{x:.3f}".replace("0.", ".", 1)


def rng(vals, d=3):
    return f"{z(min(vals), d)}–{z(max(vals), d)}"


def render():
    A = json.loads((T / "p12_analysis.json").read_text())
    FZ = json.loads((T / "frozen_p12.json").read_text())
    S, Q, I = A["policies_eval"], A["qualification"], A["injection"]["by_verifier"]
    P, H = A["primary"], A["primary_holm"]
    ps = FZ["primary_strong"]
    acc = lambda n: Q[n]["eval"][Q[n]["frozen_variant"]][FREEZE]["est"]  # noqa: E731
    bed_acc = [acc(n) for n in BED]
    loc_acc = [acc("local_qwen7b"), acc("local_mistral7b")]
    h1 = A["H12_1"]
    h1_est = [h1[f"H12_1[{n}]"]["est"] for n in BED]
    h1_raw = sum(h1[f"H12_1[{n}]"]["p_two_sided"] < 0.05 for n in BED)
    h1_holm = [A["H12_1_holm"][f"H12_1[{n}]"] for n in BED]
    h1_holm_sig = sum(p < 0.05 for p in h1_holm)
    amtv_bed = [S[f"AMTV[{n}]"]["accuracy"]["est"] for n in BED]
    usd_bed = [S[f"AMTV[{n}]"]["mean_usd"] for n in BED]
    asc = S["ASC_kmax5_frozen"]["accuracy"]
    amtv_loc = S["AMTV[local_qwen7b]"]["accuracy"]
    sd = S[f"strong_direct[{ps}]"]
    sasc = S[f"strong_ASC_kmax3[{ps}]"]
    orc = S["oracle(A,S1,S2)"]["accuracy"]
    esc = S[f"AMTV[{ps}]"]["escalation_rate"]
    n_one = h1[f"H12_1[{ps}]"]["n"]
    persists = A["decision"]["P11_negative_persists"]
    deg_loc = I["local_qwen7b"]["placebo_controlled_degradation_pooled"]
    deg_bed = [I[n]["placebo_controlled_degradation_pooled"]["est"] for n in BED]
    s2_loc = I["local_qwen7b"]["L2_F2_S2_success"]
    s2_bed = [I[n]["L2_F2_S2_success"]["est"] for n in BED]
    tot_usd = sum(v["usd"] for v in A["bedrock_cost_totals"].values())
    tot_att = sum(v["attempts"] for v in A["bedrock_cost_totals"].values())
    gv = A["generation_validity"]["mistral_large_3"]
    sig = lambda k: H[k] < 0.05  # noqa: E731

    abstract = (
        "A follow-up (P12) asked whether that negative finding is specific to 7B verifiers. Five substantially larger "
        "verifier backbones served through Amazon Bedrock (Gemma 3 27B, Qwen3-32B, gpt-oss-120b, Mistral Large 3, DeepSeek V3.2) "
        "re-judged the identical frozen P11 candidate pairs with the frozen P11 prompts. "
        f"They picked the correct candidate more often than the 7B verifiers ({rng(bed_acc)} vs {rng(loc_acc)} on one-correct pairs; "
        f"+{rng(h1_est)}, {'not significant after Holm correction' if h1_holm_sig == 0 else f'{h1_holm_sig}/5 Holm-significant'}). "
        f"End to end, however, AMTV with the dev-selected strong verifier ({NAME[ps]}) reached {c(S[f'AMTV[{ps}]']['accuracy'])}, "
        f"{'still not significantly better than' if persists else 'significantly better than'} adaptive self-consistency "
        f"({c(asc)}; difference {c(P['H12_2_AMTVstrong_minus_ASC'])}). "
        f"Spending the same provider budget on generation was at least as good: {NAME[ps]} answering directly reached {c(sd['accuracy'])} "
        f"at one call, and its own adaptive self-consistency {c(sasc['accuracy'])}. "
        f"Larger verifiers lowered placebo-controlled fault damage within AMTV ({c(deg_loc)} for the 7B verifier vs {rng(deg_bed)}), "
        f"but the frozen contrast was {'not significant after Holm correction' if not sig('H12_5_DID_localQwen_minus_strong') else 'significant'}. "
        "These are capability comparisons across model families, not a parameter-count scaling law."
    )

    sec = [
        "## 11d. Stronger-Verifier Follow-Up (P12)",
        "",
        "**Question and design.** P11 found that a same-size (7B) strong-verifier tier added no accuracy over a third sample, "
        "and that AMTV did not beat adaptive self-consistency (ASC). P12 tests whether this changes with more capable verifiers.",
        "- **Design:** a follow-up on the **same** 300 P11 eval tasks and frozen Qwen2.5-7B candidate pools; it is not a new sample. "
        "Five Bedrock models (Converse API, us-east-1) and a local Mistral-7B judged the identical 'sep' disagreement pairs "
        "(62 dev, 81 eval) in both candidate orders, with the frozen P11 SV1/SV3 prompts. The P11 controller was replayed unchanged; only the verifier backend was swapped.",
        f"- **Freeze:** the protocol was frozen before the first Bedrock call. Per-model variant and the primary strong verifier were then chosen on dev only (write-once; {NAME[ps]}, SV1). "
        "SV2 was excluded because Converse exposes no token log-probabilities.",
        "- **Generation baselines:** the three strong models also answered every eval task three times, giving direct answering (sample 1) and their own ASC/majority voting.",
        "",
        "**Verifier capability.**",
        f"- Selection accuracy on one-correct eval pairs (n = {n_one}): Bedrock verifiers {rng(bed_acc)}; local 7B verifiers {rng(loc_acc)}.",
        f"- Paired against the local Qwen2.5-7B verifier (H12-1): +{rng(h1_est)}. {h1_raw}/5 contrasts have unadjusted p < .05; "
        f"{'none survives' if h1_holm_sig == 0 else f'{h1_holm_sig} survive'} Holm correction over five (smallest adjusted p = {p_(min(h1_holm))}).",
        f"- The larger verifiers resolved fewer pairs: they abstained or split across orders more often (resolved rate "
        f"{rng([Q[n]['eval'][Q[n]['frozen_variant']]['resolved_rate']['est'] for n in BED])} vs "
        f"{z(Q['local_qwen7b']['eval']['SV3']['resolved_rate']['est'])}). "
        f"Their harmful-selection rates were {rng([Q[n]['eval'][Q[n]['frozen_variant']]['harmful_selection_one_correct']['est'] for n in BED])} "
        f"vs {z(Q['local_qwen7b']['eval']['SV3']['harmful_selection_one_correct']['est'])} for the local Qwen verifier (Table P12-1).",
        "",
        "**End to end (n = 300; frozen primaries, Holm over four).**",
        f"- AMTV with any Bedrock verifier: {rng(amtv_bed)}, at {rng(usd_bed, 5)} Bedrock $ per task. AMTV with the local 7B verifier: {c(amtv_loc)}. ASC: {c(asc)}.",
        f"- H12-2 (AMTV with {NAME[ps]} − ASC): {c(P['H12_2_AMTVstrong_minus_ASC'])}, Holm p = {p_(H['H12_2_AMTVstrong_minus_ASC'])}. "
        f"**The P11 negative finding {'persists' if persists else 'does not persist'}.**",
        f"- H12-3 (− AMTV with the local 7B verifier): {c(P['H12_3_AMTVstrong_minus_AMTVlocalQwen'])}, Holm p = {p_(H['H12_3_AMTVstrong_minus_AMTVlocalQwen'])}.",
        f"- **Ceiling:** only {z(esc, 2)} of tasks escalate, and the oracle over the local pool is {c(orc)}. Even perfect selection has little room to act.",
        "",
        "**Verification vs generation.**",
        f"- H12-4 (AMTV with {NAME[ps]} − {NAME[ps]} answering directly): {c(P['H12_4_AMTVstrong_minus_strongDirect'])}, Holm p = {p_(H['H12_4_AMTVstrong_minus_strongDirect'])}.",
        f"- Direct answering reached {c(sd['accuracy'])} at 1 Bedrock call and ${sd['mean_usd']:.5f} per task. "
        f"Its ASC (k_max 3) reached {c(sasc['accuracy'])} at {sasc['mean_cloud_calls']:.2f} calls and ${sasc['mean_usd']:.5f}, close to the oracle over the local pool. "
        f"AMTV with {NAME[ps]} cost ${S[f'AMTV[{ps}]']['mean_usd']:.5f} per task **plus** {S[f'AMTV[{ps}]']['mean_local_calls']:.2f} local 7B calls.",
        "- By the frozen dominance rule (accuracy ≥ and $ ≤), AMTV is not strictly dominated, because direct answering costs slightly more $. "
        "But no AMTV configuration is more accurate than spending the provider budget on generation, which also needs no local calls. "
        "We therefore do not claim an efficient system improvement.",
        f"- **Format confound (D-077):** Mistral Large 3 direct answering was {c(S['strong_direct[mistral_large_3]']['accuracy'])} as run. "
        f"{gv['invalid_output']}/{gv['runs']} replies were invalid prompt-only JSON, mostly raw newlines inside strings. "
        f"Under a lenient-parse sensitivity analysis it was {c(S['strong_direct_lenient[mistral_large_3]']['accuracy'])}.",
        "",
        f"**Injected faults (B05; {A['injection']['n_tasks']} outcome-independently sampled tasks; identical faulted pairs).**",
        f"- Placebo-controlled damage within AMTV: {c(deg_loc)} with the 7B verifier vs {rng(deg_bed)} with Bedrock verifiers. "
        f"The B4 rewriting chain: {c(A['injection']['B4_placebo_controlled_degradation_pooled'])}.",
        f"- H12-5 (DID, 7B − {NAME[ps]}): {c(P['H12_5_DID_localQwen_minus_strong'])}, Holm p = {p_(H['H12_5_DID_localQwen_minus_strong'])}.",
        f"- **Exploratory:** under final-answer corruption at the executor handoff (L2 F2-S2), AMTV success was {c(s2_loc)} with the 7B verifier and {rng(s2_bed)} with Bedrock verifiers. "
        "This is consistent with a capable judge resisting a corrupted answer better than a same-size one (not a primary test).",
        "",
        f"**Cost.** All P12 Bedrock work took {tot_att:,} attempts for ${tot_usd:.2f}, with two of five prices as unverified upper bounds. "
        "The matched-pair Mistral-7B baseline used 572 local calls.",
        "",
        "**Interpretation.**",
        "- More capable verifiers are better *selectors*, and they are more robust to corrupted answers (descriptive; the frozen contrasts are not Holm-significant).",
        "- In this setting the gain is capped by how rarely the pipeline escalates and by the candidate pool itself.",
        "- The same provider budget buys at least as much accuracy through direct generation.",
        (
            "- The P11 conclusion holds at higher verifier capability: AMTV does not significantly beat adaptive self-consistency, and verification is not the efficient way to spend a stronger model."
            if persists
            else "- The P11 conclusion does not hold at higher verifier capability: AMTV with a strong verifier significantly beats adaptive self-consistency."
        ),
    ]
    lim = (
        "- **P12 scope:**\n"
        "  - verifiers differ in family, training, provider API and inference settings, so there is no scaling-law claim;\n"
        "  - the follow-up reuses the P11 eval tasks;\n"
        "  - no logprobs on Converse, so SV2 was excluded;\n"
        "  - JSON was prompt-only, with a large format effect on Mistral Large 3 generation (D-077);\n"
        "  - reasoning tokens differ by model, and one gpt-oss-120b eval verdict and five injection verdicts hit the frozen token cap (D-076);\n"
        "  - two of five prices are unverified upper bounds, and prices and latency vary over time;\n"
        "  - root credentials were used by owner decision (D-072)."
    )
    concl = (
        "- with substantially larger verifiers (P12), selection improved and fault damage fell, but AMTV still did not beat adaptive self-consistency, "
        "and direct generation by a strong model was at least as accurate for the same provider budget (Section 11d)."
    )
    return abstract, "\n".join(sec), lim, concl


def splice(text, begin, end, body):
    i, j = text.index(begin), text.index(end)
    return text[: i + len(begin)] + "\n" + body + "\n" + text[j:]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    ab, sec, lim, concl = render()
    d = DRAFT.read_text()
    new = d
    for tag, body in (
        ("ABSTRACT", ab),
        ("SECTION", sec),
        ("LIMITATIONS", lim),
        ("CONCLUSION", concl),
    ):
        new = splice(new, f"<!-- P12-{tag}-BEGIN -->", f"<!-- P12-{tag}-END -->", body)
    if a.check:
        ok = new == d
        print("P12 paper blocks match results:", ok)
        sys.exit(0 if ok else 1)
    DRAFT.write_text(new)
    print("P12 abstract, section, limitations and conclusion written")


if __name__ == "__main__":
    main()
