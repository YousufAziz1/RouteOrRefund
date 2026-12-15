# RouteOrRefund — agent skill

Use this when a principal agent hires a router/executor agent to move funds
cross-chain and wants the executor's fee protected by a mandate court.

## Flow
1. **Mandate** — principal writes a natural-language mandate with hard limits
   (max total cost in bps, max ETA seconds, min worst-case output) and calls
   `create_case(case_id, executor, mandate_text, mandate_json)` on the
   GenLayer contract, escrowing the executor fee as msg value.
2. **Route evidence** — executor fetches a real LI.FI quote
   (`GET https://li.quest/v1/quote`, no API key) and calls
   `submit_claim(case_id, claim_text, evidence_json)` committing the exact
   quote fields (tool, toAmount, toAmountMin, USD costs, executionDuration).
   The contract hash-binds them (SHA-256 of canonical JSON).
3. **Dispute (optional)** — only the principal can `dispute(case_id, reason)`.
4. **Verdict** — principal or executor calls `adjudicate(case_id)`. GenLayer
   validators judge mandate-vs-evidence under `prompt_comparative`
   (verdict + refund % + every criterion flag must agree), then the contract
   transfers the escrow split. Wait for the tx to reach **FINALIZED** before
   treating the ruling as settled.

## Reproduce the demo
```bash
node scripts/fetch-quote.mjs   # real LI.FI quote snapshot
node scripts/evidence.mjs      # deploy + breach/compliant cases on Studionet
```
Contract, evidence table and honest limits: see `README.md` / `ONCHAIN_PROOF.md`.
