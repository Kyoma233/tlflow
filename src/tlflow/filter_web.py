#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""filter_web.py — 选滤镜（相机配置文件）的弹窗，列出全部选项，不预览。"""
import os
import sys
import json
import socket
import threading
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

STATE = {}

PAGE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>选择滤镜</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#111317;color:#e8eaee;font:14px/1.5 "Microsoft YaHei","Segoe UI",sans-serif}
header{padding:20px 28px 12px;border-bottom:1px solid #23272e}
h1{font-size:16px;margin:0 0 4px;font-weight:600}
.sub{color:#8a93a1;font-size:12.5px}
main{padding:18px 28px 96px;max-width:760px;margin:0 auto}
h2{font-size:13px;color:#98a1af;font-weight:600;margin:20px 0 10px;letter-spacing:.4px}
.opts{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.opt{display:flex;align-items:center;gap:8px;padding:11px 13px;border:1px solid #2a2f38;
     border-radius:9px;background:#171a20;cursor:pointer;transition:.1s}
.opt:hover{border-color:#3d4553;background:#1b1f26}
.opt.sel{border-color:#ffb454;background:rgba(255,180,84,.10)}
.opt .name{font-size:14px}
.opt .tag{margin-left:auto;font-size:11px;padding:1px 7px;border-radius:4px;background:#ffb454;color:#171717;font-weight:700}
.def{margin-top:8px;font-size:12.5px;color:#ffcf8a}
footer{position:fixed;left:0;right:0;bottom:0;display:flex;align-items:center;gap:14px;
       padding:13px 28px;background:rgba(17,19,23,.95);border-top:1px solid #23272e}
.pill{color:#8a93a1;font-size:12px}
button{margin-left:auto;background:#ffb454;color:#171717;border:0;border-radius:8px;
       padding:10px 24px;font-size:14px;font-weight:700;cursor:pointer}
button:hover{filter:brightness(1.06)}
</style></head><body>
<header>
  <h1>选择滤镜</h1>
  <div class="sub" id="sub"></div>
  <div class="def" id="def"></div>
</header>
<main id="main"></main>
<footer>
  <span class="pill" id="pill"></span>
  <button id="ok">就用这个</button>
</footer>
<script>
let D=null, sel='';
async function load(){
  D = await (await fetch('/api/list')).json();
  document.getElementById('sub').textContent = D.camera ? ('相机：' + D.camera) : '未识别相机型号，仅显示 Adobe 通用滤镜';
  document.getElementById('main').innerHTML = D.groups.map(g=>
    `<h2>${g.name}</h2><div class="opts">` + g.items.map(it=>
      `<div class="opt${it.profile===D.selected?' sel':''}" data-p="${it.profile}" data-l="${it.label}">
         <span class="name">${it.label}</span>
         ${it.note ? '<span class="tag">'+it.note.split('：')[0]+'</span>' : ''}
       </div>`).join('') + '</div>').join('');
  sel = D.selected;
  document.querySelectorAll('.opt').forEach(el=>{
    el.onclick=()=>{ sel=el.dataset.p;
      document.querySelectorAll('.opt').forEach(x=>x.classList.remove('sel'));
      el.classList.add('sel');
      document.getElementById('pill').textContent = '已选：' + el.dataset.l; };
  });
  document.getElementById('pill').textContent = '已选：' + D.selectedLabel;
  document.getElementById('def').textContent = '默认：' + D.selectedLabel +
    (D.selectedReason ? '（' + D.selectedReason + '）' : '');
}
function closeSelf(){
  try { window.open('', '_self'); window.close(); } catch(e) {}
  setTimeout(function(){
    if (!document.hidden) { document.body.innerHTML =
      '<div style="padding:100px;text-align:center"><h1>已完成</h1>'+
      '<p class="sub">可以关闭这个标签页了</p></div>'; }
  }, 300);
}
function showDone(label){
  let n = 5;
  document.body.innerHTML =
    '<div style="height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px">'+
    '<div style="font-size:22px;font-weight:700">已选择：'+label+'</div>'+
    '<div style="font-size:15px;color:#ffcf8a">正在生成预览，约 10–20 秒…</div>'+
    '<div class="sub" style="max-width:460px;text-align:center;line-height:1.7">'+
      '调色页面会在准备就绪后自动打开<br>请不要关闭那个新标签页</div>'+
    '<button id="close" style="width:260px;height:56px;font-size:16px;border-radius:12px;margin-left:0">知道了（关闭本页）</button>'+
    '<div class="sub" id="cd">'+n+' 秒后自动关闭本页</div></div>';
  document.getElementById('close').onclick = closeSelf;
  const t = setInterval(()=>{ n--; const e=document.getElementById('cd');
    if(!e){ clearInterval(t); return; }
    if(n<=0){ clearInterval(t); closeSelf(); } else { e.textContent = n+' 秒后自动关闭本页'; } }, 1000);
}
document.getElementById('ok').onclick=async()=>{
  await fetch('/api/pick',{method:'POST',headers:{'Content-Type':'application/json'},
                           body:JSON.stringify({profile:sel})});
  const lab = (D && D.selectedLabel) || '';
  const chosen = document.querySelector('.opt.sel');
  showDone(chosen ? chosen.dataset.l : lab);
  fetch('/api/result');
};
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
        if p == "/api/list":
            return self._send(200, json.dumps({
                "camera": STATE["camera"],
                "selected": STATE["selected"],
                "selectedLabel": STATE["selected_label"],
                "selectedReason": STATE["selected_reason"],
                "groups": [{"name": n, "items": [{"label": l, "profile": pf, "note": nt}
                                                 for l, pf, nt in items]}
                           for n, items in STATE["groups"]],
            }, ensure_ascii=False))
        if p == "/api/result":
            self._send(200, json.dumps({"profile": STATE["picked"]}, ensure_ascii=False))
            threading.Timer(0.8, self.server.shutdown).start()
            return
        return self._send(404, "{}")

    def do_POST(self):
        if self.path.split("?")[0] != "/api/pick":
            return self._send(404, "{}")
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        STATE["picked"] = body.get("profile") or STATE["selected"]
        return self._send(200, json.dumps({"ok": True}))


def run(groups, camera="", selected=None, selected_label="", selected_reason="", open_browser=True):
    """列出滤镜让用户选；阻塞到选定。没有可用选项时返回 None。"""
    total = sum(len(items) for _, items in groups)
    if total == 0:
        return None
    STATE.clear()
    STATE.update(groups=groups, camera=camera,
                 selected=selected or groups[0][1][0][1],
                 selected_label=selected_label or groups[0][1][0][0],
                 selected_reason=selected_reason,
                 picked=None)

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = int(os.environ.get("TLFLOW_PORT") or 0) or s.getsockname()[1]
    s.close()
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = "http://127.0.0.1:%d/" % port
    print("滤镜选择已打开：%s" % url)
    if open_browser and not os.environ.get("TLFLOW_NO_BROWSER"):
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
    return STATE["picked"]



