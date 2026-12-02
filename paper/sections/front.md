# Placebo-Controlled Fault Injection in a Multi-Role LLM Workflow: Corrupted Handoffs, Harmful Verification, and the Limits of Selective Recovery

*Working draft, 2026-12-02. The title is provisional; the working title "MultiAgent-Fail: Placebo-Controlled Reliability Evaluation and Selective Recovery in Multi-Agent LLM Workflows" was revised to match the findings.*

## Abstract

We study how a factual error in one inter-agent message affects a homogeneous planner→executor→verifier workflow built on a single 7B model (Qwen2.5-7B-Instruct), on GSM8K and HotpotQA. Each fault is a deterministic, reference-validated corruption of a typed message field. We compare it, within the same frozen source run, with a **meaning-preserving placebo** perturbation of the same message, and report the identity replay alongside.

In a locally preregistered confirmatory study (600 clean runs; 10,019 counterfactual branches; 17,677 model calls), a validated factual corruption lowered final success relative to the matched placebo by:
- **15.7 points [11.2, 20.2]** at the executor→verifier handoff;
- **7.0 points [3.1, 10.9]** at the planner→executor handoff.

Both effects are Holm-significant. Deleting required plan facts had no detectable effect when the executor also saw the full task (−2.3 [−6.5, 1.9]). The same deletion cost 24.8 points when it saw only the question: an interaction of 26.6 [19.3, 34.1]. Restricting the context had no clean cost.

Two measurement findings:
- Seed-matched identity replay reproduced outcomes in ≥ 98.5% of cases, whereas meaning-preserving placebos flipped 11–18% of outcomes, symmetrically.
- The rewriting verifier turned 22.7% of correct clean candidates into wrong answers, and 46.8% when one supporting value in the reasoning had been corrupted.

In exploratory follow-ups on a disjoint task split:
- single-agent baselines outperformed every multi-role configuration;
- detection-only and probability-scored verifiers did not improve accuracy;
- a risk-aware selective recovery controller achieved a small net gain (+6.0 points [2.0, 10.0] at two extra calls), mainly by declining to act, but remained below simply removing the verifier;
- whether a recovery action would damage a correct answer was not predictable from runtime signals (AUROC ≈ 0.5).

We release the protocol, frozen manifests and analysis code.

## 1. Introduction

Multi-agent LLM workflows pass intermediate results between role-specialised agents. Observational studies catalogue how such systems fail (MAST), and controlled studies show that corrupted or partial messages degrade downstream performance (arXiv:2610.15459, 2609.36855, AgentChaos, ErrPropBench). Two measurement questions remain under-specified:

1. **What is the right reference arm for a fault effect?** Once a message is perturbed, the downstream sample is re-drawn. A difference between a faulted branch and an identity replay therefore mixes the *semantic* content of the fault with the *generic* effect of perturbing the input.
2. **What does verification and recovery buy, and at what cost?** Verifiers and recovery steps can repair errors, but they can also damage correct answers (SCoRe, DISC, SeVRA).

We address both in a controlled, locally preregistered study of a single, homogeneous three-role chain. Our contributions are deliberately scoped (`docs/paper_contributions.md`):

- **(C1) A placebo-controlled counterfactual protocol** for inter-agent faults. It combines deterministic, type-matched, reference-validated corruption with invalid-candidate accounting; identity, placebo and fault branches from the same frozen source; and paired task-level inference. The paired design and the statistical machinery are established; the placebo reference arm and per-branch semantic validation are what we add.
- **(C2) Confirmatory estimates** of semantic fault effects at two handoffs of one chain (H1, H2), and a pre-registered test showing that context redundancy masks information loss.
- **(C3) Measurement findings:** identity replay understates perturbation noise by roughly an order of magnitude; the noise is symmetric here, so it did not bias the estimates.
- **(C4) Exploratory evidence on the verifier as a failure channel,** and on the limits of selective recovery under call budgets. This includes negative results for alternative verifiers, multi-role topologies and damage prediction.

We make no claim of being first. We did not observe autonomous or heterogeneous agents, other model families (cross-model validation was blocked), or long-horizon tool use.
