# MultiAgentFailBench: master plan (reconstructed, versioned)

**Provenance.** The original master plan text was never saved in the repository (`docs/progress.md`, P0 and P3 notes). This file was **reconstructed on 2026-12-02 (P9)** from `docs/decisions.md`, `docs/progress.md`, `docs/p1_design.md` and the phase authorizations quoted there.
- **§1:** the original plan, as far as the record shows it.
- **§2:** later additions, each with the phase and decision that introduced it.

Section numbers of the original plan (e.g. "§6 gates", "§7.4 sandbox", "§8.3 visibility") are cited in decisions, but their exact wording is not recoverable.

| Version | Date | Change |
|---|---|---|
| r1 | 2026-12-02 | Reconstruction (P9-B06) |

## 1. Original plan (P0, 2026-11-27, as recorded)

- **Goal:** a research-first benchmark for controlled failure injection and recovery in multi-agent LLM workflows.
  - Workflows: chain → star/graph.
  - Domains: math (GSM8K), code (HumanEval), supplied-context QA (HotpotQA).
- **Phase gates P0–P11.** Each gate needs passed criteria and a completion report (CLAUDE.md).
- **Fault operator families F1–F5** (`docs/failure_taxonomy.md`): information loss, factual corruption, and later extensions. Locations are typed message edges. Severities S1–S3. A placebo control.
- **Baselines B0–B3:** single, single with matched compute (self-consistency), planner→executor, planner→executor→verifier.
- **Statistics:** task-clustered bootstrap; McNemar / mixed effects; Holm.
- **Integrity rules (CLAUDE.md):**
  - agents never see references;
  - messages are immutable;
  - usage labels are never mixed;
  - HumanEval runs only in Docker;
  - no LangChain, LangGraph or AutoGen in the core;
  - frozen manifests are never edited;
  - no secrets or large data in git.
- **Research direction** (D-001, accepted 2026-11-27): the primary contribution is **resource-constrained recovery** (Direction C). Counterfactual replay is a method, not a contribution (D-002). A clean-vs-clean noise floor is mandatory (D-003). Operators are rule-based (D-004). A matched-compute single-agent baseline is required (D-005).

## 2. Later additions (by phase)

| Phase | Addition | Decision |
|---|---|---|
| P1–P2 | Schemas, clients, hash-chained traces; pinned datasets and evaluators; Docker sandbox | D-008 to D-019 |
| P3 | Qualified v1 prompts; `server_json_schema`; E0 clean baseline (rewriting verifier lowers TSR −.103) | D-020 to D-037 |
| P4 | Fault protocol v1 (F1/F2 at L1/L2, S1/S2, whitespace placebo); dev pilot | D-038 to D-040 |
| P5 | Protocol v2: typed QA swaps, context 2×2, taxonomy v2, placebo variants a/b/c, traffic monitor. **HumanEval removed from the fault matrix.** Main-study candidate | D-041 to D-044 |
| P6 | Literature/novelty update. **Primary estimand changed to a direct fault-vs-placebo contrast** (H1 F2 at L2; H2 F2 at L1). Power and MDE review. Execution-approval gate. Local preregistration freeze `main-study-v1` | D-045 to D-050 |
| P7 | Confirmatory main study executed under the frozen protocol | D-051 onward (P7) |
| P8 | Exploratory: verifier mechanisms and architectures, topology, budget-constrained selective recovery with logged action outcomes, risk prediction, placebo robustness (separate P8 split) | D-054 onward |
| P9 | Consolidation: related-work matrix, statistics review, figures/tables, paper draft, reproducibility, RL follow-up design (design only); cross-model validation BLOCKED (no alternative local model) | P9 decisions |

## 3. Scope changes relative to the original plan (explicit)

1. **HumanEval** stays in the E0 baselines but is outside the fault matrix. Code F1/F2 had no independent semantic validator (P5, D-041).
2. **The primary confirmatory question** moved from "recovery under budget" to "placebo-controlled semantic fault effects at two handoffs" (P6). Recovery became the P8 exploratory study and the RL follow-up. Direction C remains the long-term objective (P6 authorization §2).
3. **Topologies:** star/graph were not run. P8 compares the single, two-agent and three-agent chain variants of one model only.
4. **F3–F5 and S3** were not implemented.
