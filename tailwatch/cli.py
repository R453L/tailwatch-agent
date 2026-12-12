"""Command line entry: scan, watch, run (autonomous loop), wallet, serve."""
import argparse
import json
import sys
import time

from .agent import TailWatchAgent

# Well known Solana mints for the zero setup demo.
DEMO_TOKENS = {
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "WIF": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
    "USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
}


def _print_report(report):
    print(report["memo"])
    print(f"Sources: {len(report['provenance'])} calls "
          f"({report['coingecko_mode']} mode). "
          + "; ".join(f"{p['source']}: {p['endpoint']}"
                      for p in report["provenance"]))
    if report["errors"]:
        print("Partial data, errors:", *report["errors"], sep="\n  ")
    print(report["attribution"])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tailwatch", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("scan", help="risk-scan one Solana token mint")
    p.add_argument("mint")
    p.add_argument("--position-usd", type=float, default=None)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("demo", help="scan BONK, WIF, JUP and USDC live")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("watch", help="add a mint to the watchlist")
    p.add_argument("mint")
    p.add_argument("--position-usd", type=float, default=None)
    p.add_argument("--label", default=None)

    p = sub.add_parser("run", help="autonomous watchlist loop")
    p.add_argument("--interval-seconds", type=int, default=900)
    p.add_argument("--once", action="store_true")

    p = sub.add_parser("scout", help="discover trending pools and risk-rank them")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("wallet", help="scan every token a Solana wallet holds")
    p.add_argument("address")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("serve", help="local web UI")
    p.add_argument("--port", type=int, default=8765)

    args = parser.parse_args(argv)
    agent = TailWatchAgent()

    if args.cmd == "scan":
        report = agent.scan_token(args.mint, args.position_usd)
        print(json.dumps(report, indent=2) if args.json else "")
        if not args.json:
            _print_report(report)
    elif args.cmd == "demo":
        reports = [agent.scan_token(mint, position_usd=1000)
                   for mint in DEMO_TOKENS.values()]
        if args.json:
            print(json.dumps(reports, indent=2))
        else:
            for report in reports:
                _print_report(report)
                print("-" * 72)
    elif args.cmd == "watch":
        item = agent.watch(args.mint, args.position_usd, args.label)
        print(f"Watching {item['mint']} "
              f"(position ${item.get('position_usd') or 0:,.0f}). "
              f"Watchlist size: {len(agent.state['watchlist'])}")
    elif args.cmd == "run":
        while True:
            result = agent.scan_watchlist()
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            print(f"[{stamp}] scanned {len(result['reports'])} tokens, "
                  f"{len(result['new_alerts'])} new alerts")
            for alert in result["new_alerts"]:
                print(f"ALERT {alert['symbol']} {alert['from']} -> "
                      f"{alert['to']} (risk {alert['risk_score']}/100)")
                print(alert["memo"])
            if args.once:
                break
            time.sleep(args.interval_seconds)
    elif args.cmd == "scout":
        result = agent.scout_trending(args.limit)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print("Scouted CoinGecko trending Solana pools, riskiest first:")
            for report in result["reports"]:
                _print_report(report)
                print("-" * 72)
    elif args.cmd == "wallet":
        result = agent.scan_wallet(args.address)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"Wallet {result['wallet']}: {result['sol_balance']:.4f} SOL "
                  f"at ${result['sol_price_usd']}, "
                  f"{result['token_accounts_with_balance']} token balances, "
                  f"scanned {result['scanned']}, riskiest first.")
            for report in result["reports"]:
                _print_report(report)
                print("-" * 72)
    elif args.cmd == "serve":
        from .web import serve
        serve(args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
