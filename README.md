# RouteOrRefund — Internet Court × LI.FI × GenLayer

**Route it right, or refund the fee.**

A principal agent hires a router/executor agent under a natural-language
mandate — *"move 100 USDC Base → Arbitrum, cheapest LI.FI route, total cost
≤ X%, ETA ≤ Y, worst-case output ≥ Z USDC"* — and escrows the executor's fee
in a GenLayer Intelligent Contract.

- **LI.FI provides the route evidence.** The executor commits the exact fields
  of a real LI.FI quote (`tool`/bridge, `toAmount`, `toAmountMin`, USD costs,
  `executionDuration`). The contract hash-binds them (SHA-256 of canonical
  JSON), so the evidence judged is byte-identical to the evidence committed.
- **GenLayer decides the money.** Validators judge mandate-vs-evidence with an
  LLM under `gl.eq_principle.prompt_comparative`: they must agree on the
  verdict, the exact refund percentage, and every per-criterion flag
  (cost / ETA / output / route). Only the free-text reason may differ.
  Deterministic contract code derives verdict+refund from the flags and
  transfers the escrow split to the two authenticated parties.

Built for the **Internet Court: Partner Demo Lab** mission (LI.FI is a
founding Internet Court consortium member; GenLayer is the adjudication
layer). This is the missing piece for agent-to-agent routing: today a
principal agent that pays a router agent has no neutral court when the route
quietly breaches its cost/ETA/output limits.

- **Contract (GenLayer Studionet):** `0xB191fb1936FE0615d0C6CbFfeC657aF488819ebd`
- **Live demo:** https://route-or-refund.vercel.app (`frontend/index.html`;
  live LI.FI quote fetch client-side + live Studionet case reads, with
  labelled verified-snapshot fallbacks)
- **Agent skill:** `SKILL.md`
- **On-chain proof:** `ONCHAIN_PROOF.md`

## How it works

```
Principal agent ──create_case (payable, fee escrow)──► RouteMandateCourt
Executor agent  ──LI.FI GET /v1/quote (real route)──►  evidence_json
                ──submit_claim (hash-bound)─────────►  CLAIMED
Principal       ──dispute (principal only)──────────►  DISPUTED
Either party    ──adjudicate────────────────────────►  validators judge
                                                         mandate vs evidence
                                                         (prompt_comparative)
                                                      ►  SETTLED + escrow split
                                                         via emit_transfer
```

Party authentication (no decorative GenLayer, no hijackable cases):
`create_case` is payable and the caller *is* the principal; an existing
`case_id` can never be overwritten; only the named executor can
`submit_claim`; only the principal can `dispute`; only principal/executor can
`adjudicate`. A verdict exists in state only once the agreeing-consensus
transaction commits it, and the demo presents it as settled only after
FINALIZED.

Verdict derivation is deterministic code, not model whim: 0 failed criteria →
`COMPLIANT` 0% refund; 1 → `PARTIAL_BREACH` 50%; 2 → `PARTIAL_BREACH` 75%;
3+ → `BREACH` 100%. The model judges the criteria qualitatively (including
computing total cost from the USD fields); the contract owns the money math.

## Evidence (Studionet, all txs awaited to FINALIZED)

Contract `0xB191fb1936FE0615d0C6CbFfeC657aF488819ebd` · deploy tx [0x3cb15781…](https://explorer-studio.genlayer.com/tx/0x3cb157813ce8c6bbb0bc20232fbf5cd7b90bfc274961b3c382bdc55e0c6944b6) (FINALIZED)

| Step | Status | Execution | Transaction |
|---|---|---|---|
| breach-create (principal · create_case) | FINALIZED | FINISHED_WITH_RETURN | [0x5aa8a289…](https://explorer-studio.genlayer.com/tx/0x5aa8a2898b1a79f6fa74eae99f70a3e48462797e2c5538b3a0b8a49eac05c9b7) |
| third-party-overwrite-rejected (thirdParty · create_case) | FINALIZED | FINISHED_WITH_ERROR | [0x3c79911e…](https://explorer-studio.genlayer.com/tx/0x3c79911e388e6e29c1701f10f6e1fb4e0df8c4ab8cb7c754717d693689bc4f69) |
| third-party-claim-rejected (thirdParty · submit_claim) | FINALIZED | FINISHED_WITH_ERROR | [0x94aac75b…](https://explorer-studio.genlayer.com/tx/0x94aac75b2df62e253ecf732dabbdd4ed89bcc714e3e6b5fe3f3a59e2983751c3) |
| breach-claim (executor · submit_claim) | FINALIZED | FINISHED_WITH_RETURN | [0x4bd3926d…](https://explorer-studio.genlayer.com/tx/0x4bd3926d75ff10c2e59374dc002d39889d949c3ec4198ab12ce0c91396a1610a) |
| third-party-dispute-rejected (thirdParty · dispute) | FINALIZED | FINISHED_WITH_ERROR | [0x7cb72ff1…](https://explorer-studio.genlayer.com/tx/0x7cb72ff1eefc25f198509a72286efe3b545338749b455efc4c2c0a2543c70839) |
| breach-dispute (principal · dispute) | FINALIZED | FINISHED_WITH_RETURN | [0x08920257…](https://explorer-studio.genlayer.com/tx/0x08920257731e0af52217c669c45817df00e5b6ef8c13b79e2fb7683f5a8be1dc) |
| breach-adjudicate (principal · adjudicate) | FINALIZED | FINISHED_WITH_RETURN | [0x15c678fd…](https://explorer-studio.genlayer.com/tx/0x15c678fd455aab6e2d1e4a0a4ec7176b240e757a4f04f2911470804f9a2ef89d) |
| compliant-create (principal · create_case) | FINALIZED | FINISHED_WITH_RETURN | [0x26193b55…](https://explorer-studio.genlayer.com/tx/0x26193b55a5e4822d43a7487f9a0d7b1f5ce3f55f73028030f95b2af426e96427) |
| compliant-claim (executor · submit_claim) | FINALIZED | FINISHED_WITH_RETURN | [0xc6cabc38…](https://explorer-studio.genlayer.com/tx/0xc6cabc3878ea273c17630dc3f9b4fc1d0f65c040e2f26922c567a3fa332fd2b0) |
| compliant-adjudicate (executor · adjudicate) | FINALIZED | FINISHED_WITH_RETURN | [0x29e0c0d6…](https://explorer-studio.genlayer.com/tx/0x29e0c0d6bc95bf440927c912e6057de48f628ed276a319771996bed36ba914d4) |

**Breach case `breach-mxog7547`:** {"cost_ok":false,"eta_ok":false,"output_ok":true,"reason":"The token shortfall is 25 bps (100 to 99.750000 USDC); adding separately paid gas of $0.002100 on $99.3440 yields approximately 25.21 bps total, exceeding the 8 bps cap. ETA is 1080 seconds versus the 60-second cap; worst-case output equals the 99.750000 USDC minimum, and the committed LI.FI polymerStandard route matches Base USDC to Arbitrum USDC.","refund_percent":75,"route_ok":true,"verdict":"PARTIAL_BREACH"} settlement {"escrow_wei":"100000000000000000","paid_to_executor_wei":"25000000000000000","refund_to_principal_wei":"75000000000000000"}

**Compliant case `compliant-mxog7547`:** {"cost_ok":true,"eta_ok":true,"output_ok":true,"reason":"The token-denominated shortfall is 25 bps; even adding the quoted $0.248400 fee separately and $0.002100 gas against $99.3440 input value yields about 50.21 bps, below 126 bps. ETA is 1080 <= 2160 seconds, minimum output is 99750000 >= 99750000, and the committed LI.FI polymerStandard quote matches Base USDC to Arbitrum USDC.","refund_percent":0,"route_ok":true,"verdict":"COMPLIANT"} settlement {"escrow_wei":"100000000000000000","paid_to_executor_wei":"100000000000000000","refund_to_principal_wei":"0"}

The breach and compliant cases use the **same real LI.FI quote**
(`evidence/quote-snapshot.json`, fetched 2026-12-15T08:25:13.590Z): tool **polymerStandard** (Polymer (Standard)), 100 USDC Base→Arbitrum, toAmount 99750000, toAmountMin 99750000, $99.3440 → $99.8439, ETA 1080s, total cost ≈ 25.2 bps (spread+gas+fees).
The breach mandate's cost/ETA caps were set honestly *below* that quote's
actual cost/ETA — a strict mandate the executor accepted and then breached —
while the compliant mandate is satisfied by the same route. No quote numbers
were fabricated; the snapshot JSON is in the repo.

## Reproduce

```bash
node scripts/fetch-quote.mjs   # one real LI.FI quote -> evidence/quote-snapshot.json
node scripts/evidence.mjs      # deploy + breach/compliant cases (fresh Studionet
                               # wallets, keys kept outside the repo), FINALIZED
python3 -m pytest tests/test_logic.py -q   # offline logic tests
# demo UI: open frontend/index.html, or deploy frontend/ to Vercel
```

`scripts/evidence.mjs` imports `genlayer-js` from a local install path; point
the imports at your own `genlayer-js` if reproducing outside this workspace.

## Honest limitations

- The escrowed asset is **Studionet test GEN** (the executor fee). The
  fee-escrow court is the product; mainnet GEN / stablecoin escrow is the
  obvious next step.
- The LI.FI quote is committed as **evidence**; the underlying cross-chain
  swap itself is **not executed with real funds** in this demo. In production
  the executor would execute the quoted route and commit the resulting tx
  alongside the quote.
- Logo wordmarks in the demo UI are text/SVG recreations; official Internet
  Court / GenLayer / LI.FI logo assets should be used in the final video.
