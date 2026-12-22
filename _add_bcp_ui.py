"""One-off: add the Church & Dwight BCP group to the Simulations library and
give it its own dashboard stat, filter and badge. Idempotent."""

import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(p):
    return io.open(p, encoding="utf-8", newline="").read()


def write(p, s):
    io.open(p, "w", encoding="utf-8", newline="").write(s)


def patch_js():
    p = os.path.join(ROOT, "static", "app.js")
    s = read(p)
    orig = s

    # 1. library catalog: five BCP scenarios in their own group
    anchor = ("  { title: 'Vishing Attack', cat: 'BO', diff: 'INTERMEDIATE', desc: 'Spoofed calls to the care desk harvest customer data and trigger fraudulent account changes.' },\n];\n")
    bcp_cards = (
        "  /* Church & Dwight BCP group - one exercise per BCP activation trigger */\n"
        "  { title: 'BCP 1 - Loss of CXOne Telephony', cat: 'BCP', diff: 'ADVANCED', desc: 'The cloud contact-centre platform that carries every consumer call stops loading. Agents still have CRM access, but no call can be answered or routed.' },\n"
        "  { title: 'BCP 2 - Extreme Weather or Single-Site Outage', cat: 'BCP', diff: 'INTERMEDIATE', desc: 'A winter storm closes the Neenah site on a peak consumer care day. Work from home starts, then a regional outage takes part of the remote workforce offline.' },\n"
        "  { title: 'BCP 3 - Loss of Salesforce CRM and Knowledge Base', cat: 'BCP', diff: 'ADVANCED', desc: 'CXOne telephony still works but the Salesforce CRM and knowledge base are down. Agents must capture consumer contacts on the manual SharePoint form until the CRM returns.' },\n"
        "  { title: 'BCP 4 - Loss of Network Connectivity or VPN', cat: 'BCP', diff: 'INTERMEDIATE', desc: 'The Alta network and VPN go down. Agents cannot reach CXOne or Salesforce from the office, and the team must move to work from home and log in outside the Alta network.' },\n"
        "  { title: 'BCP 5 - Cyber Incident at Alta', cat: 'BCP', diff: 'ADVANCED', desc: \"A security incident hits Alta's own systems. Church & Dwight systems and the cloud applications (CXOne, Salesforce, Teams) still work, but the client must be notified in writing within 24 hours.\" },\n"
    )
    if "BCP 1 - Loss of CXOne Telephony" not in s:
        assert s.count(anchor) == 1, "catalog anchor"
        s = s.replace(anchor, anchor.replace("];\n", bcp_cards + "];\n"))

    # 2. category meta for the group header
    if "cat-bcp" not in s:
        anchor = "  BO: { label: 'BUSINESS OPERATIONS', cls: 'cat-bo', icon: `<svg viewBox=\"0 0 16 16\" width=\"15\" height=\"15\"><path d=\"M1.5 8h3l2-5 3 9 2-4h3\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.6\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>` },\n"
        assert s.count(anchor) == 1, "cat meta anchor"
        bcp_meta = ("  BCP: { label: 'CHURCH & DWIGHT BCP', cls: 'cat-bcp', icon: `<svg viewBox=\"0 0 16 16\" width=\"15\" height=\"15\"><path d=\"M2 3.2h7.2a1.8 1.8 0 011.8 1.8v8.2H3.8A1.8 1.8 0 012 11.4z\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.4\" stroke-linejoin=\"round\"/><path d=\"M11 5.4h1.6a1.6 1.6 0 011.6 1.6v6.2h-3.2\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.4\" stroke-linejoin=\"round\"/><path d=\"M4.6 6.2h4.2M4.6 8.6h4.2\" stroke=\"currentColor\" stroke-width=\"1.2\" stroke-linecap=\"round\"/></svg>` },\n")
        s = s.replace(anchor, anchor + bcp_meta)

    # 3. category helper + counts
    if "_ceCatKey" not in s:
        anchor = "function renderDashboard() {\n"
        helper = (
            "/* Which exercise group a completed run belongs to: IT, BO or the\n"
            "   Church & Dwight BCP group. Older runs were saved without a category,\n"
            "   so fall back to the scenario title in the library catalog. */\n"
            "function _ceCatKey(ex) {\n"
            "  const raw = String((ex && ex.category) || '').trim().toUpperCase();\n"
            "  if (raw.includes('BCP') || raw.includes('CHURCH')) return 'BCP';\n"
            "  if (raw === 'IT' || raw.includes('INFORMATION TECHNOLOGY')) return 'IT';\n"
            "  if (raw === 'BO' || raw.includes('BUSINESS OPERATIONS')) return 'BO';\n"
            "  const title = String((ex && (ex.name || ex.deck_name)) || '')\n"
            "    .replace(/^Table Top Exercise\\s*\\u00b7\\s*/, '').trim();\n"
            "  const hit = SCENARIOS.find((s) => s.title === title);\n"
            "  return hit ? hit.cat : '';\n"
            "}\n\n"
        )
        assert s.count(anchor) == 1
        s = s.replace(anchor, helper + anchor)

    old_counts = ("  const itCount = completedExercises.filter(e => e.category === 'IT').length;\n"
                  "  const boCount = completedExercises.filter(e => e.category === 'BO').length;\n")
    if old_counts in s:
        s = s.replace(old_counts,
                      "  const itCount = completedExercises.filter(e => _ceCatKey(e) === 'IT').length;\n"
                      "  const boCount = completedExercises.filter(e => _ceCatKey(e) === 'BO').length;\n"
                      "  const bcpCount = completedExercises.filter(e => _ceCatKey(e) === 'BCP').length;\n")

    bo_stat = ("    <div class=\"dash-stat${selectedStatFilter === 'bo' ? ' active' : ''}\" data-stat=\"bo\">\n"
               "      <div class=\"dash-stat-value\">${boCount}</div>\n"
               "      <div class=\"dash-stat-label\">Business Operations</div>\n"
               "    </div>\n")
    if 'data-stat="bcp"' not in s:
        assert s.count(bo_stat) == 1, "bo stat anchor"
        s = s.replace(bo_stat, bo_stat +
                      "    <div class=\"dash-stat${selectedStatFilter === 'bcp' ? ' active' : ''}\" data-stat=\"bcp\">\n"
                      "      <div class=\"dash-stat-value\">${bcpCount}</div>\n"
                      "      <div class=\"dash-stat-label\">Church &amp; Dwight BCP</div>\n"
                      "    </div>\n")

    old_filter = ("  } else if (selectedStatFilter === 'bo') {\n"
                  "    filtered = completedExercises.filter(e => e.category === 'BO');\n"
                  "  } else if (selectedStatFilter === 'month') {\n")
    if old_filter in s:
        s = s.replace(old_filter,
                      "  } else if (selectedStatFilter === 'bo') {\n"
                      "    filtered = completedExercises.filter(e => _ceCatKey(e) === 'BO');\n"
                      "  } else if (selectedStatFilter === 'bcp') {\n"
                      "    filtered = completedExercises.filter(e => _ceCatKey(e) === 'BCP');\n"
                      "  } else if (selectedStatFilter === 'month') {\n")

    old_it = "    filtered = completedExercises.filter(e => e.category === 'IT');\n"
    if old_it in s:
        s = s.replace(old_it, "    filtered = completedExercises.filter(e => _ceCatKey(e) === 'IT');\n")

    old_label = "  const filterLabel = selectedStatFilter === 'it' ? 'IT' : selectedStatFilter === 'bo' ? 'Business Operations' : selectedStatFilter === 'month' ? 'This Month' : '';\n"
    if old_label in s:
        s = s.replace(old_label,
                      "  const filterLabel = selectedStatFilter === 'it' ? 'IT' : selectedStatFilter === 'bo' ? 'Business Operations' : selectedStatFilter === 'bcp' ? 'Church & Dwight BCP' : selectedStatFilter === 'month' ? 'This Month' : '';\n")

    old_badge = ("          const catClass = ex.category === 'IT' ? 'it' : (ex.category === 'BO' ? 'bo' : '');\n"
                 "          const catLabel = ex.category === 'IT' ? 'IT' : (ex.category === 'BO' ? 'BO' : ex.category || 'N/A');\n")
    if old_badge in s:
        s = s.replace(old_badge,
                      "          const ceCat = _ceCatKey(ex);\n"
                      "          const catClass = ceCat === 'IT' ? 'it' : (ceCat === 'BO' ? 'bo' : (ceCat === 'BCP' ? 'bcp' : ''));\n"
                      "          const catLabel = ceCat === 'IT' ? 'IT' : (ceCat === 'BO' ? 'BO' : (ceCat === 'BCP' ? 'BCP' : (ex.category || 'N/A')));\n")

    old_cat = "    category: (full.meta && full.meta.cat) || '',\n"
    if old_cat in s:
        s = s.replace(old_cat,
                      "    category: _ceCatKey({ category: (state.meta && state.meta.cat) || (full.meta && full.meta.cat) || '', name: full.name || state.name }),\n")

    if s != orig:
        write(p, s)
    return s != orig


def patch_css():
    p = os.path.join(ROOT, "static", "style.css")
    s = read(p)
    orig = s
    if ".cat-bcp" not in s:
        anchor = ".cat-bo .cat-title { color: var(--amber); }\n"
        add = (".cat-bcp .cat-bar { background: #a78bfa; box-shadow: 0 0 10px rgba(167, 139, 250, .55); }\n"
               ".cat-bcp .cat-title { color: #a78bfa; }\n")
        assert s.count(anchor) == 1
        s = s.replace(anchor, anchor + add)
    if ".dash-badge.bcp" not in s:
        anchor = ".dash-badge.bo { background: rgba(234, 179, 8, .15); color: #eab308; }\n"
        add = ".dash-badge.bcp { background: rgba(167, 139, 250, .15); color: #a78bfa; }\n"
        assert s.count(anchor) == 1
        s = s.replace(anchor, anchor + add)
    if s != orig:
        write(p, s)
    return s != orig


if __name__ == "__main__":
    print("app.js patched:", patch_js())
    print("style.css patched:", patch_css())
