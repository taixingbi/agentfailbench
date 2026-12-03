# Paper portfolio: one platform, several papers

Written for the project owner and co-authors. Machine-readable index: `papers/portfolio.yaml`, checked by `tests/research/test_portfolio.py`. Decision: D-071.

This document adds no new results. It assigns the audited evidence from P6–P11 to separate papers and sets the rules that keep those papers from overlapping.

## 1. Why split

`paper/multiagentfail_draft.md` has grown one section per phase (§9 confirmatory, §10 verifier, §11 recovery, §11b P10, §11c P11). It now carries four different primary claims, one of them a negative result. Each claim reads better as its own paper with a single headline. The platform (`src/multiagentfailbench`) is the shared asset. Papers are views over its frozen results.

## 2. The portfolio

| ID | Working title | Primary claims (home) | Evidence class | Status |
|---|---|---|---|---|
| **A** | Placebo-controlled fault injection in multi-role LLM workflows | C1 protocol, C2 handoff effects (.157 / .070, replicated on Mistral), C3 context masking, C4 replay understates noise | Confirmatory (preregistered P7) + replication (P10) | **drafted**: the current draft §1–9 plus §11b replication |
| **B** | When the verifier is the fault: rewriting verification as a failure channel | C5 verifier harm (prompt- and pairing-dependent), R2 direction-dependent heterogeneous verification | Exploratory (P8, P10) + one P11 confirmatory test (H11-2 = +.114) | **assemblable** from existing reports; no draft yet |
| **C** | Adaptive multi-tier verification under matched budgets and injected faults: a negative result | C6 (H11-1 not supported vs ASC; H11-3 DID +.080), R1 selection-not-generation | Confirmatory within the P11 protocol | **drafted**: draft §11c + P11 reports |
| **D** | MultiAgentFailBench: an auditable platform for controlled failure injection | PLAT: immutable hash-chained messages, reference isolation, usage labelling, counterfactual replay, typed operators, traffic audits, frozen manifests | Systems / benchmark | **needs work before submission** (see §4) |
| **E** | Learning when to buy verification | none yet | Design only | **not authorized**; needs a new phase |

Claim definitions: `docs/paper_contributions.md`, `docs/p10_novelty_update.md`, `docs/p11_novelty_update.md`. R1 and R2 are the "partial" and "new candidate" findings in `p10_novelty_update.md`.

## 3. Overlap rules (to avoid duplicate publication)

1. **One home per claim.** A claim is a headline result in exactly one paper. Other papers cite it as prior or companion work and do not re-test it. The test enforces this.
2. **Shared data is disclosed.** Papers A, B and C reuse the P7/P10 source runs. Each paper says which runs it reuses and which runs are its own.
3. **Confirmatory status does not travel.** Only A can call C2/C3 confirmatory (P6 preregistration). Only C can call H11-1/2/3 confirmatory (P11 protocol). In B, the reused H11-2 result is cited, not re-claimed.
4. **Exploratory stays exploratory.** B's core evidence is exploratory. If B is to make confirmatory claims, it needs a new preregistered study (a new phase and gate).
5. **Negative results keep their headline.** C leads with "does not beat ASC", as in `p11_novelty_update.md`.
6. **Same wording constraints.** The "Not claimed" lists in the three contribution documents apply to every paper.

## 4. What each paper still needs (none of it needs GPU unless stated)

| Paper | Remaining work |
|---|---|
| A | Cut §10–11c out of the draft. Fold the Mistral replication into the results. Shorten related work to the handoff-fault literature |
| B | New draft from `p8_verifier_reliability_report.md`, `p10_heterogeneous_verification_report.md`, `p10_prompt_report.md` and `p11_light/strong_verifier_report.md`. Frame it against harmful self-correction (DISC, SCoRe) as a controlled quantification, not a discovery |
| C | Stand-alone draft from §11c and the P11 reports. Add the P8/P10 selective-recovery background as motivation |
| D | Public-release readiness: license review of the pinned datasets, an install-and-replicate path on mock and a public endpoint, a docs pass. Known gaps to state: HumanEval is out of the fault matrix (P5); two 7B models only. Possibly a small **new** demonstration (e.g. a third model or a star topology), which needs authorization |
| E | Authorization for a training phase. See `docs/p11_rl_followup_proposal.md` |

## 5. How the platform supports new papers

A new paper follows the same pipeline P6–P11 used:

1. **Protocol:** a frozen `docs/pNN_protocol.md` and a versioned config under `configs/`.
2. **Gate:** authorization, call budget and window.
3. **Run:** `experiment run` / `replay` / injection, with traffic audit.
4. **Analysis:** `scripts/pNN_analysis.py` writes `results/tables/pNN/*.json`.
5. **Report:** the Gate report.
6. **Register:** add or extend an entry in `papers/portfolio.yaml`.

Suggested later refactor (not done here): move the per-phase scripts (`scripts/p10_*`, `scripts/p11_*`) behind one `study` CLI entry point, so a new study does not need copies of the queue, finalize and audit scripts.

## 6. What this change did not touch

- `paper/` (the combined draft, figures and sections) is unchanged and stays the single source of the existing text.
- No frozen manifest, protocol, result file or tag was edited.
