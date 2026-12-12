"""Render screenshot cards and demo video frames from real captured runs.

Values below are copied from samples/demo_run.txt, samples/scout_run.txt and
samples/watch_run.txt (live runs, 11 Dec 2026). Nothing is invented.
"""
import textwrap

from PIL import Image, ImageDraw, ImageFont

BG = (11, 16, 32)
CARD = (20, 27, 51)
GREEN = (139, 224, 78)
AMBER = (255, 209, 102)
RED = (255, 122, 122)
TEXT = (232, 236, 248)
MUTED = (159, 176, 216)

F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(size, bold=False):
    return ImageFont.truetype(FB if bold else F, size)


def card(title, lines, path, accent=GREEN, size=(1280, 800)):
    img = Image.new("RGB", size, BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([40, 40, size[0] - 40, size[1] - 40], 24, fill=CARD)
    d.rectangle([40, 40, 52, size[1] - 40], fill=accent)
    d.text((90, 70), "TailWatch Agent", font=font(30, True), fill=TEXT)
    d.text((90, 112), title, font=font(24, True), fill=accent)
    y = 175
    for line, color, bold, fsize in lines:
        for wrapped in textwrap.wrap(line, width=88) or [""]:
            d.text((90, y), wrapped, font=font(fsize, bold), fill=color)
            y += fsize + 12
        y += 6
    d.text((90, size[1] - 95),
           "Market and onchain data by CoinGecko API. Risk scores are TailWatch's own.",
           font=font(19), fill=MUTED)
    img.save(path)
    return path


def main():
    card("Live scan: Bonk (BONK), risk 5/100, RELATIVELY HEALTHY", [
        ("Price $0.00000185, 24h change -3.50%, reserve $1,302,334, "
         "24h volume $407,778 (CoinGecko onchain).", TEXT, False, 24),
        ("Holders 1,015,527, top 10 hold 40.4%, GT Score 59/100 "
         "(CoinGecko token info).", TEXT, False, 24),
        ("Onchain mint check via Solana RPC at slot 480121429: mint authority "
         "revoked, freeze authority revoked.", GREEN, True, 24),
        ("+5 GT Score is 59/100, middling.", AMBER, False, 24),
        ("Exit check: a $1,000 position is 0.15% of the assumed quote side; "
         "estimated impact 0.15%, exit value about $998.", TEXT, False, 24),
        ("Every figure traces to an endpoint in the report provenance list.",
         MUTED, False, 22),
    ], "screenshots/01_scan_result.png")

    card("Scout mode: trending Solana pools, riskiest first", [
        ("Quantum Pepe (QEPE): CAUTION, risk 34/100. Reserve $33,218, "
         "volume 75.2x reserve, price -44.2% in 24h.", RED, True, 24),
        ("bob: CAUTION, risk 29/100. Reserve $16,730, price +664.8% in 24h, "
         "$1,000 exit impact about 10.68%.", AMBER, True, 24),
        ("TwoStrangers (TWO): CAUTION, risk 25/100. FDV 20x pool reserve.",
         AMBER, True, 24),
        ("The agent discovered these itself from CoinGecko trending pools. "
         "No input, no watchlist needed.", TEXT, False, 24),
        ("Authorities verified on Solana RPC for every token scanned.",
         GREEN, False, 24),
    ], "screenshots/02_scout_ranking.png", accent=AMBER)

    card("Watchlist loop: alert only when the verdict changes", [
        ("[2026-12-11 07:40:48] scanned 1 tokens, 1 new alerts", TEXT, False, 24),
        ("ALERT Bonk None -> RELATIVELY HEALTHY FOR LONG TAIL (risk 5/100)",
         GREEN, True, 24),
        ("Second pass, 9 seconds later: scanned 1 tokens, 0 new alerts.",
         TEXT, False, 24),
        ("State persists between runs, so the agent remembers yesterday's "
         "verdict and stays quiet until something actually changes.",
         MUTED, False, 22),
        ("Run it on a schedule: python3 tailwatch.py run --interval-seconds 900",
         TEXT, False, 22),
    ], "screenshots/03_watchlist_alert.png")

    frames = [
        ("The problem", [
            "Long tail Solana tokens die quietly.",
            "Liquidity drains. A mint authority stays live.",
            "Ten wallets end up holding most of the supply.",
            "You find out when the exit is already gone.",
        ], RED),
        ("TailWatch Agent", [
            "An autonomous risk guardian for Solana long tail tokens.",
            "Give it a mint, a watchlist, or a whole wallet.",
            "It answers one question with evidence:",
            "can I still get out, and what changed?",
        ], GREEN),
        ("Observe: CoinGecko API at the core", [
            "Token market data and top pools.",
            "Token info: GT Score, holders, security flags.",
            "Live onchain price and 24h change.",
            "Trending pools for scout mode. SOL price for wallets.",
        ], GREEN),
        ("Verify: Solana ground truth", [
            "Mint and freeze authority read from the mint account.",
            "Supply and largest holders from mainnet RPC.",
            "Wallet token accounts, both token programs.",
            "Every memo stamps the Solana slot it was verified at.",
        ], GREEN),
        ("Score, explain, alert", [
            "Published rubric, no black box. Bonk scores 5/100.",
            "A trending token with $16,730 reserve scores 29/100,",
            "and a $1,000 exit would cost about 10.68% in impact.",
            "Alerts fire only when a verdict changes.",
        ], AMBER),
        ("Run it yourself", [
            "Zero installs. Python standard library only.",
            "python3 tailwatch.py demo",
            "python3 tailwatch.py scout --limit 5",
            "python3 tailwatch.py serve --port 8765",
            "Data by CoinGecko API. Scores are TailWatch's own.",
        ], GREEN),
    ]
    for i, (title, lines, accent) in enumerate(frames, 1):
        card(title, [(line, TEXT, False, 30) for line in lines],
             f"docs/frame_{i:02d}.png", accent=accent, size=(1280, 720))
    print("media written")


if __name__ == "__main__":
    main()
