"""Local web UI. Stdlib only, so a judge can run it with zero installs."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .agent import RUBRIC, TailWatchAgent
from .cli import DEMO_TOKENS

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TailWatch Agent: Solana long tail risk guardian</title>
<style>
 body{font-family:system-ui,sans-serif;background:#0b1020;color:#e8ecf8;margin:0}
 main{max-width:920px;margin:0 auto;padding:28px 18px 60px}
 h1{font-size:30px;margin:0 0 6px} .sub{color:#9fb0d8;margin:0 0 22px}
 .card{background:#141b33;border:1px solid #26325c;border-radius:14px;padding:18px;margin:14px 0}
 input{width:100%;box-sizing:border-box;padding:12px;border-radius:9px;border:1px solid #33437a;
  background:#0b1020;color:#fff;font-size:15px;margin:6px 0}
 button{background:#8be04e;color:#0b1020;border:0;border-radius:9px;padding:11px 18px;
  font-weight:700;cursor:pointer;margin:6px 6px 0 0}
 button.ghost{background:#26325c;color:#e8ecf8}
 .score{font-size:40px;font-weight:800} .verdict{font-weight:800;letter-spacing:.04em}
 .bad{color:#ff7a7a}.warn{color:#ffd166}.ok{color:#8be04e}
 pre{white-space:pre-wrap;background:#0b1020;border-radius:9px;padding:12px;line-height:1.5}
 small{color:#9fb0d8} li{margin:4px 0}
</style></head><body><main>
<h1>TailWatch Agent</h1>
<p class="sub">An autonomous risk guardian for Solana long tail tokens. It watches
your mints, checks CoinGecko onchain data and the Solana chain itself, and only
alerts when the verdict changes. Built for the Superteam x CoinGecko Long Tail
hackathon, AI Agents track.</p>

<div class="card">
 <label>Solana token mint address</label>
 <input id="mint" value="DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263">
 <label>Your position size in USD (optional, for the exit check)</label>
 <input id="pos" type="number" value="1000">
 <button onclick="scan()">Scan token</button>
 <button class="ghost" onclick="watch()">Add to watchlist</button>
 <button class="ghost" onclick="runOnce()">Run agent pass</button>
 <div id="demo"></div>
</div>

<div class="card">
 <label>Or scan a whole Solana wallet (read only, no signing)</label>
 <input id="wallet" placeholder="Wallet address">
 <button onclick="scanWallet()">Scan wallet holdings</button>
</div>

<div id="out"></div>

<div class="card"><h3>How it decides</h3>
<p><small>Risk score 0 to 100 from a published rubric. Scores and verdicts are
TailWatch's own, not CoinGecko fields. Market and onchain data by CoinGecko API.
Mint and freeze authority, supply and largest holders are read directly from
Solana mainnet RPC, so a token cannot fake its own safety.</small></p>
<ul id="rubric"></ul></div>

<script>
const $=id=>document.getElementById(id);
const cls=s=>s>=55?'bad':s>=18?'warn':'ok';
function show(r){
 const f=r.facts||{};
 return `<div class="card"><div class="score ${cls(r.risk_score)}">${r.risk_score}/100</div>
 <div class="verdict ${cls(r.risk_score)}">${r.verdict}</div>
 <p><b>${f.name||'Unknown'} (${f.symbol||'?'})</b> mint <small>${r.mint}</small></p>
 <pre>${r.memo}</pre>
 <small>Sources: ${r.provenance.map(p=>p.source+': '+p.endpoint).join(' | ')}</small>
 <p><small>${r.attribution}</small></p></div>`;
}
async function get(u){const r=await fetch(u);return r.json()}
async function scan(){$('out').innerHTML='<div class="card">Agent observing CoinGecko and Solana...</div>';
 const r=await get(`/api/scan?mint=${encodeURIComponent($('mint').value)}&position_usd=${$('pos').value}`);
 $('out').innerHTML=show(r)}
async function watch(){const r=await get(`/api/watch?mint=${encodeURIComponent($('mint').value)}&position_usd=${$('pos').value}`);
 $('out').innerHTML=`<div class="card">Watching ${r.mint}. Watchlist size ${r.size}. The agent alerts only when the verdict changes.</div>`}
async function runOnce(){$('out').innerHTML='<div class="card">Agent pass running...</div>';
 const r=await get('/api/run');
 $('out').innerHTML=`<div class="card"><b>${r.new_alerts.length} new alerts</b> from ${r.reports.length} watched tokens.</div>`
  +r.reports.map(show).join('')}
async function scanWallet(){$('out').innerHTML='<div class="card">Reading wallet on Solana, then scanning each holding...</div>';
 const r=await get(`/api/wallet?address=${encodeURIComponent($('wallet').value)}`);
 $('out').innerHTML=`<div class="card"><b>${r.sol_balance.toFixed(4)} SOL</b> at $${r.sol_price_usd},
  ${r.token_accounts_with_balance} token balances, scanned ${r.scanned}, riskiest first.</div>`
  +r.reports.map(show).join('')}
get('/api/meta').then(m=>{
 $('rubric').innerHTML=m.rubric.map(x=>`<li>+${x[1]} ${x[0]}</li>`).join('');
 $('demo').innerHTML='<small>Try: '+Object.entries(m.demo).map(([k,v])=>
  `<a href="#" style="color:#8be04e" onclick="document.getElementById('mint').value='${v}';scan();return false">${k}</a>`).join(' · ')+'</small>';
});
</script></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    agent = TailWatchAgent()

    def _send(self, body, content_type="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        q = parse_qs(parsed.query)
        try:
            if parsed.path == "/":
                self._send(PAGE, "text/html; charset=utf-8")
            elif parsed.path == "/api/meta":
                self._send(json.dumps({"rubric": RUBRIC, "demo": DEMO_TOKENS}))
            elif parsed.path == "/api/scan":
                pos = q.get("position_usd", [None])[0]
                report = self.agent.scan_token(
                    q["mint"][0], float(pos) if pos else None)
                self._send(json.dumps(report))
            elif parsed.path == "/api/watch":
                pos = q.get("position_usd", [None])[0]
                item = self.agent.watch(q["mint"][0],
                                        float(pos) if pos else None)
                self._send(json.dumps(
                    {"mint": item["mint"],
                     "size": len(self.agent.state["watchlist"])}))
            elif parsed.path == "/api/run":
                self._send(json.dumps(self.agent.scan_watchlist()))
            elif parsed.path == "/api/wallet":
                self._send(json.dumps(
                    self.agent.scan_wallet(q["address"][0])))
            else:
                self.send_response(404)
                self.end_headers()
        except Exception as e:  # surface, never fake a result
            self._send(json.dumps({"error": str(e)}))

    def log_message(self, *args):
        pass


def serve(port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"TailWatch Agent UI at http://127.0.0.1:{port} (Ctrl+C to stop)")
    server.serve_forever()
