import os
import base64
import threading
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_paths = {"banner": None, "doodle": None}

PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>banner doodle thing</title>
<style>
:root {color-scheme: dark; font-family: Arial,sans-serif}
* {box-sizing: border-box}
html, body {width: 100%; height: 100%}
body {
  margin: 0; overflow: hidden;
  background: #14171b; color: #e8edf2;
  display: grid; grid-template-rows: auto minmax(0,1fr) auto;
}
button, input {font: inherit}
.bar {
  display: flex; align-items: center;
  gap: 8px; padding: 10px max(10px,env(safe-area-inset-right)) 10px max(10px,env(safe-area-inset-left));
  background: #1d2127; border-bottom: 1px solid #343a43;
  flex-wrap: wrap; scrollbar-width: thin;
}
.group {
  display: flex; align-items: center;
  gap: 6px; flex: 0 0 auto;
}
.group + .group {
  border-left: 1px solid #3a414b; padding-left: 8px;
}
.bar button, .field {
  min-height: 36px; border: 1px solid #3e4651;
  border-radius: 6px; background: #272c33;
  color: #edf1f5;
}
.bar button {
  padding: 7px 10px; cursor: pointer;
  white-space: nowrap;
}
.bar button:hover {background: #323943}
.bar button:focus-visible, .field:focus-within {
  outline: 2px solid #73aef0; outline-offset: 2px;
}
.bar button.on {
  background: #2867a8; border-color: #5798dc;
}
.bar button:disabled {opacity: .42; cursor: default}
.key {
  margin-left: 6px; padding: 1px 5px;
  border-radius: 4px; background: #14171b;
  color: #aeb7c2; font-size: 11px;
}
.field {
  display: flex; align-items: center;
  gap: 7px; padding: 5px 8px;
  color: #b9c2cc; white-space: nowrap;
}
.field input[type="color"] {
  width: 26px; height: 24px;
  padding: 0; border: 0;
  background: transparent; cursor: pointer;
}
.field input[type="range"] {width: clamp(70px,9vw,120px); accent-color: #5798dc}
.field input[type="text"] {
  width: clamp(110px,14vw,210px); border: 0;
  border-bottom: 1px solid #66717e; background: transparent;
  color: #ffffff; outline: 0;
}
.value {min-width: 25px; color: #ffffff; text-align: right}
.workspace {
  min-height: 0; min-width: 0;
  display: grid; place-items: center;
  padding: clamp(6px,1.5vw,18px); overflow: hidden;
}
.stage {
  position: relative; width: 900px;
  max-width: 100%; aspect-ratio: 3 / 1;
  border: 1px solid #4a535f; background: #20252b;
  touch-action: none; overflow: hidden;
}
.stage.pen, .stage.eraser {cursor: crosshair}
.stage.text {cursor: text}
.stage.deltext {cursor: not-allowed}
.stage canvas, .stage img {
  position: absolute; inset: 0;
  width: 100%; height: 100%;
  display: block; user-select: none;
}
.statusbar {
  display: flex; align-items: center;
  min-height: 34px; gap: 12px;
  padding: 6px max(10px,env(safe-area-inset-right)) max(6px,env(safe-area-inset-bottom)) max(10px,env(safe-area-inset-left));
  border-top: 1px solid #343a43; background: #1d2127;
  color: #aeb7c2; font-size: 12px;
}
.status {color: #ffffff}
.shortcuts {
  margin-left: auto; padding: 3px 7px;
  border: 1px solid #48515d; border-radius: 5px;
  background: #282e35; color: #e8edf2;
  cursor: pointer;
}
.dialog {
  width: min(430px,calc(100% - 28px)); border: 1px solid #4a535f;
  border-radius: 8px; padding: 0;
  background: #20252b; color: #edf1f5;
}
.dialog::backdrop {background: rgba(0,0,0,.68)}
.dialoghead {
  display: flex; align-items: center;
  justify-content: space-between; padding: 14px 16px;
  border-bottom: 1px solid #3a414b;
}
.dialoghead h2 {margin: 0; font-size: 17px}
.dialoghead button {
  border: 0; background: transparent;
  color: #ffffff; cursor: pointer;
}
.shortcutlist {
  display: grid; grid-template-columns: 1fr auto;
  gap: 10px 18px; margin: 0;
  padding: 16px; font-size: 14px;
}
.shortcutlist dt {color: #c6ced7}
.shortcutlist dd {margin: 0}
.shortcutlist kbd {
  padding: 2px 6px; border: 1px solid #515b67;
  border-radius: 4px; background: #15181c;
}
.toast {
  position: fixed; left: 50%; bottom: 48px;
  z-index: 3; transform: translateX(-50%);
  padding: 8px 14px; border-radius: 6px;
  background: #2e7d32; color: #ffffff;
  opacity: 0; pointer-events: none;
  transition: opacity .2s;
}
.toast.show {opacity: 1}
@media (max-width: 700px) {
  .bar {
    padding-top: 7px; padding-bottom: 7px;
    flex-wrap: nowrap; overflow-x: auto;
  }
  .bar button, .field {min-height: 32px}
  .key {display: none}
  .statusbar {min-height: 30px}
}
</style>
</head>
<body>
<div class="bar">
  <div class="group" aria-label="Tools">
    <button class="tool on" data-tool="pen" aria-pressed="true">Draw <span class="key">P</span></button>
    <button class="tool" data-tool="eraser" aria-pressed="false">Erase <span class="key">E</span></button>
    <button class="tool" data-tool="text" aria-pressed="false">Text <span class="key">T</span></button>
    <button class="tool" data-tool="deltext" aria-pressed="false">Remove text <span class="key">D</span></button>
  </div>
  <div class="group">
    <label class="field">Color <input class="color" type="color" value="#ffffff" aria-label="Drawing color"></label>
    <label class="field">Brush <input class="size" type="range" min="1" max="40" value="6"><output class="sizevalue value">6</output></label>
    <label class="field">Text size <input class="tsize" type="range" min="10" max="120" value="32"><output class="tsizevalue value">32</output></label>
    <label class="field">Text <input class="textvalue" type="text" maxlength="100" placeholder="Type, then click banner"></label>
  </div>
  <div class="group">
    <button class="undo" disabled>Undo <span class="key">Ctrl Z</span></button>
    <button class="redo" disabled>Redo <span class="key">Ctrl Y</span></button>
    <button class="refresh">Refresh</button>
    <button class="save">Save <span class="key">Ctrl S</span></button>
    <button class="clear">Clear</button>
  </div>
</div>
<div class="workspace">
  <div class="stage pen">
    <img class="bg" src="/banner.png" alt="Current banner" draggable="false">
    <canvas class="strokes" width="900" height="300"></canvas>
    <canvas class="texts" width="900" height="300" aria-label="Banner drawing canvas"></canvas>
  </div>
</div>
<div class="statusbar">
  <span>Tool: <strong class="status">Draw</strong></span>
  <span class="instruction">Drag on the banner to draw</span>
  <button class="shortcuts">Shortcuts ?</button>
</div>
<dialog class="dialog">
  <div class="dialoghead"><h2>Keyboard shortcuts</h2><button class="closedialog" aria-label="Close shortcuts">Close</button></div>
  <dl class="shortcutlist">
    <dt>Choose tool</dt><dd><kbd>P</kbd> <kbd>E</kbd> <kbd>T</kbd> <kbd>D</kbd></dd>
    <dt>Brush or text size</dt><dd><kbd>[</kbd> <kbd>]</kbd></dd>
    <dt>Undo / redo</dt><dd><kbd>Ctrl Z</kbd> <kbd>Ctrl Y</kbd></dd>
    <dt>Save doodle</dt><dd><kbd>Ctrl S</kbd></dd>
    <dt>Refresh background</dt><dd><kbd>R</kbd></dd>
    <dt>Show shortcuts</dt><dd><kbd>?</kbd></dd>
  </dl>
</dialog>
<div class="toast"></div>
<script>
const bw=900, bh=300
const strokes=document.querySelector(".strokes"), texts=document.querySelector(".texts")
const sctx=strokes.getContext("2d"), tctx=texts.getContext("2d")
let tool="pen", color="#ffffff", size=6, tsize=32
let drawing=false, last=null, textobjs=[], undostates=[], redostates=[]

function pos(e) {
  const r=texts.getBoundingClientRect()
  return {x: (e.clientX-r.left)*bw/r.width, y: (e.clientY-r.top)*bh/r.height}
}
function rendertexts() {
  tctx.clearRect(0,0,bw,bh); tctx.textBaseline="top"
  for(const t of textobjs) {tctx.font=t.size+"px Arial"; tctx.fillStyle=t.color; tctx.fillText(t.text,t.x,t.y)}
}
function drawline(a,b) {
  sctx.lineCap="round"; sctx.lineJoin="round"; sctx.lineWidth=size
  if(tool==="eraser") {sctx.globalCompositeOperation="destination-out"; sctx.strokeStyle="#000000"}
  else {sctx.globalCompositeOperation="source-over"; sctx.strokeStyle=color}
  sctx.beginPath(); sctx.moveTo(a.x,a.y); sctx.lineTo(b.x,b.y); sctx.stroke()
}
function snapshot() {return {image:strokes.toDataURL(),texts:structuredClone(textobjs)}}
function historybuttons() {
  document.querySelector(".undo").disabled=!undostates.length
  document.querySelector(".redo").disabled=!redostates.length
}
function remember() {undostates.push(snapshot()); redostates=[]; historybuttons()}
function restore(state) {
  sctx.clearRect(0,0,bw,bh); textobjs=structuredClone(state.texts); rendertexts()
  const image=new Image()
  image.onload=()=>sctx.drawImage(image,0,0,bw,bh)
  image.src=state.image
}
function undo() {
  if(!undostates.length)return
  redostates.push(snapshot()); restore(undostates.pop()); historybuttons()
}
function redo() {
  if(!redostates.length)return
  undostates.push(snapshot()); restore(redostates.pop()); historybuttons()
}
function selecttool(next) {
  tool=next
  const names={pen:"Draw",eraser:"Erase",text:"Text",deltext:"Remove text"}
  const instructions={pen:"Drag on the banner to draw",eraser:"Drag over marks to erase",text:"Type text above, then click to place it",deltext:"Click placed text to remove it"}
  document.querySelectorAll(".tool").forEach(button=>{
    const active=button.dataset.tool===tool
    button.classList.toggle("on",active); button.setAttribute("aria-pressed",active)
  })
  const stage=document.querySelector(".stage")
  stage.className="stage "+tool
  document.querySelector(".status").textContent=names[tool]
  document.querySelector(".instruction").textContent=instructions[tool]
}
function fitstage() {
  const workspace=document.querySelector(".workspace")
  const stage=document.querySelector(".stage")
  const style=getComputedStyle(workspace)
  const availablewidth=workspace.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)
  const availableheight=workspace.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom)
  stage.style.width=Math.max(0,Math.min(availablewidth,availableheight*3))+"px"
}
texts.addEventListener("pointerdown",e=>{
  const p=pos(e)
  if(tool==="text") {
    const value=document.querySelector(".textvalue").value.trim()
    if(!value) {document.querySelector(".textvalue").focus(); toast("Type text first"); return}
    remember(); textobjs.push({x:p.x,y:p.y,text:value,size:tsize,color:color}); rendertexts()
  } else if(tool==="deltext") {
    for(let i=textobjs.length-1;i>=0;i--) {
      const t=textobjs[i]; tctx.font=t.size+"px Arial"
      const w=tctx.measureText(t.text).width
      if(p.x>=t.x&&p.x<=t.x+w&&p.y>=t.y&&p.y<=t.y+t.size) {remember(); textobjs.splice(i,1); rendertexts(); break}
    }
  } else {remember(); drawing=true; last=p; texts.setPointerCapture(e.pointerId); drawline(p,p)}
})
texts.addEventListener("pointermove",e=>{if(drawing) {const p=pos(e); drawline(last,p); last=p}})
texts.addEventListener("pointerup",()=>{drawing=false})
texts.addEventListener("pointercancel",()=>{drawing=false})

document.querySelector(".bar").addEventListener("click",e=>{
  const b=e.target.closest(".tool")
  if(!b)return
  selecttool(b.dataset.tool)
})
document.querySelector(".color").addEventListener("input",e=>{color=e.target.value})
document.querySelector(".size").addEventListener("input",e=>{size=+e.target.value; document.querySelector(".sizevalue").value=size})
document.querySelector(".tsize").addEventListener("input",e=>{tsize=+e.target.value; document.querySelector(".tsizevalue").value=tsize})
document.querySelector(".refresh").addEventListener("click",()=>{document.querySelector(".bg").src="/banner.png?"+Date.now(); toast("Background refreshed")})
document.querySelector(".undo").addEventListener("click",undo)
document.querySelector(".redo").addEventListener("click",redo)

function toast(msg) {const t=document.querySelector(".toast"); t.textContent=msg; t.classList.add("show"); setTimeout(()=>t.classList.remove("show"),1800)}

async function save() {
  const c=document.createElement("canvas"); c.width=bw; c.height=bh
  const cx=c.getContext("2d"); cx.drawImage(strokes,0,0); cx.drawImage(texts,0,0)
  const r=await fetch("/save",{method:"POST", body:c.toDataURL("image/png")})
  toast(r.ok?"Saved - applies on the next banner update":"Save failed")
}
async function clearall() {
  if(!confirm("clear all doodles?"))return
  remember()
  sctx.clearRect(0,0,bw,bh); textobjs=[]; rendertexts()
  const response=await fetch("/clear",{method:"POST"}); toast(response.ok?"Cleared":"Clear failed")
}
document.querySelector(".save").addEventListener("click",save)
document.querySelector(".clear").addEventListener("click",clearall)
document.querySelector(".shortcuts").addEventListener("click",()=>document.querySelector(".dialog").showModal())
document.querySelector(".closedialog").addEventListener("click",()=>document.querySelector(".dialog").close())
window.addEventListener("keydown",e=>{
  const editing=e.target.matches("input")
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="s") {e.preventDefault(); save(); return}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z") {e.preventDefault(); e.shiftKey?redo():undo(); return}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="y") {e.preventDefault(); redo(); return}
  if(e.key==="Escape"&&document.querySelector(".dialog").open) {document.querySelector(".dialog").close(); return}
  if(editing)return
  const tools={p:"pen",e:"eraser",t:"text",d:"deltext"}
  const key=e.key.toLowerCase()
  if(tools[key]) {selecttool(tools[key]); return}
  if(key==="r") {document.querySelector(".refresh").click(); return}
  if(e.key==="?") {document.querySelector(".dialog").showModal(); return}
  if(e.key==="["||e.key==="]") {
    const input=document.querySelector(tool==="text"?".tsize":".size")
    input.value=Math.max(+input.min,Math.min(+input.max,+input.value+(e.key==="]"?1:-1)))
    input.dispatchEvent(new Event("input")); e.preventDefault()
  }
})
new ResizeObserver(fitstage).observe(document.querySelector(".workspace"))
const d=new Image(); d.onload=()=>sctx.drawImage(d,0,0,bw,bh); d.src="/doodle.png?"+Date.now()
fitstage()
</script>
</body>
</html>"""

#*//////////////////////////////////////////////////////////////////////*#

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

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
            if _paths["doodle"] and os.path.exists(_paths["doodle"]):
                self._serve_file(_paths["doodle"])
            else:
                self._send(204, "image/png", b"")
        elif route == "/favicon.ico":
            self._send(204, "image/x-icon", b"")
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
