import os
import base64
import threading
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# tiny localhost editor: draw / erase / add + delete text over the current
# banner, save -> writes media/doodle.png which the next update composites on.

_paths = {"banner": None, "doodle": None}

PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>banner doodle</title>
<style>
body {margin: 0; background: #15171a; color: #e6e6e6; font-family: Arial, sans-serif}
.bar {display: flex; gap: 8px; align-items: center; flex-wrap: wrap; padding: 10px}
.bar button, .bar label {background: #262a30; color: #e6e6e6; border: 1px solid #3a3f47;
  border-radius: 6px; padding: 6px 10px; cursor: pointer; font-size: 13px}
.bar button.on {background: #3b6ea5; border-color: #4f86c6}
.stage {position: relative; margin: 10px; width: 900px; max-width: calc(100vw - 20px);
  border: 1px solid #3a3f47; touch-action: none}
.stage canvas, .stage img {position: absolute; left: 0; top: 0; width: 100%; display: block}
.hint {padding: 0 10px; font-size: 12px; color: #9aa2ad}
.toast {position: fixed; bottom: 16px; left: 50%; transform: translateX(-50%);
  background: #2e7d32; padding: 8px 14px; border-radius: 6px; opacity: 0; transition: opacity .3s}
.toast.show {opacity: 1}
</style>
</head>
<body>
<div class="bar">
  <button class="tool on" data-tool="pen">pen</button>
  <button class="tool" data-tool="eraser">eraser</button>
  <button class="tool" data-tool="text">add text</button>
  <button class="tool" data-tool="deltext">del text</button>
  <label>color <input class="color" type="color" value="#ff3b3b"></label>
  <label>size <input class="size" type="range" min="1" max="40" value="6"></label>
  <label>text <input class="tsize" type="range" min="10" max="120" value="32"></label>
  <button class="refresh">refresh bg</button>
  <button class="save">save</button>
  <button class="clear">clear</button>
</div>
<div class="hint">draws onto the banner on the next update. bg may be a little outdated.</div>
<div class="stage">
  <img class="bg" src="/banner.png">
  <canvas class="strokes" width="900" height="300"></canvas>
  <canvas class="texts" width="900" height="300"></canvas>
</div>
<div class="toast"></div>
<script>
const bw=900, bh=300
const q=s=>document.querySelector(s)
const strokes=q(".strokes"), texts=q(".texts")
const sctx=strokes.getContext("2d"), tctx=texts.getContext("2d")
let tool="pen", color="#ff3b3b", size=6, tsize=32
let drawing=false, last=null, textobjs=[]

function pos(e){
  const r=texts.getBoundingClientRect()
  return {x: (e.clientX-r.left)*bw/r.width, y: (e.clientY-r.top)*bh/r.height}
}
function rendertexts(){
  tctx.clearRect(0,0,bw,bh); tctx.textBaseline="top"
  for(const t of textobjs){tctx.font=t.size+"px Arial"; tctx.fillStyle=t.color; tctx.fillText(t.text,t.x,t.y)}
}
function drawline(a,b){
  sctx.lineCap="round"; sctx.lineJoin="round"; sctx.lineWidth=size
  if(tool==="eraser"){sctx.globalCompositeOperation="destination-out"; sctx.strokeStyle="#000"}
  else{sctx.globalCompositeOperation="source-over"; sctx.strokeStyle=color}
  sctx.beginPath(); sctx.moveTo(a.x,a.y); sctx.lineTo(b.x,b.y); sctx.stroke()
}
texts.addEventListener("pointerdown",e=>{
  const p=pos(e)
  if(tool==="text"){
    const s=prompt("text:")
    if(s){textobjs.push({x:p.x, y:p.y, text:s, size:tsize, color:color}); rendertexts()}
  }else if(tool==="deltext"){
    for(let i=textobjs.length-1;i>=0;i--){
      const t=textobjs[i]; tctx.font=t.size+"px Arial"
      const w=tctx.measureText(t.text).width
      if(p.x>=t.x&&p.x<=t.x+w&&p.y>=t.y&&p.y<=t.y+t.size){textobjs.splice(i,1); rendertexts(); break}
    }
  }else{drawing=true; last=p; drawline(p,p)}
})
texts.addEventListener("pointermove",e=>{if(drawing){const p=pos(e); drawline(last,p); last=p}})
window.addEventListener("pointerup",()=>{drawing=false})

q(".bar").addEventListener("click",e=>{
  const b=e.target.closest(".tool")
  if(!b)return
  tool=b.dataset.tool
  document.querySelectorAll(".tool").forEach(x=>x.classList.toggle("on",x===b))
})
q(".color").addEventListener("input",e=>{color=e.target.value})
q(".size").addEventListener("input",e=>{size=+e.target.value})
q(".tsize").addEventListener("input",e=>{tsize=+e.target.value})
q(".refresh").addEventListener("click",()=>{q(".bg").src="/banner.png?"+Date.now()})

function toast(msg){const t=q(".toast"); t.textContent=msg; t.classList.add("show"); setTimeout(()=>t.classList.remove("show"),1800)}

q(".save").addEventListener("click",async()=>{
  const c=document.createElement("canvas"); c.width=bw; c.height=bh
  const cx=c.getContext("2d"); cx.drawImage(strokes,0,0); cx.drawImage(texts,0,0)
  const r=await fetch("/save",{method:"POST", body:c.toDataURL("image/png")})
  toast(r.ok?"saved! shows on next banner update":"save failed")
})
q(".clear").addEventListener("click",async()=>{
  if(!confirm("clear all doodles?"))return
  sctx.clearRect(0,0,bw,bh); textobjs=[]; rendertexts()
  await fetch("/clear",{method:"POST"}); toast("cleared")
})
const d=new Image(); d.onload=()=>sctx.drawImage(d,0,0,bw,bh); d.src="/doodle.png?"+Date.now()
</script>
</body>
</html>"""

#*//////////////////////////////////////////////////////////////////////*#

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass # keep the console quiet

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, path):
        if path and os.path.exists(path):
            with open(path, "rb") as f:
                self._send(200, "image/png", f.read())
        else:
            self._send(404, "text/plain", b"missing")

    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route == "/":
            self._send(200, "text/html; charset=utf-8", PAGE.encode("utf-8"))
        elif route == "/banner.png":
            self._serve_file(_paths["banner"])
        elif route == "/doodle.png":
            self._serve_file(_paths["doodle"])
        else:
            self._send(404, "text/plain", b"not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        if self.path == "/save":
            try:
                raw = body.decode("utf-8")
                png = base64.b64decode(raw.split(",", 1)[1] if "," in raw else raw)
                with open(_paths["doodle"], "wb") as f:
                    f.write(png)
                logging.info("webui: doodle saved")
                self._send(200, "application/json", b'{"ok":true}')
            except Exception as e:
                logging.error(f"webui save failed: {e}")
                self._send(500, "application/json", b'{"ok":false}')
        elif self.path == "/clear":
            try:
                if os.path.exists(_paths["doodle"]):
                    os.remove(_paths["doodle"])
                logging.info("webui: doodle cleared")
                self._send(200, "application/json", b'{"ok":true}')
            except Exception:
                self._send(500, "application/json", b'{"ok":false}')
        else:
            self._send(404, "text/plain", b"not found")

def start(banner_path, doodle_path, host="127.0.0.1", port=8731):
    _paths["banner"] = banner_path
    _paths["doodle"] = doodle_path
    try:
        srv = ThreadingHTTPServer((host, port), Handler)
    except OSError as e:
        logging.error(f"webui could not bind {host}:{port}: {e}")
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    logging.info(f"webui: doodle editor at http://{host}:{port}")
    return srv
