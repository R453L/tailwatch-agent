"""Data clients: CoinGecko API (core) and Solana JSON RPC (onchain truth).

CoinGecko modes, picked automatically:
1. Analyst / paid key in COINGECKO_API_KEY: pro-api.coingecko.com, header
   x-cg-pro-api-key, onchain paths under /onchain/...
2. Free Demo key in COINGECKO_DEMO_API_KEY: api.coingecko.com, header
   x-cg-demo-api-key.
3. No key: GeckoTerminal public API (CoinGecko's onchain product, same
   /networks/... paths without the /onchain prefix) plus keyless CoinGecko
   simple price. This keeps the demo runnable for judges with no key, and
   the Analyst key simply raises limits and unlocks exclusive endpoints.

Every call is logged into a provenance list so each number in a memo can be
traced to the exact endpoint that produced it.
"""
import json
import os
import time
import urllib.error
import urllib.request

UA = {"User-Agent": "TailWatch-Agent/1.0 (Superteam x CoinGecko Long Tail hackathon)"}


class ApiError(RuntimeError):
    pass


def _get_json(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise ApiError(f"HTTP {e.code} for {url}: {body}") from e
    except Exception as e:  # network, DNS, timeout
        raise ApiError(f"request failed for {url}: {e}") from e


class CoinGecko:
    """CoinGecko market + onchain data. This is the core data layer."""

    def __init__(self, provenance=None):
        self.provenance = provenance if provenance is not None else []
        self.pro_key = os.environ.get("COINGECKO_API_KEY", "").strip()
        self.demo_key = os.environ.get("COINGECKO_DEMO_API_KEY", "").strip()
        if self.pro_key:
            self.mode = "analyst"
            self.base = "https://pro-api.coingecko.com/api/v3"
            self.headers = {"x-cg-pro-api-key": self.pro_key}
            self.onchain_prefix = "/onchain"
        elif self.demo_key:
            self.mode = "demo"
            self.base = "https://api.coingecko.com/api/v3"
            self.headers = {"x-cg-demo-api-key": self.demo_key}
            self.onchain_prefix = "/onchain"
        else:
            self.mode = "keyless-geckoterminal"
            self.base = "https://api.geckoterminal.com/api/v2"
            self.headers = {"Accept": "application/json;version=20230302"}
            self.onchain_prefix = ""

    def _call(self, label, path):
        url = self.base + path
        started = time.time()
        data = _get_json(url, self.headers)
        self.provenance.append({
            "source": "CoinGecko API" if self.mode != "keyless-geckoterminal"
                      else "GeckoTerminal API (CoinGecko onchain)",
            "label": label,
            "endpoint": path,
            "mode": self.mode,
            "fetched_at_unix": int(started),
        })
        return data

    def token(self, mint):
        """Market data + top pools for a Solana token address."""
        return self._call("token market data and top pools",
                          f"{self.onchain_prefix}/networks/solana/tokens/{mint}?include=top_pools")

    def token_info(self, mint):
        """Name, GT Score, mint/freeze authority, holder distribution."""
        return self._call("token info, security flags, holders",
                          f"{self.onchain_prefix}/networks/solana/tokens/{mint}/info")

    def token_price(self, mint):
        """Live onchain price and 24h change by address."""
        path = (f"{self.onchain_prefix}/simple/networks/solana/token_price/{mint}"
                "?include_24hr_price_change=true&include_24hr_vol=true"
                "&include_market_cap=true")
        return self._call("onchain token price", path)

    def trending_pools(self):
        return self._call("trending Solana pools",
                          f"{self.onchain_prefix}/networks/solana/trending_pools")

    def sol_price_usd(self):
        """SOL/USD from CoinGecko simple price (keyless route when no key)."""
        if self.mode == "keyless-geckoterminal":
            url = ("https://api.coingecko.com/api/v3/simple/price"
                   "?ids=solana&vs_currencies=usd&include_24hr_change=true")
            data = _get_json(url)
            self.provenance.append({
                "source": "CoinGecko API", "label": "SOL price",
                "endpoint": "/simple/price?ids=solana", "mode": "keyless",
                "fetched_at_unix": int(time.time()),
            })
            return data
        return self._call("SOL price",
                          "/simple/price?ids=solana&vs_currencies=usd&include_24hr_change=true")


class SolanaRPC:
    """Direct Solana mainnet reads. No wallet, no signing, no funds."""

    def __init__(self, provenance=None):
        self.provenance = provenance if provenance is not None else []
        self.url = os.environ.get("SOLANA_RPC_URL",
                                  "https://api.mainnet-beta.solana.com")

    def _rpc(self, method, params):
        payload = json.dumps({"jsonrpc": "2.0", "id": 1,
                              "method": method, "params": params}).encode()
        req = urllib.request.Request(
            self.url, data=payload,
            headers={**UA, "Content-Type": "application/json"})
        out = None
        urls = [self.url, "https://solana-rpc.publicnode.com"]
        for attempt in range(2):
            try:
                if attempt == 1:
                    req = urllib.request.Request(
                        urls[1], data=payload,
                        headers={**UA, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=25) as resp:
                    out = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 308) and attempt < 1:
                    time.sleep(1)
                    continue
                raise ApiError(f"Solana RPC {method} failed: {e}") from e
            except Exception as e:
                raise ApiError(f"Solana RPC {method} failed: {e}") from e
        if "error" in out:
            raise ApiError(f"Solana RPC {method} error: {out['error']}")
        self.provenance.append({
            "source": "Solana mainnet RPC", "label": method,
            "endpoint": method, "mode": "json-rpc",
            "fetched_at_unix": int(time.time()),
        })
        return out.get("result")

    def slot(self):
        return self._rpc("getSlot", [])

    def mint_account(self, mint):
        """Parsed mint account: authorities, decimals, supply, program."""
        res = self._rpc("getAccountInfo",
                        [mint, {"encoding": "jsonParsed"}])
        return (res or {}).get("value")

    def token_supply(self, mint):
        res = self._rpc("getTokenSupply", [mint])
        return (res or {}).get("value") or {}

    def largest_accounts(self, mint):
        """20 largest token accounts, for concentration measured onchain."""
        res = self._rpc("getTokenLargestAccounts", [mint])
        return (res or {}).get("value") or []

    def wallet_token_accounts(self, wallet):
        """All SPL token accounts owned by a wallet (both token programs)."""
        accounts = []
        for program in ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                        "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"):
            res = self._rpc("getTokenAccountsByOwner",
                            [wallet, {"programId": program},
                             {"encoding": "jsonParsed"}])
            accounts.extend((res or {}).get("value") or [])
        return accounts

    def balance_lamports(self, wallet):
        res = self._rpc("getBalance", [wallet])
        return (res or {}).get("value", 0)
