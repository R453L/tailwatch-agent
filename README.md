# TailWatch Agent

**An autonomous risk guardian for Solana long tail tokens.** Give it a mint, a
watchlist, or a whole wallet. It observes CoinGecko onchain data and the Solana
chain itself, scores exit risk with a published rubric, explains every point
with its source, and only alerts you when a verdict changes.

Built for the Superteam x CoinGecko Long Tail hackathon (1 to 15 December
2026), **AI Agents track**, by Tofik Ahmed. Everything here was built during
the hackathon window.

![Scan result](screenshots/01_scan_result.png)
![Scout ranking](screenshots/02_scout_ranking.png)
![Watchlist alert](screenshots/03_watchlist_alert.png)

## The problem and the user

Long tail Solana tokens die quietly: liquidity drains, a mint authority stays
live, ten wallets end up holding most of the supply, and the holder finds out
when the exit is already gone. The user is a small holder, an airdrop farmer,
or a community manager sitting on bags they cannot watch all day. TailWatch
watches for them and answers one question with evidence: **can I still get
out, and what changed?**

## What the agent does on its own

1. **Observe.** CoinGecko onchain market data, token info and price for each
   mint, plus Solana RPC reads of the mint account, supply and largest
   holders.
2. **Score.** A transparent rubric (below). Scores and verdicts are
   TailWatch's own, not CoinGecko fields, and the UI says so.
3. **Explain.** A memo where every figure names its source. Each report
   carries a provenance list of the exact endpoints called.
4. **Alert.** Watchlist runs alert only when a verdict changes, so the agent
   does not spam. State persists between runs.
5. **Scout.** With no input at all, the agent pulls CoinGecko trending Solana
   pools, risk-scans each base token, and ranks them riskiest first.
6. **Wallet mode.** Reads every token account a Solana wallet owns onchain,
   values each holding with CoinGecko prices, and reports riskiest first with
   a per-holding exit estimate. Read only: no signing, no funds, ever.

## How CoinGecko API is used

CoinGecko data is the core of the product: without it there is no price,
reserve, volume, holder or GT Score input to score.

| Need | Endpoint |
|---|---|
| Token market data, reserve, volume, top pools | `/onchain/networks/solana/tokens/{address}?include=top_pools` |
| Name, GT Score, mint/freeze flags, holder count and distribution | `/onchain/networks/solana/tokens/{address}/info` |
| Live price, 24h change, volume, market cap by address | `/onchain/simple/networks/solana/token_price/{address}` |
| Trending Solana pools for scout mode | `/onchain/networks/solana/trending_pools` |
| SOL/USD for wallet valuation | `/simple/price?ids=solana` |

Three access modes, picked automatically in `tailwatch/clients.py`:

1. `COINGECKO_API_KEY` set (Analyst plan from the hackathon access form):
   `https://pro-api.coingecko.com/api/v3` with header `x-cg-pro-api-key`.
   This is the intended production mode: 500k calls, 500 RPM, exclusive
   onchain endpoints.
2. `COINGECKO_DEMO_API_KEY` set (free Demo plan, no card):
   `https://api.coingecko.com/api/v3` with header `x-cg-demo-api-key`.
3. No key: GeckoTerminal public endpoints (CoinGecko's onchain product, same
   paths without the `/onchain` prefix) plus keyless CoinGecko simple price,
   so a judge can run the demo with zero setup.

Market and onchain data by CoinGecko API, attributed in the UI, the CLI and
every report.

## How Solana is used

Solana is not decoration; it is the ground truth the agent cross-checks
CoinGecko against, via mainnet JSON RPC (`tailwatch/clients.py`, `SolanaRPC`):

- `getAccountInfo` on the mint: mint authority and freeze authority read
  directly from chain. A token cannot fake revoked authorities to TailWatch,
  and when RPC and aggregator data disagree, RPC wins in scoring.
- `getTokenSupply` and `getTokenLargestAccounts`: supply and onchain
  concentration of the largest accounts.
- `getTokenAccountsByOwner` (both SPL Token and Token-2022 programs) plus
  `getBalance`: full wallet holdings for wallet mode.
- `getSlot`: every memo stamps the Solana slot it was verified at.

No wallet connection, signing or transaction is required, by design: a risk
guardian should never need custody to tell you a bag is unsafe.

## The rubric (published, no black box)

Risk points, higher is riskier, capped at 100. Verdicts: 55+ AVOID / EXIT
FIRST, 35+ HIGH RISK, 18+ CAUTION, under 18 RELATIVELY HEALTHY FOR LONG TAIL.

- Reserve under $10k: +25. $10k to $50k: +15. $50k to $250k: +7.
- 24h volume under 5% of reserve (stale exit): +12. Over 300% of reserve
  (churn): +8.
- Mint authority live: +18. Freeze authority live: +14. (Issuer-controlled
  stablecoins such as USDC score +4 each instead, with the reason stated.)
- Top 10 holders over 70% of supply: +15. 55% to 70%: +8.
- Fewer than 500 holders: +8.
- GT Score under 40: +10. 40 to 65: +5.
- FDV over 20x reserve while reserve is under $1M: +10.
- Price moved over 40% in 24h: +6.

Exit estimate: constant-product approximation, quote side assumed to be half
of total reserve. The assumption is printed with every estimate. It is a
planning number, not a swap quote.

## Run it (zero installs, Python 3.9+ standard library only)

```bash
git clone <this repo>
cd longtail
cp .env.example .env   # optional: add COINGECKO_API_KEY for Analyst mode

python3 tailwatch.py demo                 # live scan: BONK, WIF, USDC, JUP
python3 tailwatch.py scout --limit 5      # discover trending pools, rank risk
python3 tailwatch.py scan <MINT> --position-usd 1000
python3 tailwatch.py wallet <WALLET_ADDRESS>
python3 tailwatch.py watch <MINT> --position-usd 1000
python3 tailwatch.py run --once           # one autonomous watchlist pass
python3 tailwatch.py run --interval-seconds 900   # loop, alert on change
python3 tailwatch.py serve --port 8765    # web UI at http://127.0.0.1:8765
python3 -m unittest discover -s tests     # unit tests
```

Add `--json` to scan, demo, scout or wallet for machine-readable reports with
full provenance, ready to pipe into Telegram, Discord or another agent.

## Architecture

```
tailwatch/
  clients.py   CoinGecko API client (Analyst / Demo / keyless) + Solana RPC
  agent.py     observe, score, explain, alert, remember; rubric; exit math
  cli.py       scan / demo / scout / watch / run / wallet / serve
  web.py       stdlib web UI, same agent, attribution on every card
tests/         scoring, parsing, exit math, concentration
samples/       real captured live runs (11 Dec 2026)
docs/          demo video script and shot list
```

## Honest limitations

- Public Solana RPC rate-limits `getTokenLargestAccounts`; when it does, the
  report says "partial data" and names the error instead of inventing a
  number. A private RPC via `SOLANA_RPC_URL` removes this.
- Top-10 holder share includes pool and exchange wallets, so thresholds are
  set high (55% / 70%) and the reason text says where the figure came from.
- The exit estimate is an approximation with stated assumptions, not a
  routed quote.
- Risk score is a triage tool, not financial advice and not a safety
  guarantee. A low score means no rubric flags fired, nothing more.

## Roadmap after the hackathon

Analyst-only endpoints (top holders history, wallet PnL, megafilter) for
holder-drain velocity alerts; Telegram and Discord alert delivery; scheduled
scout briefs for community managers; per-wallet exit plans across pools.

## License

MIT. Data by CoinGecko API; scores and verdicts are TailWatch's own.
