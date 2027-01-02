#!/usr/bin/env python3
"""DeckForge — presentation builder (dev server, Python stdlib only).

Run:  python server.py            # then open http://127.0.0.1:8420
Options:  --port 9000   --host 0.0.0.0
"""

import argparse
import datetime
import hmac
import html as _html
import http.cookies as _cookies
import json
import os
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import analyzer
import notetaker
import renderer
from scenarios import map_owner
from store import Store, _refresh_remote_history, _refresh_remote_decks

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
SERVER_VERSION = "DeckForge/1.4"

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".wasm": "application/wasm",
    ".mjs": "application/javascript; charset=utf-8",
    ".onnx": "application/octet-stream",
    ".bin": "application/octet-stream",
}

store = Store()

# -- optional authentication -------------------------------------------------
# Set the AUTH_PASSWORD environment variable to protect a deployed instance.
# When unset (local dev), the app behaves exactly as before — open access.
AUTH_PASSWORD = os.environ.get("AUTH_PASSWORD", "").strip()
AUTH_TTL = 12 * 3600  # session lifetime (sliding)
_SESSIONS = {}        # token -> expiry epoch
_SESS_LOCK = threading.Lock()
_LOGIN_ATTEMPTS = {}  # ip -> [attempt epochs]

LOGIN_PAGE = ("""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">"""
    "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
    "<title>DeckForge — Sign in</title>"
    "<style>"
    "body{font-family:'Segoe UI',Arial,sans-serif;background:#0e1320;color:#e6edf7;margin:0;"
    "min-height:100vh;display:flex;align-items:center;justify-content:center}"
    ".card{background:#171e30;border:1px solid #253049;border-radius:14px;padding:40px 36px;"
    "width:340px;box-shadow:0 10px 30px rgba(0,0,0,.35)}"
    "h1{font-size:20px;margin:0 0 4px;letter-spacing:.3px}"
    "p{color:#8fa1c4;font-size:13px;margin:0 0 22px}"
    "input{width:100%;box-sizing:border-box;padding:11px 12px;border-radius:8px;border:1px solid #2c3a5c;"
    "background:#0e1320;color:#e6edf7;font-size:14px;margin-bottom:14px}"
    "input:focus{outline:none;border-color:#38bdf8}"
    "button{width:100%;padding:11px;border:0;border-radius:8px;background:#0ea5e9;color:#04121c;"
    "font-weight:700;font-size:14px;cursor:pointer}"
    "button:hover{background:#38bdf8}"
    ".err{color:#f87171;font-size:13px;margin:0 0 12px;min-height:16px}"
    "</style></head><body>"
    "<form class=\"card\" id=\"f\" method=\"post\">"
    "<h1>DeckForge</h1><p>Table Top Exercise Builder — restricted access</p>"
    "<input type=\"password\" id=\"p\" placeholder=\"Password\" autofocus autocomplete=\"current-password\">"
    "<p class=\"err\" id=\"e\"></p><button type=\"submit\">Sign in</button></form>"
    "<script>"
    "const f=document.getElementById('f'),p=document.getElementById('p'),e=document.getElementById('e');"
    "f.addEventListener('submit',async ev=>{ev.preventDefault();e.textContent='';"
    "const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},"
    "body:JSON.stringify({password:p.value})});"
    "if(r.ok){location.href='/';}else{e.textContent=(await r.json().catch(()=>({}))).error||'Wrong password.';}});"
    "</script></body></html>")

LAYOUTS = ("title", "content", "section", "blank")

DOC_STYLE = (
    "body{font-family:Georgia,'Times New Roman',serif;max-width:720px;margin:40px auto;"
    "padding:0 28px;color:#1f2430;line-height:1.65;background:#fff}"
    "h1,h2,h3,h4{font-family:'Segoe UI',Arial,sans-serif;color:#111827;line-height:1.25}"
    "h1{font-size:26px;margin:8px 0 4px;letter-spacing:.4px}h2{font-size:18px;"
    "border-bottom:1px solid #e5e7eb;padding-bottom:6px;margin:28px 0 10px}"
    "h3{font-size:15px;margin:18px 0 6px}p{margin:8px 0}"
    "table{border-collapse:collapse;width:100%;margin:12px 0;font-size:13.5px}"
    "th,td{border:1px solid #d7dce6;padding:7px 10px;text-align:left}"
    "th{background:#f4f6fa;font-family:'Segoe UI',Arial,sans-serif;font-weight:600}"
    ".muted{color:#6b7280;font-size:12.5px}.total{margin-top:16px;font-size:15px}"
    ".meta{margin:18px 0}.meta th{width:90px;background:none;border:none}"
    ".meta td{border:none}.meta tr{border-bottom:1px solid #eef1f6}"
    "code{background:#f3f4f6;padding:1px 5px;border-radius:4px;font-size:12.5px}"
    "blockquote{border-left:3px solid #e5e7eb;margin:10px 0;padding:2px 16px;color:#4b5563}"
    "hr{border:none;border-top:1px solid #e5e7eb;margin:24px 0}"
    "ul,ol{margin:8px 0;padding-left:24px}li{margin:3px 0}"
    "pre{background:#f6f8fb;border:1px solid #e5e7eb;padding:12px;overflow:auto;border-radius:6px}"
)

HANDOUT_CSS = (
    ".handout-slide{page-break-after:always}"
    ".handout-slide:last-child{page-break-after:auto}"
    ".handout-label{font-family:'Segoe UI',Arial,sans-serif;font-size:11.5px;font-weight:700;"
    "letter-spacing:.8px;text-transform:uppercase;color:#9aa3b8;border-bottom:1px solid #e5e7eb;"
    "padding-bottom:8px;margin-bottom:4px}"
)

AFTERACTION_CSS = (
    ".report-head{font-family:'Segoe UI',Arial,sans-serif;text-align:center;margin:6px 0 4px}"
    ".report-head h1{font-size:30px;margin:0 0 2px;letter-spacing:.4px}"
    ".report-head p{color:#6b7280;font-size:13px;margin:2px 0}"
    ".report-head .framework{font-size:11.5px;color:#6d28d9;font-weight:600;letter-spacing:.3px;margin-top:8px}"
    ".aar-meta{margin:18px 0 6px;border:0}"
    ".aar-meta td{border:none;padding:5px 10px;font-size:13px;background:#fff}"
    ".aar-meta td.k{width:150px;color:#6b7280;font-weight:600;font-family:'Segoe UI',Arial,sans-serif;"
    "background:#fafbfd}"
    ".aar-meta tr{border-bottom:1px solid #eef1f6}"
    ".aar-callout{border-left:4px solid #7c3aed;background:#f7f5ff;padding:12px 16px;margin:14px 0;"
    "border-radius:0 8px 8px 0;color:#3b3663;font-size:14px;line-height:1.6}"
    ".aar-callout b{color:#4c1d95}"
    ".aar-note{color:#6b7280;font-size:12px;font-style:italic;margin:6px 0 0}"
    ".aar-section h2{font-size:19px;margin:30px 0 8px}"
    "table{font-size:12.5px}"
    "th,td{padding:6px 9px;vertical-align:top}"
    "ol,ul{margin:8px 0;padding-left:24px}li{margin:4px 0;font-size:13.5px}"
)

# Standalone HTML presentation. Slides are designed on a 1280x720 canvas and
# scaled to fit the viewport, so typography is deterministic and printing can
# simply drop the transform. %%TITLE%% / %%SLIDES%% are replaced at export time.
PRESENT_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%%TITLE%%</title>
<style>
html, body { margin: 0; height: 100%; overflow: hidden; background: #0b0e15; }
.stage {
  position: fixed; inset: 0;
  background:
    radial-gradient(1200px 640px at 50% -12%, rgba(108,123,255,.16), transparent 62%),
    radial-gradient(900px 500px at 108% 112%, rgba(160,107,255,.10), transparent 55%),
    #0b0e15;
}
/* One uniform dark palette for every slide layout (title | content | section | blank) */
.slide {
  position: absolute; left: 50%; top: 50%; width: 1280px; height: 720px;
  margin: -360px 0 0 -640px; background: #0f1322; border-radius: 6px; overflow: hidden;
  box-shadow: 0 34px 90px rgba(0,0,0,.55);
  transform: scale(var(--scale, 1)); display: none;
}
.slide.active { display: block; animation: fade .22s ease-out; }
@keyframes fade { from { opacity: 0; } }
.slide .inner {
  position: absolute; inset: 0; padding: 64px 84px; box-sizing: border-box;
  font-family: Georgia, 'Times New Roman', serif; color: #dfe4f0; line-height: 1.5;
  overflow-x: hidden; overflow-y: auto;
  background:
    radial-gradient(900px 480px at 50% -18%, rgba(108,123,255,.14), transparent 60%),
    #0f1322;
}
.slide .inner h1 { font-size: 54px; margin: 4px 0 16px; color: #ffffff; line-height: 1.15; }
.slide .inner h2 { font-size: 32px; margin: 0 0 16px; padding-bottom: 10px;
  border-bottom: 2px solid rgba(108,123,255,.55); color: #ffffff; letter-spacing: .2px; }
.slide .inner h3 { font-size: 23px; margin: 14px 0 6px; color: #ffffff; }
.slide .inner p { font-size: 21px; margin: 10px 0; color: #dfe4f0; }
.slide .inner strong { color: #ffffff; }
.slide .inner ul, .slide .inner ol { margin: 12px 0; padding-left: 32px; }
.slide .inner li { font-size: 21px; margin: 7px 0; }
.slide .inner table { border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 19px; }
.slide .inner th, .slide .inner td { border: 1px solid #2a3352; padding: 9px 12px; text-align: left; }
.slide .inner th { background: #1a2034; color: #ffffff; font-family: 'Segoe UI', Arial, sans-serif; font-weight: 600; }
.slide .inner td { background: rgba(255,255,255,.02); }
.slide .inner code { background: #1a2034; color: #aeb6f0; padding: 1px 6px; border-radius: 5px; font-size: 19px; }
.slide .inner blockquote { border-left: 3px solid #4b5478; margin: 12px 0; padding: 2px 18px; color: #aeb6cc; }
.slide .inner .muted { color: #8b93b8; font-size: 17px; }
.slide .inner pre { background: #161b2c; border: 1px solid #2a3352; color: #dfe4f0; padding: 14px; border-radius: 8px; font-size: 18px; }
.slide.title .inner, .slide.section .inner {
  display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center;
}
.slide.title h1 { font-size: 72px; margin: 0 0 22px; letter-spacing: .4px; }
.slide.title h2 { border: none; padding: 0; font-size: 30px; color: #aeb6cc; }
.slide.title p { font-size: 28px; color: #8b93b8; margin: 0; }
.slide.section h1 { color: #ffffff; font-size: 62px; letter-spacing: .5px; margin: 0 0 18px; }
.slide.section p { color: #aeb6cc; font-size: 26px; margin: 0; }
/* Closing slide: the wrap-up block is sparse, so centre it in the canvas */
.slide.closing-thanks .inner {
  display: flex; flex-direction: column; justify-content: center;
}
.slide.blank .inner { padding: 0; }
.empty-deck {
  position: fixed; left: 50%; top: 50%; transform: translate(-50%, -50%);
  color: #8b93b8; font-family: 'Segoe UI', Arial, sans-serif; font-size: 20px;
}
.controls {
  position: fixed; left: 50%; bottom: 22px; transform: translateX(-50%);
  display: flex; align-items: center; gap: 6px; z-index: 20;
  background: rgba(19,23,34,.85); border: 1px solid rgba(108,123,255,.35);
  border-radius: 999px; padding: 7px 10px; backdrop-filter: blur(8px);
}
.controls button {
  width: 34px; height: 34px; border-radius: 50%; border: 0; cursor: pointer;
  background: rgba(108,123,255,.18); color: #fff; font-size: 18px; line-height: 1;
  transition: background .15s;
}
.controls button:hover { background: rgba(108,123,255,.42); }
.controls .counter {
  color: #c9d1e5; font-family: 'Segoe UI', Arial, sans-serif; font-size: 13px;
  font-weight: 600; padding: 0 8px; min-width: 60px; text-align: center;
}
.progress { position: fixed; top: 0; left: 0; height: 4px; width: 100%; z-index: 21;
  background: rgba(108,123,255,.15); }
.progress i { display: block; height: 100%; width: 0;
  background: linear-gradient(90deg, #6c7bff, #a06bff); transition: width .25s; }
@media print {
  html, body { overflow: visible; background: #fff; }
  .stage { position: static; background: none; }
  .slide { position: relative; left: auto; top: auto; margin: 0 auto; width: 100%;
    height: auto; transform: none; border-radius: 0; box-shadow: none;
    display: block !important; page-break-after: always; }
  .slide .inner { position: static; padding: 48px 60px; overflow: visible;
    background: none !important; color: #1f2430; }
  .slide .inner h1, .slide .inner h2, .slide .inner h3, .slide .inner strong { color: #111827; }
  .slide .inner h2 { border-bottom-color: #e5e7eb; }
  .slide .inner p { color: #1f2430; }
  .slide .inner th { background: #f4f6fa; color: #111827; }
  .slide .inner th, .slide .inner td { border-color: #d7dce6; }
  .slide .inner td { background: none; }
  .slide .inner code, .slide .inner pre { background: #f6f8fb; color: #1f2430; border-color: #e5e7eb; }
  .slide .inner blockquote { border-color: #e5e7eb; color: #4b5563; }
  .slide .inner .muted { color: #6b7280; }
  .slide.title h2, .slide.title p, .slide.section p { color: #4b5563; }
  .controls, .progress { display: none !important; }
}
%%INJECT_CSS%%
</style>
</head>
<body>
<div class="stage" id="stage">
%%SLIDES%%
</div>
<div class="progress"><i id="bar"></i></div>
<div class="controls">
  <button id="prev" title="Previous (←)">&#8249;</button>
  <span class="counter" id="counter">1 / 1</span>
  <button id="next" title="Next (→)">&#8250;</button>
  <button id="fs" title="Fullscreen (F)">&#9226;</button>
</div>
%%INJECT_HTML%%
<script>
(function () {
  var slides = Array.prototype.slice.call(document.querySelectorAll('.slide'));
  var n = slides.length, i = -1;
  var counter = document.getElementById('counter');
  var bar = document.getElementById('bar');
  function show(k) {
    i = Math.max(0, Math.min(n - 1, k));
    slides.forEach(function (s, j) { s.classList.toggle('active', j === i); });
    if (counter) counter.textContent = (n ? i + 1 : 0) + ' / ' + n;
    if (bar) bar.style.width = (n > 1 ? (i / (n - 1)) * 100 : n ? 100 : 0) + '%';
  }
  function fit() {
    var maxH = 720;
    slides.forEach(function (s) { var h = parseInt(s.getAttribute('data-h') || '720', 10); if (h > maxH) maxH = h; });
    var s = Math.min(window.innerWidth / 1280, window.innerHeight / maxH);
    document.documentElement.style.setProperty('--scale', String(s));
  }
  function next() { show(i + 1); }
  function prev() { show(i - 1); }
  function toggleFs() {
    // When embedded in the app, delegate to the host so the whole present
    // overlay (Exit button included) goes fullscreen instead of just this
    // iframe. Standalone exports fall back to fullscreening the document.
    var host = (window.parent && window.parent !== window) ? window.parent : null;
    if (host && typeof host.deckForgeToggleFullscreen === 'function') {
      host.deckForgeToggleFullscreen();
      return;
    }
    if (document.fullscreenElement) { if (document.exitFullscreen) document.exitFullscreen(); }
    else { var el = document.documentElement;
      (el.requestFullscreen || function () {}).call(el); }
  }
  window.addEventListener('resize', fit);
  document.addEventListener('keydown', function (e) {
    // Never hijack keyboard when the user is typing in a textarea or input.
    var t = e.target;
    if (t && (t.tagName === 'TEXTAREA' || t.tagName === 'INPUT' || t.contentEditable === 'true')) return;
    if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown' || e.key === 'Enter') {
      e.preventDefault(); next();
    } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
      e.preventDefault(); prev();
    } else if (e.key === 'Home') { e.preventDefault(); show(0); }
    else if (e.key === 'End') { e.preventDefault(); show(n - 1); }
    else if (e.key.toLowerCase() === 'f') { toggleFs(); }
    else if (e.key === 'Escape') {
      if (document.fullscreenElement) { if (document.exitFullscreen) document.exitFullscreen(); }
      else { try { parent.postMessage({ type: 'deckforge:exit' }, '*'); } catch (err) {} }
    }
  });
  var nextBtn = document.getElementById('next'), prevBtn = document.getElementById('prev');
  if (nextBtn) nextBtn.addEventListener('click', next);
  if (prevBtn) prevBtn.addEventListener('click', prev);
  var fsBtn = document.getElementById('fs');
  if (fsBtn) fsBtn.addEventListener('click', toggleFs);
  var x0 = null;
  document.addEventListener('touchstart', function (e) { x0 = e.changedTouches[0].clientX; }, { passive: true });
  document.addEventListener('touchend', function (e) {
    if (x0 == null) return;
    var dx = e.changedTouches[0].clientX - x0;
    if (Math.abs(dx) > 60) { if (dx < 0) next(); else prev(); }
    x0 = null;
  }, { passive: true });
  fit();
  show(0);
})();
</script>
%%INJECT_JS%%
</body>
</html>
"""


def _render_slide_html(s):
    """Render one slide's body to HTML, never raising."""
    try:
        return renderer.render(s.get("body") or "", s.get("data") or {}, html_mode=True)["html"]
    except Exception as exc:  # noqa: BLE001 - surface renderer bugs inside the slide
        return "<p class='muted'>[Render error: %s]</p>" % _html.escape(str(exc))


# --------------------------------------------------------------------------- #
# Integrated inject interactivity for the exported presentation.             #
# Each Inject #N slide gets an inline team-response widget; Hotwash and      #
# After Action slides get a recorded-responses log. Self-contained so the     #
# exported .html works without the app.                                      #
# --------------------------------------------------------------------------- #
INJECT_CSS = (
    # Interactive slides can run taller than the 720p canvas (many roles, long
    # responses). Their inner box scrolls, with room above the fixed controls.
    '.slide.inj-slide .inner,.slide.roles .inner,.slide.log-slide .inner{padding-bottom:110px}'
    '.slide.inj-slide .inner,.slide.roles .inner{overflow-y:auto}'
    # Inject slides use the centred section layout. When the role form makes
    # them taller than the canvas, start at the top so nothing is cut off above.
    '.slide.inj-slide .inner{justify-content:flex-start}'
    '.inj-widget{margin-top:22px;border-top:1px solid rgba(108,123,255,.4);padding-top:16px}'
    '.inj-widget .inj-ta{width:100%;box-sizing:border-box;background:#0d1220;color:#e6e9f2;'
    'border:1px solid rgba(255,255,255,.16);border-radius:8px;padding:12px 16px;'
    'font:16px/1.5 Segoe UI,Arial,sans-serif;min-height:230px;resize:vertical}'
    '.inj-widget .inj-ta:focus{outline:none;border-color:#6c7bff;box-shadow:0 0 0 3px rgba(108,123,255,.18)}'
    '.inj-widget .inj-saved{margin-top:10px;font-size:16px;color:#a7f3d0;'
    'background:rgba(16,185,129,.1);border:1px solid rgba(16,185,129,.35);'
    'border-radius:8px;padding:10px 14px;white-space:pre-wrap}'
    '.inj-widget .inj-next{margin-top:12px;background:#6c7bff;color:#fff;border:0;'
    'border-radius:8px;padding:10px 20px;font:600 14px Segoe UI,Arial,sans-serif;cursor:pointer}'
    '.inj-widget .inj-next:hover{background:#5a68f0}'
    '.inj-widget .inj-note{color:#8b93b8;font-size:16px;font-style:italic;margin:2px 0 8px}'
    '.role-pick{margin-top:22px;border-top:1px solid rgba(108,123,255,.4);padding-top:16px}'
    '.role-opts{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px;margin:10px 0 12px}'
    '.role-opt{display:flex;align-items:flex-start;gap:9px;background:#141a2a;border:1px solid rgba(255,255,255,.1);'
    'border-radius:8px;padding:9px 12px;cursor:pointer;font:14px Segoe UI,Arial,sans-serif;color:#e6e9f2}'
    '.role-opt:hover{border-color:#6c7bff}'
    '.role-opt input{accent-color:#6c7bff;margin-top:2px}'
    '.role-opt .ro-owner{display:block;font-size:11.5px;color:#8b93b8;margin-top:1px}'
    '.role-confirm{margin-top:12px;background:#6c7bff;color:#fff;border:0;border-radius:8px;padding:10px 20px;'
    'font:600 14px Segoe UI,Arial,sans-serif;cursor:pointer}'
    '.role-confirm:hover{background:#5a68f0}'
    '.role-item{display:flex;flex-direction:column;min-width:0}'
    '.role-name-input{width:100%;box-sizing:border-box;margin-top:4px;background:#0d1220;color:#e6e9f2;'
    'border:1px solid rgba(255,255,255,.16);border-radius:6px;padding:5px 9px;'
    'font:12px Segoe UI,Arial,sans-serif}'
    '.role-name-input:focus{outline:none;border-color:#6c7bff;box-shadow:0 0 0 2px rgba(108,123,255,.18)}'
    '.role-name-input[hidden]{display:none}'
    '.role-pick .inj-saved{white-space:pre-wrap}'
    # Roles slide: compact layout so the full roster + picker fit the 720p canvas
    '.slide.roles .inner h2{margin:0 0 10px;padding-bottom:6px}'
    '.slide.roles .inner table{font-size:15px;margin:10px 0}'
    '.slide.roles .inner th,.slide.roles .inner td{padding:5px 10px;font-size:15px}'
    '.slide.roles .role-pick{margin-top:12px;padding-top:10px}'
    '.slide.roles .role-opts{gap:6px;margin:8px 0 10px}'
    '.slide.roles .role-opt{padding:6px 10px;font-size:13.5px;gap:7px}'
    '.slide.roles .role-opt .ro-owner{display:inline;font-size:11px;margin-left:6px}'
    '.slide.roles .role-name-input{margin-top:3px;padding:4px 7px;font-size:11.5px}'
    '.slide.roles .role-confirm{margin-top:8px;padding:8px 16px;font-size:13px}'
    # After Action slide: taller canvas + compact type so the full report fits.
    # overflow-y:auto is a safety net — content never clips, it scrolls.
    '.slide.aar-slide{height:940px;margin:-470px 0 0 -640px}'
    '.slide.aar-slide .inner{overflow-y:auto;padding:44px 76px}'
    '.slide.aar-slide .inner h2{font-size:24px;margin:0 0 8px;padding-bottom:5px}'
    '.slide.aar-slide .inner h3{font-size:14.5px;margin:9px 0 3px}'
    '.slide.aar-slide .inner p,.slide.aar-slide .inner li{font-size:13px;margin:3px 0}'
    '.slide.aar-slide .inner ul,.slide.aar-slide .inner ol{margin:6px 0;padding-left:22px}'
    '.slide.aar-slide .inner table{font-size:12px;margin:6px 0}'
    '.slide.aar-slide .inner th,.slide.aar-slide .inner td{padding:3px 7px;font-size:12px}'
    '.slide.aar-slide .inj-log{margin-top:10px;padding-top:8px}'
    '.slide.aar-slide .inj-log .inj-log-item{padding:6px 10px;margin:5px 0}'
    '.slide.aar-slide .inj-log h4{font-size:12.5px}'
    '.inj-log{margin-top:26px;border-top:2px dashed rgba(108,123,255,.45);padding-top:14px}'
    '.inj-log h4{margin:0 0 10px;color:#ffffff;font:700 15px Segoe UI,Arial,sans-serif;'
    'letter-spacing:.6px;text-transform:uppercase}'
    '.inj-log .inj-log-item{margin:8px 0;padding:10px 14px;background:rgba(255,255,255,.03);'
    'border:1px solid rgba(255,255,255,.1);border-radius:8px}'
    '.inj-log .inj-log-item b{color:#00f0ff;font-family:Segoe UI,Arial,sans-serif}'
    '.inj-log .inj-log-item .r{color:#a7f3d0;display:block;margin-top:4px;white-space:pre-wrap}'
    '.inj-log .inj-log-empty{color:#8b93b8;font-style:italic}'
    # Per-role response sections
    '.role-section{margin-top:10px;border:1px solid rgba(108,123,255,.25);border-radius:8px;padding:10px 12px;background:rgba(108,123,255,.04)}'
    '.role-section .role-label{font:700 13px Segoe UI,Arial,sans-serif;color:#a5b4fc;margin-bottom:4px;display:flex;align-items:center;gap:6px}'
    '.role-section .role-label .role-dot{width:8px;height:8px;border-radius:50%;display:inline-block}'
    '.role-section .role-ta{width:100%;box-sizing:border-box;background:#0d1220;color:#e6e9f2;'
    'border:1px solid rgba(255,255,255,.12);border-radius:6px;padding:8px 10px;'
    'font:13px/1.3 Segoe UI,Arial,sans-serif;height:60px;resize:vertical}'
    '.role-section .role-ta:focus{outline:none;border-color:#6c7bff;box-shadow:0 0 0 2px rgba(108,123,255,.15)}'
    '.role-section .role-saved{margin-top:4px;padding:4px 8px;background:rgba(16,185,129,.08);'
    'border:1px solid rgba(16,185,129,.25);border-radius:6px;color:#a7f3d0;white-space:pre-wrap;'
    'font:12px/1.3 Segoe UI,Arial,sans-serif}'
    '.role-sections-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}'
    '.role-sections-grid.single-col{grid-template-columns:1fr}'
    # Decision slide per-role sections
    '.dec-role-section{margin-top:8px;padding:8px 10px;background:rgba(251,191,36,.04);'
    'border:1px solid rgba(251,191,36,.2);border-radius:6px}'
    '.dec-role-section .dec-role-label{font:600 12px Segoe UI,Arial,sans-serif;color:#fbbf24;margin-bottom:3px}'
    '.dec-role-section .dec-role-ta{width:100%;box-sizing:border-box;background:#0d1220;color:#e6e9f2;'
    'border:1px solid rgba(255,255,255,.12);border-radius:5px;padding:5px 8px;'
    'font:12px/1.3 Segoe UI,Arial,sans-serif;height:36px;resize:none}'
    '.dec-role-section .dec-role-ta:focus{outline:none;border-color:#fbbf24}'
    '.dec-role-section .dec-role-saved{padding:3px 6px;background:rgba(251,191,36,.06);'
    'border:1px solid rgba(251,191,36,.2);border-radius:5px;color:#fde68a;'
    'white-space:pre-wrap;font:11px/1.3 Segoe UI,Arial,sans-serif}'
    # Inject/Decision log per-role display
    '.inj-log .role-log-group{margin:6px 0;padding:8px 10px;background:rgba(108,123,255,.06);'
    'border:1px solid rgba(108,123,255,.15);border-radius:6px}'
    '.inj-log .role-log-group .rlg-role{font:700 12px Segoe UI,Arial,sans-serif;color:#a5b4fc;margin-bottom:3px}'
    '.inj-log .role-log-group .rlg-response{color:#a7f3d0;white-space:pre-wrap;font-size:12px}'
)

# Placeholder for inject widget — dynamically filled by JS based on selected roles
INJECT_WIDGET_HTML = (
    '<div class="inj-widget" data-role-inject="1">'
    '<div class="inj-note">Record each team member\u2019s response at this decision point.</div>'
    '<div class="role-sections-grid" data-role-grid></div>'
    '<div class="inj-saved" hidden></div>'
    '<button class="inj-next">Save &amp; next inject \u2192</button>'
    '</div>'
)

DECISION_CSS = (
    '.slide.content.dec-slide .inner{overflow-y:auto;padding-bottom:80px}'
    '.dec-widget{margin-top:12px;border-top:1px solid rgba(255,193,7,.4);padding-top:10px}'
    '.dec-widget .dec-note{color:#fbbf24;font:italic 12px Segoe UI,Arial,sans-serif;margin-bottom:4px}'
    '.dec-widget .dec-q{margin-bottom:6px}'
    '.dec-widget .dec-q-label{color:#93c5fd;font:600 12px Segoe UI,Arial,sans-serif;margin-bottom:2px}'
    '.dec-widget .dec-q-ta{width:100%;box-sizing:border-box;background:#0d1220;color:#e6e9f2;'
    'border:1px solid rgba(255,255,255,.16);border-radius:6px;padding:6px 10px;'
    'font:13px/1.3 Segoe UI,Arial,sans-serif;height:44px;resize:none}'
    '.dec-widget .dec-q-ta:focus{outline:none;border-color:#fbbf24;box-shadow:0 0 0 3px rgba(251,191,36,.18)}'
    '.dec-widget .dec-saved{margin-top:4px;padding:4px 8px;background:rgba(251,191,36,.08);'
    'border:1px solid rgba(251,191,36,.3);border-radius:6px;color:#fde68a;white-space:pre-wrap;'
    'font:12px/1.3 Segoe UI,Arial,sans-serif}'
    '.dec-widget .dec-save{display:block;margin:6px auto 0;background:#f59e0b;color:#000;border:0;'
    'border-radius:8px;padding:7px 22px;font:700 13px Segoe UI,Arial,sans-serif;cursor:pointer}'
    '.dec-widget .dec-save:hover{background:#d97706}'
    '.slide.dec-slide .inner h2{font-size:22px;margin:0 0 6px;padding-bottom:5px}'
    '.slide.dec-slide .inner h3{font-size:12px;margin:2px 0 1px}'
    '.slide.dec-slide .inner blockquote{margin:1px 0 4px;padding:3px 8px;font-size:11px}'
    '.slide.dec-slide .inner p{margin:1px 0}'
)

def decision_widget_html(pairs):
    """Build a per-question, per-role response widget for a Decision slide.

    Each pair is {question, response}; we render a labeled textarea for each
    question so the facilitator can type the team's answer during the live
    presentation. Role-specific textareas are dynamically added by JS.
    """
    if not pairs:
        return ''
    q_parts = []
    for i, p in enumerate(pairs or []):
        q = _html.escape(str(p.get('question') or ''), quote=True)
        q_parts.append(
            '<div class="dec-q" data-qidx="%d">'
            '<div class="dec-q-label">Q%d. %s</div>'
            '<div class="dec-role-sections" data-dec-role-sections></div>'
            '<div class="dec-q-saved" hidden></div>'
            '</div>' % (i, i + 1, q)
        )
    return (
        '<div class="dec-widget" data-decision="1">'
        '<div class="dec-note">\u26A0\uFE0F Record each team member\u2019s response to each question below.</div>'
        '<div class="dec-questions">' + ''.join(q_parts) + '</div>'
        '<button class="dec-save">Save responses \u2192</button>'
        '</div>'
    )

INJECT_LOG_HTML = '<div class="inj-log"></div>'

# Closing slide widget: a prominent button that ends the exercise and triggers
# generation of the After-Action Report + Executive Summary. Posts a message to
# the host app (which owns the export/download logic) via the same bridge the
# Exit/Fullscreen controls already use.
CLOSING_WIDGET_HTML = (
    '<div class="closing-widget">'
    '<div class="closing-note">Wrap up the post-exercise discussion, then generate '
    'the After-Action Report and Executive Summary.</div>'
    '<button class="closing-btn" id="closing-generate" '
    'onclick="try{if(window.parent&&window.parent!==window){window.parent.postMessage({type:\'deckforge:end-exercise\'},\'*\')}else{alert(\'Open this exercise in the DeckForge app to generate the report.\')}}catch(e){}">'
    'Generate AAR &amp; Executive Summary \u2192</button>'
    '<div class="closing-hint">The report downloads automatically when the exercise ends.</div>'
    '</div>'
)

CLOSING_CSS = (
    '.closing-widget{margin-top:26px;border-top:2px solid rgba(16,185,129,.5);'
    'padding-top:18px;text-align:center}'
    '.closing-widget .closing-note{color:#a7f3d0;font:italic 17px/1.4 Segoe UI,Arial,sans-serif;'
    'margin:0 auto 16px;max-width:720px}'
    '.closing-widget .closing-btn{background:#10b981;color:#052e16;border:0;border-radius:10px;'
    'padding:16px 34px;font:700 20px Segoe UI,Arial,sans-serif;cursor:pointer;'
    'box-shadow:0 6px 20px rgba(16,185,129,.35);letter-spacing:.3px}'
    '.closing-widget .closing-btn:hover{background:#059669}'
    '.closing-widget .closing-btn:disabled{background:#374151;color:#9ca3af;cursor:default;box-shadow:none}'
    '.closing-widget .closing-hint{color:#8b93b8;font:14px Segoe UI,Arial,sans-serif;margin-top:12px}'
)


def role_picker_html(roles):
    """Checkbox grid letting the team select which roles participate. Each
    checked role gets a names field under it (several names with commas)."""
    opts = []
    for r in (roles or []):
        role = _html.escape(str(r.get("role") or ""))
        role_attr = _html.escape(str(r.get("role") or ""), quote=True)
        owner = _html.escape(str(r.get("owner") or ""))
        opts.append(
            '<div class="role-item">'
            '<label class="role-opt"><input type="checkbox" value="%s">'
            '<span>%s<span class="ro-owner">%s</span></span></label>'
            '<input class="role-name-input" type="text" autocomplete="off" '
            'aria-label="Names for %s" placeholder="Names, comma separated" hidden>'
            '</div>'
            % (role_attr, role, owner, role_attr)
        )
    return (
        '<div class="role-pick">'
        '<div class="inj-note">Select the roles participating in this exercise, then confirm. '
        'Add names under each selected role, separate with commas.</div>'
        '<div class="role-opts">' + "\n".join(opts) + '</div>'
        '<button class="role-confirm">Confirm participating roles \u2192</button>'
        '<div class="inj-saved" hidden></div>'
        '</div>'
    )


INJECT_JS = r"""
<script>
(function () {
  var responses = {};          // slideIdx -> role -> response (for injects)
  var decResponses = {};       // slideIdx -> { questionIdx -> role -> response }
  var participatingRoles = []; // set when Roles slide is confirmed
  var participantNames = [];   // all participant names, unique
  var participantRoles = [];   // [{ role: '...', names: ['...'] }]
  var roleColors = ['#6c7bff','#a06bff','#f59e0b','#10b981','#ef4444','#38bdf8','#f472b6','#84cc16'];
  var slides = Array.prototype.slice.call(document.querySelectorAll('.slide'));
  var injectIdx = [];
  slides.forEach(function (s, i) { if (s.querySelector('.inj-widget')) injectIdx.push(i); });
  var injectLast = injectIdx.length ? injectIdx[injectIdx.length - 1] : -1;

  /* Background notetaker: report every saved response to the host app. */
  function noteCapture(kind, idx, payload) {
    try {
      if (!window.parent || window.parent === window) return;
      var data = payload || {};
      data.kind = kind;
      data.slide = idx;
      data.name = (slides[idx] && slides[idx].getAttribute('data-name')) || '';
      window.parent.postMessage({ type: 'deckforge:capture', capture: data }, '*');
    } catch (e) {}
  }
  function decLabels(slide) {
    var out = {};
    slide.querySelectorAll('.dec-q').forEach(function (q) {
      var lab = q.querySelector('.dec-q-label');
      out[String(q.dataset.qidx)] = lab ? (lab.textContent || '').trim() : '';
    });
    return out;
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"''\u2018\u2019]/g, function (c) {
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&rsquo;',"\u2018":'&lsquo;',"\u2019":'&rsquo;'}[c] || c;
    });
  }

  function getRoles() {
    if (participatingRoles.length) return participatingRoles;
    /* Before confirmation, only the roles listed on the Roles slide picker may
       appear — never an invented label. 'Team' only if there is no picker. */
    var box = document.querySelector('.role-pick .role-opts');
    if (box) {
      var all = Array.prototype.slice.call(box.querySelectorAll('.role-opt input'))
        .map(function (i) { return i.value; }).filter(Boolean);
      if (all.length) return all;
    }
    return ['Team'];
  }

  function colorFor(i) { return roleColors[i % roleColors.length]; }

  /* Roles with their names: "Role: Name, Name; Role: Name". */
  function rosterLine() {
    return participantRoles.map(function (r) {
      return r.role + (r.names && r.names.length ? ': ' + r.names.join(', ') : '');
    }).join('; ');
  }

  /* Put the confirmed roles and names on the After Action slide's Participants line. */
  function updateSlideParticipants() {
    var anyNames = participantRoles.some(function (r) { return r.names && r.names.length; });
    var text = participantRoles.length && anyNames ? rosterLine()
      : (participantNames.length ? participantNames.join(', ')
      : (participatingRoles.length ? participatingRoles.join(', ') : ''));
    if (!text) return;
    slides.forEach(function (s) {
      var strongs = s.querySelectorAll('.inner strong');
      Array.prototype.forEach.call(strongs, function (el) {
        if ((el.textContent || '').trim().toLowerCase() !== 'participants:') return;
        var p = el.parentElement;
        if (!p) return;
        while (el.nextSibling) p.removeChild(el.nextSibling);
        p.appendChild(document.createTextNode(' ' + text));
      });
    });
  }

  /* Participant names typed by the facilitator: split on commas or semicolons. */
  function parseNames(raw) {
    var seen = {};
    return String(raw || '').split(/[,;\n]+/).map(function (s) {
      return s.replace(/\s+/g, ' ').trim();
    }).filter(function (s) {
      if (!s) return false;
      var k = s.toLowerCase();
      if (seen[k]) return false;
      seen[k] = 1;
      return true;
    });
  }

  /* ── Build per-role textareas inside a container ──────────────────────── */
  function buildRoleSections(container, roles, slideIdx, prefix) {
    container.innerHTML = '';
    roles.forEach(function (role, ri) {
      var sec = document.createElement('div');
      sec.className = 'role-section';
      sec.innerHTML =
        '<div class="role-label"><span class="role-dot" style="background:' + colorFor(ri) + '"></span>' + esc(role) + '</div>'
        + '<textarea class="role-ta" data-role="' + esc(role) + '" data-sidx="' + slideIdx + '" '
        + 'placeholder="Response from ' + esc(role) + '..." '
        + 'autocomplete="off" spellcheck="false"></textarea>'
        + '<div class="role-saved" hidden></div>';
      container.appendChild(sec);
    });
    if (roles.length <= 1) container.classList.add('single-col');
    else container.classList.remove('single-col');
  }

  /* ── Build per-role textareas for decision questions ─────────────────── */
  function buildDecRoleSections(widget, roles, slideIdx) {
    var questions = widget.querySelectorAll('.dec-q');
    questions.forEach(function (qEl) {
      var qidx = +qEl.dataset.qidx;
      var secContainer = qEl.querySelector('[data-dec-role-sections]');
      if (!secContainer) return;
      secContainer.innerHTML = '';
      roles.forEach(function (role, ri) {
        var dsec = document.createElement('div');
        dsec.className = 'dec-role-section';
        dsec.innerHTML =
          '<div class="dec-role-label" style="color:' + colorFor(ri) + '">' + esc(role) + '</div>'
          + '<textarea class="dec-role-ta" data-role="' + esc(role) + '" data-qidx="' + qidx + '" '
          + 'placeholder="' + esc(role) + ' response..." '
          + 'autocomplete="off" spellcheck="false"></textarea>'
          + '<div class="dec-role-saved" hidden></div>';
        secContainer.appendChild(dsec);
      });
    });
  }

  /* ── Collect all role responses for a slide ──────────────────────────── */
  function collectRoleResponses(slide) {
    var result = {};
    var tas = slide.querySelectorAll('.role-ta');
    tas.forEach(function (ta) {
      var role = ta.dataset.role;
      var v = ta.value.trim();
      if (v) result[role] = v;
    });
    return result;
  }

  function collectDecRoleResponses(widget) {
    var result = {};  // { questionIdx: { role: response } }
    var tas = widget.querySelectorAll('.dec-role-ta');
    tas.forEach(function (ta) {
      var role = ta.dataset.role;
      var qidx = +ta.dataset.qidx;
      var v = ta.value.trim();
      if (v) {
        if (!result[qidx]) result[qidx] = {};
        result[qidx][role] = v;
      }
    });
    return result;
  }

  /* ── Render an inject slide ──────────────────────────────────────────── */
  function renderInjectSlide(slide, idx) {
    var widget = slide.querySelector('.inj-widget');
    if (!widget) return;
    var grid = widget.querySelector('[data-role-grid]');
    var saved = widget.querySelector('.inj-saved');
    var btn = widget.querySelector('.inj-next');
    var existing = responses[idx];  // role -> response object
    if (existing && typeof existing === 'object' && Object.keys(existing).length) {
      // Show saved per-role responses
      if (grid) grid.style.display = 'none';
      if (btn) btn.textContent = 'Next inject \u2192';
      if (saved) {
        saved.hidden = false;
        var lines = [];
        Object.keys(existing).forEach(function (role) {
          lines.push(role + ': ' + existing[role]);
        });
        saved.textContent = lines.join('\n\n');
      }
    } else {
      // Build role textareas if not yet built
      if (grid && !grid.children.length) {
        buildRoleSections(grid, getRoles(), idx, 'inj');
      }
      if (grid) grid.style.display = '';
      if (saved) saved.hidden = true;
      if (btn) btn.textContent = (idx === injectLast) ? 'Finish exercise \u2192' : 'Save & next inject \u2192';
    }
  }

  /* ── Render a decision slide ─────────────────────────────────────────── */
  function renderDecisionSlide(slide, idx) {
    var widget = slide.querySelector('.dec-widget');
    if (!widget || widget.dataset.init) return;
    widget.dataset.init = '1';
    var dBtn = widget.querySelector('.dec-save');
    var existing = decResponses[idx];  // { qidx: { role: response } }
    if (existing && Object.keys(existing).length) {
      // Show saved per-role responses
      widget.querySelectorAll('.dec-role-ta').forEach(function (t) { t.style.display = 'none'; });
      widget.querySelectorAll('.dec-role-label').forEach(function (l) {});
      if (dBtn) dBtn.style.display = 'none';
      widget.querySelectorAll('.dec-q').forEach(function (qEl) {
        var qidx = +qEl.dataset.qidx;
        var secContainer = qEl.querySelector('[data-dec-role-sections]');
        var savedBox = qEl.querySelector('.dec-q-saved');
        var qAns = existing[qidx] || {};
        if (Object.keys(qAns).length) {
          var lines = Object.keys(qAns).map(function (r) { return r + ': ' + qAns[r]; });
          if (savedBox) { savedBox.hidden = false; savedBox.textContent = lines.join('\n'); }
          if (secContainer) secContainer.style.display = 'none';
        }
      });
    } else {
      // Build role textareas for each question
      buildDecRoleSections(widget, getRoles(), idx);
    }
  }

  /* ── Render a role-picker slide ──────────────────────────────────────── */
  function renderRoleSlide(slide, idx) {
    var pick = slide.querySelector('.role-pick');
    if (!pick) return;
    var opts = pick.querySelector('.role-opts');
    var conf = pick.querySelector('.role-confirm');
    var saved2 = pick.querySelector('.inj-saved');
    var peopleWrap = pick.querySelector('.role-people-wrap');
    if (responses[idx] != null) {
      if (opts) opts.style.display = 'none';
      if (conf) conf.style.display = 'none';
      if (peopleWrap) peopleWrap.style.display = 'none';
      if (saved2) {
        saved2.hidden = false;
        var parts = [String(responses[idx])];
        var savedRoster = [];
        try { savedRoster = JSON.parse(saved2.dataset.roster || '[]'); } catch (err) { savedRoster = []; }
        if (savedRoster.length) {
          parts.push('Participants:\n' + savedRoster.map(function (r) {
            return '- ' + r.role + (r.names && r.names.length ? ': ' + r.names.join(', ') : '');
          }).join('\n'));
        } else if (saved2.dataset.participants) {
          parts.push('Participants: ' + saved2.dataset.participants);
        }
        saved2.textContent = parts.join('\n');
      }
    } else {
      if (opts) opts.style.display = '';
      if (conf) conf.style.display = '';
      if (peopleWrap) peopleWrap.style.display = '';
      if (saved2) saved2.hidden = true;
    }
  }

  /* ── Render the Hotwash / After-Action log ───────────────────────────── */
  function renderLogSlide(slide) {
    var log = slide.querySelector('.inj-log');
    if (!log) return;
    var hasAny = Object.keys(responses).length || Object.keys(decResponses).length;
    if (!hasAny) {
      log.innerHTML = '<div class="inj-log-empty">No team responses recorded yet \u2014 walk the injects and record the team\u2019s decision at each point.</div>';
      return;
    }
    var html = '<h4>Recorded team responses</h4>';
    // Inject responses (per-role)
    Object.keys(responses).sort(function(a,b){return +a-+b;}).forEach(function (k) {
      var s = slides[+k];
      var title = s ? (s.getAttribute('data-name') || ('Inject ' + (+k + 1))) : ('Inject ' + (+k + 1));
      var rMap = responses[k];
      if (rMap == null) return;       // cleared until the grid is rebuilt
      var rolePickSlide = s && s.querySelector('.role-pick');
      html += '<div class="inj-log-item"><b>' + esc(title) + '</b>';
      if (typeof rMap === 'object') {
        Object.keys(rMap).forEach(function (role) {
          html += '<div class="role-log-group"><div class="rlg-role">' + esc(role) + '</div><div class="rlg-response">' + esc(rMap[role]) + '</div></div>';
        });
      } else {
        html += '<span class="r">' + esc(String(rMap)) + '</span>';
      }
      if (rolePickSlide && participantRoles.length) {
        participantRoles.forEach(function (r) {
          html += '<span class="r">' + esc(r.role) + (r.names && r.names.length ? ': ' + esc(r.names.join(', ')) : '') + '</span>';
        });
      } else if (rolePickSlide && participantNames.length) {
        html += '<span class="r"><b>Participants:</b> ' + esc(participantNames.join(', ')) + '</span>';
      }
      html += '</div>';
    });
    // Decision responses (per-role)
    Object.keys(decResponses).sort(function(a,b){return +a-+b;}).forEach(function (k) {
      var s = slides[+k];
      var title = s ? (s.getAttribute('data-name') || ('Decision ' + (+k + 1))) : ('Decision ' + (+k + 1));
      var ans = decResponses[k];
      if (ans == null) return;        // cleared until the grid is rebuilt
      html += '<div class="inj-log-item"><b>' + esc(title) + '</b>';
      // Check if per-role: { qidx: { role: response } }
      var firstVal = ans[Object.keys(ans)[0]];
      if (firstVal && typeof firstVal === 'object') {
        Object.keys(ans).sort(function(a,b){return +a-+b;}).forEach(function (qi) {
          html += '<div style="margin:4px 0"><b style="color:#93c5fd">Q' + (+qi + 1) + '</b>';
          var qAns = ans[qi];
          Object.keys(qAns).forEach(function (role) {
            html += '<div class="role-log-group"><div class="rlg-role">' + esc(role) + '</div><div class="rlg-response">' + esc(qAns[role]) + '</div></div>';
          });
          html += '</div>';
        });
      } else {
        var text = Object.keys(ans).sort().map(function (qi) {
          return 'Q' + (+qi + 1) + ': ' + ans[qi];
        }).join('\n\n');
        html += '<span class="r">' + esc(text) + '</span>';
      }
      html += '</div>';
    });
    log.innerHTML = html;
  }

  /* ── Snapshot of live responses for the host app's End Exercise action ───
     Works even when the Hotwash or After Action log slide was never shown.
     Includes saved responses and text typed in the current form fields. */
  window.deckForgeGetLiveResponses = function () {
    var items = [];
    var rolesText = '';
    var participantsText = '';
    var participantRolesSnap = [];
    slides.forEach(function (s) {
      var pick = s.querySelector('.role-pick');
      if (!pick) return;
      var saved = pick.querySelector('.inj-saved');
      if (!saved) return;
      if (saved.dataset.roles) rolesText = saved.dataset.roles;
      if (saved.dataset.participants) participantsText = saved.dataset.participants;
      if (saved.dataset.roster) {
        try {
          var parsedRoster = JSON.parse(saved.dataset.roster || '[]');
          if (parsedRoster.length) participantRolesSnap = parsedRoster;
        } catch (err) {}
      }
    });
    var injMap = {};
    Object.keys(responses).forEach(function (k) {
      if (responses[k] != null) injMap[k] = responses[k];
    });
    slides.forEach(function (s, si) {
      if (!s.querySelector('.inj-widget[data-role-inject]')) return;
      var typed = collectRoleResponses(s);
      if (!Object.keys(typed).length) return;
      if (injMap[si] && typeof injMap[si] === 'object') {
        var merged = {};
        Object.keys(injMap[si]).forEach(function (r) { merged[r] = injMap[si][r]; });
        Object.keys(typed).forEach(function (r) { merged[r] = typed[r]; });
        injMap[si] = merged;
      } else {
        injMap[si] = typed;
      }
    });
    Object.keys(injMap).sort(function (a, b) { return +a - +b; }).forEach(function (k) {
      var s = slides[+k];
      var title = s ? (s.getAttribute('data-name') || ('Inject ' + (+k + 1))) : ('Inject ' + (+k + 1));
      var rMap = injMap[k];
      if (rMap == null) return;
      items.push({ title: title, body: (typeof rMap === 'object') ? JSON.stringify(rMap) : String(rMap) });
    });
    var decMap = {};
    Object.keys(decResponses).forEach(function (k) {
      if (decResponses[k] != null) decMap[k] = decResponses[k];
    });
    slides.forEach(function (s, si) {
      var dw = s.querySelector('.dec-widget');
      if (!dw) return;
      var typedDec = collectDecRoleResponses(dw);
      if (!Object.keys(typedDec).length) return;
      var cur = (decMap[si] && typeof decMap[si] === 'object') ? decMap[si] : {};
      var mergedDec = {};
      Object.keys(cur).forEach(function (q) { mergedDec[q] = cur[q]; });
      Object.keys(typedDec).forEach(function (q) {
        mergedDec[q] = {};
        if (cur[q] && typeof cur[q] === 'object') {
          Object.keys(cur[q]).forEach(function (r) { mergedDec[q][r] = cur[q][r]; });
        }
        Object.keys(typedDec[q]).forEach(function (r) { mergedDec[q][r] = typedDec[q][r]; });
      });
      decMap[si] = mergedDec;
    });
    Object.keys(decMap).sort(function (a, b) { return +a - +b; }).forEach(function (k) {
      var s = slides[+k];
      var title = s ? (s.getAttribute('data-name') || ('Decision ' + (+k + 1))) : ('Decision ' + (+k + 1));
      var ans = decMap[k];
      if (ans == null) return;
      var firstVal = ans[Object.keys(ans)[0]];
      if (firstVal && typeof firstVal === 'object') {
        var roleMap = {};
        Object.keys(ans).sort(function (a, b) { return +a - +b; }).forEach(function (qi) {
          var qAns = ans[qi];
          Object.keys(qAns).forEach(function (role) {
            var line = 'Q' + (+qi + 1) + ': ' + qAns[role];
            roleMap[role] = roleMap[role] ? (roleMap[role] + '\n' + line) : line;
          });
        });
        items.push({ title: title, body: JSON.stringify(roleMap) });
      } else {
        var text = Object.keys(ans).sort().map(function (qi) {
          return 'Q' + (+qi + 1) + ': ' + ans[qi];
        }).join('\n\n');
        items.push({ title: title, body: text });
      }
    });
    return { roles: rolesText, items: items, participants: participantsText,
             participant_roles: participantRolesSnap };
  };

  /* ── Main render dispatcher ──────────────────────────────────────────── */
  function renderSlide(idx) {
    var slide = slides[idx];
    if (!slide) return;
    if (slide.querySelector('.inj-widget[data-role-inject]')) {
      renderInjectSlide(slide, idx);
    } else if (slide.querySelector('.inj-widget')) {
      // Legacy non-role inject widget (fallback)
      var ta = slide.querySelector('.inj-ta');
      var saved = slide.querySelector('.inj-saved');
      var btn = slide.querySelector('.inj-next');
      if (responses[idx]) {
        if (ta) ta.style.display = 'none';
        if (saved) { saved.hidden = false; saved.textContent = (typeof responses[idx] === 'object') ? JSON.stringify(responses[idx]) : responses[idx]; }
        if (btn) btn.textContent = 'Next inject \u2192';
      } else {
        if (ta) ta.style.display = '';
        if (saved) saved.hidden = true;
        if (btn) btn.textContent = (idx === injectLast) ? 'Finish exercise \u2192' : 'Save & next inject \u2192';
      }
    }
    if (slide.querySelector('.dec-widget')) renderDecisionSlide(slide, idx);
    renderRoleSlide(slide, idx);
    if (slide.querySelector('.inj-log')) renderLogSlide(slide);
  }

  /* Show the names field under a role when its checkbox is selected. */
  document.addEventListener('change', function (e) {
    var t = e.target;
    if (!t || !t.matches || !t.matches('.role-opt input[type="checkbox"]')) return;
    var item = t.closest('.role-item');
    var inp = item ? item.querySelector('.role-name-input') : null;
    if (!inp) return;
    inp.hidden = !t.checked;
    if (t.checked) { try { inp.focus(); } catch (err) {} }
  });

  /* ── Click handlers ──────────────────────────────────────────────────── */
  document.addEventListener('click', function (e) {
    // Role confirm button
    var conf = e.target.closest('.role-confirm');
    if (conf) {
      var slide = conf.closest('.slide');
      var idx = slides.indexOf(slide);
      var picked = [];
      var roster = [];
      var names = [];
      var seenNames = {};
      Array.prototype.forEach.call(slide.querySelectorAll('.role-opt input:checked'), function (cb) {
        var role = cb.value;
        picked.push(role);
        var item = cb.closest('.role-item');
        var inp = item ? item.querySelector('.role-name-input') : null;
        var people = parseNames(inp ? inp.value : '');
        roster.push({ role: role, names: people });
        people.forEach(function (p) {
          var k = p.toLowerCase();
          if (!seenNames[k]) { seenNames[k] = true; names.push(p); }
        });
      });
      participatingRoles = picked;
      participantRoles = roster;
      participantNames = names;
      responses[idx] = picked.length ? ('Participating roles: ' + picked.join(', ')) : 'No roles selected.';
      var savedRole = slide.querySelector('.inj-saved');
      if (savedRole) {
        savedRole.dataset.roles = responses[idx];
        savedRole.dataset.participants = names.join(', ');
        savedRole.dataset.roster = JSON.stringify(roster);
      }
      noteCapture('roles', idx, { roles: picked, participants: names, participant_roles: roster });
      // Rebuild ALL inject grids with the confirmed roles
      slides.forEach(function (s, si) {
        var injW = s.querySelector('.inj-widget[data-role-inject]');
        if (injW) {
          var grid = injW.querySelector('[data-role-grid]');
          if (grid) {
            responses[si] = null; // clear any saved state so grid rebuilds
            buildRoleSections(grid, getRoles(), si, 'inj');
          }
        }
        // Also rebuild decision slide role sections
        var decW = s.querySelector('.dec-widget');
        if (decW) {
          decW.removeAttribute('data-init'); // allow re-init
          decResponses[si] = null; // clear any saved state
          renderDecisionSlide(s, si);
        }
      });
      updateSlideParticipants();
      renderSlide(idx);
      return;
    }
    // Decision save button — collect per-role responses
    var dBtn = e.target.closest('.dec-save');
    if (dBtn) {
      var dSlide = dBtn.closest('.slide');
      var dIdx = slides.indexOf(dSlide);
      var decAns = collectDecRoleResponses(dSlide.querySelector('.dec-widget'));
      if (!Object.keys(decAns).length) return;
      decResponses[dIdx] = decAns;
      noteCapture('decision', dIdx, { answers: decAns, labels: decLabels(dSlide) });
      // Also update the widget display
      var dw = dSlide.querySelector('.dec-widget');
      if (dw) {
        dw.querySelectorAll('.dec-role-ta').forEach(function (t) { t.style.display = 'none'; });
        dBtn.style.display = 'none';
        dw.querySelectorAll('.dec-q').forEach(function (qEl) {
          var qidx = +qEl.dataset.qidx;
          var qAns = decAns[qidx] || {};
          var savedBox = qEl.querySelector('.dec-q-saved');
          var secContainer = qEl.querySelector('[data-dec-role-sections]');
          if (Object.keys(qAns).length) {
            var lines = Object.keys(qAns).map(function (r) { return r + ': ' + qAns[r]; });
            if (savedBox) { savedBox.hidden = false; savedBox.textContent = lines.join('\n'); }
            if (secContainer) secContainer.style.display = 'none';
          }
        });
      }
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
      return;
    }
    // Inject next/finish button — collect per-role responses
    var btn = e.target.closest('.inj-next');
    if (!btn) return;
    var slide = btn.closest('.slide');
    var idx = slides.indexOf(slide);
    var roleRes = collectRoleResponses(slide);
    if (Object.keys(roleRes).length) {
      responses[idx] = roleRes;
      noteCapture('inject', idx, { responses: roleRes });
    } else {
      responses[idx] = { 'Team': 'No response recorded.' };
    }
    renderSlide(idx);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
  });

  /* ── Prevent keyboard shortcuts when typing in textareas ──────────────── */
  document.addEventListener('keydown', function (e) {
    var t = e.target;
    if (t && (t.tagName === 'TEXTAREA' || t.tagName === 'INPUT' || t.contentEditable === 'true')) {
      e.stopImmediatePropagation();
      e.stopPropagation();
    }
  }, true);

  /* ── MutationObserver to re-render on slide change ───────────────────── */
  var mo = new MutationObserver(function () {
    var active = document.querySelector('.slide.active');
    if (active) renderSlide(slides.indexOf(active));
  });
  slides.forEach(function (s) { mo.observe(s, { attributes: true, attributeFilter: ['class'] }); });
  var stage = document.getElementById('stage');
  if (stage) mo.observe(stage, { childList: true });
  renderSlide(slides.indexOf(document.querySelector('.slide.active')));
})();
</script>
"""




def build_presentation(name, slides, injects=None, meta=None):
    parts = []
    has_inject_ui = False
    has_closing = False
    for i, s in enumerate(slides or []):
        layout = (s.get("layout") or "content").strip().lower()
        if layout not in LAYOUTS:
            layout = "content"
        sname = _html.escape(str(s.get("name") or "Slide %d" % (i + 1)).strip(), quote=True)
        slide_html = _render_slide_html(s)
        sname_raw = str(s.get("name") or "")
        if sname_raw.startswith("Inject #"):
            slide_html += INJECT_WIDGET_HTML
            has_inject_ui = True
        elif sname_raw.startswith("Decision"):
            pairs = ((s.get("data") or {}).get("pairs") or [])
            slide_html += decision_widget_html(pairs)
            has_inject_ui = True
        elif sname_raw == "Roles":
            slide_html += role_picker_html((s.get("data") or {}).get("roles"))
            has_inject_ui = True
        elif sname_raw == "Hotwash" or sname_raw.startswith("After Action Executive"):
            slide_html += INJECT_LOG_HTML
            has_inject_ui = True
        if sname_raw == "Post-Exercise Discussion & Next Steps":
            slide_html += CLOSING_WIDGET_HTML
            has_closing = True
        extra = ' roles' if sname_raw == 'Roles' else ''
        if sname_raw.startswith("Inject #"):
            extra += ' inj-slide'
        if sname_raw == "Hotwash" or sname_raw.startswith("After Action Executive"):
            extra += ' log-slide'
        if sname_raw == "Post-Exercise Discussion & Next Steps":
            extra += ' closing-slide'
        if sname_raw == "Thank You":
            extra += ' closing-thanks'
        if sname_raw.startswith('Decision'):
            extra += ' dec-slide'
        data_h = ''
        if sname_raw.startswith('After Action Executive'):
            extra += ' aar-slide'
            data_h = ' data-h="940"'
        parts.append('<section class="slide %s%s" data-name="%s"%s><div class="inner">%s</div></section>'
                     % (layout, extra, sname, data_h, slide_html))
    body = "\n".join(parts) or '<div class="empty-deck">This presentation has no slides yet.</div>'
    ex_css = ex_js = ""
    if has_inject_ui or injects:
        ex_css = INJECT_CSS + DECISION_CSS
        ex_js = INJECT_JS
    if has_closing:
        ex_css += CLOSING_CSS
    return (PRESENT_PAGE.replace("%%TITLE%%", _html.escape(name))
                        .replace("%%SLIDES%%", body)
                        .replace("%%INJECT_CSS%%", ex_css)
                        .replace("%%INJECT_HTML%%", "")
                        .replace("%%INJECT_JS%%", ex_js))


# ---------------------------------------------------------------------------
# SEC-POL-033 — Incident Management, Forensics & Business Continuity (Rev. 01)
# Report procedure for the After-Action Report / Executive Summary export:
#   \u00a78.6   required contents of the formal report (8.6.1\u20138.6.8)
#   \u00a79.7   executive reporting content (9.7.5\u20139.7.10)
#   \u00a710.5  exercise report requirements — objectives & scope, roles and
#         decision validation, control gaps, corrective-action tracking,
#         executive review, distribution and retention
# Deck data may override any of these; the values below are the fallback so
# older decks still export policy-conformant reports without re-seeding.
# ---------------------------------------------------------------------------
POLICY_BASIS = (
    "Formal exercise report prepared under SEC-POL-033 \u2014 Incident Management, "
    "Forensics & Business Continuity (Rev. 01) \u00a710.5.13; required contents per "
    "\u00a78.6 (investigation report) and executive reporting content per \u00a79.7.")

POLICY_EXEC_REPORTING = [
    {"item": "Impact assessment",
     "finding": "To be confirmed from the exercise transcript: services, clients and "
                "processes affected by the scenario."},
    {"item": "Financial exposure",
     "finding": "To be quantified from the decision log: recovery cost, downtime, "
                "service credits and any contractual penalties."},
    {"item": "Regulatory risk",
     "finding": "Notification obligations assessed against the \u00a79.1 trigger criteria; "
                "the 72-hour regulatory clock starts at incident confirmation."},
    {"item": "Customer impact",
     "finding": "Clients affected, services degraded, communications issued and SLA "
                "relief considered."},
    {"item": "Containment status",
     "finding": "Containment actions taken and time-to-contain recorded against the "
                "declared response SLOs."},
    {"item": "Remediation plan",
     "finding": "The CAPA register below carries owners and defined remediation "
                "timelines (\u00a710.5.11)."},
]

POLICY_ROLES_VALIDATION = [
    "Decision authority follows the policy matrix: operational decisions within approved "
    "risk appetite; high/very-high risk, material client impact or regulatory exposure "
    "escalated to executive governance and the S.A.F.E. Audit & Risk Committee (\u00a74).",
    "Incident declaration, severity classification, escalation and closure roles were "
    "exercised against the decision authority matrix (\u00a77).",
    "Each listed role's concerns were exercised through the injects and decision points \u2014 "
    "validate against the recorded responses in this report (\u00a710.5.9).",
]

POLICY_ROOT_CAUSE_DEFAULT = (
    "To be determined through Root Cause Analysis (\u00a77.7.1) after the exercise. The "
    "tabletop discussion itself does not assert a cause: record the confirmed root cause, "
    "contributing factors and the control failures that allowed the scenario to progress, "
    "then feed them into the CAPA register below.")

POLICY_SCOPE_DEFAULT = (
    "Scope of affected systems and data is to be confirmed against the exercise transcript "
    "and the scenario background: identify affected systems, data categories, record "
    "volumes and client-facing services (\u00a78.6.4).")

POLICY_REGULATORY = [
    "Assess notification triggers against \u00a79.1: unauthorised access, disclosure, alteration "
    "or destruction of regulated/sensitive data, payment card compromise, personal-data "
    "exposure, significant operational disruption and contractual thresholds.",
    "Regulatory notification within 72 hours of incident confirmation where GDPR or similar "
    "applies; executive governance reporting within 24 hours for High or Critical incidents "
    "(\u00a79.2.8).",
    "Engage the legal function immediately when thresholds are met; the data-protection "
    "function reviews and approves any personal-data breach notification (\u00a79.1, \u00a79.3).",
    "Customer and partner communication must be factual, non-speculative, approved by Legal "
    "and executive governance, and issued from pre-approved templates (\u00a79.5).",
    "Payment card data: compromise is automatically High or Critical, acquiring bank and "
    "payment brands notified immediately, PCI-approved forensic investigator engaged where "
    "required (\u00a79.4).",
    "No public disclosure, media engagement or public statement without legal review, "
    "executive approval and a coordinated communications strategy (\u00a79.8).",
]

POLICY_CONTROL_GAPS = [
    "Detection & classification: were reporting channels, the central incident log and "
    "severity classification exercised as written? (\u00a77.2\u20137.3)",
    "Containment & eradication: did containment choices preserve evidence, and were "
    "eradication steps verifiable? (\u00a77.4\u20137.5)",
    "Recovery & continuity: were RTO/RPO targets and the BCP activation trigger understood "
    "and applied? (\u00a77.6, \u00a710)",
    "Notification & escalation: did the team apply the 24-hour executive and 72-hour "
    "regulatory clocks and the escalation thresholds? (\u00a74, \u00a79.2.8)",
    "Evidence & records: were chain-of-custody and time-stamped decision records captured "
    "as audit evidence? (\u00a78.3, \u00a714)",
    "Any capability domain left \u2018To be scored\u2019 above remains an open control gap until "
    "validated.",
]

POLICY_EVIDENCE_DEFAULT = [
    "Exercise records: objectives, scope, documented scenario, participant roles and the "
    "decision log (\u00a710.5.7\u201310.5.9, \u00a714.1).",
    "Time-stamped inject timeline and decision points captured in this report (\u00a78.6.2).",
    "Root cause analysis, scope determination and notification decisions to be filed on "
    "completion (\u00a78.6.3\u20138.6.4, \u00a79.9, \u00a714.3).",
    "CAPA register with owners and remediation timelines, tracked to closure "
    "(\u00a710.5.11, \u00a714.6).",
]

POLICY_RECOMMENDATIONS_DEFAULT = [
    "Complete the remediation recommendations from the confirmed exercise findings and the "
    "CAPA register below (\u00a78.6.7).",
    "Feed the confirmed findings into the ISMS improvement plan and the risk register (\u00a715).",
]

POLICY_LESSONS_DEFAULT = [
    "Record the lessons learned from the hotwash and post-exercise discussion before "
    "issuing this report (\u00a77.7.2, \u00a78.6.8).",
]

POLICY_EXEC_REVIEW = [
    {"step": "Exercise outcomes reviewed (\u00a710.5.12)", "name": "", "date": ""},
    {"step": "Executive review of test outcomes (\u00a710.5.12)", "name": "", "date": ""},
    {"step": "Report accepted and retained as policy evidence (\u00a710.5.15)", "name": "", "date": ""},
]

POLICY_DISTRIBUTION = (
    "Executive governance; S.A.F.E. Audit & Risk Committee; ISMS governance record "
    "(SEC-POL-033 \u00a710.5.14, \u00a79.7.2).")

POLICY_RETENTION = (
    "Retained in secure, access-controlled repositories as evidence of ISO/IEC 27002 "
    "operational compliance, TISAX Level 3 maturity and PCI DSS 4.0 \u00a712.10, together with "
    "the exercise records, decision log and corrective-action tracking "
    "(SEC-POL-033 \u00a710.5.13\u201310.5.15, \u00a714).")


def _condense(text, limit=220):
    """One clean sentence condensed from a free-text participant response."""
    t = " ".join(str(text or "").split()).strip("-*:— ").strip()
    if not t:
        return ""
    for i, ch in enumerate(t):
        if ch in ".!?":
            nxt = t[i + 1] if i + 1 < len(t) else ""
            if not (ch == "." and nxt.isdigit()):
                t = t[:i + 1]
                break
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t


def clean_mod_text(v):
    return re.sub(r"\s+", " ", str(v or "").strip())


def _role_pairs(item):
    """[(role, response)] for one recorded inject/decision item."""
    body = str(item.get("body") or "").strip()
    if not body:
        return []
    try:
        parsed = json.loads(body)
    except (ValueError, TypeError):
        parsed = None
    placeholder = ("no response recorded", "no response captured", "none recorded",
                   "not recorded", "n/a", "none", "-", "--")

    def useful(v):
        t = clean_mod_text(v).strip(".!;: ").lower()
        return bool(t) and t not in placeholder

    if isinstance(parsed, dict):
        return [(str(k).strip(), str(v).strip()) for k, v in parsed.items() if useful(v)]
    return [("Discussion", body)] if useful(body) else []


def _discussion_points(live_responses):
    """[(title, [(role, response)])] captured during the exercise, newest last."""
    points = []
    for it in ((live_responses or {}).get("items") or []):
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "").strip()
        body = str(it.get("body") or "").strip()
        if not title and not body:
            continue
        if title.lower() == "roles" and body.lower().startswith("participating roles"):
            continue
        pairs = _role_pairs(it)
        if pairs:
            points.append((title, pairs))
    return points


def _participants_line(live_responses, listed_roles=None):
    if not (live_responses and isinstance(live_responses, dict)):
        return ""
    roles_text = str(live_responses.get("roles") or "").strip()
    if roles_text and listed_roles and not roles_text.lower().startswith("no roles"):
        picked = [x.strip() for x in roles_text.replace("Participating roles:", "").split(",") if x.strip()]
        picked = [x for x in picked if x in listed_roles]
        roles_text = ("Participating roles: " + ", ".join(picked)) if picked else ""
    return roles_text


def _participant_roles(live_responses):
    """Participating roles with their names: [{role, names}] ("" when none)."""
    if not (live_responses and isinstance(live_responses, dict)):
        return []
    out = []
    for item in (live_responses.get("participant_roles") or []):
        if not isinstance(item, dict):
            continue
        role = re.sub(r"\s+", " ", str(item.get("role") or "")).strip()
        if not role:
            continue
        names = item.get("names")
        if isinstance(names, str):
            names = re.split(r"[,;\n]+", names)
        cleaned = []
        for n in (names or []):
            n = re.sub(r"\s+", " ", str(n)).strip()
            if n and n not in cleaned:
                cleaned.append(n)
        out.append({"role": role, "names": cleaned})
    return out


def _participant_names(live_responses):
    """All participant names across the roles, as a clean list."""
    if not (live_responses and isinstance(live_responses, dict)):
        return []
    raw = live_responses.get("participants")
    if isinstance(raw, (list, tuple)):
        parts = [str(x) for x in raw]
    else:
        parts = re.split(r"[,;\n]+", str(raw or ""))
    out = []
    for p in parts:
        p = re.sub(r"\s+", " ", p).strip()
        if p and p not in out:
            out.append(p)
    if not out:
        for r in _participant_roles(live_responses):
            for p in r["names"]:
                if p not in out:
                    out.append(p)
    return out


def _discussion_prose_html(live_responses, listed_roles=None):
    """Prose condensation of the recorded discussion for the executive summary."""
    points = _discussion_points(live_responses)
    if not points:
        return ""
    esc = lambda v: _html.escape("" if v is None else str(v))
    out = ""
    participants = _participants_line(live_responses, listed_roles)
    if participants:
        out += "<p><b>%s</b></p>" % esc(participants)
    n_responses = sum(len(pairs) for _, pairs in points)
    out += ("<p>The team worked through %d discussion points and recorded %d role responses. "
            "Their decisions are condensed below.</p>" % (len(points), n_responses))
    for title, pairs in points:
        sentences = []
        for role, text in pairs:
            s = _condense(text)
            if s:
                sentences.append("<b>%s</b>: %s" % (esc(role), esc(s)))
        if not sentences:
            continue
        lead = ("<b>%s.</b> " % esc(title)) if title else ""
        out += "<p>%s%s</p>" % (lead, " ".join(sentences))
    return out


def _discussion_takeaways(live_responses, max_points=6, per_role=150, max_roles=2):
    """Short takeaway bullets drawn from the recorded discussion responses."""
    out = []
    for title, pairs in _discussion_points(live_responses)[:max_points]:
        bits = []
        for role, text in pairs[:max_roles]:
            s = _condense(text, per_role).rstrip(". ")
            if s:
                bits.append("%s — %s" % (role, s))
        if bits:
            out.append(("%s: " % title if title else "") + "; ".join(bits))
    return out



def _capa_deadline(base_date, target="", due=""):
    """Concrete deadline date for a CAPA row, counted from the exercise date."""
    try:
        base = datetime.date.fromisoformat(str(base_date or "").strip()[:10])
    except (ValueError, TypeError):
        base = datetime.date.today()
    text = (str(due or "") + " " + str(target or "")).lower()
    if "working day" in text:
        days, count, cur = 5, 0, base
        while count < days:
            cur += datetime.timedelta(days=1)
            if cur.weekday() < 5:
                count += 1
        return cur.isoformat()
    if "quarter" in text:
        return (base + datetime.timedelta(days=90)).isoformat()
    nums = [int(n) for n in re.findall(r"\d+", text)]
    offset = max(nums) if nums else 30
    if offset <= 0:
        offset = 30
    return (base + datetime.timedelta(days=offset)).isoformat()


AAR_VERSION = 2


def build_afteraction(name, slides, live_responses=None, completed_date=None, injects=None, transcript=None, aar_version=None, grammar_reviews=None):
    """Word-ready After-Action Report & Executive Summary built from the deck's
    summary slide data, formatted to the SEC-POL-033 report procedure:
    title block + control framework + policy basis line, meta table, then
    \u00a78.6 required contents (executive summary of findings, timeline of events,
    root cause, scope of affected systems and data, evidence summary, regulatory
    impact, recommendations, lessons learned), \u00a79.7 executive reporting summary,
    \u00a710.5 exercise-report requirements (objectives & scope, roles and
    decision-making validation, control gaps, CAPA with remediation timelines,
    executive review and retention), plus readiness score, highlights,
    capability assessment, framework alignment, roadmap, KPIs, executive
    decisions and live responses. Sections with no data fall back to the
    policy defaults above so older decks still export cleanly.

    When *live_responses* is provided (captured from the presentation iframe),
    the roles and per-slide inject/decision responses are appended at the end.

    When *injects* is provided (the deck's interactive inject timeline), it is used
    as the transcript source for decks whose summary slide carries no discussion
    data (the hand-written BPO decks).

    When *completed_date* is provided (from the 'End Exercise' button), it is
    used as the exercise date instead of auto-filling with today's date.

    When *transcript* is provided (the local speech-to-text phrases), the report
    gets only an executive summary of the transcription, an analysis of the
    recorded responses against it, and a readiness and capability score derived
    from it. The full transcript and the notes stay in the separate notes file.

    Returns (html, None) on success or (None, error_message).
    """
    summary = next((s for s in (slides or []) if (s.get("name") or "").startswith("After Action Executive")), None)
    if summary is None:
        return None, "This deck has no After Action Executive Summary slide."
    data = (summary.get("data") or {}) or {}
    try:
        use_deck_first = int(aar_version or 0) >= AAR_VERSION
    except (TypeError, ValueError):
        use_deck_first = False

    def rows(key):
        v = data.get(key) or []
        return v if isinstance(v, list) else []

    # Local analysis of the spoken phrases and written role responses:
    # executive summary, response analysis and scoring. None when the
    # exercise has neither a transcript nor a written response.
    # Resolve exercise-specific curated summary data (clean highlights and
    # question summaries) from the scenario, so analyzer.py stays generic.
    _scenario_title = ""
    for _sl in (slides or []):
        if str((_sl or {}).get("name") or "").strip() == "Title":
            _d = (_sl.get("data") or {}) if isinstance(_sl, dict) else {}
            _scenario_title = str((_d.get("scenario") or {}).get("title") or "").strip()
            break
    if not _scenario_title:
        _scenario_title = str(name or "").replace("Table Top Exercise · ", "").strip()
    try:
        import scenarios as _scn
        _curated = _scn.curated_for_scenario(_scenario_title)
    except Exception:
        _curated = None
    _scenario_highlights = []
    if isinstance(data, dict):
        _scenario_highlights = list(data.get("highlights") or []) + list(data.get("lessons") or [])
    talk = analyzer.analyze(transcript, live_responses, rows("capability"), curated=_curated,
                           scenario_highlights=_scenario_highlights)

    def esc(v):
        return _html.escape("" if v is None else str(v))

    def table(headers, keys, rws):
        if not rws:
            return ""
        out = ["<table><tr>"]
        out += ["<th>%s</th>" % esc(h) for h in headers]
        out.append("</tr>")
        for r in rws:
            cells = [(r.get(k) if isinstance(r, dict) else "") for k in keys]
            out.append("<tr>" + "".join("<td>%s</td>" % esc(c) for c in cells) + "</tr>")
        out.append("</table>")
        return "".join(out)

    def bullets(items):
        return "<ul>" + "".join("<li>%s</li>" % esc(i) for i in items) + "</ul>" if items else ""

    def numbered(items):
        return "<ol>" + "".join("<li>%s</li>" % esc(i) for i in items) + "</ol>" if items else ""

    def section(title, inner):
        return '<div class="aar-section"><h2>%s</h2>%s</div>' % (esc(title), inner)

    # -- deck-derived context for the policy sections (\u00a710.5.7\u201310.5.9) -------
    def _slide_data(prefix, exact=False):
        for s in slides or []:
            nm = str((s or {}).get("name") or "").strip()
            if (nm == prefix) if exact else nm.startswith(prefix):
                d = s.get("data")
                return d if isinstance(d, dict) else {}
        return {}

    _obj = _slide_data("Objectives & ground rules").get("objectives")
    obj_items = [str(i) for i in (_obj.get("items") or [])] if isinstance(_obj, dict) else []
    bg = _slide_data("Scenario background")
    setting = str(bg.get("setting") or "").strip()
    systems = [str(x) for x in (bg.get("systems") or []) if str(x).strip()]
    role_rows = [r for r in (_slide_data("Roles", exact=True).get("roles") or [])
                 if isinstance(r, dict) and (r.get("role") or r.get("owner"))]

    # Roles listed on the Roles slide — the only role names allowed anywhere
    # in this report. When the exercise recorded a selection, only the selected
    # listed roles are named; otherwise all listed roles are shown.
    listed_roles = [str(r.get("role") or "").strip() for r in role_rows if r.get("role")]
    _selected = []
    if live_responses and isinstance(live_responses, dict):
        _raw = str(live_responses.get("roles") or "").strip()
        if _raw and not _raw.lower().startswith("no roles"):
            _selected = [x.strip()
                         for x in _raw.replace("Participating roles:", "").split(",") if x.strip()]
    _selected = [x for x in _selected if x in listed_roles]
    if listed_roles:
        participants = ", ".join(_selected or listed_roles)
    else:
        participants = str(data.get("participants") or "").strip()
    people = _participant_names(live_responses)
    roster = _participant_roles(live_responses)

    meta = dict(data.get("meta")) if isinstance(data.get("meta"), dict) else {}
    exercise = data.get("exercise") if isinstance(data.get("exercise"), dict) else {}
    ex_name = str(exercise.get("name") or name)
    # Use completion date from frontend, or auto-fill with today's date
    today_str = time.strftime("%Y-%m-%d")
    _placeholder_dates = ("", "0000-00-00", "TBD", "N/A", "n/a", "--", "TBD")
    if completed_date:
        ex_date = completed_date
    else:
        raw_date = str(exercise.get("date") or "").strip()
        ex_date = today_str if (raw_date in _placeholder_dates or not raw_date) else raw_date

    head = ["<div class='report-head'><h1>After-Action Report &amp; Executive Summary</h1>"]
    head.append("<p>%s%s</p>" % (esc(ex_name), (" &middot; " + esc(ex_date)) if ex_date else ""))
    if meta.get("framework"):
        head.append("<div class='framework'>%s</div>" % esc(meta["framework"]))
    head.append("<div class='framework'>%s</div>" % esc(POLICY_BASIS))
    head.append("</div>")

    parts = []

    if meta:
        # Auto-fill prepared_date with today if missing or placeholder
        pd_raw = str(meta.get("prepared_date") or "").strip()
        if pd_raw in _placeholder_dates or not pd_raw:
            meta["prepared_date"] = today_str
        if listed_roles:
            # audience must also be roles from the Roles slide (selected if recorded)
            meta["prepared_for"] = participants
        if people:
            meta["participants"] = ", ".join(people)
        meta_rows = ""
        for k, label in (("prepared_for", "Prepared for"), ("participants", "Participants"),
                         ("prepared_date", "Prepared date"),
                         ("source_document", "Source document"), ("status", "Status")):
            if meta.get(k):
                meta_rows += "<tr><td class='k'>%s</td><td>%s</td></tr>" % (esc(label), esc(meta[k]))
        if meta_rows:
            parts.append("<table class='aar-meta'>%s</table>" % meta_rows)

    story = str(data.get("story") or "").strip()
    callout = str(data.get("executive_assessment") or "").strip()
    exec_inner = ""
    if roster:
        exec_inner += ("<p><b>Participants:</b></p><ul>"
                       + "".join(
                           "<li><b>%s</b>%s</li>" % (
                               esc(r["role"]),
                               ("<br>" + esc(", ".join(r["names"]))) if r["names"] else "")
                           for r in roster)
                       + "</ul>")
    elif people:
        exec_inner += "<p><b>Participants:</b> %s</p>" % esc(", ".join(people))
    if story:
        exec_inner += "<p>%s</p>" % esc(story)
    domain_highlights = [c for c in ((talk or {}).get("capability") or [])
                         if isinstance(c, dict) and c.get("highlight")]
    if domain_highlights:
        hl_html = "<ul>" + "".join(
            "<li><b>%s (%s):</b> %s</li>" % (esc(c.get("domain")), esc(c.get("score")),
                                              esc(c.get("highlight")))
            for c in domain_highlights) + "</ul>"
        exec_inner += "<div class='aar-callout'><b>Executive assessment:</b>%s</div>" % hl_html
    elif callout:
        exec_inner += "<div class='aar-callout'><b>Executive assessment:</b> %s</div>" % esc(callout)
    resp_html = _discussion_prose_html(live_responses, listed_roles)
    if resp_html:
        exec_inner += ("<h3>Exercise discussion &amp; participant responses</h3>"
                       + resp_html)
    if talk and use_deck_first:
        if talk.get("summary_bullets"):
            exec_inner += ("<h3>Exercise evidence summary</h3>"
                           + bullets(talk["summary_bullets"]))
    elif talk:
        summary_in_responses = bool(resp_html and talk.get("summary_paragraph"))
        if summary_in_responses:
            exec_inner += ("<p><b>Summary from the transcript:</b> %s</p>"
                           % esc(talk["summary_paragraph"]))
        exec_inner += ("<h3>Executive summary of the exercise evidence</h3>"
                       + ("" if summary_in_responses
                          else "<p>%s</p>" % esc(talk["summary_paragraph"]))
                       + bullets(talk.get("summary_bullets") or []))
        if talk.get("analysis_bullets"):
            exec_inner += ("<h3>Analysis of responses from the transcript and written answers</h3>"
                           + bullets(talk["analysis_bullets"]))
    if not exec_inner:
        exec_inner = ("<p>Exercise findings are summarised from the exercise transcript, "
                      "decision log and hotwash recorded in this report. Complete the "
                      "narrative assessment from those records (SEC-POL-033 §8.6.1).</p>")
    parts.append(section("Executive Summary of Findings (§8.6.1)", exec_inner))

    # \u00a79.7.5\u20139.7.10 — content required in executive reporting
    ex_rows = [r for r in (data.get("exec_reporting") or []) if isinstance(r, dict)]
    if not ex_rows:
        ex_rows = POLICY_EXEC_REPORTING
    parts.append(section("Executive Reporting Summary (\u00a79.7.5\u20139.7.10)",
                         table(("Executive reporting element", "Finding from the exercise"),
                               ("item", "finding"), ex_rows)
                         + "<p class='aar-note'>Executive reporting content required for "
                           "material incidents (SEC-POL-033 \u00a79.7.5\u20139.7.10).</p>"))

    computed = (talk or {}).get("score") or {}
    score = data.get("score") if isinstance(data.get("score"), dict) else {}
    if use_deck_first:
        has_deck_score = any(str(score.get(k, "")).strip() for k in ("score", "rating", "risk", "priority"))
        has_deck_capability = bool(rows("capability"))
        if has_deck_score:
            parts.append(section(
                "Readiness Score",
                table(("Revised Score", "Readiness Rating", "Business Risk", "Executive Priority"),
                      ("score", "rating", "risk", "priority"), [score])
                + "<p class='aar-note'>Scoring is taken from the deck's executive summary data. "
                  "It is an internal executive readiness assessment; it is not a certification opinion.</p>"))
        elif computed and not has_deck_capability:
            parts.append(section(
                "Readiness Score",
                table(("Revised Score", "Readiness Rating", "Business Risk", "Executive Priority"),
                      ("score", "rating", "risk", "priority"),
                      [{"score": computed["score"], "rating": computed["rating"],
                        "risk": computed["risk"], "priority": computed["priority"]}])
                + bullets(computed.get("basis") or [])
                + "<p class='aar-note'>Scoring is derived from the exercise transcript and written "
                  "responses by local word analysis; it is not a certification opinion. The full notes "
                  "and transcription are kept in the separate notes file.</p>"))
    else:
        if computed:
            parts.append(section(
                "Readiness Score",
                table(("Revised Score", "Readiness Rating", "Business Risk", "Executive Priority"),
                      ("score", "rating", "risk", "priority"),
                      [{"score": computed["score"], "rating": computed["rating"],
                        "risk": computed["risk"], "priority": computed["priority"]}])
                + bullets(computed.get("basis") or [])
                + "<p class='aar-note'>Scoring is derived from the exercise transcript and written "
                  "responses by local word analysis; it is not a certification opinion. The full notes "
                  "and transcription are kept in the separate notes file.</p>"))
        elif any(score.get(k) for k in ("score", "rating", "risk", "priority")):
            parts.append(section(
                "Readiness Score",
                table(("Revised Score", "Readiness Rating", "Business Risk", "Executive Priority"),
                      ("score", "rating", "risk", "priority"), [score])
                + "<p class='aar-note'>Scoring is an internal executive readiness assessment derived from the "
                  "exercise transcript; it is not a certification opinion.</p>"))

    if rows("highlights"):
        parts.append(section("Exercise Highlights", bullets(rows("highlights"))))

    # -- §10.5.7–10.5.8 objectives, scope and documented scenario -----------
    obj_inner = ""
    if obj_items:
        obj_inner += "<h3>Objectives</h3>" + bullets(obj_items)
    if setting:
        obj_inner += "<h3>Documented scenario</h3><p>%s</p>" % esc(setting)
    scope_txt = str(data.get("exercise_scope") or "").strip()
    if not scope_txt:
        if systems:
            scope_txt = ("Discussion-based tabletop of %s. In scope for discussion: %s. "
                         "No live systems, client data or production changes are touched by "
                         "the exercise itself." % (ex_name, ", ".join(systems)))
        else:
            scope_txt = ("Discussion-based tabletop of %s. No live systems, client data or "
                         "production changes are touched by the exercise itself." % ex_name)
    obj_inner += "<h3>Scope</h3><p>%s</p>" % esc(scope_txt)
    parts.append(section("Exercise Objectives, Scope & Scenario (§10.5.7–10.5.8)", obj_inner))

    # -- Exercise transcript: inject timeline + decision points -------------
    disc = data.get("discussion") if isinstance(data.get("discussion"), dict) else {}
    t_inj = [r for r in (disc.get("injects") or []) if isinstance(r, dict)]
    t_dec = [r for r in (disc.get("decisions") or []) if isinstance(r, dict)]
    if not (t_inj or t_dec):
        # Older decks carry the transcript on a standalone Discussion Summary slide
        dsl = next((s for s in (slides or [])
                    if str((s or {}).get("name") or "").strip().lower() == "discussion summary"), None)
        sd = (dsl.get("data") or {}) if isinstance(dsl, dict) else {}
        t_inj = [r for r in (sd.get("injects") or []) if isinstance(r, dict)]
        t_dec = [r for r in (sd.get("decisions") or []) if isinstance(r, dict)]
    if not t_inj and injects:
        # Hand-written BPO decks: the interactive inject timeline is the transcript
        t_inj = [{"inject": "Inject #%d — %s" % (i + 1, str(inj.get("title") or "").strip()),
                  "time": str(inj.get("time") or ""), "detail": str(inj.get("detail") or "")}
                 for i, inj in enumerate(x for x in injects if isinstance(x, dict))]
    if not t_dec:
        # Last resort: the deck's Decision slides keep the question set
        for s in (slides or []):
            nm = str((s or {}).get("name") or "")
            if not nm.lower().startswith("decision"):
                continue
            sdata = s.get("data") if isinstance(s.get("data"), dict) else {}
            resps = [str(pr.get("response") or "").strip()
                     for pr in (sdata.get("pairs") or [])
                     if isinstance(pr, dict) and str(pr.get("response") or "").strip()]
            t_dec.append({"decision": nm, "responses": resps})
    tr_parts = []
    if t_inj:
        tr_parts.append("<h3>Inject timeline</h3>"
                        + table(("Inject", "Time", "Detail"), ("inject", "time", "detail"), t_inj))
    dec_html = ""
    for d in t_dec:
        title = str(d.get("decision") or "").strip()
        if not title:
            continue
        resps = [str(r).strip() for r in (d.get("responses") or []) if str(r or "").strip()]
        dec_html += "<p><b>%s</b></p>" % esc(title)
        if resps:
            dec_html += bullets(resps)
    if dec_html:
        tr_parts.append("<h3>Decision points</h3>" + dec_html)
    q_rows = analyzer.capture_question_responses(slides, transcript, live_responses, curated=_curated)
    if grammar_reviews:
        # Use the reviewed summary that carries the human grammar decisions:
        # accepted corrections are applied, rejected ones keep the original text.
        _reviewed = {}
        for _r in grammar_reviews:
            if not isinstance(_r, dict):
                continue
            _q = str(_r.get("question") or "").strip()
            if _q and isinstance(_r.get("summary"), str):
                _reviewed[_q] = _r["summary"]
        for _r in q_rows:
            _q = str(_r.get("question") or "").strip()
            if _q in _reviewed:
                _r["summary"] = _reviewed[_q]
    if q_rows and (any(r.get("captured") for r in q_rows)
                   or analyzer.normalize_transcript(transcript)):
        tr_parts.append(
            "<h3>Slide questions and summarized responses</h3>"
            + table(("Slide question", "Summarized response"),
                    ("question", "summary"), q_rows)
            + "<p class='aar-note'>Each response combines the written answers with a clean "
              "summary of the transcription. The full transcription stays in the separate "
              "notes file.</p>")
    if tr_parts:
        parts.append(section("Timeline of Events & Decision Points (§8.6.2)", "".join(tr_parts)))
    else:
        parts.append(section("Timeline of Events & Decision Points (§8.6.2)",
                             "<p class='aar-note'>No inject timeline or decision points were "
                             "recorded — reconstruct the event timeline, declaration and decision "
                             "sequence from the scribe notes and decision log "
                             "(SEC-POL-033 §8.6.2).</p>"))

    # -- §10.5.9 participant roles & decision-making validation -------------
    rv = ""
    if roster:
        rv += ("<p><b>Participants:</b></p><ul>"
               + "".join(
                   "<li><b>%s</b>%s</li>" % (
                       esc(r["role"]),
                       ("<br>" + esc(", ".join(r["names"]))) if r["names"] else "")
                   for r in roster)
               + "</ul>")
    elif people:
        rv += "<p><b>Participants:</b> %s</p>" % esc(", ".join(people))
    if participants:
        rv += "<p><b>Participating roles:</b> %s</p>" % esc(participants)
    if role_rows:
        rv += table(("Role", "Owner", "Key concerns"), ("role", "owner", "concern"), role_rows)
    rv_v = data.get("roles_validation")
    rv_v = [str(x) for x in rv_v if str(x).strip()] if isinstance(rv_v, list) else []
    rv += bullets(rv_v or POLICY_ROLES_VALIDATION)
    parts.append(section("Participant Roles & Decision-Making Validation (§10.5.9)", rv))

    # -- §8.6.3 root cause determination ------------------------------------
    rc = str(data.get("root_cause") or "").strip() or POLICY_ROOT_CAUSE_DEFAULT
    parts.append(section("Root Cause Determination (§8.6.3)", "<p>%s</p>" % esc(rc)))

    # -- §8.6.4 scope of affected systems and data --------------------------
    aff_raw = data.get("affected_scope")
    aff = [str(x) for x in aff_raw if str(x).strip()] if isinstance(aff_raw, list) else []
    if not aff:
        if systems:
            aff = ["%s — identified in the scenario background; confirm the actual "
                   "affected scope against the exercise transcript (§8.6.4)." % s
                   for s in systems]
        else:
            aff = [POLICY_SCOPE_DEFAULT]
    parts.append(section("Scope of Affected Systems & Data (§8.6.4)", bullets(aff)))

    # -- §8.6.5 evidence summary (rendered here so §8.6 contents stay in order)
    ev = rows("evidence")
    parts.append(section("Evidence Summary (§8.6.5)", bullets(ev or POLICY_EVIDENCE_DEFAULT)))

    # -- §8.6.6 regulatory impact assessment --------------------------------
    reg_raw = data.get("regulatory")
    reg = [str(x) for x in reg_raw if str(x).strip()] if isinstance(reg_raw, list) else []
    parts.append(section("Regulatory Impact Assessment (§8.6.6 / §9)",
                         bullets(reg or POLICY_REGULATORY)
                         + "<p class='aar-note'>Notification determinations follow a documented "
                           "risk assessment; the legal and data-protection functions are engaged "
                           "when the §9.1 thresholds are met.</p>"))

    recs = rows("recommendations")
    parts.append(section("Priority Recommendations (§8.6.7)",
                         numbered(recs or POLICY_RECOMMENDATIONS_DEFAULT)))

    lsn = rows("lessons")
    lessons_inner = bullets(lsn or POLICY_LESSONS_DEFAULT)
    takeaways = _discussion_takeaways(live_responses)
    if takeaways:
        lessons_inner += "<h3>From the exercise discussion</h3>" + bullets(takeaways)
    parts.append(section("Key Lessons Learned (§8.6.8 / §7.7)", lessons_inner))

    cap_rows = rows("capability")
    cap_note = ""
    if cap_rows:
        if use_deck_first:
            if not any(str(r.get("score", "")).strip() for r in cap_rows):
                if talk and talk.get("capability"):
                    cap_rows = talk["capability"]
                    cap_note = ("<p class='aar-note'>Scores and assessments are derived from the "
                                "exercise transcript and written responses by local word analysis.</p>")
        elif talk and talk.get("capability"):
            cap_rows = talk["capability"]
            cap_note = ("<p class='aar-note'>Scores and assessments are derived from the "
                        "exercise transcript and written responses by local word analysis.</p>")
        parts.append(section("Executive Capability Assessment",
                             table(("Capability Domain", "Score", "Executive Assessment"),
                                   ("domain", "score", "assessment"), cap_rows) + cap_note))

    # -- §10.5.10 control gaps ----------------------------------------------
    gaps_raw = data.get("control_gaps")
    gaps = [str(x) for x in gaps_raw if str(x).strip()] if isinstance(gaps_raw, list) else []
    parts.append(section("Control Gaps Identified (§10.5.10)",
                         bullets(gaps or POLICY_CONTROL_GAPS)
                         + "<p class='aar-note'>Gaps confirmed here drive the CAPA register below "
                           "(SEC-POL-033 §10.5.10–10.5.11).</p>"))

    if rows("framework_alignment"):
        parts.append(section(
            "Framework Alignment Summary",
            table(("Control Theme", "SOC 2 Focus", "TISAX AL3 / VDA ISA Focus", "ISO 27001/27002 Focus"),
                  ("theme", "soc2", "tisax", "iso"), rows("framework_alignment"))
            + "<p class='aar-note'>The mapping is intended for remediation planning and evidence collection; "
              "final applicability should be validated against the organization's audit scope and Statement of "
              "Applicability.</p>"))

    capa = (talk or {}).get("capa") or rows("capa")
    if capa and listed_roles:
        fallback_owner = ("Program Manager" if "Program Manager" in listed_roles
                          else listed_roles[0])
        fixed = []
        for r in capa:
            if not isinstance(r, dict):
                fixed.append(r)
                continue
            owner = map_owner(r.get("owner"), listed_roles)
            if not str(owner or "").strip() or str(owner).strip() in ("\u2014", "-", "\u2013"):
                owner = fallback_owner
            fixed.append(dict(r, owner=owner,
                              deadline=_capa_deadline(ex_date, r.get("target"), r.get("due"))))
        capa = fixed
    elif capa:
        capa = [dict(r, deadline=_capa_deadline(ex_date, r.get("target"), r.get("due")))
                if isinstance(r, dict) else r for r in capa]
    if capa:
        if any(isinstance(r, dict) and r.get("target") for r in capa):
            capa_html = table(("Action", "Owner", "Target", "Deadline", "Framework Focus", "Evidence / Success Metric"),
                              ("item", "owner", "target", "deadline", "framework_focus", "evidence"), capa)
        else:
            capa_html = table(("Action", "Type", "Owner", "Deadline", "Due"),
                              ("item", "type", "owner", "deadline", "due"), capa)
    else:
        capa_html = ("<p class='aar-note'>No corrective or preventive actions were recorded in "
                     "this deck — assign each action an owner and a deadline "
                     "before issuing the report.</p>")
    parts.append(section("Executive Action Plan (CAPA) (§10.5.11)",
                         capa_html
                         + "<p class='aar-note'>Every action carries an owner and a deadline "
                           "counted from the exercise date; closure is tracked and validated for "
                           "effectiveness (SEC-POL-033 §10.5.11, §15).</p>"))

    if rows("roadmap"):
        parts.append(section("Roadmap View",
                             table(("Period", "Executive Milestones"),
                                   ("period", "milestones"), rows("roadmap"))))

    if rows("kpis"):
        parts.append(section("Recommended Executive KPIs",
                             table(("KPI", "Target"), ("kpi", "target"), rows("kpis"))))

    if rows("decisions"):
        parts.append(section("Executive Decisions Requested", bullets(rows("decisions"))))

    # -- §10.5.12 executive review + §10.5.14–10.5.15 distribution/retention --
    rev_raw = data.get("exec_review")
    rev_rows = [r for r in rev_raw if isinstance(r, dict)] if isinstance(rev_raw, list) else []
    parts.append(section("Executive Review & Record Retention (§10.5.12, §10.5.14–10.5.15)",
                         table(("Step", "Name", "Date"),
                               ("step", "name", "date"), rev_rows or POLICY_EXEC_REVIEW)
                         + "<p><b>Distribution:</b> %s</p>" % esc(POLICY_DISTRIBUTION)
                         + "<p><b>Retention:</b> %s</p>" % esc(POLICY_RETENTION)))


    footer = ""
    if meta.get("reference"):
        footer = "<p class='aar-note'>Framework Reference Basis: %s</p>" % esc(meta["reference"])

    stamp = time.strftime("%Y-%m-%d")
    full = ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>After-Action Report &amp; Executive Summary — %s</title>"
            "<style>%s%s</style></head><body>%s%s%s</body></html>"
            ) % (esc(ex_name), DOC_STYLE, AFTERACTION_CSS, "".join(head), "".join(parts), footer)
    return full, None


def build_handout(name, slides):
    parts = []
    for i, s in enumerate(slides or []):
        sname = _html.escape(str(s.get("name") or "Slide %d" % (i + 1)).strip())
        parts.append('<section class="handout-slide"><div class="handout-label">%s</div>%s</section>'
                     % (sname, _render_slide_html(s)))
    body = "\n".join(parts) or "<p class='muted'>No slides yet.</p>"
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>%s</title>"
            "<style>%s%s</style></head><body>%s</body></html>"
            ) % (_html.escape(name), DOC_STYLE, HANDOUT_CSS, body)


def _deployment_health():
    """Public health check that shows which image the site is running."""
    import importlib.util
    lt_pkg = importlib.util.find_spec("language_tool_python") is not None
    java_ok = False
    try:
        import transcript_review as _tr
        java_ok = bool(_tr._ensure_java_on_path())
    except Exception:
        java_ok = False
    base = os.environ.get("LTP_PATH") or os.path.join(os.path.expanduser("~"), ".cache", "language_tool_python")
    lt_files = False
    try:
        lt_files = any(name.startswith("LanguageTool") for name in os.listdir(base))
    except OSError:
        lt_files = False
    hosted = bool(os.environ.get("LANGUAGETOOL_URL", "").strip())
    try:
        import transcript_review as _tr
        lt_state = dict(_tr._REMOTE_STATE)
        if hosted and _tr.remote_ready():
            lt_state["ready"] = True
    except Exception:
        lt_state = {"ready": False, "warmed": False, "error": "unavailable"}
    storage = "local"
    try:
        import remote_store
        if remote_store.configured():
            storage = "supabase"
    except Exception:
        pass
    return {
        "app": "DeckForge",
        "server": SERVER_VERSION,
        "aar_version": AAR_VERSION,
        "history_storage": storage,
        "language_tool_package": lt_pkg,
        "java": java_ok,
        "language_tool_files": lt_files,
        "hosted_language_tool": hosted,
        "language_tool_ready": bool(lt_state.get("ready")) if hosted else False,
        "language_tool_warmed": bool(lt_state.get("warmed")) if hosted else False,
        "language_tool_error": str(lt_state.get("error") or ""),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = SERVER_VERSION

    def log_message(self, fmt, *args):
        sys.stderr.write("[DeckForge] %s\n" % (fmt % args))

    # -- helpers ------------------------------------------------------------

    def _send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        hdrs = dict(headers or {})
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", hdrs.pop("Cache-Control", "no-store"))
        # security hardening headers (harmless locally, useful when deployed)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        for k, v in hdrs.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = 0
        if n <= 0:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    # -- auth helpers ---------------------------------------------------------

    def _session_token(self):
        raw = self.headers.get("Cookie", "")
        if not raw:
            return None
        c = _cookies.SimpleCookie()
        c.load(raw)
        m = c.get("df_session")
        return m.value if m else None

    def _new_session(self):
        tok = secrets.token_urlsafe(32)
        with _SESS_LOCK:
            _SESSIONS[tok] = time.time() + AUTH_TTL
        return tok

    def _valid_session(self):
        if not AUTH_PASSWORD:
            return True
        tok = self._session_token()
        if not tok:
            return False
        with _SESS_LOCK:
            exp = _SESSIONS.get(tok)
            if exp is None:
                return False
            if exp < time.time():
                _SESSIONS.pop(tok, None)
                return False
            _SESSIONS[tok] = time.time() + AUTH_TTL  # sliding expiry
            return True

    def _clear_session(self):
        tok = self._session_token()
        if tok:
            with _SESS_LOCK:
                _SESSIONS.pop(tok, None)

    def _login_blocked(self, ip):
        now = time.time()
        with _SESS_LOCK:
            stamps = [t for t in _LOGIN_ATTEMPTS.get(ip, []) if now - t < 300]
            if len(stamps) >= 10:
                _LOGIN_ATTEMPTS[ip] = stamps
                return True
            stamps.append(now)
            _LOGIN_ATTEMPTS[ip] = stamps
            return False

    def _auth_cookie(self, tok):
        return "df_session=%s; HttpOnly; SameSite=Lax; Path=/; Max-Age=%d" % (tok, AUTH_TTL)

    def _static(self, name):
        rel = name.replace("\\", "/").strip("/")
        parts = [p for p in rel.split("/") if p]
        root = os.path.abspath(STATIC)
        bad = (not parts or any(p in (".", "..") or ":" in p for p in parts))
        full = "" if bad else os.path.abspath(os.path.join(root, *parts))
        if bad or not full.startswith(root + os.sep) or not os.path.isfile(full):
            self._json(404, {"error": "not found"})
            return
        ext = os.path.splitext(full)[1].lower()
        ctype = MIME.get(ext, "application/octet-stream")
        with open(full, "rb") as f:
            data = f.read()
        # Vendor libraries (the local speech model loader) change rarely:
        # let the browser cache them. Everything else stays no-cache.
        extra = {"Cache-Control": "public, max-age=86400"} if parts[0] == "vendor" else {"Cache-Control": "no-cache"}
        self._send(200, data, ctype, extra)

    # -- routes -------------------------------------------------------------

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz":
            self._json(200, _deployment_health())
            return
        if AUTH_PASSWORD:
            if path == "/logout":
                self._clear_session()
                self._send(302, "", "text/html; charset=utf-8", {"Location": "/login"})
                return
            if path == "/login":
                if self._valid_session():
                    self._send(302, "", "text/html; charset=utf-8", {"Location": "/"})
                    return
                self._send(200, LOGIN_PAGE, "text/html; charset=utf-8")
                return
            if not self._valid_session():
                if not path.startswith("/api/"):
                    self._send(302, "", "text/html; charset=utf-8", {"Location": "/login"})
                    return
                self._json(401, {"error": "authentication required"})
                return
        if path in ("/", "/index.html"):
            self._static("index.html")
        elif path.startswith("/api/"):
            if path == "/api/decks":
                self._json(200, store.list_decks())
            elif path.startswith("/api/decks/"):
                did = path.rsplit("/", 1)[-1]
                d = store.get_deck(did)
                if d:
                    self._json(200, d)
                else:
                    self._json(404, {"error": "deck not found"})
            elif path == "/api/completed-exercises":
                items = store.list_completed_exercises()
                try:
                    import transcript_review as tr
                    paths = store.completed_exercise_paths()
                    for ex in items:
                        ex["review"] = tr.review_status_for(paths.get(ex.get("id")))
                except Exception as exc:  # noqa: BLE001 - keep the list working
                    print("[server] review status failed: %s" % exc, file=sys.stderr)
                self._json(200, items)
            elif path == "/api/notetaker/status":
                self._json(200, notetaker.NOTETAKER.status())
            elif path == "/api/notetaker/notes":
                st = notetaker.NOTETAKER.status()
                np = st.get("path") or ""
                text = ""
                if np and os.path.exists(np):
                    with open(np, encoding="utf-8") as f:
                        text = f.read()
                self._json(200, {"running": bool(st.get("running")), "path": np, "text": text})
            elif path == "/api/notetaker/notes/download":
                exported = notetaker.NOTETAKER.export_notes()
                if not exported:
                    self._json(404, {"error": "no notes available"})
                else:
                    fname, text = exported
                    self._send(200, text, "text/markdown; charset=utf-8", {
                        "Content-Disposition": "attachment; filename*=UTF-8''%s" % fname,
                    })
            elif path == "/api/history/export":
                # Pull every completed run as one downloadable JSON file.
                items = store.list_completed_exercises()
                payload = json.dumps({
                    "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "count": len(items),
                    "completed_exercises": items,
                }, ensure_ascii=False, indent=2)
                self._send(200, payload, headers={
                    "Content-Disposition": "attachment; filename=deckforge-history-%s.json" % time.strftime("%Y-%m-%d"),
                })
            elif path.startswith("/api/completed-exercises/") and path.endswith("/review"):
                eid = path[len("/api/completed-exercises/"):-len("/review")].strip("/")
                history_path = store.completed_exercise_path(eid)
                if not history_path:
                    self._json(404, {"error": "exercise not found"})
                else:
                    import transcript_review as tr
                    sidecar_path = tr.sidecar_path(history_path)
                    if os.path.isfile(sidecar_path) and not tr.sidecar_stale(history_path):
                        with open(sidecar_path, encoding="utf-8") as f:
                            sidecar = json.load(f)
                    else:
                        sidecar = tr.run_review(history_path)
                    self._json(200, {
                        "history": os.path.basename(history_path),
                        "sidecar": sidecar,
                        "decisions": tr.load_grammar_decisions(history_path),
                    })
            elif path.startswith("/api/completed-exercises/"):
                eid = path.rsplit("/", 1)[-1]
                ex = store.get_completed_exercise(eid)
                if ex:
                    self._json(200, ex)
                else:
                    self._json(404, {"error": "exercise not found"})
            else:
                self._json(404, {"error": "unknown endpoint"})
        else:
            name = path.lstrip("/")
            if name and name != "api" and not name.startswith("api/"):
                self._static(name)
            else:
                self._json(404, {"error": "not found"})

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/api/login":
            if not AUTH_PASSWORD:
                self._json(404, {"error": "auth not enabled"})
                return
            if self._login_blocked(self.client_address[0]):
                self._json(429, {"error": "too many attempts — try again later"})
                return
            b = self._body()
            given = (b.get("password") or "").encode("utf-8")
            if not given or not hmac.compare_digest(given, AUTH_PASSWORD.encode("utf-8")):
                self._json(401, {"error": "invalid password"})
                return
            tok = self._new_session()
            self._send(200, json.dumps({"ok": True}), headers={"Set-Cookie": self._auth_cookie(tok)})
            return
        if AUTH_PASSWORD and not self._valid_session():
            self._json(401, {"error": "authentication required"})
            return
        if path == "/api/decks":
            b = self._body()
            name = (b.get("name") or "Untitled presentation").strip() or "Untitled presentation"
            slides = b.get("slides")
            if not isinstance(slides, list):
                slides = []
            d = store.create_deck(name, slides, b.get("injects"), b.get("meta"))
            self._json(201, d)
        elif path == "/api/render":
            b = self._body()
            try:
                h = renderer.render(b.get("body", ""), b.get("data", {}), html_mode=True,
                                    fill=bool(b.get("fill")))
                t = renderer.render(b.get("body", ""), b.get("data", {}), html_mode=False)
                errors, seen = [], set()
                for e in h["errors"] + t["errors"]:
                    if e not in seen:
                        seen.add(e)
                        errors.append(e)
                self._json(200, {
                    "html": h["html"], "text": t["text"],
                    "variables": h["variables"],
                    "form_variables": h["form_variables"],
                    "loop_variables": h["loop_variables"],
                    "errors": errors,
                })
            except Exception as exc:  # noqa: BLE001 - surface any renderer bug to the UI
                self._json(500, {"error": str(exc)})
        elif path == "/api/export":
            b = self._body()
            fmt = (b.get("format") or "presentation").lower()
            name = (b.get("name") or "presentation").strip() or "presentation"
            slides = b.get("slides")
            if not isinstance(slides, list):
                slides = []
            slug = re.sub(r"[^\w\- ]+", "", name).strip().replace(" ", "-") or "presentation"
            if fmt == "afteraction":
                grammar_reviews = None
                eid = b.get("exerciseId") or b.get("exercise_id")
                if eid:
                    history_path = store.completed_exercise_path(str(eid))
                    if history_path:
                        import transcript_review as tr
                        grammar_reviews = tr.finalized_reviews_for(history_path)
                full, err = build_afteraction(name, slides, b.get("liveResponses"), b.get("completedDate"), b.get("injects"), b.get("transcript"), b.get("aarVersion"), grammar_reviews=grammar_reviews)
                if err:
                    self._json(400, {"error": err})
                    return
                ctype, ext = "application/msword", "doc"
            elif fmt == "handout":
                full, ctype, ext = build_handout(name, slides), "application/msword", "doc"
            else:
                full, ctype, ext = build_presentation(name, slides, b.get("injects"), b.get("meta")), "text/html; charset=utf-8", "html"
            self._send(200, full, ctype, {
                "Content-Disposition": "attachment; filename*=UTF-8''%s.%s" % (slug, ext)
            })
        elif path == "/api/notetaker/start":
            b = self._body()
            self._json(200, notetaker.NOTETAKER.start(b.get("deckId"), b.get("name"), b.get("slides")))
        elif path == "/api/notetaker/capture":
            b = self._body()
            self._json(200, notetaker.NOTETAKER.capture(b.get("event"), b.get("deckId")))
        elif path == "/api/notetaker/stop":
            b = self._body()
            self._json(200, notetaker.NOTETAKER.stop(b.get("reason") or "closed", b.get("deckId")))
        elif re.match(r"^/api/completed-exercises/([^/]+)/grammar-decisions$", path):
            eid = re.match(r"^/api/completed-exercises/([^/]+)/grammar-decisions$", path).group(1)
            history_path = store.completed_exercise_path(eid)
            if not history_path:
                self._json(404, {"error": "exercise not found"})
                return
            b = self._body()
            accept = b.get("accept") or []
            reject = b.get("reject") or []
            if not isinstance(accept, list) or not isinstance(reject, list):
                self._json(400, {"error": "accept and reject must be lists of offsets"})
                return
            import transcript_review as tr
            tr.record_grammar_decisions(history_path, accept, reject)
            sidecar = tr.run_review(history_path)
            self._json(200, {
                "history": os.path.basename(history_path),
                "sidecar": sidecar,
                "decisions": tr.load_grammar_decisions(history_path),
            })
        elif path == "/api/completed-exercises":
            b = self._body()
            # Save the completed exercise with its data, responses, and completion date
            exercise_data = {
                "deck_id": b.get("deckId"),
                "name": b.get("name", "Untitled Exercise"),
                "deck_name": b.get("deckName", ""),
                "completed_date": b.get("completedDate", time.strftime("%Y-%m-%d")),
                "live_responses": b.get("liveResponses", {}),
                "injects": b.get("injects") or [],
                "slides": b.get("slides", []),
                "transcript": b.get("transcript") or [],
                "notes": b.get("notes") or "",
                "category": b.get("category", ""),
                "run_type": ("test" if (b.get("isTest") or str(b.get("runType") or "").lower() == "test") else "real"),
                "is_test": bool(b.get("isTest") or str(b.get("runType") or "").lower() == "test"),
                "aar_version": AAR_VERSION,
            }
            result = store.add_completed_exercise(exercise_data)
            # Run the transcript review on the server right after the save, so
            # grammar drafts are ready when a person opens the review window.
            # This stays server-side; the browser never runs LanguageTool.
            try:
                history_path = store.completed_exercise_path(result.get("id"))
                if history_path:
                    import transcript_review as tr
                    _t0 = time.time()
                    tr.run_review(history_path)
                    print("[server] transcript review took %.1fs" % (time.time() - _t0), file=sys.stderr)
            except Exception as exc:  # noqa: BLE001 - never block the exercise save
                print("[server] transcript review failed: %s" % exc, file=sys.stderr)
            notetaker.NOTETAKER.stop("completed", b.get("deckId"))
            self._json(201, result)
        else:
            self._json(404, {"error": "unknown endpoint"})

    def do_PUT(self):
        path = urlsplit(self.path).path
        if AUTH_PASSWORD and not self._valid_session():
            self._json(401, {"error": "authentication required"})
            return
        m = re.match(r"^/api/decks/([^/]+)$", path)
        if not m:
            self._json(404, {"error": "unknown endpoint"})
            return
        b = self._body()
        d = store.update_deck(m.group(1), name=b.get("name"), slides=b.get("slides"),
                              injects=b.get("injects"), meta=b.get("meta"))
        if d:
            self._json(200, d)
        else:
            self._json(404, {"error": "deck not found"})

    def do_DELETE(self):
        path = urlsplit(self.path).path
        if AUTH_PASSWORD and not self._valid_session():
            self._json(401, {"error": "authentication required"})
            return
        m = re.match(r"^/api/completed-exercises/([^/]+)$", path)
        if m:
            if store.delete_completed_exercise(m.group(1)):
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "exercise not found"})
            return
        m = re.match(r"^/api/decks/([^/]+)$", path)
        if not m:
            self._json(404, {"error": "unknown endpoint"})
            return
        if store.delete_deck(m.group(1)):
            self._json(200, {"ok": True})
        else:
            self._json(404, {"error": "deck not found"})


def main():
    ap = argparse.ArgumentParser(description="DeckForge presentation builder")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8420)))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    args = ap.parse_args()
    # Pull the saved history from remote storage before taking requests, so a
    # new instance (or a wake from sleep) has the same records again.
    try:
        _refresh_remote_history(force=True)
    except Exception as exc:  # noqa: BLE001 - the server still starts
        print("[server] history sync failed: %s" % exc, file=sys.stderr)
    # Pull the saved decks from remote storage before taking requests, so deck
    # edits on the live site survive a deploy or a wake from sleep.
    try:
        if _refresh_remote_decks(force=True):
            store.reload_decks()
    except Exception as exc:  # noqa: BLE001 - the server still starts
        print("[server] deck sync failed: %s" % exc, file=sys.stderr)
    try:
        httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as exc:
        print("Could not bind to %s:%s — %s" % (args.host, args.port, exc))
        print("Try a different port:  python server.py --port 9000")
        sys.exit(1)
    print("=" * 56)
    print("  DeckForge - presentation builder")
    print("  Open:   http://%s:%s" % (args.host, args.port))
    print("  Press Ctrl+C to stop.")
    print("=" * 56)
    # Warm the hosted LanguageTool in the background, so the server accepts
    # traffic at once and the first grammar review is fast.
    if os.environ.get("LANGUAGETOOL_URL", "").strip():
        try:
            import threading
            import transcript_review as _tr
            threading.Thread(target=_tr.warm_up_remote, name="lt-warmup", daemon=True).start()
        except Exception as exc:  # noqa: BLE001 - warm up is optional
            print("[server] LanguageTool warm up did not start: %s" % exc, file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping DeckForge.")


if __name__ == "__main__":
    main()
