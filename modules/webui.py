import os
import base64
import threading
import logging
import json
import io
import time
from pathlib import Path
from PIL import Image as imagefile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_paths = {"banner": None, "doodle": None, "overlay": None, "cloud": None}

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
.material {
  width: 22px; height: 22px;
  fill: currentColor; display: block;
}
.bar {
  display: grid; gap: 6px;
  padding: 8px max(8px,env(safe-area-inset-right)) 8px max(8px,env(safe-area-inset-left));
  background: #1d2127; min-width: 0;
}
.topbar {border-bottom: 1px solid #343a43}
.bottombar {
  border-top: 1px solid #343a43; padding-bottom: max(8px,env(safe-area-inset-bottom));
}
.controlrow {
  display: grid; gap: 6px;
  min-width: 0; align-items: center;
}
.toolrow {grid-template-columns: repeat(7,minmax(0,1fr))}
.settingsrow {grid-template-columns: auto minmax(0,1fr)}
.textrow {grid-template-columns: minmax(0,1fr) minmax(120px,.8fr)}
.actionrow {grid-template-columns: repeat(6,minmax(0,1fr))}
.bar button, .field {
  min-height: 40px; border: 1px solid #3e4651;
  border-radius: 6px; background: #272c33;
  color: #edf1f5; min-width: 0;
}
.bar button {
  padding: 6px 2px; cursor: pointer;
  display: grid; place-items: center;
}
.bar button:hover {background: #323943}
.bar button:focus-visible, .field:focus-within {
  outline: 2px solid #73aef0; outline-offset: 2px;
}
.bar button.on {
  background: #2867a8; border-color: #5798dc;
}
.bar button:disabled {opacity: .42; cursor: default}
.field {
  display: flex; align-items: center;
  gap: 6px; padding: 5px 7px;
  color: #b9c2cc; white-space: nowrap;
  font-size: 13px;
}
.field input[type="color"] {
  width: 26px; height: 24px;
  padding: 0; border: 0;
  background: transparent; cursor: pointer;
}
.field input[type="range"] {
  width: 0; min-width: 0;
  flex: 1 1 0; accent-color: #5798dc;
}
.field input[type="text"] {
  width: 0; min-width: 0;
  flex: 1 1 0; border: 0;
  border-bottom: 1px solid #66717e; background: transparent;
  color: #ffffff; outline: 0;
}
.value {
  min-width: 22px; color: #ffffff;
  text-align: right;
}
.workspace {
  min-height: 0; min-width: 0;
  display: grid; place-items: center;
  padding: clamp(6px,1.5vw,18px); overflow: hidden;
  touch-action: none;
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
.stage .overlays {pointer-events: none}
.stage canvas, .stage img {
  position: absolute; inset: 0;
  width: 100%; height: 100%;
  display: block; user-select: none;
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
  position: fixed; left: 50%; bottom: max(118px,calc(env(safe-area-inset-bottom) + 118px));
  z-index: 3; transform: translateX(-50%);
  padding: 8px 14px; border-radius: 6px;
  background: #2e7d32; color: #ffffff;
  opacity: 0; pointer-events: none;
  transition: opacity .2s;
}
.toast.show {opacity: 1}
</style>
</head>
<body>
<div class="bar topbar" aria-label="Drawing controls">
  <div class="controlrow toolrow">
    <button class="tool on" data-tool="pen" aria-pressed="true" title="Draw (P)" aria-label="Draw (P)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M200-200h57l391-391-57-57-391 391v57Zm-80 80v-170l528-527q12-11 26.5-17t30.5-6q16 0 31 6t26 18l55 56q12 11 17.5 26t5.5 30q0 16-5.5 30.5T817-647L290-120H120Zm640-584-56-56 56 56Zm-141 85-28-29 57 57-29-28Z"/></svg>
    </button>
    <button class="tool" data-tool="eraser" aria-pressed="false" title="Erase (E)" aria-label="Erase (E)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M690-240h190v80H610l80-80Zm-500 80-85-85q-23-23-23.5-57t22.5-58l440-456q23-24 56.5-24t56.5 23l199 199q23 23 23 57t-23 57L520-160H190Zm296-80 314-322-198-198-442 456 64 64h262Zm-6-240Z"/></svg>
    </button>
    <button class="tool" data-tool="text" aria-pressed="false" title="Text (T)" aria-label="Text (T)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M280-160v-520H80v-120h520v120H400v520H280Zm360 0v-320H520v-120h360v120H760v320H640Z"/></svg>
    </button>
    <button class="tool" data-tool="deltext" aria-pressed="false" title="Remove text (D)" aria-label="Remove text (D)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="m528-546-93-93-121-121h486v120H568l-40 94ZM792-56 460-388l-80 188H249l119-280L56-792l56-56 736 736-56 56Z"/></svg>
    </button>
    <button class="zoomout" title="Zoom out" aria-label="Zoom out">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M784-120 532-372q-30 24-69 38t-83 14q-109 0-184.5-75.5T120-580q0-109 75.5-184.5T380-840q109 0 184.5 75.5T640-580q0 44-14 83t-38 69l252 252-56 56ZM380-400q75 0 127.5-52.5T560-580q0-75-52.5-127.5T380-760q-75 0-127.5 52.5T200-580q0 75 52.5 127.5T380-400ZM280-540v-80h200v80H280Z"/></svg>
    </button>
    <button class="zoomin" title="Zoom in" aria-label="Zoom in">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M784-120 532-372q-30 24-69 38t-83 14q-109 0-184.5-75.5T120-580q0-109 75.5-184.5T380-840q109 0 184.5 75.5T640-580q0 44-14 83t-38 69l252 252-56 56ZM380-400q75 0 127.5-52.5T560-580q0-75-52.5-127.5T380-760q-75 0-127.5 52.5T200-580q0 75 52.5 127.5T380-400Zm-40-60v-80h-80v-80h80v-80h80v80h80v80h-80v80h-80Z"/></svg>
    </button>
    <button class="zoomfit" title="Fit banner" aria-label="Fit banner">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M800-600v-120H680v-80h120q33 0 56.5 23.5T880-720v120h-80Zm-720 0v-120q0-33 23.5-56.5T160-800h120v80H160v120H80Zm600 440v-80h120v-120h80v120q0 33-23.5 56.5T800-160H680Zm-520 0q-33 0-56.5-23.5T80-240v-120h80v120h120v80H160Zm80-160v-320h480v320H240Zm80-80h320v-160H320v160Zm0 0v-160 160Z"/></svg>
    </button>
  </div>
  <div class="controlrow settingsrow">
    <label class="field colorfield">Color <input class="color" type="color" value="#ffffff" aria-label="Drawing color"></label>
    <label class="field brushfield">Brush <input class="size" type="range" min="1" max="40" value="6"><output class="sizevalue value">6</output></label>
  </div>
</div>
<div class="workspace">
  <div class="stage pen">
    <img class="bg" src="/banner.png" alt="Current banner" draggable="false">
    <canvas class="strokes" width="900" height="300"></canvas>
    <canvas class="texts" width="900" height="300" aria-label="Banner drawing canvas"></canvas>
    <img class="overlays" src="/overlay.png" alt="" draggable="false">
  </div>
</div>
<div class="bar bottombar" aria-label="Text and file controls">
  <div class="controlrow textrow">
    <label class="field textfield">Text <input class="textvalue" type="text" maxlength="100" placeholder="Type, then tap banner"></label>
    <label class="field textsizefield">Size <input class="tsize" type="range" min="10" max="120" value="32" aria-label="Text size"><output class="tsizevalue value">32</output></label>
  </div>
  <div class="controlrow actionrow">
    <button class="undo" disabled title="Undo (Ctrl Z)" aria-label="Undo (Ctrl Z)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M280-200v-80h284q63 0 109.5-40T720-420q0-60-46.5-100T564-560H312l104 104-56 56-200-200 200-200 56 56-104 104h252q97 0 166.5 63T800-420q0 94-69.5 157T564-200H280Z"/></svg>
    </button>
    <button class="redo" disabled title="Redo (Ctrl Y)" aria-label="Redo (Ctrl Y)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M396-200q-97 0-166.5-63T160-420q0-94 69.5-157T396-640h252L544-744l56-56 200 200-200 200-56-56 104-104H396q-63 0-109.5 40T240-420q0 60 46.5 100T396-280h284v80H396Z"/></svg>
    </button>
    <button class="refresh" title="Refresh (R)" aria-label="Refresh (R)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M480-160q-134 0-227-93t-93-227q0-134 93-227t227-93q69 0 132 28.5T720-690v-110h80v280H520v-80h168q-32-56-87.5-88T480-720q-100 0-170 70t-70 170q0 100 70 170t170 70q77 0 139-44t87-116h84q-28 106-114 173t-196 67Z"/></svg>
    </button>
    <button class="save" title="Save (Ctrl S)" aria-label="Save (Ctrl S)">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M840-680v480q0 33-23.5 56.5T760-120H200q-33 0-56.5-23.5T120-200v-560q0-33 23.5-56.5T200-840h480l160 160Zm-80 34L646-760H200v560h560v-446ZM480-240q50 0 85-35t35-85q0-50-35-85t-85-35q-50 0-85 35t-35 85q0 50 35 85t85 35ZM240-560h360v-160H240v160Zm-40-86v446-560 114Z"/></svg>
    </button>
    <button class="clear" title="Clear" aria-label="Clear">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M280-120q-33 0-56.5-23.5T200-200v-520h-40v-80h200v-40h240v40h200v80h-40v520q0 33-23.5 56.5T680-120H280Zm400-600H280v520h400v-520ZM360-280h80v-360h-80v360Zm160 0h80v-360h-80v360ZM280-720v520-520Z"/></svg>
    </button>
    <button class="shortcuts" title="Keyboard shortcuts" aria-label="Keyboard shortcuts">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="M478-240q21 0 35.5-14.5T528-290q0-21-14.5-35.5T478-340q-21 0-35.5 14.5T428-290q0 21 14.5 35.5T478-240Zm-36-154h74q0-33 7.5-52t42.5-52q26-26 41-49.5t15-56.5q0-56-41-86t-97-30q-57 0-92.5 30T342-618l66 26q5-18 22.5-39t53.5-21q32 0 48 17.5t16 38.5q0 20-12 37.5T506-526q-44 39-54 59t-10 73Zm38 314q-83 0-156-31.5T197-197q-54-54-85.5-127T80-480q0-83 31.5-156T197-763q54-54 127-85.5T480-880q83 0 156 31.5T763-763q54 54 85.5 127T880-480q0 83-31.5 156T763-197q-54 54-127 85.5T480-80Zm0-80q134 0 227-93t93-227q0-134-93-227t-227-93q-134 0-227 93t-93 227q0 134 93 227t227 93Zm0-320Z"/></svg>
    </button>
  </div>
</div>
<dialog class="dialog">
  <div class="dialoghead"><h2>Keyboard shortcuts</h2><button class="closedialog" title="Close shortcuts" aria-label="Close shortcuts">
      <svg class="material" viewBox="0 -960 960 960" aria-hidden="true"><path d="m256-200-56-56 224-224-224-224 56-56 224 224 224-224 56 56-224 224 224 224-56 56-224-224-224 224Z"/></svg>
    </button></div>
  <dl class="shortcutlist">
    <dt>Zoom / pan</dt><dd>Pinch / two fingers</dd>
    <dt>Zoom with mouse</dt><dd><kbd>Ctrl</kbd> + wheel</dd>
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
const workspace=document.querySelector(".workspace")
const sctx=strokes.getContext("2d",{willReadFrequently:true}), tctx=texts.getContext("2d")
let tool="pen", color="#ffffff", size=6, tsize=32
let drawing=false, last=null, textobjs=[], undostates=[], redostates=[]
let revision=null
let zoom=1, pan={x:0,y:0}, pinch=null, gesturing=false, strokehistory=null
const touches=new Map()
let tap=null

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
  if(a.x===b.x&&a.y===b.y) {
    sctx.fillStyle=sctx.strokeStyle
    sctx.beginPath(); sctx.arc(a.x,a.y,size/2,0,Math.PI*2); sctx.fill()
    return
  }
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
  document.querySelectorAll(".tool").forEach(button=>{
    const active=button.dataset.tool===tool
    button.classList.toggle("on",active); button.setAttribute("aria-pressed",active)
  })
  const stage=document.querySelector(".stage")
  stage.className="stage "+tool
}
function fitstage() {
  const workspace=document.querySelector(".workspace")
  const stage=document.querySelector(".stage")
  const style=getComputedStyle(workspace)
  const availablewidth=workspace.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)
  const availableheight=workspace.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom)
  stage.style.width=Math.max(0,Math.min(availablewidth,availableheight*3))+"px"
  viewtransform()
}

function viewtransform() {
  const stage=document.querySelector(".stage")
  const workspace=document.querySelector(".workspace")
  const style=getComputedStyle(workspace)
  const width=workspace.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)
  const height=workspace.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom)
  const horizontal=Math.max(0,(stage.offsetWidth*zoom-width)/2)
  const vertical=Math.max(0,(stage.offsetHeight*zoom-height)/2)
  pan.x=Math.max(-horizontal,Math.min(horizontal,pan.x))
  pan.y=Math.max(-vertical,Math.min(vertical,pan.y))
  stage.style.transform="translate("+pan.x+"px,"+pan.y+"px) scale("+zoom+")"
}

function zoomat(next, point) {
  const stage=document.querySelector(".stage").getBoundingClientRect()
  const origin={x:stage.x+stage.width/2-pan.x,y:stage.y+stage.height/2-pan.y}
  const ratio=Math.max(1,Math.min(8,next))/zoom
  pan.x=point.x-origin.x-(point.x-origin.x-pan.x)*ratio
  pan.y=point.y-origin.y-(point.y-origin.y-pan.y)*ratio
  zoom=Math.max(1,Math.min(8,next))
  viewtransform()
}

function cancelstroke() {
  if(drawing&&strokehistory) {
    sctx.putImageData(strokehistory.pixels,0,0)
    undostates.pop()
    redostates=strokehistory.redo
    historybuttons()
  }
  drawing=false
  last=null
  strokehistory=null
}

function startpinch() {
  cancelstroke()
  tap=null
  gesturing=true
  const [first,second]=Array.from(touches.values())
  const rectangle=document.querySelector(".stage").getBoundingClientRect()
  pinch={
    distance:Math.hypot(first.x-second.x,first.y-second.y),
    center:{x:(first.x+second.x)/2,y:(first.y+second.y)/2},
    origin:{x:rectangle.x+rectangle.width/2-pan.x,y:rectangle.y+rectangle.height/2-pan.y},
    zoom:zoom,pan:{...pan}
  }
}

function taptool(p) {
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
  }
}

workspace.addEventListener("pointerdown",e=>{
  workspace.setPointerCapture(e.pointerId)
  if(e.pointerType==="touch") {
    touches.set(e.pointerId,{x:e.clientX,y:e.clientY})
    if(touches.size===2) {startpinch(); return}
    if(gesturing)return
  }
  if(e.target!==texts)return
  const p=pos(e)
  if(tool==="text"||tool==="deltext") {
    if(e.pointerType==="touch")tap={id:e.pointerId,x:e.clientX,y:e.clientY,point:p}
    else taptool(p)
    return
  }
  strokehistory={pixels:sctx.getImageData(0,0,bw,bh),redo:redostates}
  remember()
  drawing=true
  last=p
  drawline(p,p)
})
workspace.addEventListener("pointermove",e=>{
  if(touches.has(e.pointerId))touches.set(e.pointerId,{x:e.clientX,y:e.clientY})
  if(gesturing) {
    if(touches.size>=2&&pinch) {
      const [first,second]=Array.from(touches.values())
      const center={x:(first.x+second.x)/2,y:(first.y+second.y)/2}
      zoom=Math.max(1,Math.min(8,pinch.zoom*Math.hypot(first.x-second.x,first.y-second.y)/Math.max(1,pinch.distance)))
      const ratio=zoom/pinch.zoom
      pan.x=center.x-pinch.origin.x-(pinch.center.x-pinch.origin.x-pinch.pan.x)*ratio
      pan.y=center.y-pinch.origin.y-(pinch.center.y-pinch.origin.y-pinch.pan.y)*ratio
      viewtransform()
    }
    return
  }
  if(tap&&Math.hypot(e.clientX-tap.x,e.clientY-tap.y)>10)tap=null
  if(drawing) {const p=pos(e); drawline(last,p); last=p}
})
workspace.addEventListener("pointerup",e=>{
  touches.delete(e.pointerId)
  if(gesturing) {
    if(touches.size>=2)startpinch()
    else pinch=null
    if(!touches.size)gesturing=false
    return
  }
  if(tap&&tap.id===e.pointerId)taptool(tap.point)
  tap=null
  drawing=false
  last=null
  strokehistory=null
})
workspace.addEventListener("pointercancel",()=>{
  cancelstroke()
  touches.clear()
  pinch=null
  gesturing=false
  tap=null
})
workspace.addEventListener("lostpointercapture",e=>{
  if(!touches.has(e.pointerId))return
  touches.delete(e.pointerId)
  drawing=false
  last=null
  if(touches.size<2)pinch=null
  if(!touches.size)gesturing=false
})

document.querySelector(".workspace").addEventListener("wheel",e=>{
  if(!e.ctrlKey)return
  e.preventDefault()
  zoomat(zoom*Math.exp(-e.deltaY*.005),{x:e.clientX,y:e.clientY})
},{passive:false})

function changezoom(factor) {
  const rectangle=document.querySelector(".stage").getBoundingClientRect()
  zoomat(zoom*factor,{x:rectangle.x+rectangle.width/2,y:rectangle.y+rectangle.height/2})
}

document.querySelector(".zoomin").addEventListener("click",()=>changezoom(1.5))
document.querySelector(".zoomout").addEventListener("click",()=>changezoom(1/1.5))
document.querySelector(".zoomfit").addEventListener("click",()=>{
  zoom=1
  pan={x:0,y:0}
  viewtransform()
})

document.querySelector(".bar").addEventListener("click",e=>{
  const b=e.target.closest(".tool")
  if(!b)return
  selecttool(b.dataset.tool)
})
document.querySelector(".color").addEventListener("input",e=>{color=e.target.value})
document.querySelector(".size").addEventListener("input",e=>{size=+e.target.value; document.querySelector(".sizevalue").value=size})
document.querySelector(".tsize").addEventListener("input",e=>{tsize=+e.target.value; document.querySelector(".tsizevalue").value=tsize})
document.querySelector(".refresh").addEventListener("click",async()=>{
  try {
    remember()
    await loaddoodle()
    document.querySelector(".bg").src="/banner.png?"+Date.now()
    document.querySelector(".overlays").src="/overlay.png?"+Date.now()
    toast("Refreshed")
  } catch {toast("Refresh failed")}
})
document.querySelector(".undo").addEventListener("click",undo)
document.querySelector(".redo").addEventListener("click",redo)

function toast(msg) {const t=document.querySelector(".toast"); t.textContent=msg; t.classList.add("show"); setTimeout(()=>t.classList.remove("show"),1800)}

async function save() {
  const c=document.createElement("canvas"); c.width=bw; c.height=bh
  const cx=c.getContext("2d"); cx.drawImage(strokes,0,0); cx.drawImage(texts,0,0)
  try {
    if(revision===null)await loadrevision()
    const r=await fetch("/save",{method:"POST",headers:{"If-Match":String(revision)},body:c.toDataURL("image/png")})
    const result=await r.json()
    if(r.ok) {revision=result.revision; toast("Saved")}
    else toast(r.status===409?"Drawing changed. Refresh before saving":"Save failed")
  } catch {toast("Save failed")}
}
async function clearall() {
  if(!confirm("clear all doodles?"))return
  remember()
  sctx.clearRect(0,0,bw,bh); textobjs=[]; rendertexts()
  try {
    if(revision===null)await loadrevision()
    const response=await fetch("/clear",{method:"POST",headers:{"If-Match":String(revision)}})
    const result=await response.json()
    if(response.ok) {revision=result.revision; toast("Cleared")}
    else toast(response.status===409?"Drawing changed. Refresh before clearing":"Clear failed")
  } catch {toast("Clear failed")}
}

async function loadrevision() {
  const response=await fetch("/revision")
  if(!response.ok)throw new Error("Drawing unavailable")
  revision=(await response.json()).revision
}

async function loaddoodle() {
  const response=await fetch("/doodle.png?"+Date.now())
  if(!response.ok)throw new Error("Drawing unavailable")
  const next=response.headers.get("ETag")
  if(response.status===204) {
    sctx.clearRect(0,0,bw,bh)
  } else {
    const url=URL.createObjectURL(await response.blob())
    try {
      const image=new Image()
      await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=reject;image.src=url})
      sctx.clearRect(0,0,bw,bh)
      sctx.drawImage(image,0,0,bw,bh)
    } finally {URL.revokeObjectURL(url)}
  }
  textobjs=[]
  rendertexts()
  if(next!==null)revision=next.replaceAll(String.fromCharCode(34),"")
  else await loadrevision()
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
loaddoodle().catch(()=>toast("Drawing unavailable"))
fitstage()
</script>
</body>
</html>"""

#*//////////////////////////////////////////////////////////////////////*#

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, ctype, body, headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, path, revision=None):
        if path and os.path.exists(path):
            with open(path, "rb") as f:
                self._send(200, "image/png", f.read(), {"ETag": "\"" + str(revision) + "\""} if revision is not None else None)
        else:
            self._send(404, "text/plain", b"missing")

    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route == "/":
            self._send(200, "text/html; charset=utf-8", PAGE.encode("utf-8"))
        elif route == "/banner.png":
            self._serve_file(_paths["banner"])
        elif route == "/doodle.png":
            if _paths["cloud"] and _paths["cloud"].enabled:
                try:
                    _paths["cloud"].pull(Path(_paths["doodle"]).parent.parent)
                except Exception:
                    logging.exception("could not refresh cloud drawing")
            if _paths["doodle"] and os.path.exists(_paths["doodle"]):
                client = _paths["cloud"]
                self._serve_file(_paths["doodle"], client.doodlerevision if client and client.enabled else localrevision())
            else:
                self._send(204, "image/png", b"")
        elif route == "/overlay.png":
            self._serve_file(_paths["overlay"])
        elif route == "/revision":
            try:
                client = _paths["cloud"]
                revision = client.revision() if client and client.enabled else localrevision()
                self._send(200, "application/json", json.dumps({"revision": revision}).encode())
            except Exception:
                self._send(502, "application/json", b'{"error":"Drawing unavailable"}')
        elif route == "/favicon.ico":
            self._send(204, "image/x-icon", b"")
        else:
            self._send(404, "text/plain", b"not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        if self.path in ("/save", "/clear"):
            client = _paths["cloud"]
            if client and client.enabled:
                try:
                    result = client.savedoodle(Path(_paths["doodle"]).parent.parent, body,
                                               self.headers.get("If-Match", ""), clear=self.path == "/clear")
                    self._send(200, "application/json", json.dumps(result).encode())
                except Exception as error:
                    response = getattr(error, "response", None)
                    code = 409 if response is not None and response.status_code == 409 else 502
                    self._send(code, "application/json", b'{"error":"Save failed"}')
                return
            if self.headers.get("If-Match") != str(localrevision()):
                self._send(409, "application/json", b'{"error":"Drawing changed"}')
                return
        if self.path == "/save":
            try:
                raw = body.decode("utf-8")
                png = base64.b64decode(raw.split(",", 1)[1] if "," in raw else raw)
                with imagefile.open(io.BytesIO(png)) as image:
                    if image.size != (900, 300):
                        raise ValueError("invalid drawing dimensions")
                    image.load()
                savelocal(png)
                logging.info("webui: doodle saved")
                self._send(200, "application/json", json.dumps({"revision": localrevision()}).encode())
            except Exception as e:
                logging.error(f"webui save failed: {e}")
                self._send(500, "application/json", b'{"ok":false}')
        elif self.path == "/clear":
            try:
                output = io.BytesIO()
                imagefile.new("RGBA", (900, 300)).save(output, format="PNG")
                savelocal(output.getvalue())
                logging.info("webui: doodle cleared")
                self._send(200, "application/json", json.dumps({"revision": localrevision()}).encode())
            except Exception:
                self._send(500, "application/json", b'{"ok":false}')
        else:
            self._send(404, "text/plain", b"not found")

#//////////////////////////////////////////////////////////////////////#

def localrevision():
    path = Path(_paths["doodle"])
    return str(path.stat().st_mtime_ns) if path.exists() else "0"


def savelocal(data):
    path = Path(_paths["doodle"])
    if path.exists():
        folder = path.parent.parent / ".claude" / "doodles"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (str(time.time_ns()) + ".png")).write_bytes(path.read_bytes())
    temporary = path.with_suffix(".tmp")
    with temporary.open("wb") as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)


def start(banner_path, doodle_path, host="127.0.0.1", port=8731, overlay_path=None, client=None):
    _paths["banner"] = banner_path
    _paths["doodle"] = doodle_path
    _paths["overlay"] = overlay_path
    _paths["cloud"] = client
    try:
        srv = ThreadingHTTPServer((host, port), Handler)
    except OSError as e:
        logging.error(f"webui could not bind {host}:{port}: {e}")
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    logging.info(f"webui: doodle editor at http://{host}:{port}")
    return srv
