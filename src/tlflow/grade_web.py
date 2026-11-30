#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""grade_web.py — 四步调色向导（阴影 / 高光 / 饱和度 / 去除薄雾）。"""
import os
import sys
import json
import base64
import socket
import io
import threading
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grade as G

STATE = {}
CELL_W = 400


def b64(arr):
    im = Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")
    im = im.resize((CELL_W, int(CELL_W * im.height / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def step_payload(i):
    key, name, values, hint = G.STEPS[i]
    cells = []
    for idx, v in enumerate(values):
        p = dict(STATE["params"])
        p[key] = v
        cells.append({"i": idx, "label": "%+d" % v, "img": b64(G.apply_params(STATE["base"], p))})
    if "orig" not in STATE:
        STATE["orig"] = b64(STATE["base"])
    return {"step": i, "total": len(G.STEPS), "key": key, "name": name,
            "hint": hint, "cells": cells, "current": dict(STATE["params"]),
            "orig": STATE["orig"]}


PAGE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>调色</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#0f1114;color:#e8eaee;font:14px/1.55 "Microsoft YaHei","Segoe UI",sans-serif}
header{display:flex;align-items:center;gap:14px;padding:15px 26px;border-bottom:1px solid #262b33}
h1{font-size:15px;margin:0;font-weight:600}
.steps{display:flex;gap:7px;margin-left:auto}
.dot{width:25px;height:25px;border-radius:50%;border:1px solid #2f3540;display:grid;place-items:center;font-size:11.5px;color:#7d8794}
.dot.on{border-color:#ffb454;color:#ffb454;background:rgba(255,180,84,.1)}
.dot.done{border-color:#3f7d4f;color:#5fbb77;background:rgba(95,187,119,.1)}
main{padding:20px 26px 92px;max-width:1260px;margin:0 auto}
h2{font-size:18px;margin:0 0 4px}
.hint{color:#8b94a2;font-size:13px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.cell{position:relative;border:2px solid transparent;border-radius:9px;overflow:hidden;cursor:pointer;background:#171a1f;transition:.1s}
.cell img{width:100%;display:block}
.cell span{position:absolute;left:8px;bottom:6px;font-size:13px;font-weight:600;padding:2px 8px;border-radius:5px;background:rgba(0,0,0,.62)}
.cell:hover{transform:translateY(-2px);border-color:#4a5563}
.cell.sel{border-color:#ffb454;box-shadow:0 0 0 3px rgba(255,180,84,.18)}
footer{position:fixed;left:0;right:0;bottom:0;display:flex;align-items:center;gap:14px;padding:13px 26px;background:rgba(15,17,20,.95);border-top:1px solid #262b33}
.pill{font-size:12px;color:#8b94a2}
.pill b{color:#e8eaee}
button{margin-left:auto;background:#ffb454;color:#171717;border:0;border-radius:8px;padding:10px 24px;font-size:14px;font-weight:700;cursor:pointer;opacity:.45}
button.on{opacity:1}
button.ghost{background:#2a3038;color:#dfe4ec;margin-left:auto;opacity:1;width:92px;padding:10px 0;font-size:13px;font-weight:600}
button.ghost:disabled{opacity:.3}
button.cmp{width:132px;margin-left:0;background:#1d222a;border:1px solid #333b47}
button.cmp:active{background:#ffb454;color:#171717}
.done{max-width:560px;margin:50px auto;text-align:center}
.kv{display:inline-block;text-align:left;background:#15181d;border:1px solid #262b33;border-radius:10px;padding:14px 20px;margin:16px 0}
.kv div{font-variant-numeric:tabular-nums}
.kv span{color:#8b94a2;display:inline-block;width:88px}
.done button{opacity:1;width:250px;height:56px;font-size:16px;border-radius:12px;margin:8px 0 0}
</style></head><body>
<header><h1>调色</h1><div class="steps" id="steps"></div></header>
<main id="main"></main>
<footer><button id="cmp" class="ghost cmp">按住对比原图</button><span class="pill" id="pill"></span><button id="back" class="ghost">上一步</button><button id="next" disabled>下一步</button></footer>
<script>
let R=null, sel=-1;
const $=s=>document.querySelector(s);
function dots(cur){
  $('#steps').innerHTML=[0,1,2,3].map(i=>{
    const c=i<cur?'done':(i===cur?'on':'');
    return `<div class="dot ${c}">${i<cur?'✓':i+1}</div>`;}).join('');
}
function pill(p){
  return '阴影 <b>'+p.shadows+'</b>　高光 <b>'+p.highlights+'</b>　饱和 <b>'+p.saturation+'</b>　去雾 <b>'+p.dehaze+'</b>';
}
async function load(){
  R = await (await fetch('/api/step')).json();
  if (R.done) return finish();
  dots(R.step); sel=-1;
  $('#back').disabled = (R.step === 0);
  $('#next').disabled=true; $('#next').classList.remove('on');
  $('#main').innerHTML = `<h2>第 ${R.step+1} 步 · ${R.name}</h2><div class="hint">${R.hint}</div>
    <div class="grid">${R.cells.map(c=>
      `<div class="cell" data-i="${c.i}"><img src="${c.img}"><span>${c.label}</span></div>`).join('')}</div>`;
  const cmp=$('#cmp');
  const imgs=[...document.querySelectorAll('.cell img')];
  imgs.forEach(im=>{ im.dataset.own = im.src; });
  const showOrig=()=>{ imgs.forEach(im=>{ im.src = R.orig; }); };
  const showOwn =()=>{ imgs.forEach(im=>{ if(im.dataset.own) im.src = im.dataset.own; }); };
  cmp.onpointerdown=e=>{ e.preventDefault(); showOrig(); };
  cmp.onpointerup=showOwn; cmp.onpointerleave=showOwn; cmp.onpointercancel=showOwn;
  document.querySelectorAll('.cell').forEach(el=>{
    el.onclick=()=>{ sel=+el.dataset.i;
      document.querySelectorAll('.cell').forEach(x=>x.classList.remove('sel'));
      el.classList.add('sel');
      const b=$('#next'); b.disabled=false; b.classList.add('on'); };
  });
  $('#pill').innerHTML = pill(R.current);
}
$('#back').onclick=async()=>{
  await fetch('/api/back',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  load();
};
$('#next').onclick=async()=>{
  if(sel<0) return;
  const r = await (await fetch('/api/choose',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({index:sel})})).json();
  if(r.done) finish(); else load();
};
function closeSelf(){
  try { window.open('', '_self'); window.close(); } catch(e) {}
  setTimeout(function(){ if(!document.hidden) document.body.innerHTML =
    '<div style="padding:100px;text-align:center"><h2>已完成</h2><p class="hint">可以关闭这个标签页了</p></div>'; }, 300);
}
async function finish(){
  const r = await (await fetch('/api/params')).json();
  const p = r.params;
  $('#steps').innerHTML='<div class="dot done">✓</div>';
  let n=8, confirmed=false;
  $('#main').innerHTML = `<div class="done"><h2>调色完成</h2>
    <div class="kv">
      <div><span>阴影</span>${p.shadows}</div>
      <div><span>高光</span>${p.highlights}</div>
      <div><span>饱和度</span>${p.saturation}</div>
      <div><span>去除薄雾</span>${p.dehaze}</div>
    </div>
    <div style="margin-top:14px">
      <button id="close2" style="margin-left:0">完成，继续</button>
      <button id="again" class="ghost" style="margin-left:10px;width:120px">返回修改</button>
    </div>
    <p class="hint" id="cd">${n} 秒后自动继续</p></div>`;
  const go=async()=>{ if(confirmed) return; confirmed=true;
    await fetch('/api/result'); closeSelf(); };
  $('#close2').onclick=go;
  $('#again').onclick=async()=>{ clearInterval(t);
    await fetch('/api/back',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    load(); };
  const t=setInterval(()=>{ n--; const e=document.getElementById('cd');
    if(!e){clearInterval(t);return;}
    if(n<=0){clearInterval(t);go();} else {e.textContent=n+' 秒后自动继续';} },1000);
  $('#pill').textContent='参数已就绪';
  $('#next').style.display='none';
  $('#back').style.display='none';
}
load();
</script></body></html>"""


class H(BaseHTTPRequestHandler):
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
        p = self.path.split("?")[0]
        if p == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if p == "/api/step":
            if STATE["step"] >= len(G.STEPS):
                return self._send(200, json.dumps({"done": True}))
            return self._send(200, json.dumps(step_payload(STATE["step"]), ensure_ascii=False))
        if p == "/api/params":
            return self._send(200, json.dumps({"params": STATE["params"]}, ensure_ascii=False))
        if p == "/api/result":
            self._send(200, json.dumps({"params": STATE["params"]}, ensure_ascii=False))
            threading.Timer(1.0, self.server.shutdown).start()
            return
        return self._send(404, "{}")

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/back":
            if STATE["step"] > 0:
                STATE["step"] -= 1
            return self._send(200, json.dumps({"step": STATE["step"]}))
        if path != "/api/choose":
            return self._send(404, "{}")
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        i = int(body.get("index", -1))
        key, name, values, _ = G.STEPS[STATE["step"]]
        if not (0 <= i < len(values)):
            return self._send(400, "{}")
        STATE["params"][key] = values[i]
        STATE["step"] += 1
        return self._send(200, json.dumps({"done": STATE["step"] >= len(G.STEPS)}))


def run(base_path, xmp_path=None, out_path=None, open_browser=True):
    """启动四步调色向导；阻塞到选完。返回参数字典。"""
    STATE.clear()
    STATE.update(base=G.load_base(base_path), params=dict(G.DEFAULT), step=0)

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = int(os.environ.get("TLFLOW_PORT") or 0) or s.getsockname()[1]
    s.close()
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = "http://127.0.0.1:%d/" % port
    print("调色向导已启动：%s" % url)
    if open_browser and not os.environ.get("TLFLOW_NO_BROWSER"):
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    finally:
        srv.server_close()

    params = STATE["params"]
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(params, f, indent=1, ensure_ascii=False)
        print("调色参数已写入 %s" % out_path)
    return params
