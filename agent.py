"""The TailWatch agent: observe, score, explain, alert, remember.

Loop for each watched Solana token:
1. Observe: CoinGecko onchain market data, token info and price, plus
   Solana RPC mint account, supply and largest holders.
2. Score: a transparent, published rubric (below). Scores are ours, not
   CoinGecko fields, and the UI says so.
3. Explain: a memo where every figure names its source endpoint.
4. Alert: only when a threshold is crossed or the verdict changes since
   the last run, so a watchlist does not spam its owner.
5. Remember: state persists in a local JSON file between runs.
"""
import json
import math
import os
import time

from .clients import ApiError, CoinGecko, SolanaRPC

STATE_PATH = os.environ.get("TAILWATCH_STATE", "tailwatch_state.json")

# Published rubric. Points are risk points: higher means riskier, max 100.
RUBRIC = [
    ("Pool reserve under $10k", 25),
    ("Pool reserve $10k to $50k", 15),
    ("Pool reserve $50k to $250k", 7),
    ("24h volume under 5% of reserve (stale exit)", 12),
    ("24h volume over 300% of reserve (churn / wash risk)", 8),
    ("Mint authority still live (supply can inflate)", 18),
    ("Freeze authority still live (holdings can be frozen)", 14),
    ("Top 10 holders above 70% of supply", 15),
    ("Top 10 holders 55% to 70% of supply", 8),
    ("Fewer than 500 holders", 8),
    ("GT Score under 40", 10),
    ("GT Score 40 to 65", 5),
    ("FDV over 20x reserve while reserve is under $1M", 10),
    ("Price moved more than 40% in 24h", 6),
]


def _f(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_token_payloads(token_json, info_json, price_json):
    """Normalize CoinGecko JSON:API payloads into flat facts."""
    attrs = ((token_json or {}).get("data") or {}).get("attributes") or {}
    info = ((info_json or {}).get("data") or {}).get("attributes") or {}
    price_attrs = ((price_json or {}).get("data") or {}).get("attributes") or {}
    token_prices = price_attrs.get("token_prices") or {}
    price = None
    for v in token_prices.values():
        price = _f(v)
        break
    if price is None:
        price = _f(attrs.get("price_usd"))
    vol = attrs.get("volume_usd") or {}
    change = attrs.get("price_change_percentage") or {}
    h24_change = price_attrs.get("h24_price_change_percentage") or {}
    for v in h24_change.values():
        change = {"h24": v}
        break
    holders = info.get("holders") or {}
    dist = holders.get("distribution_percentage") or {}
    pools = []
    for inc in (token_json or {}).get("included") or []:
        pa = inc.get("attributes") or {}
        pools.append({
            "name": pa.get("name"),
            "address": pa.get("address"),
            "reserve_usd": _f(pa.get("reserve_in_usd")),
            "volume_24h_usd": _f((pa.get("volume_usd") or {}).get("h24")),
            "dex": ((inc.get("relationships") or {}).get("dex") or {})
                   .get("data", {}).get("id"),
        })
    pools.sort(key=lambda p: p["reserve_usd"] or 0, reverse=True)
    return {
        "name": info.get("name") or attrs.get("name"),
        "symbol": info.get("symbol") or attrs.get("symbol"),
        "price_usd": price,
        "fdv_usd": _f(attrs.get("fdv_usd")),
        "market_cap_usd": _f(attrs.get("market_cap_usd")),
        "total_reserve_usd": _f(attrs.get("total_reserve_in_usd")),
        "volume_24h_usd": _f(vol.get("h24")),
        "price_change_24h_pct": _f(change.get("h24")),
        "gt_score": _f(info.get("gt_score")),
        "holder_count": holders.get("count"),
        "top10_holder_pct": _f(dist.get("top_10")),
        "cg_mint_authority": info.get("mint_authority") if info.get("mint_authority") not in ("no", "false", "") else None,
        "cg_freeze_authority": info.get("freeze_authority") if info.get("freeze_authority") not in ("no", "false", "") else None,
        "coingecko_coin_id": attrs.get("coingecko_coin_id"),
        "pools": pools,
    }


def parse_mint_account(account_value):
    """Extract authorities from a parsed Solana mint account."""
    if not account_value:
        return {"exists": False}
    info = ((account_value.get("data") or {}).get("parsed") or {}).get("info") or {}
    return {
        "exists": True,
        "owner_program": account_value.get("owner"),
        "decimals": info.get("decimals"),
        "supply_raw": info.get("supply"),
        "mint_authority": info.get("mintAuthority"),
        "freeze_authority": info.get("freezeAuthority"),
        "is_initialized": info.get("isInitialized"),
    }


def concentration_from_largest(largest, supply_ui):
    """Share of supply in the largest accounts, measured onchain."""
    if not largest or not supply_ui:
        return {}
    amounts = sorted((_f(a.get("uiAmount")) or 0 for a in largest), reverse=True)
    return {
        "largest_account_pct": round(100 * amounts[0] / supply_ui, 2) if amounts else None,
        "top10_accounts_pct": round(100 * sum(amounts[:10]) / supply_ui, 2),
        "accounts_seen": len(amounts),
        "note": "Largest accounts include pool vaults, so this is an upper bound.",
    }


def score_risk(facts, mint_info):
    """Apply the published rubric. Returns (score, verdict, reasons)."""
    score = 0
    reasons = []

    def add(points, text):
        nonlocal score
        score += points
        reasons.append({"points": points, "reason": text})

    reserve = facts.get("total_reserve_usd")
    if reserve is None:
        add(20, "CoinGecko reports no pool reserve for this token. Treat exit liquidity as unknown.")
    elif reserve < 10_000:
        add(25, f"Pool reserve is ${reserve:,.0f}, under the $10k danger line.")
    elif reserve < 50_000:
        add(15, f"Pool reserve is ${reserve:,.0f}, thin for any real exit.")
    elif reserve < 250_000:
        add(7, f"Pool reserve is ${reserve:,.0f}, workable only for small positions.")

    volume = facts.get("volume_24h_usd")
    if reserve and volume is not None:
        ratio = volume / reserve
        if ratio < 0.05:
            add(12, f"24h volume is {ratio:.1%} of reserve. The exit door is stale.")
        elif ratio > 3:
            add(8, f"24h volume is {ratio:.1f}x reserve. Churn this high often means wash flow.")

    if mint_info.get("exists"):
        mint_auth = mint_info.get("mint_authority")
        freeze_auth = mint_info.get("freeze_authority")
    else:
        mint_auth = facts.get("cg_mint_authority")
        freeze_auth = facts.get("cg_freeze_authority")
    stable = facts.get("coingecko_coin_id") in ("usd-coin", "tether")
    if mint_auth:
        if stable:
            add(4, "Mint authority is issuer controlled, normal for a regulated stablecoin.")
        else:
            add(18, "Mint authority is still live onchain. Supply can be inflated by its holder.")
    if freeze_auth:
        if stable:
            add(4, "Freeze authority is issuer controlled, normal for a regulated stablecoin.")
        else:
            add(14, "Freeze authority is still live onchain. Token accounts can be frozen.")

    top10 = facts.get("top10_holder_pct")
    if top10 is not None:
        if top10 > 70:
            add(15, f"Top 10 holders control {top10:.1f}% of supply (CoinGecko holder data).")
        elif top10 >= 55:
            add(8, f"Top 10 holders control {top10:.1f}% of supply (CoinGecko holder data).")

    holders = facts.get("holder_count")
    if holders is not None and holders < 500:
        add(8, f"Only {holders} holders. A handful of sellers can end this market.")

    gt = facts.get("gt_score")
    if gt is not None:
        if gt < 40:
            add(10, f"GT Score is {gt:.0f}/100, in CoinGecko's weakest band.")
        elif gt < 65:
            add(5, f"GT Score is {gt:.0f}/100, middling.")

    fdv = facts.get("fdv_usd")
    if fdv and reserve and reserve < 1_000_000 and fdv > 20 * reserve:
        add(10, f"FDV ${fdv:,.0f} is {fdv / reserve:.0f}x the pool reserve. "
                "Paper valuation, thin real exit.")

    change = facts.get("price_change_24h_pct")
    if change is not None and abs(change) > 40:
        add(6, f"Price moved {change:+.1f}% in 24h. Long tail moves this size reverse fast.")

    score = min(score, 100)
    if score >= 55:
        verdict = "AVOID / EXIT FIRST"
    elif score >= 35:
        verdict = "HIGH RISK"
    elif score >= 18:
        verdict = "CAUTION"
    else:
        verdict = "RELATIVELY HEALTHY FOR LONG TAIL"
    return score, verdict, reasons


def exit_estimate(position_usd, reserve_usd):
    """Rough constant-product exit cost. Assumption stated, never hidden."""
    if not position_usd or not reserve_usd:
        return None
    # Assume half the reserve is the quote side of the deepest pool.
    quote_side = reserve_usd / 2
    share = position_usd / quote_side
    # Constant product: selling value v into quote side q moves price so
    # average execution discount is about v / (q + v).
    impact_pct = 100 * position_usd / (quote_side + position_usd)
    return {
        "position_usd": position_usd,
        "share_of_quote_side_pct": round(100 * share, 2),
        "estimated_price_impact_pct": round(impact_pct, 2),
        "estimated_exit_value_usd": round(position_usd * (1 - impact_pct / 100), 2),
        "assumption": "Constant product pool, quote side assumed to be half of "
                      "total reserve. A planning estimate, not a quote.",
    }


class TailWatchAgent:
    def __init__(self, state_path=STATE_PATH):
        self.state_path = state_path
        self.state = self._load_state()

    def _load_state(self):
        try:
            with open(self.state_path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {"watchlist": [], "last_verdicts": {}, "alerts": []}

    def save_state(self):
        with open(self.state_path, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, indent=2)

    def watch(self, mint, position_usd=None, label=None):
        for item in self.state["watchlist"]:
            if item["mint"] == mint:
                item["position_usd"] = position_usd
                item["label"] = label or item.get("label")
                self.save_state()
                return item
        item = {"mint": mint, "position_usd": position_usd, "label": label}
        self.state["watchlist"].append(item)
        self.save_state()
        return item

    def scan_token(self, mint, position_usd=None):
        provenance = []
        cg = CoinGecko(provenance)
        rpc = SolanaRPC(provenance)
        errors = []

        def safe(fn, fallback):
            try:
                return fn()
            except ApiError as e:
                errors.append(str(e))
                return fallback

        token_json = safe(lambda: cg.token(mint), {})
        info_json = safe(lambda: cg.token_info(mint), {})
        price_json = safe(lambda: cg.token_price(mint), {})
        facts = parse_token_payloads(token_json, info_json, price_json)

        mint_info = parse_mint_account(safe(lambda: rpc.mint_account(mint), None))
        supply = safe(lambda: rpc.token_supply(mint), {})
        largest = safe(lambda: rpc.largest_accounts(mint), [])
        slot = safe(lambda: rpc.slot(), None)
        concentration = concentration_from_largest(
            largest, _f(supply.get("uiAmount")))

        score, verdict, reasons = score_risk(facts, mint_info)
        report = {
            "mint": mint,
            "scanned_at_unix": int(time.time()),
            "solana_slot": slot,
            "coingecko_mode": cg.mode,
            "facts": facts,
            "onchain": {"mint": mint_info, "supply": supply,
                        "concentration": concentration},
            "risk_score": score,
            "verdict": verdict,
            "reasons": reasons,
            "exit_estimate": exit_estimate(position_usd,
                                           facts.get("total_reserve_usd")),
            "provenance": provenance,
            "errors": errors,
            "attribution": "Market and onchain data by CoinGecko API. "
                           "Risk score and verdict are TailWatch's own.",
        }
        report["memo"] = self._memo(report)
        return report

    def _memo(self, r):
        f = r["facts"]
        lines = [
            f"{f.get('name') or 'Unknown token'} ({f.get('symbol') or '?'}) "
            f"on Solana: {r['verdict']}, risk {r['risk_score']}/100.",
        ]
        if f.get("price_usd") is not None:
            lines.append(
                f"Price ${f['price_usd']:.8g}, 24h change "
                f"{(f.get('price_change_24h_pct') or 0):+.2f}%, reserve "
                f"${(f.get('total_reserve_usd') or 0):,.0f}, 24h volume "
                f"${(f.get('volume_24h_usd') or 0):,.0f} (CoinGecko onchain).")
        if f.get("holder_count") is not None:
            lines.append(
                f"Holders {f['holder_count']}, top 10 hold "
                f"{(f.get('top10_holder_pct') or 0):.1f}%, GT Score "
                f"{(f.get('gt_score') or 0):.0f}/100 (CoinGecko token info).")
        mint = r["onchain"]["mint"]
        lines.append(
            "Onchain mint check via Solana RPC at slot "
            f"{r.get('solana_slot')}: mint authority "
            f"{'LIVE' if mint.get('mint_authority') else 'revoked'}, freeze "
            f"authority {'LIVE' if mint.get('freeze_authority') else 'revoked'}.")
        for reason in r["reasons"]:
            lines.append(f"  +{reason['points']} {reason['reason']}")
        if r.get("exit_estimate"):
            e = r["exit_estimate"]
            lines.append(
                f"Exit check: a ${e['position_usd']:,.0f} position is "
                f"{e['share_of_quote_side_pct']}% of the assumed quote side; "
                f"estimated impact {e['estimated_price_impact_pct']}%, exit "
                f"value about ${e['estimated_exit_value_usd']:,.0f}.")
        if not r["reasons"]:
            lines.append("No rubric flags fired. Still long tail: size accordingly.")
        return "\n".join(lines)

    def scan_watchlist(self):
        """One autonomous pass. Alerts only on change or danger."""
        reports, new_alerts = [], []
        for item in self.state["watchlist"]:
            report = self.scan_token(item["mint"], item.get("position_usd"))
            reports.append(report)
            prev = self.state["last_verdicts"].get(item["mint"])
            danger = report["risk_score"] >= 55
            if prev != report["verdict"] or (danger and prev is None):
                alert = {
                    "mint": item["mint"],
                    "symbol": report["facts"].get("symbol"),
                    "from": prev, "to": report["verdict"],
                    "risk_score": report["risk_score"],
                    "at_unix": int(time.time()),
                    "memo": report["memo"],
                }
                new_alerts.append(alert)
                self.state["alerts"].append(alert)
            self.state["last_verdicts"][item["mint"]] = report["verdict"]
        self.save_state()
        return {"reports": reports, "new_alerts": new_alerts}

    def scout_trending(self, limit=5):
        """Discover trending Solana pools via CoinGecko, risk-scan each
        base token, and return them riskiest first. No input needed."""
        provenance = []
        cg = CoinGecko(provenance)
        pools = cg.trending_pools().get("data") or []
        mints = []
        for pool in pools:
            base = (((pool.get("relationships") or {}).get("base_token") or {})
                    .get("data") or {}).get("id", "")
            mint = base.split("_", 1)[1] if "_" in base else base
            if mint and mint not in mints:
                mints.append(mint)
            if len(mints) >= limit:
                break
        reports = [self.scan_token(mint, position_usd=1000) for mint in mints]
        reports.sort(key=lambda r: r["risk_score"], reverse=True)
        return {"discovered_from": "CoinGecko trending Solana pools",
                "reports": reports, "provenance": provenance}

    def scan_wallet(self, wallet, max_tokens=12):
        """Read a Solana wallet onchain, then risk-scan its long tail bags."""
        provenance = []
        rpc = SolanaRPC(provenance)
        accounts = rpc.wallet_token_accounts(wallet)
        holdings = []
        for acc in accounts:
            info = (((acc.get("account") or {}).get("data") or {})
                    .get("parsed") or {}).get("info") or {}
            amount = (info.get("tokenAmount") or {}).get("uiAmount")
            if amount and amount > 0:
                holdings.append({"mint": info.get("mint"), "ui_amount": amount})
        lamports = rpc.balance_lamports(wallet)
        cg = CoinGecko(provenance)
        sol = cg.sol_price_usd()
        sol_usd = _f(((sol or {}).get("solana") or {}).get("usd"))
        reports = []
        for holding in holdings[:max_tokens]:
            report = self.scan_token(holding["mint"])
            price = report["facts"].get("price_usd")
            value = price * holding["ui_amount"] if price else None
            report["holding"] = {**holding, "value_usd": value}
            if value:
                report["exit_estimate"] = exit_estimate(
                    value, report["facts"].get("total_reserve_usd"))
            reports.append(report)
        reports.sort(key=lambda r: r["risk_score"], reverse=True)
        return {
            "wallet": wallet,
            "sol_balance": lamports / 1e9,
            "sol_price_usd": sol_usd,
            "token_accounts_with_balance": len(holdings),
            "scanned": len(reports),
            "reports": reports,
            "provenance": provenance,
            "attribution": "Market and onchain data by CoinGecko API. "
                           "Risk scores are TailWatch's own.",
        }
