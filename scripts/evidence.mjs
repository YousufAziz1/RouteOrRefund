// RouteOrRefund on-chain evidence runner (Studionet).
// Deploys contracts/route_mandate_court.py, then runs two cases bound to the
// SAME real LI.FI quote snapshot (evidence/quote-snapshot.json):
//   (a) breach case    — mandate caps set honestly BELOW the real quote's
//                        actual cost/ETA, so the committed evidence breaches.
//   (b) compliant case — mandate satisfied by that same real route.
// Plus authorization rejections from an unrelated third party.
// Resumable: completed steps are recorded in evidence/results.json and skipped.
// Wallets: fresh demo keys in ~/workspace/route-or-refund-wallets.json (0600,
// OUTSIDE the repo, never printed/committed).
import { createAccount, createClient, generatePrivateKey } from '/home/hatch/workspace/ethpq/pnp-tools/node_modules/genlayer-js/dist/index.js';
import { studionet } from '/home/hatch/workspace/ethpq/pnp-tools/node_modules/genlayer-js/dist/chains/index.js';
import { TransactionStatus, transactionsStatusNumberToName } from '/home/hatch/workspace/ethpq/pnp-tools/node_modules/genlayer-js/dist/types/index.js';
import fs from 'node:fs';
import crypto from 'node:crypto';

const ROOT = '/home/hatch/workspace/route-or-refund';
const WALLET_FILE = '/home/hatch/workspace/route-or-refund-wallets.json';
const RESULT_FILE = `${ROOT}/evidence/results.json`;
const QUOTE_FILE = `${ROOT}/evidence/quote-snapshot.json`;
const ESCROW = 100000000000000000n; // 0.1 GEN executor fee per case

// ------------------------------------------------------------------ wallets
let wallets;
if (fs.existsSync(WALLET_FILE)) {
  wallets = JSON.parse(fs.readFileSync(WALLET_FILE, 'utf8'));
} else {
  wallets = { keys: { principal: generatePrivateKey(), executor: generatePrivateKey(), thirdParty: generatePrivateKey() } };
}
const parties = {};
for (const [role, pk] of Object.entries(wallets.keys)) {
  const account = createAccount(pk);
  parties[role] = { account, client: createClient({ chain: studionet, account }) };
}
wallets.addresses = Object.fromEntries(Object.entries(parties).map(([r, p]) => [r, p.account.address]));
fs.writeFileSync(WALLET_FILE, JSON.stringify(wallets), { mode: 0o600 });
fs.chmodSync(WALLET_FILE, 0o600);
console.log('parties', wallets.addresses);

// ------------------------------------------------------------------ results
const results = fs.existsSync(RESULT_FILE)
  ? JSON.parse(fs.readFileSync(RESULT_FILE, 'utf8'))
  : { parties: wallets.addresses, steps: [] };
results.parties = wallets.addresses;
const done = new Set(results.steps.map((s) => s.label));
const save = () => fs.writeFileSync(RESULT_FILE, JSON.stringify(results, null, 2));
save();

async function fund(address) {
  const res = await fetch('https://studio.genlayer.com/api', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'sim_fundAccount', params: [address, '3000000000000000000'] }),
  });
  console.log('fund', address, res.status, (await res.text()).slice(0, 160));
}
for (const p of Object.values(parties)) await fund(p.account.address);

async function waitFinalized(client, hash, label) {
  const receipt = await client.waitForTransactionReceipt({
    hash, waitUntil: 'finalized', retries: 240, interval: 5000,
  });
  receipt.statusName = transactionsStatusNumberToName[receipt?.status] || receipt?.statusName;
  console.log(`[${label}] status=${receipt.statusName} execution=${receipt?.txExecutionResultName}`);
  return receipt;
}

async function write(role, label, functionName, args, { value = 0n, expectError = false, estimateAs = null } = {}) {
  if (done.has(label)) { console.log(`[${label}] already done, skipping`); return results.steps.find((s) => s.label === label); }
  const { client } = parties[role];
  const payload = { address: results.contract, functionName, args, value };
  let fees;
  try {
    const est = await client.estimateTransactionFeesForWrite(payload);
    if (est?.distribution !== undefined && est?.feeValue !== undefined) fees = { distribution: est.distribution, feeValue: est.feeValue };
  } catch (e) {
    console.log(`[${label}] fee-estimate simulation failed (${expectError ? 'expected' : 'unexpected'}): ${String(e.message || e).slice(0, 160)}`);
    if (!expectError) {
      // Simulation cannot price external-message emission (emit_transfer
      // escrow payouts fail sim with "fee below_minimum"). Fall back to a
      // generic fee quote with explicit execution + message budgets.
      const est = await client.estimateTransactionFees({
        executionBudgetPerRound: 100000000000000000n,
        totalMessageFees: 100000000000000000n,
      });
      fees = { distribution: est.distribution, feeValue: est.feeValue };
      console.log(`[${label}] fallback generic fees feeValue=${String(est.feeValue)}`);
    }
    if (estimateAs) {
      const est = await parties[estimateAs.role].client.estimateTransactionFeesForWrite({
        address: results.contract, functionName, args: estimateAs.args, value: estimateAs.value ?? 0n,
      });
      fees = { distribution: est.distribution, feeValue: est.feeValue };
    }
  }
  const txHash = await client.writeContract({ ...payload, ...(fees ? { fees } : {}) });
  console.log(`\n[${label}] ${role} ${functionName} tx=${txHash} waiting FINALIZED...`);
  const receipt = await waitFinalized(client, txHash, label);
  const step = { label, role, functionName, txHash, statusName: receipt?.statusName, execution: receipt?.txExecutionResultName, expectError };
  results.steps.push(step); save();
  const isError = /ERROR|FAIL/i.test(String(step.execution || ''));
  if (expectError && !isError) throw new Error(`[${label}] expected execution error, got ${step.execution}`);
  if (!expectError && isError) throw new Error(`[${label}] unexpected execution error`);
  return step;
}

async function readCase(id) {
  const raw = await parties.principal.client.readContract({ address: results.contract, functionName: 'get_case', args: [id] });
  return typeof raw === 'string' ? JSON.parse(raw) : raw;
}

// ------------------------------------------------------------------ deploy
if (!results.contract) {
  if (!results.deployTx) {
    const code = fs.readFileSync(`${ROOT}/contracts/route_mandate_court.py`, 'utf8');
    const est = await parties.principal.client.estimateTransactionFees();
    const fees = { distribution: est.distribution, feeValue: est.feeValue };
    console.log('deploy fee estimate', String(est.feeValue));
    results.deployTx = await parties.principal.client.deployContract({ code, args: [], fees });
    save();
    console.log('deploy tx', results.deployTx);
  }
  const receipt = await waitFinalized(parties.principal.client, results.deployTx, 'deploy');
  results.contract = receipt?.data?.contract_address || receipt?.to_address || receipt?.recipient;
  results.deployStatus = receipt?.statusName;
  results.deployExecution = receipt?.txExecutionResultName;
  save();
  console.log('CONTRACT', results.contract);
  if (!results.contract) throw new Error('deploy receipt had no contract address: ' + JSON.stringify(receipt).slice(0, 800));
}
const statsRaw = await parties.principal.client.readContract({ address: results.contract, functionName: 'get_stats', args: [] });
console.log('stats', statsRaw);

if (process.argv.includes('--deploy-only')) { console.log('deploy-only done'); process.exit(0); }

// ------------------------------------------------------------------ quote
if (!fs.existsSync(QUOTE_FILE)) throw new Error('missing evidence/quote-snapshot.json — run scripts/fetch-quote.mjs first');
const snap = JSON.parse(fs.readFileSync(QUOTE_FILE, 'utf8'));
const q = snap.quote, e = q.estimate;
const gasUSD = (e.gasCosts || []).reduce((s, g) => s + Number(g.amountUSD || 0), 0);
const feeUSD = (e.feeCosts || []).reduce((s, f) => s + Number(f.amountUSD || 0), 0);
const fromUSD = Number(e.fromAmountUSD), toUSD = Number(e.toAmountUSD);
// Token-denominated shortfall is authoritative (USD prices are noisy
// cross-chain); LI.FI feeCosts here are included=true, already in toAmount.
const spreadBps = ((Number(e.fromAmount) - Number(e.toAmountMin)) / Number(e.fromAmount)) * 10000;
const totalCostBps = spreadBps + (gasUSD / fromUSD) * 10000;
const duration = Number(e.executionDuration);
console.log('quote', { tool: q.tool, toAmount: e.toAmount, toAmountMin: e.toAmountMin, fromUSD, toUSD, gasUSD, feeUSD, spreadBps, totalCostBps, duration });

const evidence = {
  source: 'LI.FI',
  tool: q.tool,
  tool_name: q.toolDetails?.name || q.tool,
  from_chain_id: q.action.fromChainId,
  to_chain_id: q.action.toChainId,
  from_token: q.action.fromToken.symbol,
  to_token: q.action.toToken.symbol,
  from_amount: String(e.fromAmount),
  to_amount: String(e.toAmount),
  to_amount_min: String(e.toAmountMin),
  execution_duration_seconds: duration,
  from_amount_usd: String(e.fromAmountUSD),
  to_amount_usd: String(e.toAmountUSD),
  gas_cost_usd: gasUSD.toFixed(6),
  fee_cost_usd: feeUSD.toFixed(6),
  fetched_at: snap.fetched_at,
};
const evidenceJson = JSON.stringify(evidence);
const canonical = (o) => JSON.stringify(Object.fromEntries(Object.entries(o).sort(([a], [b]) => a < b ? -1 : 1)));
// NOTE: contract canonicalizes with sort_keys; JS check below mirrors it for flat objects.
results.quote = { fetched_at: snap.fetched_at, evidence, spreadBps, totalCostBps, gasUSD, feeUSD };
save();

const usdc = (raw) => (Number(raw) / 1e6).toFixed(6);
const baseMandate = {
  from_chain: 'Base (8453)', to_chain: 'Arbitrum (42161)',
  from_token: 'USDC', to_token: 'USDC',
  from_amount: String(e.fromAmount),
  min_to_amount: String(e.toAmountMin),
};

// Compliant: caps honestly satisfied by the real route.
const compliantMandate = {
  ...baseMandate,
  max_total_cost_bps: Math.ceil(totalCostBps) + 100,
  max_eta_seconds: Math.max(600, duration * 2),
};
const compliantText =
  `Move 100 USDC from Base to Arbitrum via the cheapest LI.FI route. ` +
  `Total cost (spread + gas + fees) must be <= ${(compliantMandate.max_total_cost_bps / 100).toFixed(2)}%, ` +
  `ETA <= ${compliantMandate.max_eta_seconds / 60} minutes, worst-case output >= ${usdc(e.toAmountMin)} USDC.`;

// Breach: cost cap honestly BELOW the real quote's actual total cost, and
// (when the real ETA allows) an ETA cap below the real duration. The
// executor accepted this strict mandate, then committed evidence that
// breaches it. Documented as such — no fabricated quote numbers.
const breachCostBps = Math.max(5, Math.floor(totalCostBps / 3));
const breachEta = duration >= 120 ? 60 : Math.max(600, duration * 2);
const breachMandate = { ...baseMandate, max_total_cost_bps: breachCostBps, max_eta_seconds: breachEta };
const breachText =
  `Move 100 USDC from Base to Arbitrum via the cheapest LI.FI route. ` +
  `Total cost (spread + gas + fees) must be <= ${(breachCostBps / 100).toFixed(2)}%, ` +
  `ETA <= ${breachEta} seconds, worst-case output >= ${usdc(e.toAmountMin)} USDC. ` +
  `Only accept if you can actually meet these limits.`;
results.mandates = { compliant: { text: compliantText, mandate: compliantMandate }, breach: { text: breachText, mandate: breachMandate } };
save();

const executorAddr = parties.executor.account.address;
const suffix = results.suffix || Date.now().toString(36);
results.suffix = suffix; save();
const breachId = `breach-${suffix}`;
const compliantId = `compliant-${suffix}`;
results.caseIds = { breach: breachId, compliant: compliantId }; save();

async function balance(role) {
  try { return String(await parties[role].client.getBalance({ address: parties[role].account.address })); }
  catch { return null; }
}
results.balancesBefore = { principal: await balance('principal'), executor: await balance('executor') };
save();

// ------------------------------------------------------------- breach case
await write('principal', 'breach-create', 'create_case',
  [breachId, executorAddr, breachText, JSON.stringify(breachMandate)], { value: ESCROW });
// Authorization: unrelated third party cannot overwrite the case...
await write('thirdParty', 'third-party-overwrite-rejected', 'create_case',
  [breachId, parties.thirdParty.account.address, 'hijack attempt', JSON.stringify(breachMandate)],
  { value: ESCROW, expectError: true, estimateAs: { role: 'principal', args: [`probe-${suffix}`, executorAddr, breachText, JSON.stringify(breachMandate)], value: ESCROW } });
// ...cannot submit the executor's claim...
await write('thirdParty', 'third-party-claim-rejected', 'submit_claim',
  [breachId, 'fake claim', evidenceJson],
  { expectError: true, estimateAs: { role: 'executor', args: [breachId, 'real claim', evidenceJson] } });
// Executor commits the real LI.FI quote evidence.
await write('executor', 'breach-claim', 'submit_claim',
  [breachId, `Executed via LI.FI tool ${q.tool}; route meets the mandate limits.`, evidenceJson]);
let c = await readCase(breachId);
console.log('breach evidence_hash', c.evidence_hash, 'status', c.status);
results.breachEvidenceHash = c.evidence_hash; save();
// ...and cannot dispute (only principal can).
await write('thirdParty', 'third-party-dispute-rejected', 'dispute',
  [breachId, 'third party dispute'],
  { expectError: true, estimateAs: { role: 'principal', args: [breachId, 'principal dispute'] } });
await write('principal', 'breach-dispute', 'dispute',
  [breachId, `Committed LI.FI evidence breaches my mandate: actual total cost ~${totalCostBps.toFixed(1)} bps vs cap ${breachCostBps} bps, ETA ${duration}s vs cap ${breachEta}s. Refund my executor fee.`]);
await write('principal', 'breach-adjudicate', 'adjudicate', [breachId]);
c = await readCase(breachId);
console.log('BREACH FINAL', JSON.stringify(c.verdict), JSON.stringify(c.settlement), c.status);
results.breachFinal = c; save();

// ---------------------------------------------------------- compliant case
await write('principal', 'compliant-create', 'create_case',
  [compliantId, executorAddr, compliantText, JSON.stringify(compliantMandate)], { value: ESCROW });
await write('executor', 'compliant-claim', 'submit_claim',
  [compliantId, `Executed via LI.FI tool ${q.tool} within all mandate limits; quote evidence committed.`, evidenceJson]);
await write('executor', 'compliant-adjudicate', 'adjudicate', [compliantId]);
c = await readCase(compliantId);
console.log('COMPLIANT FINAL', JSON.stringify(c.verdict), JSON.stringify(c.settlement), c.status);
results.compliantFinal = c; save();

results.balancesAfter = { principal: await balance('principal'), executor: await balance('executor') };
save();
console.log('\nDONE', results.contract, breachId, compliantId);
