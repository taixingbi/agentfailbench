# P12-B01: Bedrock preflight (CPU-only part)

Written for the project owner. Times are ET; machine logs stay in UTC. **Status: BLOCKED on two owner actions** (§4). No Bedrock call of any kind (paid or free) has been made.

## 1. Source repository (read only, not modified)

| Item | Value |
|---|---|
| Repository | https://github.com/taixingbi/bedrock-runtime |
| Commit | `9170c0000b75008d3142e0b17d1336c7c170131e` (2026-12-02 21:20 ET, "Commit models.json") |
| `models.json` sha256 | `c2304cb28594bb3ad37dea852de10ce5dc6ae2d93646402e4e544be1ec072ffb` |
| `main.py` sha256 | `f12209d8e011e4fd54924f0abf1100f79892c68f3e9fc2f37083a0bd50494949` |
| `README.md` sha256 | `bfaf57c25ad569b1c134947d5237e51defa71860585d771c5e855a60d5d42c33` |
| `requirements.txt` sha256 | `30febf488d4670fb1e5e875ddd892de45fe6081b2b524b22ce22f18c464a1945` (`boto3`, unpinned) |
| Catalog | verified 2026-12-02, region us-east-1, 46 models, all 5 P12 candidates present with on-demand quotas |

**Invocation pattern reused** (`main.py`): `client.converse(modelId=..., messages=[{"role": "user", "content": [{"text": ...}]}], inferenceConfig={"maxTokens": ...})`, text taken from `output.message.content[*].text`. The P12 adapter extends it with `system`, `temperature`, per-attempt ledgering and reasoning-block separation (§3).

`check_models.py` was **not** run (spec).

## 2. Credentials: finding

- The catalog's own `aws.role` field is **`root`**: `models.json` was produced with root credentials.
- On this machine, the default AWS credential chain (no `AWS_PROFILE`, no env keys) also resolves to a **root** identity (checked with `sts get-caller-identity`; only the identity *type* was read; no account id or ARN was printed or stored).
- The machine has 5 named profiles. They were **not** probed: some may be employer accounts, which P12 forbids.
- The public `models.json` contains an AWS account id and account name (the upstream README warns about this). Nothing from that block is copied into this repository.

**Consequence:** P12 cannot proceed on the default chain. The runner (`scripts/p12_sv_run.py`) refuses root at start-up (fail closed).

## 3. Model access and parameters (to be verified at smoke, after approval)

| Model | Catalog | Price status | May emit reasoning blocks | Smoke checks |
|---|---|---|---|---|
| `qwen.qwen3-32b-v1:0` | present | upper bound (unverified) | yes (hybrid thinking) | access, non-empty text, JSON validity, usage, maxTokens honoured, `temperature` accepted, reasoning blocks, latency |
| `openai.gpt-oss-120b-1:0` | present | upper bound (unverified) | yes | same |
| `mistral.mistral-large-3-675b-instruct` | present | verified page | no | same |
| `deepseek.v3.2` | present | verified page | yes (hybrid) | same |
| `google.gemma-3-27b-it` (optional) | present | verified page | no | same |

Known API limits, from the adapter design rather than measurement: Converse returns no token log-probabilities, so **SV2 (logprob-expected score) is excluded** from P12, and Converse has no server-side JSON schema, so JSON validity is prompt-only (parse mode recorded per call: strict / extracted from code fences / invalid). Service Quotas are not treated as capacity or as free inference.

## 4. Owner actions required before any Bedrock call

1. **Credentials.** Provide a non-root IAM user or role in a personal (non-employer) account, e.g. by naming the profile to use (`AWS_PROFILE=<name>`). Minimum permissions: `bedrock:InvokeModel` on the 5 model ARNs in us-east-1 and `sts:GetCallerIdentity`.
2. **Spending ceiling.** Approve a ceiling (see `docs/p12_cost_estimate.md`: worst case $20.27, expected ≈ $10.70; proposed ceiling **$25**, **5,000 calls**). On approval it is written to `approvals/execution/p12_bedrock_budget.json`, which the runner requires.
