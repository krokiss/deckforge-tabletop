"""One-off: wire the background notetaker into the server and the app.
Idempotent."""

import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(p):
    return io.open(p, encoding="utf-8", newline="").read()


def write(p, s):
    io.open(p, "w", encoding="utf-8", newline="").write(s)


def patch_server():
    p = os.path.join(ROOT, "server.py")
    s = read(p)
    orig = s

    if "import notetaker" not in s:
        anchor = "import renderer\nfrom scenarios import map_owner\n"
        assert s.count(anchor) == 1
        s = s.replace(anchor, "import notetaker\nimport renderer\nfrom scenarios import map_owner\n")

    # capture hooks inside the presentation iframe
    anchor = ("  var injectLast = injectIdx.length ? injectIdx[injectIdx.length - 1] : -1;\n"
              "\n"
              "  function esc(s) {\n")
    if "function noteCapture(" not in s:
        assert s.count(anchor) == 1, "js anchor"
        helper = (
            "  var injectLast = injectIdx.length ? injectIdx[injectIdx.length - 1] : -1;\n"
            "\n"
            "  /* Background notetaker: report every saved response to the host app. */\n"
            "  function noteCapture(kind, idx, payload) {\n"
            "    try {\n"
            "      if (!window.parent || window.parent === window) return;\n"
            "      var data = payload || {};\n"
            "      data.kind = kind;\n"
            "      data.slide = idx;\n"
            "      data.name = (slides[idx] && slides[idx].getAttribute('data-name')) || '';\n"
            "      window.parent.postMessage({ type: 'deckforge:capture', capture: data }, '*');\n"
            "    } catch (e) {}\n"
            "  }\n"
            "  function decLabels(slide) {\n"
            "    var out = {};\n"
            "    slide.querySelectorAll('.dec-q').forEach(function (q) {\n"
            "      var lab = q.querySelector('.dec-q-label');\n"
            "      out[String(q.dataset.qidx)] = lab ? (lab.textContent || '').trim() : '';\n"
            "    });\n"
            "    return out;\n"
            "  }\n"
            "\n"
            "  function esc(s) {\n")
        s = s.replace(anchor, helper)

    a_roles = ("      responses[idx] = picked.length ? ('Participating roles: ' + picked.join(', ')) : 'No roles selected.';\n")
    if "noteCapture('roles'" not in s:
        assert s.count(a_roles) == 1
        s = s.replace(a_roles, a_roles + "      noteCapture('roles', idx, { roles: picked });\n")

    a_dec = "      decResponses[dIdx] = decAns;\n"
    if "noteCapture('decision'" not in s:
        assert s.count(a_dec) == 1
        s = s.replace(a_dec, a_dec + "      noteCapture('decision', dIdx, { answers: decAns, labels: decLabels(dSlide) });\n")

    a_inj = ("    if (Object.keys(roleRes).length) {\n"
             "      responses[idx] = roleRes;\n"
             "    } else {\n")
    if "noteCapture('inject'" not in s:
        assert s.count(a_inj) == 1
        s = s.replace(a_inj,
                      "    if (Object.keys(roleRes).length) {\n"
                      "      responses[idx] = roleRes;\n"
                      "      noteCapture('inject', idx, { responses: roleRes });\n"
                      "    } else {\n")

    # GET routes: status + current notes
    a_get = '            elif path == "/api/history/export":\n'
    if '"/api/notetaker/status"' not in s:
        assert s.count(a_get) == 1, "get anchor"
        get_block = (
            '            elif path == "/api/notetaker/status":\n'
            '                self._json(200, notetaker.NOTETAKER.status())\n'
            '            elif path == "/api/notetaker/notes":\n'
            '                st = notetaker.NOTETAKER.status()\n'
            '                np = st.get("path") or ""\n'
            '                text = ""\n'
            '                if np and os.path.exists(np):\n'
            '                    with open(np, encoding="utf-8") as f:\n'
            '                        text = f.read()\n'
            '                self._json(200, {"running": bool(st.get("running")), "path": np, "text": text})\n')
        s = s.replace(a_get, get_block + a_get)

    # POST routes
    a_post = ('            self._send(200, full, ctype, {\n'
              '                "Content-Disposition": "attachment; filename*=UTF-8\'\'%s.%s" % (slug, ext)\n'
              '            })\n'
              '        elif path == "/api/completed-exercises":\n')
    if '"/api/notetaker/start"' not in s:
        assert s.count(a_post) == 1, "post anchor"
        post_block = (
            '            self._send(200, full, ctype, {\n'
            '                "Content-Disposition": "attachment; filename*=UTF-8\'\'%s.%s" % (slug, ext)\n'
            '            })\n'
            '        elif path == "/api/notetaker/start":\n'
            '            b = self._body()\n'
            '            self._json(200, notetaker.NOTETAKER.start(b.get("deckId"), b.get("name"), b.get("slides")))\n'
            '        elif path == "/api/notetaker/capture":\n'
            '            b = self._body()\n'
            '            self._json(200, notetaker.NOTETAKER.capture(b.get("event"), b.get("deckId")))\n'
            '        elif path == "/api/notetaker/stop":\n'
            '            b = self._body()\n'
            '            self._json(200, notetaker.NOTETAKER.stop(b.get("reason") or "closed", b.get("deckId")))\n'
            '        elif path == "/api/completed-exercises":\n')
        s = s.replace(a_post, post_block)

    # a saved exercise closes the session as well
    a_done = ("            result = store.add_completed_exercise(exercise_data)\n"
              "            self._json(201, result)\n")
    if "NOTETAKER.stop(\"completed\"" not in s:
        assert s.count(a_done) == 1
        s = s.replace(a_done,
                      "            result = store.add_completed_exercise(exercise_data)\n"
                      "            notetaker.NOTETAKER.stop(\"completed\", b.get(\"deckId\"))\n"
                      "            self._json(201, result)\n")

    if s != orig:
        write(p, s)
    return s != orig


def patch_app_js():
    p = os.path.join(ROOT, "static", "app.js")
    s = read(p)
    orig = s

    # start the notetaker when the exercise starts (Present opens)
    a_pres = ("    els.presentOverlay.hidden = false;\n"
              "    els.presentFrame.srcdoc = html;\n")
    if "/api/notetaker/start" not in s:
        assert s.count(a_pres) == 1, "present anchor"
        s = s.replace(a_pres,
                      "    els.presentOverlay.hidden = false;\n"
                      "    els.presentFrame.srcdoc = html;\n"
                      "    /* Background notetaker: it launches only when the exercise starts. */\n"
                      "    api('/api/notetaker/start', {\n"
                      "      method: 'POST',\n"
                      "      body: JSON.stringify({\n"
                      "        deckId: state.deckId, name: state.name,\n"
                      "        slides: (state.slides || []).map((sl) => ({ name: sl.name })),\n"
                      "      }),\n"
                      "    }).catch(() => {});\n")

    # stop it when the presentation closes
    old_close = ("function closePresent() {\n"
                 "  if (els.presentOverlay.hidden) return;\n"
                 "  if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();\n"
                 "  els.presentOverlay.hidden = true;\n"
                 "  els.presentFrame.srcdoc = '';\n"
                 "}\n")
    new_close = ("function closePresent(reason) {\n"
                 "  if (els.presentOverlay.hidden) return;\n"
                 "  if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();\n"
                 "  els.presentOverlay.hidden = true;\n"
                 "  els.presentFrame.srcdoc = '';\n"
                 "  /* Close the notetaker session and write the closing summary. */\n"
                 "  api('/api/notetaker/stop', {\n"
                 "    method: 'POST',\n"
                 "    body: JSON.stringify({ deckId: state.deckId, reason: reason || 'closed' }),\n"
                 "  }).catch(() => {});\n"
                 "}\n")
    if old_close in s:
        s = s.replace(old_close, new_close)

    if "closePresent('completed')" not in s:
        a_end = "  closePresent();\n"
        assert s.count(a_end) == 1, "endExercise closePresent"
        s = s.replace(a_end, "  closePresent('completed');\n")

    # forward each captured response from the presentation to the notetaker
    a_msg = "    if (e.data && e.data.type === 'deckforge:end-exercise') endExercise();\n"
    if "deckforge:capture" not in s:
        assert s.count(a_msg) == 1
        s = s.replace(a_msg,
                      a_msg +
                      "    /* Background notetaker: every saved response, as it is saved. */\n"
                      "    if (e.data && e.data.type === 'deckforge:capture') {\n"
                      "      api('/api/notetaker/capture', {\n"
                      "        method: 'POST',\n"
                      "        body: JSON.stringify({ deckId: state.deckId, event: e.data.capture || {} }),\n"
                      "      }).catch(() => {});\n"
                      "    }\n")

    if s != orig:
        write(p, s)
    return s != orig


def patch_gitignore():
    p = os.path.join(ROOT, ".gitignore")
    s = read(p)
    if "data/notes/" not in s:
        s = s.rstrip("\n") + "\n\n# Notetaker notes from live exercises (local only, like history)\ndata/notes/\n"
        write(p, s)
        return True
    return False


if __name__ == "__main__":
    print("server.py patched:", patch_server())
    print("app.js patched:", patch_app_js())
    print(".gitignore patched:", patch_gitignore())
