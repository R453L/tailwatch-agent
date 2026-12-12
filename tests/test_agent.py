import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tailwatch.agent import (concentration_from_largest, exit_estimate,
                             parse_mint_account, parse_token_payloads,
                             score_risk)


class TestScoring(unittest.TestCase):
    def test_thin_risky_token_scores_high(self):
        facts = {"total_reserve_usd": 4000, "volume_24h_usd": 100,
                 "top10_holder_pct": 78, "holder_count": 120,
                 "gt_score": 22, "fdv_usd": 900000,
                 "price_change_24h_pct": 65}
        mint = {"mint_authority": "SomeKey", "freeze_authority": "SomeKey"}
        score, verdict, reasons = score_risk(facts, mint)
        self.assertGreaterEqual(score, 55)
        self.assertEqual(verdict, "AVOID / EXIT FIRST")
        self.assertTrue(reasons)

    def test_healthy_token_scores_low(self):
        facts = {"total_reserve_usd": 5_000_000, "volume_24h_usd": 800_000,
                 "top10_holder_pct": 18, "holder_count": 900000,
                 "gt_score": 92, "fdv_usd": 900_000_000,
                 "price_change_24h_pct": 3}
        # FDV is 180x reserve here, so one flag fires by design.
        score, verdict, _ = score_risk(facts, {"mint_authority": None,
                                               "freeze_authority": None})
        self.assertLess(score, 18)

    def test_exit_estimate_math(self):
        est = exit_estimate(1000, 20000)
        self.assertEqual(est["share_of_quote_side_pct"], 10.0)
        self.assertAlmostEqual(est["estimated_price_impact_pct"], 9.09, places=2)

    def test_parse_payloads(self):
        token = {"data": {"attributes": {
            "name": "Test", "symbol": "TST", "price_usd": "0.5",
            "total_reserve_in_usd": "12345", "volume_usd": {"h24": "999"},
            "price_change_percentage": {"h24": "4.2"}}},
            "included": [{"attributes": {"name": "TST / SOL",
                                         "reserve_in_usd": "10000",
                                         "volume_usd": {"h24": "500"}},
                          "relationships": {"dex": {"data": {"id": "raydium"}}}}]}
        info = {"data": {"attributes": {
            "gt_score": 55, "holders": {"count": 321,
            "distribution_percentage": {"top_10": "44.5"}}}}}
        facts = parse_token_payloads(token, info, {})
        self.assertEqual(facts["symbol"], "TST")
        self.assertEqual(facts["holder_count"], 321)
        self.assertEqual(facts["pools"][0]["dex"], "raydium")

    def test_mint_and_concentration(self):
        account = {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                   "data": {"parsed": {"info": {
                       "decimals": 6, "supply": "1000000",
                       "mintAuthority": None, "freezeAuthority": "Key",
                       "isInitialized": True}}}}
        mint = parse_mint_account(account)
        self.assertIsNone(mint["mint_authority"])
        self.assertEqual(mint["freeze_authority"], "Key")
        conc = concentration_from_largest(
            [{"uiAmount": 50}, {"uiAmount": 25}], 100)
        self.assertEqual(conc["largest_account_pct"], 50.0)
        self.assertEqual(conc["top10_accounts_pct"], 75.0)


if __name__ == "__main__":
    unittest.main()
