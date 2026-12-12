# Demo video script and shot list (max 3 minutes)

Recorded version: `tailwatch_demo.mp4` in this folder, 2 minutes 12 seconds,
captioned slides built from real captured runs. For the final submission,
re-record with screen capture and voiceover using this exact script; it is
stronger with a human voice. Upload to YouTube, Loom or X, viewable by
anyone with the link.

## Shot list with voiceover

**0:00 to 0:20, problem.** Screen: terminal, a long tail token chart or the
scout output. Say: "Long tail Solana tokens die quietly. Liquidity drains, a
mint authority stays live, ten wallets end up holding most of the supply,
and you find out when the exit is already gone."

**0:20 to 0:40, product.** Screen: web UI home. Say: "TailWatch is an
autonomous risk guardian. Give it a mint, a watchlist, or a whole wallet. It
answers one question with evidence: can I still get out, and what changed?"

**0:40 to 1:20, live scan.** Screen: run `python3 tailwatch.py demo`, then
scan one trending mint with `--position-usd 1000`. Say: "CoinGecko API is
the core: onchain market data, token info with GT Score and holder
distribution, live price, trending pools. Every figure in the memo names
its source, and the report carries the exact endpoints called."

**1:20 to 1:50, Solana verification.** Screen: memo lines showing slot and
authorities. Say: "Then it cross-checks Solana itself. Mint and freeze
authority come from the mint account on mainnet RPC, so a token cannot fake
revoked authorities. Wallet mode reads every token account onchain, both
token programs, read only, no signing ever."

**1:50 to 2:30, agent behaviour.** Screen: `scout --limit 5`, then `watch`
and two `run --once` passes. Say: "Scout mode needs no input: it discovers
trending Solana pools and ranks them riskiest first. The watchlist loop
alerts only when a verdict changes, then stays quiet. The rubric is
published in the README, no black box."

**2:30 to 2:50, close.** Screen: README run commands. Say: "Zero installs,
Python standard library only. Judges can run the demo in one command.
TailWatch: know if you can still get out, before the door closes."

## Recording checklist

- Terminal font large, dark background, no API key visible anywhere.
- Show real live output, never a mock. If an endpoint rate-limits, the
  partial data line is honest and can stay in.
- Keep under 3:00. Add subtitles; the script above is the subtitle text.
- End card: repo URL, "Data by CoinGecko API. Scores are TailWatch's own."
