"""P2 可选工具：基于 JSONL 事件日志的纯标准库本地可视化回放与实时监控页。

用法：
    python tools/visualize.py --root results --port 8765
"""
import argparse
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

LOG_FILES = ("sender.jsonl", "channel.jsonl", "receiver.jsonl")

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>弱网可靠文件传输 · JSONL 回放与实时监控</title>
<style>
  :root { --bg:#f4f7fb; --card:#fff; --ink:#0f172a; --muted:#64748b; --line:#e2e8f0; --teal:#0f766e; --copper:#c2410c; --blue:#2868a9; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:"Microsoft YaHei",system-ui,sans-serif; background:var(--bg); color:var(--ink); }
  header { background:#0f172a; color:#fff; padding:12px 20px; display:flex; align-items:center; justify-content:space-between; }
  header h1 { margin:0; font-size:17px; }
  main { max-width:1180px; margin:16px auto; padding:0 16px; display:grid; gap:12px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
  .controls { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
  select, button, input[type=range] { font:inherit; }
  select { padding:5px 8px; border:1px solid var(--line); border-radius:6px; max-width:440px; }
  button { padding:5px 12px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; }
  button.primary { background:var(--teal); color:#fff; border-color:var(--teal); }
  .metrics { display:grid; grid-template-columns:repeat(auto-fit, minmax(140px,1fr)); gap:8px; }
  .metric { background:#f8fafc; border:1px solid var(--line); border-radius:8px; padding:8px 10px; }
  .metric .k { font-size:12px; color:var(--muted); }
  .metric .v { font-size:18px; font-weight:700; margin-top:2px; }
  canvas { width:100%; display:block; border:1px solid var(--line); border-radius:8px; background:#fff; }
  .logbox { max-height:240px; overflow:auto; font-family:Consolas,monospace; font-size:12px; line-height:1.5; border-top:1px solid var(--line); margin-top:8px; padding-top:6px; }
  .ev { padding:2px 6px; border-radius:4px; }
  .ev.active { background:#ccf7ef; font-weight:600; }
  .ev.drop,.ev.corrupt,.ev.invalid_ack,.ev.reject { color:var(--copper); }
  .ev.ack,.ev.complete,.ev.write { color:var(--teal); }
</style>
</head>
<body>
<header>
  <h1>弱网可靠文件传输 · JSONL 回放与实时监控</h1>
  <span id="status" style="font-size:12px;color:#94a3b8;">就绪</span>
</header>
<main>
  <div class="card controls">
    <label>轮次目录：</label>
    <select id="runSelect"></select>
    <button id="refreshBtn">刷新列表</button>
    <button id="playBtn" class="primary">播放</button>
    <button id="stepBtn">单步</button>
    <button id="resetBtn">重置</button>
    <label>倍速：</label>
    <select id="speedSelect">
      <option value="1">1×</option>
      <option value="2">2×</option>
      <option value="5" selected>5×</option>
      <option value="10">10×</option>
    </select>
    <label><input type="checkbox" id="liveChk"> 实时轮询 (500ms)</label>
    <input type="range" id="scrubber" min="0" max="0" value="0" style="flex:1;min-width:140px;">
    <span id="cursorText" style="font-size:12px;color:#64748b;">0 / 0</span>
  </div>
  <div class="card metrics" id="metrics"></div>
  <div class="card">
    <div style="font-size:13px;font-weight:700;margin-bottom:6px;">三端报文时序泳道（发送端 ⇄ 弱网代理 ⇄ 接收端）</div>
    <canvas id="laneCanvas" width="1100" height="240"></canvas>
  </div>
  <div class="card">
    <div style="font-size:13px;font-weight:700;margin-bottom:6px;">逐块 RTT / RTO 曲线（空心圆点=无歧义首传 RTT，实线=RTO）</div>
    <canvas id="rttCanvas" width="1100" height="210"></canvas>
  </div>
  <div class="card">
    <div style="font-size:13px;font-weight:700;">合并事件明细</div>
    <div class="logbox" id="logBox"></div>
  </div>
</main>
<script>
let events = [], series = [], idx = 0, playing = false, timer = null, liveTimer = null;
const el = id => document.getElementById(id);
const KIND = {1:'START',2:'DATA',3:'ACK',4:'FIN'};

async function fetchRuns() {
  const res = await fetch('/api/runs');
  const data = await res.json();
  const sel = el('runSelect');
  const prev = sel.value;
  sel.innerHTML = '';
  for (const r of data.runs) {
    const opt = document.createElement('option');
    opt.value = r.path;
    opt.textContent = r.path + (r.logs.length ? ` [${r.logs.join(',')}]` : '');
    sel.appendChild(opt);
  }
  if (prev && [...sel.options].some(o => o.value === prev)) sel.value = prev;
  if (sel.value) await loadRun(sel.value);
}

async function loadRun(runPath) {
  const res = await fetch('/api/events?run=' + encodeURIComponent(runPath));
  const data = await res.json();
  events = data.events || [];
  series = data.rtt_rto_series || [];
  el('scrubber').max = Math.max(0, events.length - 1);
  if (el('liveChk').checked) idx = Math.max(0, events.length - 1);
  else if (idx >= events.length) idx = 0;
  renderMetrics(data.summary || {});
  renderLogs();
  renderLanes();
  renderRtt();
  el('status').textContent = `已加载 ${events.length} 条事件`;
}

function renderMetrics(s) {
  const items = [
    ['总事件数', events.length],
    ['发送/重传', `${s.send || 0} / ${s.timeout || 0}`],
    ['丢包/损坏', `${s.drop || 0} / ${s.corrupt || 0}`],
    ['写盘/去重', `${s.write || 0} / ${s.duplicate || 0}`],
    ['无效/过时ACK', `${s.invalid_ack || 0} / ${s.stale_ack || 0}`],
    ['乱序转发', s.reordered || 0],
  ];
  el('metrics').innerHTML = items.map(([k,v]) => `<div class="metric"><div class="k">${k}</div><div class="v">${v}</div></div>`).join('');
}

function renderLogs() {
  const box = el('logBox');
  const start = Math.max(0, idx - 30), end = Math.min(events.length, start + 80);
  box.innerHTML = '';
  for (let i = start; i < end; i++) {
    const e = events[i];
    const div = document.createElement('div');
    div.className = 'ev ' + e.event + (i === idx ? ' active' : '');
    const k = e.kind ? (KIND[e.kind] || e.kind) : '';
    div.textContent = `+${e.t_ms.toFixed(1)}ms [${e.source}] ${e.event} blk=${e.block ?? '-'} ${k} ${JSON.stringify(e.details)}`;
    box.appendChild(div);
  }
  el('scrubber').value = idx;
  el('cursorText').textContent = events.length ? `${idx + 1} / ${events.length}` : '0 / 0';
}

function renderLanes() {
  const c = el('laneCanvas'), ctx = c.getContext('2d');
  ctx.clearRect(0, 0, c.width, c.height);
  const xs = {sender:180, channel:550, receiver:920};
  const labels = {sender:'发送端 (sender)', channel:'弱网代理 (channel)', receiver:'接收端 (receiver)'};
  ctx.font = 'bold 14px Microsoft YaHei'; ctx.textAlign = 'center';
  for (const [k, x] of Object.entries(xs)) {
    ctx.strokeStyle = '#cbd5e1'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(x, 36); ctx.lineTo(x, 224); ctx.stroke();
    ctx.fillStyle = '#0f172a'; ctx.fillText(labels[k], x, 24);
  }
  const win = events.slice(Math.max(0, idx - 11), idx + 1);
  win.forEach((e, i) => {
    const y = 48 + i * 15;
    let x1 = xs[e.source] || 550, x2 = x1, color = '#475569';
    if (e.event === 'send') { x1 = xs.sender; x2 = xs.channel; color = '#2868a9'; }
    else if (e.event === 'drop' || e.event === 'corrupt') { x1 = xs.channel; x2 = xs.channel; color = '#c2410c'; }
    else if (e.event === 'forward') { x1 = xs.channel; x2 = e.direction === 'b' ? xs.sender : xs.receiver; color = e.details.reordered ? '#b45309' : '#0f766e'; }
    else if (e.event === 'ack' && e.source === 'receiver') { x1 = xs.receiver; x2 = xs.channel; color = '#0f766e'; }
    else if (e.event === 'ack' && e.source === 'sender') { x1 = xs.channel; x2 = xs.sender; color = '#0f766e'; }
    else if (e.event === 'timeout' || e.event === 'invalid_ack' || e.event === 'stale_ack') { x1 = xs.sender; x2 = xs.sender; color = '#c2410c'; }
    else if (e.event === 'write' || e.event === 'duplicate') { x1 = xs.receiver; x2 = xs.receiver; color = '#0f766e'; }
    ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = i === win.length - 1 ? 3 : 1.6;
    if (x1 === x2) {
      ctx.beginPath(); ctx.arc(x1, y, 4, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y); ctx.stroke();
      const dir = x2 > x1 ? -6 : 6;
      ctx.beginPath(); ctx.moveTo(x2, y); ctx.lineTo(x2 + dir, y - 3); ctx.lineTo(x2 + dir, y + 3); ctx.closePath(); ctx.fill();
    }
    ctx.font = '11px Consolas'; ctx.textAlign = 'left';
    ctx.fillText(`${e.event}(${e.block ?? '-'})`, Math.min(x1, x2) + 8, y - 3);
  });
}

function renderRtt() {
  const c = el('rttCanvas'), ctx = c.getContext('2d');
  ctx.clearRect(0, 0, c.width, c.height);
  if (!series.length) {
    ctx.fillStyle = '#94a3b8'; ctx.font = '13px Microsoft YaHei'; ctx.textAlign = 'center';
    ctx.fillText('当前轮次无 ACK RTT/RTO 样本', c.width / 2, c.height / 2);
    return;
  }
  const pad = {l:54, r:24, t:18, b:30}, pw = c.width - pad.l - pad.r, ph = c.height - pad.t - pad.b;
  const maxB = Math.max(1, ...series.map(p => p.block));
  const maxMs = Math.max(10, ...series.flatMap(p => [p.rto_ms || 0, p.rtt_ms || 0])) * 1.15;
  const xp = b => pad.l + (b / maxB) * pw;
  const yp = v => pad.t + ph - (v / maxMs) * ph;
  ctx.strokeStyle = '#e2e8f0'; ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const v = maxMs * i / 4, y = yp(v);
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(c.width - pad.r, y); ctx.stroke();
    ctx.fillStyle = '#64748b'; ctx.font = '11px Consolas'; ctx.textAlign = 'right';
    ctx.fillText(v.toFixed(0) + 'ms', pad.l - 6, y + 4);
  }
  ctx.strokeStyle = '#2868a9'; ctx.lineWidth = 2; ctx.beginPath();
  series.forEach((p, i) => { if (p.rto_ms != null) { if (i === 0) ctx.moveTo(xp(p.block), yp(p.rto_ms)); else ctx.lineTo(xp(p.block), yp(p.rto_ms)); } });
  ctx.stroke();
  series.forEach(p => {
    if (p.rtt_ms != null) {
      ctx.beginPath(); ctx.arc(xp(p.block), yp(p.rtt_ms), 3, 0, Math.PI * 2);
      ctx.fillStyle = '#fff'; ctx.fill(); ctx.strokeStyle = '#0f766e'; ctx.lineWidth = 1.5; ctx.stroke();
    } else {
      ctx.strokeStyle = '#c2410c'; ctx.beginPath(); ctx.moveTo(xp(p.block), pad.t + ph - 6); ctx.lineTo(xp(p.block), pad.t + ph); ctx.stroke();
    }
  });
}

function tick() {
  if (!playing || !events.length) return;
  if (idx < events.length - 1) {
    idx++; renderLogs(); renderLanes();
    const speed = Number(el('speedSelect').value) || 5;
    timer = setTimeout(tick, Math.max(25, 300 / speed));
  } else {
    playing = false; el('playBtn').textContent = '播放';
  }
}

el('refreshBtn').onclick = fetchRuns;
el('runSelect').onchange = e => { idx = 0; loadRun(e.target.value); };
el('playBtn').onclick = () => { playing = !playing; el('playBtn').textContent = playing ? '暂停' : '播放'; if (playing) tick(); else clearTimeout(timer); };
el('stepBtn').onclick = () => { if (idx < events.length - 1) { idx++; renderLogs(); renderLanes(); } };
el('resetBtn').onclick = () => { playing = false; el('playBtn').textContent = '播放'; clearTimeout(timer); idx = 0; renderLogs(); renderLanes(); };
el('scrubber').oninput = e => { idx = Number(e.target.value); renderLogs(); renderLanes(); };
el('liveChk').onchange = e => {
  clearInterval(liveTimer);
  if (e.target.checked) liveTimer = setInterval(() => { if (el('runSelect').value) loadRun(el('runSelect').value); }, 500);
};
fetchRuns();
</script>
</body>
</html>
"""


def discover_runs(root):
    root = Path(root).resolve()
    if not root.exists():
        return []
    found = []
    seen = set()
    for log_name in LOG_FILES:
        for path in root.rglob(log_name):
            parent = path.parent.resolve()
            if parent in seen:
                continue
            seen.add(parent)
            logs = [fn for fn in LOG_FILES if (parent / fn).exists()]
            mtime = max((parent / fn).stat().st_mtime for fn in logs)
            found.append(dict(path=parent.relative_to(root).as_posix(), logs=logs, mtime=mtime))
    found.sort(key=lambda item: item["mtime"], reverse=True)
    return found


def load_run_events(run_dir):
    run_dir = Path(run_dir)
    merged = []
    summary = {}
    rtt_rto_series = []
    for source_name, fn in (("sender", "sender.jsonl"), ("channel", "channel.jsonl"), ("receiver", "receiver.jsonl")):
        path = run_dir / fn
        if not path.exists():
            continue
        order = {"sender": 0, "channel": 1, "receiver": 2}[source_name]
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                continue
            ev = raw.get("event", "")
            summary[ev] = summary.get(ev, 0) + 1
            if source_name == "channel" and ev == "forward" and raw.get("reordered"):
                summary["reordered"] = summary.get("reordered", 0) + 1
            if source_name == "sender" and ev == "ack":
                rtt_rto_series.append(dict(
                    block=raw.get("block"),
                    attempt=raw.get("attempt", 0),
                    rtt_ms=round(float(raw["rtt"]) * 1000.0, 3) if raw.get("rtt") is not None else None,
                    rto_ms=round(float(raw["rto"]) * 1000.0, 3) if raw.get("rto") is not None else None,
                ))
            details = {k: v for k, v in raw.items() if k not in ("time", "event", "block", "kind", "direction")}
            merged.append((
                float(raw.get("time", 0.0)), order,
                dict(
                    t_raw=float(raw.get("time", 0.0)),
                    source=source_name,
                    event=ev,
                    block=raw.get("block", raw.get("expected_block")),
                    kind=raw.get("kind"),
                    direction=raw.get("direction"),
                    details=details,
                ),
            ))
    merged.sort(key=lambda item: (item[0], item[1]))
    events = []
    if merged:
        t0 = merged[0][0]
        for ts, _, item in merged:
            item["t_ms"] = round((ts - t0) * 1000.0, 3)
            del item["t_raw"]
            events.append(item)
    return dict(events=events, summary=summary, rtt_rto_series=rtt_rto_series)


class VisualizeHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, root_dir=None, **kwargs):
        self.root_dir = Path(root_dir).resolve()
        super().__init__(*args, **kwargs)

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/api/runs":
            self._send_json(200, {"runs": discover_runs(self.root_dir)})
        elif parsed.path == "/api/events":
            query = parse_qs(parsed.query)
            rel = (query.get("run") or [""])[0]
            if not rel:
                self._send_json(400, {"error": "缺少 run 参数"})
                return
            target = (self.root_dir / rel).resolve()
            try:
                target.relative_to(self.root_dir)
            except ValueError:
                self._send_json(403, {"error": "非法路径"})
                return
            if not target.is_dir():
                self._send_json(404, {"error": "轮次目录不存在"})
                return
            self._send_json(200, load_run_events(target))
        else:
            self._send_json(404, {"error": "Not found"})

    def log_message(self, format, *args):
        return


def create_server(root_dir, host="127.0.0.1", port=8765):
    handler = partial(VisualizeHandler, root_dir=Path(root_dir).resolve())
    return ThreadingHTTPServer((host, port), handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"), help="日志扫描根目录")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = create_server(args.root, args.host, args.port)
    print(f"JSONL 可视化服务已启动：http://{args.host}:{server.server_address[1]} （目录：{args.root.resolve()}），Ctrl+C 退出。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
