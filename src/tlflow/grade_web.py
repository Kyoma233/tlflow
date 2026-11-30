#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
grade_web.py — 网页版调色向导。

启动一个只监听 127.0.0.1 的临时服务，浏览器里点选九宫格，
三轮结束后写入 grade.json 并自动退出。没有外部依赖，不联网。
"""
import os
import io
import sys
import json
import base64
import socket
import threading
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grade as G  # 复用同一套 apply_delta / grid 逻辑

CELL_W = 420
STATE = {}
TITLE = "延时调色"


def b64(img_array):
    im = Image.fromarray((np.clip(img_array, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")
    im = im.resize((CELL_W, int(CELL_W * im.height / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def round_cells(round_idx):
    """返回该轮的九宫格定义：[(label, params)]"""
    st = STATE
    dhi, dsh = st["dhi"], st["dsh"]
    if round_idx == 0:
        return [("高光 %+d　阴影 %+d" % (h, s), dict(dhi=h, dsh=s))
                for s in (-40, 0, 40) for h in (-40, 0, 40)]
    if round_idx == 1:
        return [("高光 %+d　阴影 %+d" % (dhi + h, dsh + s), dict(dhi=dhi + h, dsh=dsh + s))
                for s in (-15, 0, 15) for h in (-15, 0, 15)]
    return [("饱和 %+d　曝光 %+.2fEV" % (sa, ev), dict(dhi=dhi, dsh=dsh, dsat=sa, dev=ev))
            for ev in (-0.12, 0.0, 0.12) for sa in (-15, 0, 15)]


ROUND_TITLES = [
    "第 1 步 · 定基调",
    "第 2 步 · 收窄一档",
    "第 3 步 · 色彩与亮度",
]
ROUND_HINTS = [
    "横向：高光压得更多　纵向：阴影提得更多　中间那格＝你现在的样子",
    "在刚才那格附近再微调一点　中间那格＝上一步的结果",
    "横向：饱和度更高　纵向：整体更亮",
]


def build_round(idx):
    cells = round_cells(idx)
    data = []
    for i, (label, prm) in enumerate(cells):
        out = G.apply_delta(STATE["base"], **prm)
        data.append({"i": i, "label": label, "img": b64(out)})
    return {
        "round": idx,
        "total": 3,
        "title": ROUND_TITLES[idx],
        "hint": ROUND_HINTS[idx],
        "cells": data,
        "baseline": state_view(),
    }


def state_view():
    st = STATE
    return {
        "highlights": st["cur"]["highlights"] + st["dhi"],
        "shadows": st["cur"]["shadows"] + st["dsh"],
        "vibrance": st["cur"]["vibrance"] + st["dsat"],
        "exposure": st["cur"]["exposure"] + st["dev"],
    }


PAGE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>延时调色</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#0f1114;color:#e8eaee;font:14px/1.55 "Microsoft YaHei","Segoe UI",sans-serif}
header{display:flex;align-items:center;gap:14px;padding:16px 26px;border-bottom:1px solid #262b33}
header h1{font-size:15px;margin:0;font-weight:600;letter-spacing:.5px}
.steps{display:flex;gap:8px;margin-left:auto}
.dot{width:26px;height:26px;border-radius:50%;border:1px solid #2f3540;display:grid;place-items:center;font-size:12px;color:#7d8794}
.dot.on{border-color:#ffb454;color:#ffb454;background:rgba(255,180,84,.10)}
.dot.done{border-color:#3f7d4f;color:#5fbb77;background:rgba(95,187,119,.10)}
main{padding:22px 26px 90px;max-width:1180px;margin:0 auto}
h2{font-size:17px;margin:0 0 4px}
.hint{color:#8b94a2;font-size:13px;margin-bottom:18px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.cell{position:relative;border:2px solid transparent;border-radius:10px;overflow:hidden;cursor:pointer;background:#171a1f;transition:border-color .12s,transform .12s}
.cell img{width:100%;display:block}
.cell span{position:absolute;left:8px;bottom:6px;font-size:12px;padding:2px 7px;border-radius:5px;background:rgba(0,0,0,.62)}
.cell:hover{transform:translateY(-2px);border-color:#4a5563}
.cell.sel{border-color:#ffb454;box-shadow:0 0 0 3px rgba(255,180,84,.18)}
.cell.mid:after{content:"当前";position:absolute;right:8px;top:8px;font-size:11px;background:#ffb454;color:#151515;padding:1px 7px;border-radius:4px;font-weight:600}
footer{position:fixed;left:0;right:0;bottom:0;display:flex;align-items:center;gap:16px;padding:14px 26px;background:rgba(15,17,20,.94);border-top:1px solid #262b33;backdrop-filter:blur(6px)}
.pill{font-size:12px;color:#8b94a2}
.pill b{color:#e8eaee;font-weight:600}
button{margin-left:auto;background:#ffb454;color:#171717;border:0;border-radius:8px;padding:10px 22px;font-size:14px;font-weight:700;cursor:pointer;opacity:.45;transition:opacity .12s}
button.on{opacity:1}
button.on:hover{filter:brightness(1.06)}
.done{max-width:640px;margin:60px auto;text-align:center}
.done h2{font-size:22px}
.done button{opacity:1;width:260px;height:58px;font-size:16px;border-radius:12px;margin-left:0}
.kv{display:inline-block;text-align:left;margin:18px auto;background:#15181d;border:1px solid #262b33;border-radius:10px;padding:16px 22px}
.kv div{font-variant-numeric:tabular-nums}
.kv span{color:#8b94a2;display:inline-block;width:96px}
</style></head><body>
<header><h1>延时调色</h1><div class="steps" id="steps"></div></header>
<main id="main"></main>
<footer><span class="pill" id="pill"></span><button id="next" disabled>下一步</button></footer>
<script>
let R=null, sel=-1;
const $=s=>document.querySelector(s);
function dots(cur){
  $('#steps').innerHTML=[0,1,2].map(i=>{
    const c = i<cur?'done':(i===cur?'on':'');
    return `<div class="dot ${c}">${i<cur?'✓':i+1}</div>`;
  }).join('');
}
async function load(){
  R = await (await fetch('/api/round')).json();
  if (R.done) return finish();
  dots(R.round); sel=-1; $('#next').disabled=true; $('#next').classList.remove('on');
  $('#main').innerHTML = `<h2>${R.title}</h2><div class="hint">${R.hint}</div>
    <div class="grid">${R.cells.map(c=>
      `<div class="cell${c.i===4?' mid':''}" data-i="${c.i}"><img src="${c.img}"><span>${c.label}</span></div>`
    ).join('')}</div>`;
  document.querySelectorAll('.cell').forEach(el=>{
    el.onclick=()=>{
      sel=+el.dataset.i;
      document.querySelectorAll('.cell').forEach(x=>x.classList.remove('sel'));
      el.classList.add('sel');
      $('#next').disabled=false; $('#next').classList.add('on');
    };
  });
  $('#pill').innerHTML = `预览参数　高光 <b>${R.baseline.highlights.toFixed(0)}</b>　阴影 <b>${R.baseline.shadows.toFixed(0)}</b>　自然饱和 <b>${R.baseline.vibrance.toFixed(0)}</b>`;
}
$('#next').onclick=async()=>{
  if (sel<0) return;
  const r = await (await fetch('/api/choose',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index:sel})})).json();
  if (r.done) return finish(); else load();
};
function closeSelf(){
  try { window.open('', '_self'); window.close(); } catch(e) {}
  setTimeout(function(){
    if (!document.hidden) { document.body.innerHTML =
      '<div style="padding:100px;text-align:center"><h2>已完成</h2>'+
      '<p class="hint">可以关闭这个标签页了</p></div>'; }
  }, 300);
}
async function finish(){
  const r = await (await fetch('/api/result')).json();
  const p = r.params;
  $('#steps').innerHTML='<div class="dot done">✓</div>';
  let n = 5;
  $('#main').innerHTML = `<div class="done"><h2>调色完成</h2>
    <div class="kv">
      <div><span>高光</span>${p.highlights.toFixed(0)}</div>
      <div><span>阴影</span>${p.shadows.toFixed(0)}</div>
      <div><span>自然饱和</span>${p.vibrance.toFixed(0)}</div>
      <div><span>曝光</span>${p.exposure.toFixed(2)} EV</div>
    </div>
    <div style="margin-top:26px"><button id="close2">继续（关闭本页）</button></div>
    <p class="hint" id="cd">5 秒后自动关闭</p></div>`;
  $('#close2').onclick = closeSelf;
  const t = setInterval(()=>{ n--; const e=document.getElementById('cd');
    if(!e){ clearInterval(t); return; }
    if(n<=0){ clearInterval(t); closeSelf(); } else { e.textContent = n+' 秒后自动关闭'; } }, 1000);
  $('#pill').textContent='已写入 grade.json';
  $('#next').style.display='none';
}
load();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if u.path == "/api/round":
            if STATE["step"] >= 3:
                return self._send(200, json.dumps({"done": True}))
            return self._send(200, json.dumps(build_round(STATE["step"]), ensure_ascii=False))
        if u.path == "/api/result":
            self._send(200, json.dumps({"params": STATE["final"]}, ensure_ascii=False))
            threading.Timer(1.2, self.server.shutdown).start()
            return
        return self._send(404, "{}")

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/choose":
            return self._send(404, "{}")
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        idx = int(body.get("index", -1))
        step = STATE["step"]
        cells = round_cells(step)
        if not (0 <= idx < len(cells)):
            return self._send(400, json.dumps({"error": "bad index"}))
        prm = cells[idx][1]
        if step < 2:
            STATE["dhi"] = prm["dhi"]
            STATE["dsh"] = prm["dsh"]
        else:
            STATE["dsat"] = prm.get("dsat", 0.0)
            STATE["dev"] = prm.get("dev", 0.0)
        STATE["step"] += 1
        if STATE["step"] >= 3:
            STATE["final"] = state_view()
        return self._send(200, json.dumps({"done": STATE["step"] >= 3}))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def run(base_path, xmp_path, out_path, open_browser=True):
    """启动向导；阻塞到用户点完三轮。返回写入的参数。"""
    STATE.clear()
    STATE.update(base=G.load_base(base_path), cur=G.read_xmp_values(xmp_path),
                 step=0, dhi=0.0, dsh=0.0, dsat=0.0, dev=0.0, final=None)

    port = int(os.environ.get("TLFLOW_PORT") or 0) or free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d/" % port
    print("调色向导已启动：%s" % url)
    print("在浏览器里点选九宫格，三轮结束后这里会自动继续。")
    if open_browser and not os.environ.get("TLFLOW_NO_BROWSER"):
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        srv.serve_forever()          # /api/result 被访问后由定时器关闭
    finally:
        srv.server_close()

    p = STATE["final"] or state_view()
    cur = STATE["cur"]
    result = {
        "highlights": cur["highlights"] + STATE["dhi"],
        "shadows": cur["shadows"] + STATE["dsh"],
        "vibrance": cur["vibrance"] + STATE["dsat"],
        "saturation": cur["saturation"],
        "exposure": cur["exposure"] + STATE["dev"],
        "delta": dict(highlights=STATE["dhi"], shadows=STATE["dsh"],
                      saturation=STATE["dsat"], exposure=STATE["dev"]),
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, ensure_ascii=False)
    print("最终：高光 %+.0f　阴影 %+.0f　自然饱和 %+.0f　曝光 %+.2f" % (
        result["highlights"], result["shadows"], result["vibrance"], result["exposure"]))
    print("已写入 %s" % out_path)
    return result


