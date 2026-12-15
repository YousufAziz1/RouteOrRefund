// Fetch ONE real LI.FI quote (Base USDC -> Arbitrum USDC, 100 USDC) and
// snapshot the exact JSON + fetch timestamp to evidence/quote-snapshot.json.
// Retries on 429 respecting retry-after. Never fabricates numbers.
import fs from 'node:fs';

const OUT = new URL('../evidence/quote-snapshot.json', import.meta.url).pathname;
const WALLET_FILE = '/home/hatch/workspace/route-or-refund-wallets.json';
let fromAddress = '0x0000000000000000000000000000000000000001';
try {
  const w = JSON.parse(fs.readFileSync(WALLET_FILE, 'utf8'));
  if (w.addresses?.executor) fromAddress = w.addresses.executor;
} catch {}

const params = new URLSearchParams({
  fromChain: '8453', // Base
  toChain: '42161', // Arbitrum
  fromToken: '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913', // USDC on Base
  toToken: '0xaf88d065e77c8cC2239327C5EDb3A432268e5831', // USDC on Arbitrum
  fromAmount: '100000000', // 100 USDC (6 decimals)
  fromAddress,
  integrator: 'route-or-refund',
});
const url = `https://li.quest/v1/quote?${params}`;

for (let attempt = 1; attempt <= 20; attempt++) {
  const fetchedAt = new Date().toISOString();
  let res;
  try {
    res = await fetch(url, { headers: { accept: 'application/json' }, signal: AbortSignal.timeout(60000) });
  } catch (err) {
    console.log('fetch error', String(err.cause?.code || err.message));
    await new Promise((r) => setTimeout(r, 30000));
    continue;
  }
  const text = await res.text();
  console.log(`attempt ${attempt} ${fetchedAt} HTTP ${res.status}`);
  if (res.ok) {
    const quote = JSON.parse(text);
    fs.writeFileSync(OUT, JSON.stringify({ fetched_at: fetchedAt, request_url: url, quote }, null, 2));
    const e = quote.estimate || {};
    console.log('SAVED', OUT);
    console.log(JSON.stringify({
      tool: quote.tool, toolDetails: quote.toolDetails?.name,
      fromAmount: e.fromAmount, toAmount: e.toAmount, toAmountMin: e.toAmountMin,
      fromAmountUSD: e.fromAmountUSD, toAmountUSD: e.toAmountUSD,
      executionDuration: e.executionDuration,
      gasCosts: e.gasCosts, feeCosts: e.feeCosts,
    }, null, 2));
    process.exit(0);
  }
  console.log(text.slice(0, 300));
  const retryAfter = Number(res.headers.get('retry-after') || 300);
  const waitS = Math.min(Math.max(retryAfter, 60), 2400);
  console.log(`waiting ${waitS}s`);
  await new Promise((r) => setTimeout(r, waitS * 1000));
}
console.error('quote fetch exhausted retries');
process.exit(1);
