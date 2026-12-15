# RouteOrRefund — Internet Court Partner Demo Lab submission (paste-ready)

**Title:** RouteOrRefund — Internet Court × LI.FI × GenLayer: route it right, or refund the fee

**Partner:** LI.FI (founding Internet Court consortium member)

**What it is:** A principal agent hires a router/executor agent under a
natural-language mandate ("move 100 USDC Base → Arbitrum, cheapest LI.FI
route, total cost ≤ X%, ETA ≤ Y, worst-case output ≥ Z") and escrows the
executor's fee in a GenLayer Intelligent Contract. LI.FI provides the route
evidence; GenLayer validators judge mandate-vs-evidence and split the escrow.

**Why GenLayer is not decorative:** GenLayer decides the money. Validators
judge the mandate against the hash-bound LI.FI quote under
`gl.eq_principle.prompt_comparative` — verdict, exact refund %, and every
criterion flag (cost/ETA/output/route) must agree — then deterministic
contract code transfers the escrow split. Remove GenLayer and there is no
court; remove LI.FI and there is no route evidence.

**Live evidence (GenLayer Studionet, every tx FINALIZED):**
- Contract: `0xB191fb1936FE0615d0C6CbFfeC657aF488819ebd`
- Real LI.FI quote (2026-12-15T08:25:13Z): tool `polymerStandard`
  (Polymer Standard), 100 USDC Base→Arbitrum, toAmount/toAmountMin
  99.750000 USDC, ETA 1080s, total cost ≈25.2 bps. Exact JSON in repo
  (`evidence/quote-snapshot.json`).
- Breach case `breach-mxog7547` (mandate caps 8 bps / 60s, honestly below the
  real quote): verdict **PARTIAL_BREACH, 75% refund** to principal
  (0.075 GEN), 0.025 GEN to executor. Adjudication tx
  `0x15c678fd455aab6e2d1e4a0a4ec7176b240e757a4f04f2911470804f9a2ef89d`.
- Compliant case `compliant-mxog7547` (same route, caps 126 bps / 2160s):
  verdict **COMPLIANT, 0% refund**, full 0.1 GEN fee paid to executor.
  Adjudication tx
  `0x29e0c0d6bc95bf440927c912e6057de48f628ed276a319771996bed36ba914d4`.
- Authorization: unrelated third-party overwrite/claim/dispute attempts all
  rejected on-chain (FINISHED_WITH_ERROR). Full table in `ONCHAIN_PROOF.md`.

**Reproduce:** `node scripts/fetch-quote.mjs && node scripts/evidence.mjs`
(fresh Studionet wallets; breach + compliant cases awaited to FINALIZED), or
open `frontend/index.html` — it fetches a live LI.FI quote client-side and
reads both cases live from Studionet, with labelled verified-snapshot
fallbacks. Agent usage: `SKILL.md`.

**Repository:** https://github.com/YousufAziz1/RouteOrRefund

**Honest limitations:** escrow is Studionet test GEN (the executor fee — that
fee-escrow court is the product); the LI.FI quote is committed as hash-bound
evidence and the underlying swap is not executed with real funds in this
demo. Demo UI wordmarks are text/SVG; official logos go in the final video.

**Demo video:** [45s video link — to add before submitting]
