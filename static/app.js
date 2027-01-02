/* ============================================================
   DeckForge — frontend application
   ============================================================ */
'use strict';

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];

const state = {
  decks: [],
  deckId: null,
  name: '',
  slides: [],
  currentSlide: 0,
  variables: [],
  formVariables: [],
  loopVariables: [],
  mode: 'form',          // 'form' | 'json'
  dirty: false,
  renderTimer: null,
  saveTimer: null,
  search: '',
  previewHtml: '',
  fillMode: (() => { try { return localStorage.getItem('deckforge.fillMode') === '1'; } catch { return false; } })(),
  injects: [],
  meta: null,
  transcript: [],
};

const els = {};
const IDS = ['deck-name', 'deck-list', 'btn-new', 'search', 'btn-help', 'btn-help-close',
  'help-modal', 'empty-state', 'workspace', 'editor', 'editor-hl', 'editor-code', 'editor-wrap',
  'insert-var', 'insert-block', 'preview', 'tab-preview', 'tab-data', 'btn-form', 'btn-json',
  'json-editor', 'json-error', 'form-wrap', 'btn-reset-data', 'btn-print', 'btn-export',
  'export-menu', 'save-state', 'err-pill', 'var-count', 'gutter', 'toast', 'deck-count',
  'btn-empty-new', 'btn-empty-sample', 'empty-decks', 'editor-pane', 'right-pane',
  'btn-import', 'file-import', 'deck-menu', 'btn-preview-mode', 'btn-fill-mode',
  'fill-wrap', 'preview-fill', 'btn-insert-slide', 'slide-strip', 'slide-menu',
  'btn-present', 'present-overlay', 'present-frame', 'btn-exit-present', 'btn-end-exercise', 'chk-test-run', 'deck-bar', 'slide-count',
  'btn-simulations', 'btn-dashboard', 'btn-decks', 'scenario-lib', 'scenario-cats', 'btn-add-inject'];
for (const id of IDS) els[id.replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = document.getElementById(id);

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const uid = () => (window.crypto && crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2, 12));

/* ============================================================
   API
   ============================================================ */
async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  const ct = res.headers.get('Content-Type') || '';
  const data = ct.includes('application/json') ? await res.json() : await res.text();
  if (!res.ok) throw new Error(typeof data === 'object' ? (data.error || res.statusText) : data);
  return data;
}

/* ============================================================
   Init
   ============================================================ */
async function init() {
  bindEvents();
  applyFillModeUi();
  try {
    await reloadDecks();
    // Hide deck list by default, show dashboard
    els.deckList.hidden = true;
    showDashboard();
  } catch (e) {
    showToast('Could not reach the server: ' + e.message, true);
  }
}

function applyFillModeUi() {
  els.btnPreviewMode.classList.toggle('active', !state.fillMode);
  els.btnFillMode.classList.toggle('active', state.fillMode);
  els.preview.hidden = state.fillMode;
  els.fillWrap.hidden = !state.fillMode;
}

function setFillMode(on) {
  if (state.fillMode === on) return;
  state.fillMode = on;
  try { localStorage.setItem('deckforge.fillMode', on ? '1' : '0'); } catch { /* ignore */ }
  applyFillModeUi();
  refreshRender();
}

/* ============================================================
   Scenario library (Available Simulations)
   ============================================================ */
const SCENARIOS = [
  { title: 'Cyber-Intrusion', cat: 'IT', diff: 'INTERMEDIATE', desc: 'Active Directory compromise via VPN with shadow admin accounts and disabled logging.' },
  { title: 'Data Loss', cat: 'IT', diff: 'INTERMEDIATE', desc: 'Sensitive customer data exposed via misconfigured cloud storage permissions.' },
  { title: 'Ransomware', cat: 'IT', diff: 'ADVANCED', desc: 'Mass encryption attack with backup integrity concerns and ransom demand.' },
  { title: 'Denial of Service', cat: 'IT', diff: 'INTERMEDIATE', desc: 'DDoS attack targeting public-facing infrastructure causing service degradation.' },
  { title: 'Insider Threat', cat: 'IT', diff: 'ADVANCED', desc: 'Disgruntled employee attempts to exfiltrate proprietary data and disrupt operations.' },
  { title: 'Compromised Credentials', cat: 'IT', diff: 'INTERMEDIATE', desc: 'Multiple user credentials leaked in dark web forum enabling lateral movement.' },
  { title: 'Cyberattack on CRM System', cat: 'IT', diff: 'ADVANCED', desc: 'CRM system used for client interactions is compromised, exposing sensitive customer data.' },
  { title: 'Backup & Recovery DR Test', cat: 'IT', diff: 'ADVANCED', desc: 'A scheduled disaster-recovery test exposes a corrupt backup set, a silent backup gap, and a blown recovery-time objective.' },
  { title: 'Network Outage Affecting Global Connectivity', cat: 'BO', diff: 'INTERMEDIATE', desc: 'The dedicated link to the client drops mid-shift, isolating a single customer-care program.' },
  { title: 'Fire at Secondary Site During Peak Hours', cat: 'BO', diff: 'ADVANCED', desc: 'Fire closes Site B mid-peak; the single client customer-care program loses half its delivery floor.' },
  { title: 'Complete Power Outage at HQ', cat: 'BO', diff: 'ADVANCED', desc: 'A multi-hour power outage takes the client customer-care center offline mid peak call window.' },
  { title: 'Geopolitic Concerns Reducing Workforce Availability', cat: 'BO', diff: 'ADVANCED', desc: 'A health crisis removes 60% of the workforce from the client customer-care program.' },
  { title: 'Vishing Attack', cat: 'BO', diff: 'INTERMEDIATE', desc: 'Spoofed calls to the care desk harvest customer data and trigger fraudulent account changes.' },
  /* Church & Dwight BCP group - one exercise per BCP activation trigger */
  { title: 'BCP 1 - Loss of CXOne Telephony', cat: 'BCP', diff: 'ADVANCED', desc: 'The cloud contact-centre platform that carries every consumer call stops loading. Agents still have CRM access, but no call can be answered or routed.' },
  { title: 'BCP 2 - Extreme Weather or Single-Site Outage', cat: 'BCP', diff: 'INTERMEDIATE', desc: 'A winter storm closes the Neenah site on a peak consumer care day. Work from home starts, then a regional outage takes part of the remote workforce offline.' },
  { title: 'BCP 3 - Loss of Salesforce CRM and Knowledge Base', cat: 'BCP', diff: 'ADVANCED', desc: 'CXOne telephony still works but the Salesforce CRM and knowledge base are down. Agents must capture consumer contacts on the manual SharePoint form until the CRM returns.' },
  { title: 'BCP 4 - Loss of Network Connectivity or VPN', cat: 'BCP', diff: 'INTERMEDIATE', desc: 'The Alta network and VPN go down. Agents cannot reach CXOne or Salesforce from the office, and the team must move to work from home and log in outside the Alta network.' },
  { title: 'BCP 5 - Cyber Incident at Alta', cat: 'BCP', diff: 'ADVANCED', desc: "A security incident hits Alta's own systems. Church & Dwight systems and the cloud applications (CXOne, Salesforce, Teams) still work, but the client must be notified in writing within 24 hours." },
];

const CAT_META = {
  IT: { label: 'INFORMATION TECHNOLOGY', cls: 'cat-it', icon: `<svg viewBox="0 0 16 16" width="15" height="15"><path d="M8 1.5l5 2v4c0 3.2-2.1 5.7-5 7-2.9-1.3-5-3.8-5-7v-4z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M5.6 8l1.7 1.7 3-3.4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>` },
  BO: { label: 'BUSINESS OPERATIONS', cls: 'cat-bo', icon: `<svg viewBox="0 0 16 16" width="15" height="15"><path d="M1.5 8h3l2-5 3 9 2-4h3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>` },
  BCP: { label: 'CHURCH & DWIGHT BCP', cls: 'cat-bcp', icon: `<svg viewBox="0 0 16 16" width="15" height="15"><path d="M2 3.2h7.2a1.8 1.8 0 011.8 1.8v8.2H3.8A1.8 1.8 0 012 11.4z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M11 5.4h1.6a1.6 1.6 0 011.6 1.6v6.2h-3.2" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M4.6 6.2h4.2M4.6 8.6h4.2" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg>` },
};

function scenarioDeckName(title) {
  return 'Table Top Exercise · ' + title;
}

function renderLibrary() {
  const cats = {};
  for (const s of SCENARIOS) (cats[s.cat] = cats[s.cat] || []).push(s);
  // Determine which scenario card is currently selected
  const selectedName = state.deckId ? (state.decks.find(d => d.id === state.deckId) || {}).name : '';
  els.scenarioCats.innerHTML = Object.keys(CAT_META).map((key) => {
    const meta = CAT_META[key];
    const cards = (cats[key] || []).map((s) => {
      const deckName = scenarioDeckName(s.title);
      const isActive = selectedName === deckName;
      return `
      <div class="scenario-card${isActive ? ' active' : ''}" data-title="${esc(s.title)}">
        <div class="sc-card-head">
          <span class="sc-icon">${meta.icon}</span>
          <span class="sc-diff ${s.diff === 'ADVANCED' ? 'advanced' : 'intermediate'}">${s.diff}</span>
        </div>
        <h3>${esc(s.title)}</h3>
        <p class="sc-desc">${esc(s.desc)}</p>
        <div class="sc-actions">
          <button class="btn ghost small" data-act="flowchart">Flowchart</button>
          <button class="btn ghost small" data-act="aar" title="Download this exercise's After Action Executive Summary (.doc)">AAR ↓</button>
          <button class="btn primary small" data-act="start">Start</button>
        </div>
      </div>`;
    }).join('');
    return `<section class="scenario-cat ${meta.cls}">
      <div class="cat-head"><span class="cat-bar"></span><span class="cat-title">${meta.label}</span></div>
      <div class="scenario-grid">${cards}</div>
    </section>`;
  }).join('');
}

function showLibrary() {
  els.emptyState.hidden = true;
  els.workspace.hidden = true;
  els.deckBar.hidden = true;
  els.scenarioLib.hidden = false;
  const dashView = document.getElementById('dashboard-view');
  if (dashView) dashView.hidden = true;  // Hide dashboard when showing simulations
  els.deckList.hidden = false;  // Show deck list when viewing simulations
  els.btnSimulations.classList.add('active');
  els.btnDashboard.classList.remove('active');
  els.btnDecks && els.btnDecks.classList.remove('active');
  renderLibrary();
}

function showDeckView() {
  els.scenarioLib.hidden = true;
  const dashView = document.getElementById('dashboard-view');
  if (dashView) dashView.hidden = true;
  els.deckList.hidden = false;  // Show deck list when viewing decks
  els.btnSimulations.classList.remove('active');
  els.btnDashboard.classList.remove('active');
  if (els.btnDecks) els.btnDecks.classList.add('active');
}

async function downloadAfterAction(deck) {
  try {
    let full = deck;
    if (!full.slides) full = await api('/api/decks/' + deck.id);
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: full.name, slides: full.slides, format: 'afteraction',
                             injects: full.injects, meta: full.meta }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || res.statusText);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = slug(full.name) + '-executive-summary.doc';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('Executive summary downloaded: ' + slug(deck.name));
  } catch (e) {
    showToast('Download failed: ' + e.message, true);
  }
}

function runScenario(act, title) {
  const deck = state.decks.find((d) => d.name === scenarioDeckName(title));
  if (!deck) {
    showToast('Scenario deck not loaded — refresh the page', true);
    return;
  }
  if (act === 'aar') {
    downloadAfterAction(deck);
    return;
  }
  selectDeck(deck.id).then(() => {
    if (act === 'start') {
      openPresent();
      showToast('Exercise started: ' + deck.name);
    }
  });
}

function renderEmptyDecks() {
  els.emptyDecks.innerHTML = state.decks.length
    ? state.decks
        .map((d) => `<button class="sample-chip" data-id="${d.id}">${esc(d.name)}</button>`)
        .join('')
    : '';
}

async function reloadDecks() {
  state.decks = await api('/api/decks');
  renderDecks();
  renderEmptyDecks();
  if (!state.decks.length) showEmpty(true);
}

/* ============================================================
   Sidebar
   ============================================================ */
function renderDecks() {
  const q = state.search.toLowerCase();
  const list = state.decks.filter((d) => d.name.toLowerCase().includes(q));
  els.deckList.innerHTML = list.length
    ? list.map((d) => `
      <div class="deck-item ${d.id === state.deckId ? 'active' : ''}" data-id="${d.id}" role="button" tabindex="0">
        <span class="deck-name">${esc(d.name)}</span>
        <span class="deck-meta">
          <span class="deck-slides">${d.slide_count} ${d.slide_count === 1 ? 'slide' : 'slides'}</span>
          <span class="deck-date">${fmtDate(d.updated)}</span>
        </span>
        <span class="deck-more" title="More actions" data-more="${d.id}">⋯</span>
        <span class="deck-del" title="Delete deck" data-del="${d.id}">✕</span>
      </div>`).join('')
    : `<div class="side-empty">${q ? 'No decks match “' + esc(q) + '”' : 'No decks yet'}</div>`;
  els.deckCount.textContent = state.decks.length === 1
    ? '1 deck' : state.decks.length + ' decks';
}

function fmtDate(iso) {
  if (!iso) return '';
  const d = new Date(iso.length === 10 ? iso + 'T00:00:00' : iso);
  if (isNaN(d)) return '';
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function showEmpty(on) {
  els.emptyState.hidden = !on;
  els.workspace.hidden = on;
  els.deckBar.hidden = on;
  els.scenarioLib.hidden = true;
  const dashView = document.getElementById('dashboard-view');
  if (dashView) dashView.hidden = true;
  els.btnSimulations.classList.remove('active');
  els.btnDashboard.classList.remove('active');
  if (els.btnDecks) els.btnDecks.classList.remove('active');
  els.deckName.value = '';
  els.errPill.hidden = true;
  if (on) {
    els.saveState.textContent = '';
    els.saveState.className = 'save-state';
    els.preview.srcdoc = '';
    els.previewFill.innerHTML = '';
    els.formWrap.innerHTML = '';
    els.varCount.textContent = '';
    els.slideStrip.innerHTML = '';
    els.slideCount.textContent = '';
  }
}

function cur() {
  return state.slides[state.currentSlide] || null;
}

async function selectDeck(id) {
  let deck;
  try {
    deck = await api('/api/decks/' + id);
  } catch (e) {
    showToast('Could not load deck: ' + e.message, true);
    return;
  }
  showDeckView();
  state.deckId = id;
  state.name = deck.name;
  state.slides = Array.isArray(deck.slides) ? deck.slides : [];
  state.injects = Array.isArray(deck.injects) ? deck.injects : [];
  state.meta = deck.meta || null;
  els.btnAddInject.hidden = !state.injects.length;
  state.currentSlide = 0;
  state.dirty = false;
  els.deckName.value = deck.name;
  els.emptyState.hidden = true;
  els.workspace.hidden = false;
  els.deckBar.hidden = false;
  els.saveState.textContent = '';
  els.saveState.className = 'save-state';
  renderDecks();
  renderStrip();
  updateSlideCount();
  if (state.slides.length) {
    selectSlide(0);
  } else {
    els.editor.value = '';
    els.jsonEditor.value = '{}';
    els.formWrap.innerHTML = '';
    els.preview.srcdoc = '';
    els.previewFill.innerHTML = '';
    els.varCount.textContent = '';
    updateHighlight();
  }
}

async function createDeck() {
  try {
    const deck = await api('/api/decks', {
      method: 'POST',
      body: JSON.stringify({ name: 'Untitled presentation', slides: [] }),
    });
    state.decks.unshift({ id: deck.id, name: deck.name, updated: deck.updated, slide_count: 0 });
    renderDecks();
    await selectDeck(deck.id);
    insertSlide('title');
    els.editor.focus();
    showToast('Deck created — start adding slides');
  } catch (e) {
    showToast('Could not create deck: ' + e.message, true);
  }
}

async function deleteDeck(id) {
  const deck = state.decks.find((d) => d.id === id);
  if (!deck) return;
  if (!confirm(`Delete presentation “${deck.name}”? This cannot be undone.`)) return;
  try {
    await api('/api/decks/' + id, { method: 'DELETE' });
    state.decks = state.decks.filter((d) => d.id !== id);
    if (state.deckId === id) {
      state.deckId = null;
      if (state.decks.length) selectDeck(state.decks[0].id);
      else showEmpty(true);
    }
    renderDecks();
    renderEmptyDecks();
    showToast('Deck deleted');
  } catch (e) {
    showToast('Could not delete deck: ' + e.message, true);
  }
}

/* ============================================================
   Import decks
   ============================================================ */
async function importDecks(fileList) {
  const file = fileList && fileList[0];
  if (!file) return;
  const ext = (file.name.split('.').pop() || '').toLowerCase();
  const baseName = file.name.replace(/\.[^.]+$/, '') || 'Imported deck';
  const text = await file.text();
  const created = [];
  try {
    if (ext === 'json') {
      const parsed = JSON.parse(text);
      const list = Array.isArray(parsed) ? parsed
        : parsed && Array.isArray(parsed.decks) ? parsed.decks
        : [parsed];
      for (const d of list) {
        if (!d || typeof d !== 'object') continue;
        if (typeof d.name !== 'string' && !Array.isArray(d.slides)) continue;
        let slides = Array.isArray(d.slides) ? d.slides : [];
        // accept old DocForge template bundles as a single-slide deck
        if (!slides.length && typeof d.body === 'string') {
          slides = [{ name: 'Slide 1', layout: 'content', body: d.body, data: d.data || {} }];
        }
        slides = slides
          .filter((s) => s && typeof s === 'object')
          .map((s) => ({
            id: uid(),
            name: String(s.name || 'Slide'),
            layout: ['title', 'content', 'section', 'blank'].includes(s.layout) ? s.layout : 'content',
            body: typeof s.body === 'string' ? s.body : '',
            data: s.data && typeof s.data === 'object' ? s.data : {},
          }));
        const deck = await api('/api/decks', {
          method: 'POST',
          body: JSON.stringify({ name: (d.name || baseName).trim() || baseName, slides }),
        });
        created.push(deck.id);
      }
      if (!created.length) {
        showToast('No decks found in that JSON file.', true);
        return;
      }
    } else {
      // .md / .txt / .html — a new deck from the file contents (one slide)
      const deck = await api('/api/decks', {
        method: 'POST',
        body: JSON.stringify({
          name: baseName,
          slides: [{ id: uid(), name: 'Slide 1', layout: 'content', body: text, data: {} }],
        }),
      });
      created.push(deck.id);
    }
    await reloadDecks();
    if (created.length) await selectDeck(created[0]);
    showToast('Imported ' + created.length + ' deck' + (created.length > 1 ? 's' : ''));
  } catch (e) {
    showToast('Import failed: ' + e.message, true);
  } finally {
    els.fileImport.value = ''; // allow re-importing the same file
  }
}

/* ============================================================
   Per-deck actions (⋯ menu)
   ============================================================ */
let deckMenuFor = null;

function openDeckMenu(id, x, y) {
  const deck = state.decks.find((d) => d.id === id);
  if (!deck) return;
  els.deckMenu.innerHTML = `
    <div class="menu-head">${esc(deck.name)}</div>
    <button class="menu-item" data-act="open">Open</button>
    <button class="menu-item" data-act="rename">✎ Rename</button>
    <button class="menu-item" data-act="duplicate">⧉ Duplicate</button>
    <button class="menu-item" data-act="download">↓ Download (.json)</button>
    <div class="menu-sep"></div>
    <button class="menu-item danger" data-act="delete">✕ Delete</button>`;
  els.deckMenu.hidden = false;
  deckMenuFor = id;
  const rect = els.deckMenu.getBoundingClientRect();
  els.deckMenu.style.left = Math.max(8, Math.min(x, window.innerWidth - rect.width - 8)) + 'px';
  els.deckMenu.style.top = Math.max(8, Math.min(y, window.innerHeight - rect.height - 8)) + 'px';
}

function closeDeckMenu() {
  els.deckMenu.hidden = true;
  deckMenuFor = null;
}

async function renameDeck(id) {
  const deck = state.decks.find((d) => d.id === id);
  if (!deck) return;
  const name = prompt('Rename presentation:', deck.name);
  if (name === null) return;
  const trimmed = name.trim();
  if (!trimmed) {
    showToast('Name cannot be empty.', true);
    return;
  }
  if (trimmed === deck.name) return;
  try {
    await api('/api/decks/' + id, { method: 'PUT', body: JSON.stringify({ name: trimmed }) });
    if (state.deckId === id) {
      state.name = trimmed;
      els.deckName.value = trimmed;
    }
    await reloadDecks();
    showToast('Renamed to “' + trimmed + '”');
  } catch (e) {
    showToast('Rename failed: ' + e.message, true);
  }
}

async function duplicateDeck(id) {
  try {
    const deck = await api('/api/decks/' + id);
    const created = await api('/api/decks', {
      method: 'POST',
      body: JSON.stringify({
        name: deck.name + ' (copy)',
        slides: deck.slides.map((s) => ({ ...s, id: uid() })),
      }),
    });
    await reloadDecks();
    await selectDeck(created.id);
    showToast('Duplicated “' + deck.name + '”');
  } catch (e) {
    showToast('Duplicate failed: ' + e.message, true);
  }
}

async function downloadDeck(id) {
  try {
    const deck = await api('/api/decks/' + id);
    const blob = new Blob(
      [JSON.stringify({ name: deck.name, slides: deck.slides }, null, 2)],
      { type: 'application/json' },
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = slug(deck.name) + '.deck.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('Downloaded ' + slug(deck.name) + '.deck.json');
  } catch (e) {
    showToast('Download failed: ' + e.message, true);
  }
}

/* ============================================================
   Slides — strip, insert, reorder
   ============================================================ */
const LAYOUT_LABEL = { title: 'Title', content: 'Content', section: 'Section', blank: 'Blank', exercise: 'Exercise' };

const SLIDE_TEMPLATES = {
  title: {
    name: 'Title slide', layout: 'title',
    body: '# {{title}}\n\n{{subtitle | default:"Add a subtitle"}}',
    data: { title: 'Presentation title', subtitle: '' },
  },
  content: {
    name: 'Content slide', layout: 'content',
    body: '## {{heading}}\n\n- First point\n- Second point\n- Third point',
    data: { heading: 'Section title' },
  },
  section: {
    name: 'Section divider', layout: 'section',
    body: '# {{heading}}',
    data: { heading: 'New section' },
  },
  exercise: {
    name: 'Exercise slide', layout: 'exercise',
    body: '## {{heading}}\n\n{{question}}\n\nAnswer: {{answer}}',
    data: { heading: 'Practice exercise', question: 'Write the question here', answer: 'Write the answer here' },
  },
  blank: {
    name: 'Blank slide', layout: 'blank',
    body: '<!-- Blank slide — add your content -->',
    data: {},
  },
};

function renderStrip() {
  const idx = state.currentSlide;
  els.slideStrip.innerHTML = state.slides.length
    ? state.slides.map((s, i) => `
      <div class="slide-card ${i === idx ? 'active' : ''}" data-idx="${i}" draggable="true" title="Slide ${i + 1}">
        <span class="slide-idx">${i + 1}</span>
        <span class="slide-name">${esc(s.name || 'Slide')}</span>
        <span class="slide-layout lay-${esc(s.layout || 'content')}">${LAYOUT_LABEL[s.layout] || 'Content'}</span>
        <span class="slide-more" data-more="${i}">⋯</span>
      </div>`).join('')
    : `<div class="side-empty" style="padding:8px 12px">No slides yet — hit “Insert slide”.</div>`;
}

function updateSlideCount() {
  els.slideCount.textContent = state.slides.length === 1
    ? '1 slide' : state.slides.length + ' slides';
}

function selectSlide(i) {
  if (i < 0 || i >= state.slides.length) return;
  state.currentSlide = i;
  const sl = cur();
  els.editor.value = sl.body || '';
  els.jsonEditor.value = JSON.stringify(sl.data || {}, null, 2);
  renderStrip();
  updateSlideCount();
  updateHighlight();
  buildForm();
  refreshRender();
}

function insertSlide(layout) {
  const t = SLIDE_TEMPLATES[layout] || SLIDE_TEMPLATES.content;
  const sl = {
    id: uid(),
    name: t.name,
    layout: t.layout,
    body: t.body,
    data: JSON.parse(JSON.stringify(t.data)),
  };
  state.slides.splice(state.currentSlide + 1, 0, sl);
  const newIdx = Math.min(state.currentSlide + 1, state.slides.length - 1);
  state.dirty = true;
  selectSlide(newIdx);
  els.editor.focus();
  scheduleSave();
  showToast(t.name + ' added');
}

function duplicateSlide(i) {
  const src = state.slides[i];
  if (!src) return;
  const copy = {
    id: uid(),
    name: src.name + ' (copy)',
    layout: src.layout,
    body: src.body,
    data: JSON.parse(JSON.stringify(src.data || {})),
  };
  state.slides.splice(i + 1, 0, copy);
  state.dirty = true;
  selectSlide(Math.min(i + 1, state.slides.length - 1));
  scheduleSave();
  showToast('Slide duplicated');
}

function deleteSlide(i) {
  if (!state.slides.length) return;
  if (!confirm(`Delete slide “${state.slides[i].name || 'Slide ' + (i + 1)}”?`)) return;
  state.slides.splice(i, 1);
  state.currentSlide = Math.max(0, Math.min(state.currentSlide, state.slides.length - 1));
  state.dirty = true;
  if (state.slides.length) {
    selectSlide(state.currentSlide);
  } else {
    els.editor.value = '';
    els.jsonEditor.value = '{}';
    els.formWrap.innerHTML = '';
    els.preview.srcdoc = '';
    els.previewFill.innerHTML = '';
    els.varCount.textContent = '';
    renderStrip();
    updateSlideCount();
    updateHighlight();
  }
  scheduleSave();
  showToast('Slide deleted');
}

function moveSlide(i, dir) {
  const j = i + dir;
  if (j < 0 || j >= state.slides.length) return;
  const [m] = state.slides.splice(i, 1);
  state.slides.splice(j, 0, m);
  state.currentSlide = j;
  state.dirty = true;
  selectSlide(j);
  scheduleSave();
}

function renameSlide(i) {
  const sl = state.slides[i];
  if (!sl) return;
  const name = prompt('Rename slide:', sl.name || '');
  if (name === null) return;
  sl.name = name.trim() || 'Slide';
  state.dirty = true;
  renderStrip();
  scheduleSave();
}

let slideMenuFor = null;

function openSlideMenu(i, x, y) {
  const sl = state.slides[i];
  if (!sl) return;
  els.slideMenu.innerHTML = `
    <div class="menu-head">Slide ${i + 1} · ${esc(sl.name || '')}</div>
    <button class="menu-item" data-act="rename">✎ Rename</button>
    <button class="menu-item" data-act="duplicate">⧉ Duplicate</button>
    <button class="menu-item" data-act="left" ${i === 0 ? 'disabled style="opacity:.4"' : ''}>← Move left</button>
    <button class="menu-item" data-act="right" ${i === state.slides.length - 1 ? 'disabled style="opacity:.4"' : ''}>Move right →</button>
    <div class="menu-sep"></div>
    <button class="menu-item danger" data-act="delete">✕ Delete</button>`;
  els.slideMenu.hidden = false;
  slideMenuFor = i;
  const rect = els.slideMenu.getBoundingClientRect();
  els.slideMenu.style.left = Math.max(8, Math.min(x, window.innerWidth - rect.width - 8)) + 'px';
  els.slideMenu.style.top = Math.max(8, Math.min(y, window.innerHeight - rect.height - 8)) + 'px';
}

function closeSlideMenu() {
  els.slideMenu.hidden = true;
  slideMenuFor = null;
}

function openInsertMenu() {
  slideMenuFor = null; // the insert menu is not attached to a specific slide
  els.slideMenu.innerHTML = `
    <div class="menu-head">Insert slide after</div>
    <button class="menu-item" data-layout="title"><span class="badge md">T</span><span>Title slide<span class="mi-desc">Large heading + subtitle</span></span></button>
    <button class="menu-item" data-layout="content"><span class="badge doc">C</span><span>Content slide<span class="mi-desc">Heading + body / bullets</span></span></button>
    <button class="menu-item" data-layout="section"><span class="badge txt">S</span><span>Section divider<span class="mi-desc">Dark chapter break</span></span></button>
    <button class="menu-item" data-layout="exercise"><span class="badge html">E</span><span>Exercise slide<span class="mi-desc">Fill-in-the-blank placeholders</span></span></button>
    <button class="menu-item" data-layout="blank"><span class="badge txt">B</span><span>Blank slide<span class="mi-desc">Empty canvas</span></span></button>
    <div class="menu-sep"></div>
    <button class="menu-item" data-act="duplicate">⧉ Duplicate current slide</button>`;
  els.slideMenu.hidden = false;
  const btn = els.btnInsertSlide.getBoundingClientRect();
  const rect = els.slideMenu.getBoundingClientRect();
  els.slideMenu.style.left = Math.max(8, Math.min(btn.left, window.innerWidth - rect.width - 8)) + 'px';
  els.slideMenu.style.top = Math.min(btn.bottom + 8, window.innerHeight - rect.height - 8) + 'px';
}

/* drag-and-drop reorder */
let dragIdx = null;

function initSlideDnd() {
  els.slideStrip.addEventListener('dragstart', (e) => {
    const card = e.target.closest('.slide-card');
    if (!card) return;
    dragIdx = +card.dataset.idx;
    e.dataTransfer.effectAllowed = 'move';
    card.classList.add('dragging');
  });
  els.slideStrip.addEventListener('dragover', (e) => {
    const card = e.target.closest('.slide-card');
    if (!card || dragIdx == null) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    const over = +card.dataset.idx;
    if (over === dragIdx) return;
    const [m] = state.slides.splice(dragIdx, 1);
    state.slides.splice(over, 0, m);
    if (state.currentSlide === dragIdx) state.currentSlide = over;
    else if (dragIdx < state.currentSlide && over >= state.currentSlide) state.currentSlide--;
    else if (dragIdx > state.currentSlide && over <= state.currentSlide) state.currentSlide++;
    dragIdx = over;
    state.dirty = true;
    scheduleSave();
    renderStrip();
  });
  els.slideStrip.addEventListener('dragend', () => {
    dragIdx = null;
    renderStrip();
  });
}

/* ============================================================
   Editor highlight overlay
   ============================================================ */
const TOKEN_RE = /(\{\{\{.*?\}\}\}|\{\{.*?\}\})/g;

function isBlockToken(m) {
  return m.startsWith('{{#') || m.startsWith('{{/') || m.startsWith('{{!') || m === '{{else}}';
}

function updateHighlight() {
  const body = els.editor.value;
  const hl = body
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(TOKEN_RE, (m) => `<span class="${isBlockToken(m) ? 'tok-block' : 'tok'}">${m}</span>`)
    .replace(/\n$/, '\n ');
  els.editorCode.innerHTML = hl || '<span class="ph">Start typing…</span>';
  syncScroll();
}

function syncScroll() {
  els.editorHl.scrollTop = els.editor.scrollTop;
  els.editorHl.scrollLeft = els.editor.scrollLeft;
}

/* ============================================================
   Editor events / insert helpers
   ============================================================ */
function onEditorInput() {
  const sl = cur();
  if (!sl) return;
  sl.body = els.editor.value;
  state.dirty = true;
  updateHighlight();
  scheduleRender();
  scheduleSave();
}

function insertAtCursor(text, extraAfter = '') {
  const ta = els.editor;
  const start = ta.selectionStart, end = ta.selectionEnd;
  const value = ta.value;
  ta.value = value.slice(0, start) + text + extraAfter + value.slice(end);
  ta.selectionStart = ta.selectionEnd = start + text.length;
  ta.focus();
  onEditorInput();
}

function refreshInsertVar() {
  const sel = els.insertVar;
  sel.innerHTML = '<option value="">＋ Insert variable</option>' +
    state.variables.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join('');
}

/* ============================================================
   Rendering (live preview)
   ============================================================ */
const PREVIEW_CSS = `
  /* uniform dark palette — matches the exported presentation */
  html,body{height:100%;margin:0}
  body{display:flex;align-items:flex-start;justify-content:center;padding:26px 18px;
       font-family:Georgia,'Times New Roman',serif;color:#dfe4f0;line-height:1.6;background:#10131f}
  .wrap{max-width:860px;width:100%;border-radius:10px;padding:46px 52px;
        box-shadow:0 10px 40px rgba(0,0,0,.45);
        background:radial-gradient(700px 380px at 50% -28%, rgba(108,123,255,.12), transparent 60%), #0f1322}
  h1,h2,h3,h4{font-family:'Segoe UI',Arial,sans-serif;color:#ffffff;line-height:1.25}
  h1{font-size:30px;margin:6px 0 4px;letter-spacing:.4px}h2{font-size:21px;
     border-bottom:1px solid rgba(108,123,255,.5);padding-bottom:8px;margin:26px 0 12px}
  h3{font-size:17px;margin:16px 0 6px}p{margin:8px 0;color:#dfe4f0}
  strong{color:#ffffff}
  table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}
  th,td{border:1px solid #2a3352;padding:8px 12px;text-align:left}
  th{background:#1a2034;color:#ffffff;font-family:'Segoe UI',Arial,sans-serif;font-weight:600}
  td{background:rgba(255,255,255,.02)}
  .muted{color:#8b93b8;font-size:13px}
  code{background:#1a2034;color:#aeb6f0;padding:1px 6px;border-radius:5px;font-size:13px}
  blockquote{border-left:3px solid #4b5478;margin:10px 0;padding:2px 16px;color:#aeb6cc}
  ul,ol{margin:8px 0;padding-left:26px}li{margin:4px 0}
  pre{background:#161b2c;border:1px solid #2a3352;color:#dfe4f0;padding:12px;overflow:auto;border-radius:8px}
`;

function scheduleRender() {
  clearTimeout(state.renderTimer);
  state.renderTimer = setTimeout(refreshRender, 220);
}

let renderSeq = 0;

async function refreshRender(focus = null) {
  const sl = cur();
  if (!sl || !state.deckId) return;
  const seq = ++renderSeq;
  try {
    const r = await api('/api/render', {
      method: 'POST',
      body: JSON.stringify({ body: sl.body || '', data: sl.data || {}, fill: state.fillMode }),
    });
    if (seq !== renderSeq) return; // a newer render superseded this one
    if (state.fillMode) {
      const scrollTop = els.previewFill.scrollTop;
      let targetPath = null, caret = null;
      const active = document.activeElement;
      if (focus && active && els.previewFill.contains(active)) {
        if (active.classList.contains('tpl-fill')) {
          targetPath = active.dataset.path === focus.path ? focus.path : (active.dataset.path || null);
          if (targetPath === focus.path) caret = focus.caret;
        }
      }
      els.previewFill.innerHTML = (sl.body || '').trim()
        ? '<div class="doc">' + r.html + '</div>'
        : '<div class="fill-empty">Write a template on the left — its blanks will appear here.</div>';
      els.previewFill.scrollTop = scrollTop;
      if (targetPath) {
        const el = els.previewFill.querySelector('[data-path="' + CSS.escape(targetPath) + '"]');
        if (el) {
          el.focus();
          if (caret != null) {
            const at = Math.min(caret, el.value.length);
            el.setSelectionRange(at, at);
          }
        }
      }
    } else {
      els.preview.srcdoc = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${PREVIEW_CSS}</style></head><body><div class="wrap">${r.html}</div></body></html>`;
      state.previewHtml = r.html;
    }
    if (JSON.stringify(r.variables) !== JSON.stringify(state.variables)
        || JSON.stringify(r.form_variables || r.variables) !== JSON.stringify(state.formVariables)
        || JSON.stringify(r.loop_variables || []) !== JSON.stringify(state.loopVariables)) {
      state.variables = r.variables;
      state.formVariables = r.form_variables || r.variables;
      state.loopVariables = r.loop_variables || [];
      buildForm();
      refreshInsertVar();
    }
    els.varCount.textContent = state.variables.length ? state.variables.length + ' variables' : '';
    const errors = r.errors || [];
    if (errors.length) {
      els.errPill.textContent = errors.length + ' syntax issue' + (errors.length > 1 ? 's' : '');
      els.errPill.title = errors.join('\n');
      els.errPill.hidden = false;
    } else {
      els.errPill.hidden = true;
    }
  } catch (e) {
    showToast('Render failed: ' + e.message, true);
  }
}

/* ============================================================
   Fill-in-the-blanks preview
   ============================================================ */
let fillRenderTimer = null;

function syncFormValue(path, val) {
  const field = els.formWrap.querySelector('[data-path="' + CSS.escape(path) + '"]');
  if (field && field.dataset.kind !== 'json') field.value = val;
}

function coerceFillValue(v) {
  return /^-?(0|[1-9]\d*)(\.\d+)?$/.test(v) ? Number(v) : v;
}

function handleFillInput(e) {
  const input = e.target.closest('.tpl-fill');
  if (!input) return;
  const sl = cur();
  if (!sl) return;
  const path = input.dataset.path;
  if (!sl.data || typeof sl.data !== 'object') sl.data = {};
  setByPath(sl.data, path, coerceFillValue(input.value));
  state.dirty = true;
  els.jsonEditor.value = JSON.stringify(sl.data, null, 2);
  syncFormValue(path, input.value);
  scheduleSave();
  clearTimeout(fillRenderTimer);
  const caret = input.selectionStart;
  fillRenderTimer = setTimeout(() => {
    buildForm();
    refreshRender({ path, caret });
  }, 150);
}

function addLoopItem(loopPath) {
  const sl = cur();
  if (!sl) return;
  if (!sl.data || typeof sl.data !== 'object') sl.data = {};
  let arr = getByPath(sl.data, loopPath);
  if (!Array.isArray(arr)) {
    arr = [];
    setByPath(sl.data, loopPath, arr);
  }
  const objectItems = arr.length > 0 && typeof arr[0] === 'object' && arr[0] !== null;
  arr.push(objectItems ? {} : '');
  state.dirty = true;
  els.jsonEditor.value = JSON.stringify(sl.data, null, 2);
  buildForm();
  scheduleSave();
  showToast('Item added — fill it in below');
  refreshRender();
}

function removeLoopItem(loopPath) {
  const sl = cur();
  if (!sl) return;
  const arr = getByPath(sl.data, loopPath);
  if (!Array.isArray(arr) || !arr.length) {
    showToast('No items left to remove', true);
    return;
  }
  arr.pop();
  state.dirty = true;
  els.jsonEditor.value = JSON.stringify(sl.data, null, 2);
  buildForm();
  scheduleSave();
  showToast('Last item removed');
  refreshRender();
}

function removeLoopItemAt(loopPath, idx) {
  const sl = cur();
  if (!sl) return;
  const arr = getByPath(sl.data, loopPath);
  if (!Array.isArray(arr) || !arr.length) {
    showToast('No items left to remove', true);
    return;
  }
  if (!Number.isInteger(idx) || idx < 0 || idx >= arr.length) {
    showToast('Item not found', true);
    return;
  }
  arr.splice(idx, 1);
  state.dirty = true;
  els.jsonEditor.value = JSON.stringify(sl.data, null, 2);
  buildForm();
  scheduleSave();
  showToast('Item removed');
  refreshRender();
}

/* ============================================================
   Data editing: form mode
   ============================================================ */
function getByPath(obj, path) {
  return path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), obj);
}

function setByPath(obj, path, val) {
  const keys = path.split('.');
  let o = obj;
  for (let i = 0; i < keys.length - 1; i++) {
    if (typeof o[keys[i]] !== 'object' || o[keys[i]] === null) o[keys[i]] = {};
    o = o[keys[i]];
  }
  o[keys[keys.length - 1]] = val;
}

function inferFieldType(path, value) {
  if (state.loopVariables.includes(path)) return 'json';
  if (Array.isArray(value) || (value && typeof value === 'object')) return 'json';
  const name = path.toLowerCase();
  if (typeof value === 'number') return 'number';
  if (/(^|\.)(date|issued|due|created|updated|day|when)$/.test(name)) return 'date';
  if (name.includes('email')) return 'email';
  if (name.includes('url') || name.includes('site')) return 'url';
  if (value && String(value).includes('\n')) return 'textarea';
  return 'text';
}

function buildForm() {
  const wrap = els.formWrap;
  wrap.innerHTML = '';
  if (!state.variables.length) {
    wrap.innerHTML = '<div class="empty-note">No variables yet — add <code>{{placeholder}}</code> tokens to this slide and a form will appear here automatically.</div>';
    return;
  }
  const grid = document.createElement('div');
  grid.className = 'form-grid';
  let normalized = false;

  for (const path of state.formVariables.length ? state.formVariables : state.variables) {
    const sl = cur();
    const value = getByPath(sl ? sl.data : {}, path);
    const type = inferFieldType(path, value);
    const field = document.createElement('label');
    field.className = 'field' + (type === 'textarea' || type === 'json' ? ' wide' : '');

    const label = document.createElement('span');
    label.className = 'field-label';
    label.textContent = path;
    label.title = path;
    field.appendChild(label);

    let input;
    if (type === 'json') {
      input = document.createElement('textarea');
      input.className = 'field-input json';
      let shown = value;
      if (typeof value === 'string') {
        try {
          shown = JSON.parse(value);
          setByPath(sl.data, path, shown); // normalize persisted strings
          normalized = true;
        } catch { /* keep raw string */ }
      }
      input.value = shown == null ? '' : JSON.stringify(shown, null, 2);
      const hint = document.createElement('span');
      hint.className = 'field-hint';
      hint.innerHTML = 'List / object — edit as JSON (used by <code>{{#each}}</code>)';
      field.appendChild(hint);
    } else {
      input = document.createElement('input');
      input.className = 'field-input';
      if (type === 'number') input.type = 'number';
      else input.type = type; // text | date | email | url
      input.value = value == null ? '' : String(value);
    }
    input.dataset.path = path;
    input.dataset.kind = type;
    input.addEventListener('input', () => onFieldChange(path, input));
    field.appendChild(input);
    grid.appendChild(field);
  }
  wrap.appendChild(grid);
  if (normalized) {
    els.jsonEditor.value = JSON.stringify(cur().data, null, 2);
    scheduleRender();
    scheduleSave();
  }
}

function onFieldChange(path, input) {
  const sl = cur();
  if (!sl) return;
  if (!sl.data || typeof sl.data !== 'object') sl.data = {};
  let val = input.value;
  const kind = input.dataset.kind;
  if (kind === 'number') val = val === '' ? '' : Number(val);
  else if (kind === 'json') {
    try {
      val = JSON.parse(val);
    } catch {
      input.style.borderColor = 'rgba(248,113,113,.6)';
      return;
    }
    input.style.borderColor = '';
  }
  setByPath(sl.data, path, val);
  state.dirty = true;
  els.jsonEditor.value = JSON.stringify(sl.data, null, 2);
  scheduleRender();
  scheduleSave();
}

/* ============================================================
   Data editing: JSON mode
   ============================================================ */
function switchDataMode(mode) {
  state.mode = mode;
  els.btnForm.classList.toggle('active', mode === 'form');
  els.btnJson.classList.toggle('active', mode === 'json');
  els.formWrap.hidden = mode !== 'form';
  els.jsonEditor.hidden = mode !== 'json';
  els.jsonError.hidden = true;
  if (mode === 'json') els.jsonEditor.focus();
}

function onJsonInput() {
  const sl = cur();
  if (!sl) return;
  try {
    const parsed = JSON.parse(els.jsonEditor.value);
    sl.data = parsed && typeof parsed === 'object' ? parsed : {};
    els.jsonError.hidden = true;
    els.jsonEditor.style.borderColor = '';
    state.dirty = true;
    buildForm();
    scheduleRender();
    scheduleSave();
  } catch (e) {
    els.jsonError.textContent = 'JSON error: ' + e.message;
    els.jsonError.hidden = false;
    els.jsonEditor.style.borderColor = 'rgba(248,113,113,.6)';
  }
}

/* ============================================================
   Saving
   ============================================================ */
function setSaveState(text, cls) {
  els.saveState.textContent = text;
  els.saveState.className = 'save-state' + (cls ? ' ' + cls : '');
}

let saving = false;
let saveQueued = false;

function scheduleSave() {
  if (!state.deckId) return;
  clearTimeout(state.saveTimer);
  setSaveState('Saving…');
  const snap = {
    id: state.deckId,
    name: state.name,
    slides: JSON.parse(JSON.stringify(state.slides)),
    injects: JSON.parse(JSON.stringify(state.injects)),
    meta: state.meta || null,
  };
  state.saveTimer = setTimeout(() => doSave(snap), 700);
}

async function doSave(snap) {
  const target = snap || { id: state.deckId, name: state.name, slides: state.slides };
  if (!target.id) return;
  if (saving) {
    saveQueued = true;
    return;
  }
  saving = true;
  try {
    const deck = await api('/api/decks/' + target.id, {
      method: 'PUT',
      body: JSON.stringify({ name: target.name, slides: target.slides, injects: target.injects, meta: target.meta }),
    });
    state.dirty = false;
    setSaveState('Saved ✓', 'ok');
    const meta = state.decks.find((d) => d.id === target.id);
    if (meta) {
      meta.name = deck.name;
      meta.updated = deck.updated;
      meta.slide_count = (deck.slides || []).length;
      renderDecks();
    }
  } catch (e) {
    setSaveState('Save failed', 'err');
    showToast('Save failed: ' + e.message, true);
  } finally {
    saving = false;
    if (saveQueued) {
      saveQueued = false;
      scheduleSave();
    }
  }
}

/* ============================================================
   Present & export
   ============================================================ */
function slug(s) {
  return (s || 'presentation').toLowerCase().replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '-') || 'presentation';
}

/* ============================================================
   Voice transcription for the notetaker
   Local in-browser Whisper (static/vendor/browser-whisper.js). The sound
   is recorded, cut into phrases and transcribed inside this browser tab.
   No speech service is called, so the audio never leaves the computer.
   Only the final text goes to the local notetaker and the notes file.
   The model files come from this server (about 120 MB) and are cached by
   the browser on the first run; later runs load them from that cache.
   ============================================================ */
const SPEECH_MODEL = 'whisper-tiny';   // onnx-community/whisper-tiny, runs locally
const speech = {
  active: false, capturing: false, gen: 0,
  stream: null, ctx: null, src: null, node: null, mute: null, rate: 48000,
  whisper: null, modelReady: null, queue: [], busy: false, pending: [],
  frames: [], preroll: [], speaking: false, noise: 0, dur: 0, sil: 0,
};

function startSpeech() {
  if (speech.active) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showToast('Voice notes are off: microphone not available', true);
    return;
  }
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) {
    showToast('Voice notes are off: audio capture not supported', true);
    return;
  }
  speech.active = true;
  speech.capturing = true;
  speech.gen += 1;
  speech.queue = []; speech.busy = false; speech.pending = [];
  speech.frames = []; speech.preroll = [];
  speech.speaking = false; speech.noise = 0; speech.dur = 0; speech.sil = 0;
  /* Start loading the local model now; the mic opens at the same time. */
  loadSpeechModel();
  navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  }).then((stream) => {
    if (!speech.active) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    speech.stream = stream;
    const ctx = new AC();
    speech.ctx = ctx;
    speech.rate = ctx.sampleRate || 48000;
    if (ctx.state === 'suspended') { try { ctx.resume(); } catch { /* ignore */ } }
    const src = ctx.createMediaStreamSource(stream);
    speech.src = src;
    const node = ctx.createScriptProcessor(4096, 1, 1);
    speech.node = node;
    node.onaudioprocess = (ev) => {
      if (speech.active && speech.capturing) speechFrame(ev.inputBuffer.getChannelData(0));
    };
    const mute = ctx.createGain();
    mute.gain.value = 0;            /* keep the mic silent on the speakers */
    speech.mute = mute;
    src.connect(node);
    node.connect(mute);
    mute.connect(ctx.destination);
  }).catch((err) => {
    speech.active = false;
    const name = (err && err.name) || '';
    const why = (name === 'NotAllowedError' || name === 'SecurityError')
      ? 'microphone permission denied'
      : ((err && err.message) || name || 'microphone unavailable');
    showToast('Voice notes are off: ' + why, true);
  });
}

function stopSpeech() {
  speech.active = false;
  speech.capturing = false;
  speech.gen += 1;
  speech.queue = [];
  speech.frames = []; speech.preroll = [];
  speech.speaking = false; speech.dur = 0; speech.sil = 0;
  if (speech.node) { try { speech.node.onaudioprocess = null; speech.node.disconnect(); } catch { /* ignore */ } }
  if (speech.src) { try { speech.src.disconnect(); } catch { /* ignore */ } }
  if (speech.mute) { try { speech.mute.disconnect(); } catch { /* ignore */ } }
  if (speech.stream) { try { speech.stream.getTracks().forEach((t) => t.stop()); } catch { /* ignore */ } }
  if (speech.ctx) { try { speech.ctx.close(); } catch { /* ignore */ } }
  speech.node = speech.src = speech.mute = speech.ctx = speech.stream = null;
  if (speech.whisper) { try { speech.whisper.dispose(); } catch { /* ignore */ } }
  speech.whisper = null;
  speech.modelReady = null;
}

/* End of the exercise: stop taking new sound, then wait until every phrase
   already captured is transcribed and sent to the notetaker. That keeps the
   last words spoken before End Exercise. Returns after ms at the latest. */
async function finishSpeech(ms = 120000) {
  if (!speech.active) return;
  speech.capturing = false;
  if (speech.speaking) flushSpeech();      /* keep the phrase in progress */
  speech.frames = []; speech.preroll = []; speech.speaking = false; speech.sil = 0; speech.dur = 0;
  if (speech.node) { try { speech.node.onaudioprocess = null; speech.node.disconnect(); } catch { /* ignore */ } }
  if (speech.src) { try { speech.src.disconnect(); } catch { /* ignore */ } }
  if (speech.mute) { try { speech.mute.disconnect(); } catch { /* ignore */ } }
  if (speech.stream) { try { speech.stream.getTracks().forEach((t) => t.stop()); } catch { /* ignore */ } }
  if (speech.ctx) { try { speech.ctx.close(); } catch { /* ignore */ } }
  speech.node = speech.src = speech.mute = speech.ctx = speech.stream = null;
  const end = Date.now() + ms;
  while (speech.active && Date.now() < end) {
    if (!speech.queue.length && !speech.busy) break;
    await new Promise((r) => setTimeout(r, 150));
  }
  try { await Promise.allSettled(speech.pending.slice()); } catch { /* ignore */ }
}

/* Load the local Whisper worker. The model files come from this server
   and are cached in OPFS by the browser, so later runs need no download. */
function loadSpeechModel() {
  if (speech.modelReady) return speech.modelReady;
  const gen = speech.gen;
  showToast('Loading the local speech model. The first time can take a minute.');
  speech.modelReady = import('/vendor/browser-whisper.js')
    .then((mod) => {
      const w = new mod.BrowserWhisper({ model: SPEECH_MODEL, language: 'en' });
      return w.downloadModel({ model: SPEECH_MODEL }).then(() => {
        if (!speech.active || speech.gen !== gen) {
          try { w.dispose(); } catch { /* ignore */ }
          return false;
        }
        speech.whisper = w;
        return true;
      });
    })
    .catch(() => {
      if (speech.gen !== gen) return false;
      speech.modelReady = null;
      speech.active = false;
      speech.gen += 1;
      showToast('Voice notes stopped: could not load the local speech model', true);
      return false;
    });
  return speech.modelReady;
}

/* Cut the microphone stream into phrases: wait for sound, then stop after
   about one second of quiet (or after 15 seconds at most). */
function speechFrame(input) {
  const rate = speech.rate || 48000;
  let sum = 0;
  for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
  const rms = Math.sqrt(sum / Math.max(1, input.length));
  const thr = Math.max(0.012, speech.noise * 3);
  if (!speech.speaking) {
    speech.noise = speech.noise ? speech.noise * 0.95 + rms * 0.05 : rms;
    const keep = Math.max(1, Math.round(rate * 0.3 / input.length));
    speech.preroll.push(input.slice());
    if (speech.preroll.length > keep) speech.preroll.shift();
    if (rms > thr) {
      speech.speaking = true;
      speech.frames = speech.preroll.slice();
      speech.preroll = [];
      speech.dur = 0;
      for (const f of speech.frames) speech.dur += f.length;
      speech.sil = 0;
    }
    return;
  }
  speech.frames.push(input.slice());
  speech.dur += input.length;
  if (rms > thr) speech.sil = 0;
  else speech.sil += input.length;
  if (speech.sil > rate * 0.9 || speech.dur > rate * 15) flushSpeech();
}

function flushSpeech() {
  const frames = speech.frames;
  speech.frames = [];
  speech.speaking = false; speech.sil = 0; speech.dur = 0;
  let total = 0;
  for (const f of frames) total += f.length;
  if (total < speech.rate * 0.4) return;
  const pcm = new Float32Array(total);
  let off = 0;
  for (const f of frames) { pcm.set(f, off); off += f.length; }
  speech.queue.push(resample16k(pcm, speech.rate));
  drainSpeech();
}

/* Whisper takes 16 kHz mono samples; the browser may capture 44.1/48 kHz. */
function resample16k(pcm, rate) {
  if (!rate || rate === 16000) return pcm;
  const ratio = rate / 16000;
  const out = new Float32Array(Math.max(1, Math.floor(pcm.length / ratio)));
  for (let i = 0; i < out.length; i++) {
    const pos = i * ratio;
    const i0 = Math.floor(pos);
    const i1 = Math.min(pcm.length - 1, i0 + 1);
    const w = pos - i0;
    out[i] = pcm[i0] * (1 - w) + pcm[i1] * w;
  }
  return out;
}

/* Transcribe queued phrases one at a time and send the text to the notes. */
async function drainSpeech() {
  if (speech.busy) return;
  const gen = speech.gen;
  speech.busy = true;
  try {
    while (speech.queue.length && speech.active && speech.gen === gen) {
      const pcm = speech.queue.shift();
      const ready = await loadSpeechModel();
      if (!ready || !speech.active || speech.gen !== gen) break;
      let segs = [];
      try {
        segs = await speech.whisper.transcribePCM(pcm).collect();
      } catch { segs = []; }
      const text = (segs || []).map((s) => (s && s.text) || '').join(' ').replace(/\s+/g, ' ').trim();
      if (!text || !speech.active || speech.gen !== gen) continue;
      if (/^[\[(].*[\])]$/.test(text)) continue;   /* [Music], (silence), ... */
      sendSpeech(text);
    }
  } finally {
    if (speech.gen === gen) speech.busy = false;
  }
}

function sendSpeech(text) {
  /* Keep the transcript for the AAR summary and scoring. */
  state.transcript.push({ ts: new Date().toISOString(), text });
  const post = api('/api/notetaker/capture', {
    method: 'POST',
    body: JSON.stringify({ deckId: state.deckId, event: { kind: 'speech', text } }),
  }).catch(() => {});
  speech.pending.push(post);
}

async function openPresent() {
  // If deck is selected but not loaded, load it first
  if (state.deckId && !state.slides.length) {
    try {
      const deck = await api('/api/decks/' + state.deckId);
      state.name = deck.name;
      state.slides = Array.isArray(deck.slides) ? deck.slides : [];
      state.injects = Array.isArray(deck.injects) ? deck.injects : [];
      state.meta = deck.meta || null;
    } catch (e) {
      showToast('Could not load deck: ' + e.message, true);
      return;
    }
  }
  
  if (!state.slides.length) {
    showToast('Select or create a deck first', true);
    return;
  }
  state.transcript = [];
  if (els.chkTestRun) els.chkTestRun.checked = false;  /* every run starts as a real run */
  try {
    const html = await api('/api/export', {
      method: 'POST',
      body: JSON.stringify({ name: state.name, slides: state.slides, format: 'presentation',
                            injects: state.injects, meta: state.meta }),
    });
    els.presentOverlay.hidden = false;
    els.presentFrame.srcdoc = html;
    /* Background notetaker: it launches only when the exercise starts. */
    api('/api/notetaker/start', {
      method: 'POST',
      body: JSON.stringify({
        deckId: state.deckId, name: state.name,
        slides: (state.slides || []).map((sl) => ({ name: sl.name })),
      }),
    }).catch(() => {});
    /* The notetaker listens to the speaker while the exercise runs. */
    startSpeech();
    els.presentFrame.addEventListener('load', () => {
      try { els.presentFrame.contentWindow.focus(); } catch { /* ignore */ }
    });
  } catch (e) {
    showToast('Could not start presentation: ' + e.message, true);
  }
}

function closePresent(reason) {
  if (els.presentOverlay.hidden) return;
  stopSpeech();
  if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();
  els.presentOverlay.hidden = true;
  els.presentFrame.srcdoc = '';
  /* Close the notetaker session and write the closing summary. */
  api('/api/notetaker/stop', {
    method: 'POST',
    body: JSON.stringify({ deckId: state.deckId, reason: reason || 'closed' }),
  }).catch(() => {});
}

/* Wait until the notetaker has written the closing notes. */
async function waitForNotetakerStop(ms = 5000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const st = await api('/api/notetaker/status');
      if (!st || !st.running) return;
    } catch { return; }
    await new Promise((r) => setTimeout(r, 250));
  }
}

/* Download one text file (the notes stay in their own file). */
function downloadTextFile(filename, text, mime) {
  const blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/* A run is a test run when the user ticks "Test run", the page was opened with
   ?test=1, or the browser is driven by automation (navigator.webdriver). */
function _isTestRun() {
  if (els.chkTestRun && els.chkTestRun.checked) return true;
  try { if (navigator.webdriver === true) return true; } catch { /* ignore */ }
  try { if (new URLSearchParams(location.search).get('test') === '1') return true; } catch { /* ignore */ }
  return false;
}

function _isTestExercise(ex) {
  return !!(ex && (ex.is_test === true || ex.isTest === true ||
    String(ex.run_type || ex.runType || '').toLowerCase() === 'test'));
}

/* End Exercise — close presentation + download After-Action Report */
async function endExercise() {
  if (els.presentOverlay.hidden) return;
  const isTestRun = _isTestRun();
  const endMsg = isTestRun
    ? 'End this TEST exercise?\n\nThe After-Action Report (Word) will download automatically. It is not kept in history.'
    : 'End this exercise?\n\nThe After-Action Report (Word) will download automatically.';
  if (!confirm(endMsg)) return;
  
  // Capture the completion date (when End Exercise is clicked)
  const completedDate = new Date().toISOString().split('T')[0]; // YYYY-MM-DD format
  
  /* Extract live exercise responses from the presentation iframe before closing.
     The presentation exposes its saved and typed responses directly, so the
     data is kept even when the Hotwash / After Action log slide was not shown. */
  let liveResponses = null;
  try {
    const iWin = els.presentFrame.contentWindow;
    if (iWin && typeof iWin.deckForgeGetLiveResponses === 'function') {
      liveResponses = iWin.deckForgeGetLiveResponses();
    } else {
    const iDoc = els.presentFrame.contentDocument;
    if (iDoc) {
      const slides = iDoc.querySelectorAll('.slide');
      const injLog = iDoc.querySelector('.inj-log');
      /* Read the inj-log items (Roles, Injects, Decisions) — supports per-role format */
      const items = [];
      if (injLog) {
        injLog.querySelectorAll('.inj-log-item').forEach(el => {
          const title = (el.querySelector('b') || {}).textContent || '';
          /* Check for per-role groups (role-log-group divs) */
          const roleGroups = el.querySelectorAll('.role-log-group');
          if (roleGroups.length) {
            const roleMap = {};
            roleGroups.forEach(rg => {
              const roleName = (rg.querySelector('.rlg-role') || {}).textContent || '';
              const roleResp = (rg.querySelector('.rlg-response') || {}).textContent || '';
              if (roleName) roleMap[roleName] = roleResp;
            });
            items.push({ title, body: JSON.stringify(roleMap) });
          } else {
            const body = (el.querySelector('.r') || {}).textContent || '';
            items.push({ title, body });
          }
        });
      }
      /* Also read role-checkbox selections and participant names from the Roles slide */
      let roles = '';
      let participants = '';
      let participantRoles = [];
      slides.forEach(s => {
        const pick = s.querySelector('.role-pick');
        if (pick) {
          const saved = pick.querySelector('.inj-saved');
          if (saved) {
            roles = saved.dataset.roles || (saved.textContent || '').split('\n')[0];
            participants = saved.dataset.participants || '';
            try {
              const parsed = JSON.parse(saved.dataset.roster || '[]');
              participantRoles = Array.isArray(parsed) ? parsed : [];
            } catch { participantRoles = []; }
          }
        }
      });
      liveResponses = { roles, items, participants, participant_roles: participantRoles };
    }
    }
  } catch { /* cross-origin or iframe gone — continue without live data */ }
  /* Finish the speech queue (last words included), then close the session and keep the notes. */
  await finishSpeech();
  closePresent('completed');
  await waitForNotetakerStop();
  let notesText = '';
  try {
    const notesRes = await api('/api/notetaker/notes');
    notesText = (notesRes && notesRes.text) || '';
  } catch { /* ignore */ }

  // Save the completed exercise to history (server + localStorage backup)
  const full = state.decks.find(d => d.id === state.deckId) || { name: state.name, slides: state.slides };
  const cePayload = {
    deckId: state.deckId,
    name: full.name || state.name,
    deckName: full.name || state.name,
    completedDate: completedDate,
    liveResponses: liveResponses,
    injects: full.injects || state.injects || [],
    slides: full.slides || state.slides,
    transcript: state.transcript.slice(),
    notes: notesText,
    category: _ceCatKey({ category: (state.meta && state.meta.cat) || (full.meta && full.meta.cat) || '', name: full.name || state.name }),
    runType: isTestRun ? 'test' : 'real',
  };
  let savedExerciseId = null;
  try {
    const result = await api('/api/completed-exercises', {
      method: 'POST',
      body: JSON.stringify(cePayload),
    });
    savedExerciseId = (result && result.id) || null;
    /* Real runs also go to localStorage as backup for ephemeral filesystems
       (Render free tier). Test runs are kept out of the history. */
    if (!isTestRun) {
      const localList = _loadLocalCE();
      localList.unshift(result);  /* server response includes id, completed_at */
      _saveLocalCE(localList);
    }
  } catch (e) {
    console.error('Failed to save to server, saving to localStorage only:', e);
    /* Server save failed — still persist to localStorage so dashboard shows it */
    if (!isTestRun) {
      const localList = _loadLocalCE();
      localList.unshift({
        id: Math.random().toString(36).substring(2, 14),
        ...cePayload,
        completed_date: completedDate,
        completed_at: new Date().toISOString().replace('T', ' ').substring(0, 19),
      });
      _saveLocalCE(localList);
    }
  }
  
  try {
    const full = state.decks.find(d => d.id === state.deckId) || { name: state.name, slides: state.slides };
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: full.name || state.name,
        slides: full.slides || state.slides,
        format: 'afteraction',
        injects: full.injects || state.injects,
        meta: full.meta || state.meta,
        liveResponses,
        transcript: state.transcript.slice(),
        completedDate: completedDate,
        aarVersion: 2,
        exerciseId: savedExerciseId || undefined,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || res.statusText);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = slug(state.name) + '-after-action-' + completedDate + '.doc';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    if (notesText) {
      downloadTextFile(slug(state.name) + '-notes-' + completedDate + '.md', notesText, 'text/markdown;charset=utf-8');
    }
    showToast('Exercise ended on ' + completedDate + ' — After-Action Report and notes downloaded' + (isTestRun ? ' (test run, not saved to history)' : ''));
  } catch (e) {
    showToast('Report download failed: ' + e.message, true);
  }
}

async function exportDeck(fmt) {
  try {
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: state.name, slides: state.slides, format: fmt,
                             injects: state.injects, meta: state.meta }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || res.statusText);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = slug(state.name) + '.' + (fmt === 'presentation' ? 'html' : 'doc');
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('Exported ' + slug(state.name) + '.' + (fmt === 'presentation' ? 'html' : 'doc'));
  } catch (e) {
    showToast('Export failed: ' + e.message, true);
  }
}

async function doPrint() {
  try {
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: state.name, slides: state.slides, format: 'handout' }),
    });
    if (!res.ok) throw new Error('Export failed');
    const text = await res.text();
    const w = window.open('', '_blank');
    if (!w) {
      showToast('Please allow pop-ups to print.', true);
      return;
    }
    w.document.write(text);
    w.document.close();
    w.focus();
    setTimeout(() => { w.print(); }, 350);
  } catch (e) {
    showToast('Print failed: ' + e.message, true);
  }
}

/* ============================================================
   Add Inject — appends an inject slide to the deck's timeline
   ============================================================ */
function addInject() {
  const inj = {
    time: '09:00',
    title: 'New inject',
    detail: 'Describe what the team observes at this point in the scenario.',
    prompt: 'Team Response — Critical decision point',
  };
  state.injects.push(inj);
  const n = state.injects.length;
  const sl = {
    id: uid(),
    name: 'Inject #' + n + ' — ' + inj.title,
    layout: 'section',
    body: '# Inject #' + n + ' — {{title}}\n\n**{{time}}** — {{detail}}\n\n> {{prompt}}',
    data: { number: n, time: inj.time, title: inj.title, detail: inj.detail, prompt: inj.prompt },
  };
  state.slides.push(sl);
  state.dirty = true;
  scheduleSave();
  selectSlide(state.slides.length - 1);
  showToast('Inject #' + n + ' added to the deck — saved');
}

/* ============================================================
   Toast
   ============================================================ */
let toastTimer = null;
function showToast(msg, isErr = false) {
  els.toast.textContent = msg;
  els.toast.className = 'toast' + (isErr ? ' err' : '');
  els.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { els.toast.hidden = true; }, 2600);
}

/* ============================================================
   Gutter resize
   ============================================================ */
function initGutter() {
  let dragging = false;
  const onMove = (e) => {
    if (!dragging) return;
    const rect = els.workspace.getBoundingClientRect();
    const pct = Math.min(0.75, Math.max(0.25, (e.clientX - rect.left) / rect.width)) * 100;
    els.editorPane.style.flex = `${pct} 1 0`;
    els.rightPane.style.flex = `${100 - pct} 1 0`;
  };
  els.gutter.addEventListener('mousedown', (e) => {
    dragging = true;
    els.gutter.classList.add('dragging');
    document.body.style.cursor = 'col-resize';
    e.preventDefault();
  });
  window.addEventListener('mousemove', onMove);
  window.addEventListener('mouseup', () => {
    dragging = false;
    els.gutter.classList.remove('dragging');
    document.body.style.cursor = '';
  });
}

/* ============================================================
   Event wiring
   ============================================================ */
function bindEvents() {
  els.deckName.addEventListener('input', () => {
    state.name = els.deckName.value;
    state.dirty = true;
    scheduleSave();
  });

  els.deckList.addEventListener('click', (e) => {
    const more = e.target.closest('[data-more]');
    if (more) {
      const rect = more.getBoundingClientRect();
      openDeckMenu(more.dataset.more, rect.left, rect.bottom + 6);
      return;
    }
    const del = e.target.closest('[data-del]');
    if (del) { deleteDeck(del.dataset.del); return; }
    const item = e.target.closest('.deck-item');
    if (item) selectDeck(item.dataset.id);
  });
  els.deckList.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      const item = e.target.closest('.deck-item');
      if (item) {
        e.preventDefault();
        selectDeck(item.dataset.id);
      }
    }
  });

  els.search.addEventListener('input', () => {
    state.search = els.search.value;
    renderDecks();
  });

  els.btnNew.addEventListener('click', createDeck);
  els.btnSimulations.addEventListener('click', showLibrary);
  els.btnDashboard.addEventListener('click', showDashboard);
  if (els.btnDecks) {
    els.btnDecks.addEventListener('click', () => {
      if (state.deckId) selectDeck(state.deckId);
      else showLibrary();
    });
  }
  els.scenarioCats.addEventListener('click', (e) => {
    // Check if a button was clicked
    const btn = e.target.closest('[data-act]');
    if (btn) {
      const card = btn.closest('.scenario-card');
      if (card) runScenario(btn.dataset.act, card.dataset.title);
      return;
    }
    // If clicked anywhere on the card, select the deck and highlight the card
    const card = e.target.closest('.scenario-card');
    if (card && card.dataset.title) {
      const deck = state.decks.find((d) => d.name === scenarioDeckName(card.dataset.title));
      if (deck) {
        // Store the deck ID for Present button
        state.deckId = deck.id;
        // Render library to highlight the selected card
        renderLibrary();
        showToast('Selected: ' + card.dataset.title + ' \u2014 click Present to start');
      }
    }
  });
  els.btnImport.addEventListener('click', () => els.fileImport.click());
  els.fileImport.addEventListener('change', (e) => importDecks(e.target.files));
  els.btnEmptyNew.addEventListener('click', createDeck);
  els.btnEmptySample.addEventListener('click', () => {
    const first = state.decks[0];
    if (first) selectDeck(first.id);
  });
  els.emptyDecks.addEventListener('click', (e) => {
    const chip = e.target.closest('.sample-chip');
    if (chip) selectDeck(chip.dataset.id);
  });

  /* slide strip */
  els.slideStrip.addEventListener('click', (e) => {
    const more = e.target.closest('.slide-more');
    if (more) {
      const rect = more.getBoundingClientRect();
      openSlideMenu(+more.dataset.more, rect.left, rect.bottom + 6);
      return;
    }
    const card = e.target.closest('.slide-card');
    if (card) selectSlide(+card.dataset.idx);
  });
  els.btnInsertSlide.addEventListener('click', (e) => {
    e.stopPropagation();
    openInsertMenu();
  });
  els.slideMenu.addEventListener('click', (e) => {
    const item = e.target.closest('[data-layout], [data-act]');
    if (!item) return;
    if (item.dataset.layout) {
      els.slideMenu.hidden = true;
      insertSlide(item.dataset.layout);
      return;
    }
    if (!item.dataset.act) return;
    const act = item.dataset.act;
    els.slideMenu.hidden = true;
    if (act === 'duplicate') {
      if (slideMenuFor != null) duplicateSlide(slideMenuFor);
      else if (state.slides.length) duplicateSlide(state.currentSlide);
    }
  });

  /* editor */
  els.editor.addEventListener('input', onEditorInput);
  els.editor.addEventListener('scroll', syncScroll);
  els.editor.addEventListener('keydown', (e) => {
    if (e.key === 'Tab') {
      e.preventDefault();
      const ta = els.editor;
      const start = ta.selectionStart, end = ta.selectionEnd;
      ta.value = ta.value.slice(0, start) + '  ' + ta.value.slice(end);
      ta.selectionStart = ta.selectionEnd = start + 2;
      onEditorInput();
    }
  });

  els.insertVar.addEventListener('change', () => {
    const v = els.insertVar.value;
    if (v) insertAtCursor('{{' + v + '}}');
    els.insertVar.value = '';
  });

  els.insertBlock.addEventListener('change', () => {
    const kind = els.insertBlock.value;
    els.insertBlock.value = '';
    if (!kind) return;
    if (kind === 'if') insertAtCursor('{{#if ', '\n  \n{{/if}}');
    else if (kind === 'unless') insertAtCursor('{{#unless ', '\n  \n{{/unless}}');
    else if (kind === 'each') insertAtCursor('{{#each ', '\n  {{this}}\n{{/each}}');
    else if (kind === 'else') insertAtCursor('{{else}}');
    else if (kind === 'comment') insertAtCursor('{{! comment }}');
  });

  /* data editing */
  els.btnForm.addEventListener('click', () => switchDataMode('form'));
  els.btnJson.addEventListener('click', () => switchDataMode('json'));
  els.jsonEditor.addEventListener('input', debounce(onJsonInput, 350));

  els.btnResetData.addEventListener('click', async () => {
    if (!state.deckId) return;
    try {
      const deck = await api('/api/decks/' + state.deckId);
      state.slides = Array.isArray(deck.slides) ? deck.slides : [];
      state.currentSlide = Math.min(state.currentSlide, Math.max(0, state.slides.length - 1));
      if (state.slides.length) {
        selectSlide(state.currentSlide);
      } else {
        els.editor.value = '';
        els.jsonEditor.value = '{}';
        els.formWrap.innerHTML = '';
        els.preview.srcdoc = '';
        els.previewFill.innerHTML = '';
        renderStrip();
        updateSlideCount();
      }
      showToast('Data reset to last saved version');
    } catch (e) {
      showToast('Reset failed: ' + e.message, true);
    }
  });

  /* tabs */
  $$('.tab').forEach((tab) => tab.addEventListener('click', () => {
    $$('.tab').forEach((t) => t.classList.toggle('active', t === tab));
    els.tabPreview.hidden = tab.dataset.tab !== 'preview';
    els.tabData.hidden = tab.dataset.tab !== 'data';
  }));

  /* export menu */
  els.btnExport.addEventListener('click', (e) => {
    e.stopPropagation();
    els.exportMenu.hidden = !els.exportMenu.hidden;
  });
  els.exportMenu.addEventListener('click', (e) => {
    const item = e.target.closest('[data-fmt]');
    if (item) {
      els.exportMenu.hidden = true;
      exportDeck(item.dataset.fmt);
    }
  });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('.export-wrap')) els.exportMenu.hidden = true;
    if (!e.target.closest('#deck-menu') && !e.target.closest('[data-more]')) closeDeckMenu();
    if (!e.target.closest('#slide-menu')
        && !e.target.closest('[data-more]')
        && e.target !== els.btnInsertSlide) closeSlideMenu();
  });

  els.deckMenu.addEventListener('click', (e) => {
    const item = e.target.closest('[data-act]');
    if (!item || !deckMenuFor) return;
    const id = deckMenuFor;
    const act = item.dataset.act;
    closeDeckMenu();
    if (act === 'open') selectDeck(id);
    else if (act === 'rename') renameDeck(id);
    else if (act === 'duplicate') duplicateDeck(id);
    else if (act === 'download') downloadDeck(id);
    else if (act === 'delete') deleteDeck(id);
  });

  /* drag & drop a deck file onto the app */
  window.addEventListener('dragover', (e) => {
    if (e.dataTransfer && [...e.dataTransfer.types].includes('Files')) e.preventDefault();
  });
  window.addEventListener('drop', (e) => {
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
      e.preventDefault();
      importDecks(e.dataTransfer.files);
    }
  });

  els.btnPrint.addEventListener('click', doPrint);
  els.btnPresent.addEventListener('click', openPresent);
  els.btnExitPresent.addEventListener('click', closePresent);
  els.btnEndExercise.addEventListener('click', endExercise);

  els.btnAddInject.addEventListener('click', addInject);

  els.btnPreviewMode.addEventListener('click', () => setFillMode(false));
  els.btnFillMode.addEventListener('click', () => setFillMode(true));

  els.previewFill.addEventListener('input', handleFillInput);
  els.previewFill.addEventListener('click', (e) => {
    const add = e.target.closest('.tpl-add');
    if (add) { addLoopItem(add.dataset.loop); return; }
    const itemDel = e.target.closest('.tpl-item-del');
    if (itemDel) { removeLoopItemAt(itemDel.dataset.loop, +itemDel.dataset.idx); return; }
    const del = e.target.closest('.tpl-del');
    if (del) removeLoopItem(del.dataset.loop);
  });
  els.previewFill.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    const input = e.target.closest('.tpl-fill');
    if (!input) return;
    const fills = els.previewFill.querySelectorAll('.tpl-fill');
    const next = fills[[...fills].indexOf(input) + 1];
    if (!next) return;
    e.preventDefault();
    next.focus();
  });

  els.btnHelp.addEventListener('click', () => { els.helpModal.hidden = false; });
  els.btnHelpClose.addEventListener('click', () => { els.helpModal.hidden = true; });
  els.helpModal.addEventListener('click', (e) => {
    if (e.target === els.helpModal) els.helpModal.hidden = true;
  });

  window.addEventListener('message', (e) => {
    if (e.data && e.data.type === 'deckforge:exit') closePresent();
    /* Closing slide's "Generate AAR & Executive Summary" button ends the
       exercise, saving it to history and downloading the report. */
    if (e.data && e.data.type === 'deckforge:end-exercise') endExercise();
    /* Background notetaker: every saved response, as it is saved. */
    if (e.data && e.data.type === 'deckforge:capture') {
      api('/api/notetaker/capture', {
        method: 'POST',
        body: JSON.stringify({ deckId: state.deckId, event: e.data.capture || {} }),
      }).catch(() => {});
    }
  });

  // Fullscreen the whole present overlay (Exit button included), so a
  // facilitator can leave the exercise with one click instead of exiting
  // fullscreen first. Called synchronously from inside the presentation
  // iframe (same origin), which preserves the user-gesture requirement.
  window.deckForgeToggleFullscreen = () => {
    if (els.presentOverlay.hidden) return;
    if (document.fullscreenElement) {
      if (document.exitFullscreen) document.exitFullscreen();
    } else if (els.presentOverlay.requestFullscreen) {
      els.presentOverlay.requestFullscreen();
    }
  };

  window.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      doSave();
    }
    if (e.key === 'Escape') {
      if (!els.helpModal.hidden) els.helpModal.hidden = true;
      if (!els.presentOverlay.hidden) closePresent();
      closeDeckMenu();
      closeSlideMenu();
    }
  });

  initGutter();
  initSlideDnd();
  initDashboard();
}

/* ============================================================
   Dashboard - Exercise History
   ============================================================ */
let completedExercises = [];
let selectedStatFilter = null; // null = show all, 'all', 'it', 'bo', 'month

/* ── localStorage backup for completed exercises ──
   Ensures history survives server restarts (e.g. Render ephemeral filesystem).
   Server is primary; localStorage is fallback & sync.
*/
const CE_STORAGE_KEY = 'deckforge_completed_exercises';

function _loadLocalCE() {
  try {
    const raw = localStorage.getItem(CE_STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch { return []; }
}

function _saveLocalCE(exercises) {
  try { localStorage.setItem(CE_STORAGE_KEY, JSON.stringify(exercises)); } catch {}
}

function _syncLocalToServer(localList) {
  /* Push any localStorage entries that the server doesn't have yet */
  localList.forEach(ex => {
    if (!ex.id) return;
    /* Fire-and-forget — don't block UI */
    api('/api/completed-exercises', {
      method: 'POST',
      body: JSON.stringify({
        deckId: ex.deck_id || ex.deckId,
        name: ex.name,
        deckName: ex.deck_name || ex.deckName || '',
        completedDate: ex.completed_date || ex.completedDate || new Date().toISOString().split('T')[0],
        liveResponses: ex.live_responses || ex.liveResponses || {},
        injects: ex.injects || [],
        slides: ex.slides || [],
        transcript: ex.transcript || [],
        notes: ex.notes || '',
        category: ex.category || '',
        aarVersion: ex.aar_version || ex.aarVersion || undefined,
      }),
    }).catch(() => {});
  });
}

async function initDashboard() {
  await loadCompletedExercises();
  renderDashboard();
}

async function loadCompletedExercises() {
  try {
    const serverList = (await api('/api/completed-exercises')).filter(e => !_isTestExercise(e));
    const localList = _loadLocalCE().filter(e => !_isTestExercise(e));
    /* Merge: server is primary, add any localStorage-only entries */
    const serverIds = new Set(serverList.map(e => e.id));
    const merged = [...serverList];
    localList.forEach(ex => {
      if (ex.id && !serverIds.has(ex.id)) merged.push(ex);
    });
    /* Sort newest first by completed_date or completedDate or completed_at */
    merged.sort((a, b) => (b.completed_date || b.completedDate || b.completed_at || '').localeCompare(a.completed_date || a.completedDate || a.completed_at || ''));
    completedExercises = merged;
    /* Sync any localStorage-only entries back to server (fire-and-forget) */
    _syncLocalToServer(localList.filter(ex => ex.id && !serverIds.has(ex.id) && !_isTestExercise(ex)));
  } catch (e) {
    console.error('Failed to load from server, using localStorage:', e);
    completedExercises = _loadLocalCE();
  }
}

/* Which exercise group a completed run belongs to: IT, BO or the
   Church & Dwight BCP group. Older runs were saved without a category,
   so fall back to the scenario title in the library catalog. */
function _ceCatKey(ex) {
  const raw = String((ex && ex.category) || '').trim().toUpperCase();
  if (raw.includes('BCP') || raw.includes('CHURCH')) return 'BCP';
  if (raw === 'IT' || raw.includes('INFORMATION TECHNOLOGY')) return 'IT';
  if (raw === 'BO' || raw.includes('BUSINESS OPERATIONS')) return 'BO';
  const title = String((ex && (ex.name || ex.deck_name)) || '')
    .replace(/^Table Top Exercise\s*\u00b7\s*/, '').trim();
  const hit = SCENARIOS.find((s) => s.title === title);
  return hit ? hit.cat : '';
}

function renderDashboard() {
  const statsEl = document.getElementById('dash-stats');
  const historyEl = document.getElementById('dash-history');
  if (!statsEl || !historyEl) return;

  // Calculate stats
  const totalExercises = completedExercises.length;
  const itCount = completedExercises.filter(e => _ceCatKey(e) === 'IT').length;
  const boCount = completedExercises.filter(e => _ceCatKey(e) === 'BO').length;
  const bcpCount = completedExercises.filter(e => _ceCatKey(e) === 'BCP').length;
  const thisMonth = completedExercises.filter(e => {
    const d = new Date(e.completed_date || e.completedDate);
    const now = new Date();
    return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear();
  }).length;

  statsEl.innerHTML = `
    <div class="dash-stat${selectedStatFilter === 'all' || selectedStatFilter === null ? ' active' : ''}" data-stat="all">
      <div class="dash-stat-value">${totalExercises}</div>
      <div class="dash-stat-label">Total Exercises</div>
    </div>
    <div class="dash-stat${selectedStatFilter === 'it' ? ' active' : ''}" data-stat="it">
      <div class="dash-stat-value">${itCount}</div>
      <div class="dash-stat-label">IT Exercises</div>
    </div>
    <div class="dash-stat${selectedStatFilter === 'bo' ? ' active' : ''}" data-stat="bo">
      <div class="dash-stat-value">${boCount}</div>
      <div class="dash-stat-label">Business Operations</div>
    </div>
    <div class="dash-stat${selectedStatFilter === 'bcp' ? ' active' : ''}" data-stat="bcp">
      <div class="dash-stat-value">${bcpCount}</div>
      <div class="dash-stat-label">Church &amp; Dwight BCP</div>
    </div>
    <div class="dash-stat${selectedStatFilter === 'month' ? ' active' : ''}" data-stat="month">
      <div class="dash-stat-value">${thisMonth}</div>
      <div class="dash-stat-label">This Month</div>
    </div>
  `;

  // Add click handlers to stat cards for filtering
  statsEl.querySelectorAll('.dash-stat').forEach(el => {
    el.addEventListener('click', () => {
      const stat = el.dataset.stat;
      // Toggle filter: if clicking the same one, deselect (show all)
      selectedStatFilter = (selectedStatFilter === stat) ? null : stat;
      renderDashboard();
    });
  });

  // Apply filter to exercises
  let filtered = completedExercises;
  if (selectedStatFilter === 'it') {
    filtered = completedExercises.filter(e => _ceCatKey(e) === 'IT');
  } else if (selectedStatFilter === 'bo') {
    filtered = completedExercises.filter(e => _ceCatKey(e) === 'BO');
  } else if (selectedStatFilter === 'bcp') {
    filtered = completedExercises.filter(e => _ceCatKey(e) === 'BCP');
  } else if (selectedStatFilter === 'month') {
    const now = new Date();
    filtered = completedExercises.filter(e => {
      const d = new Date(e.completed_date || e.completedDate);
      return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear();
    });
  }

  const filterLabel = selectedStatFilter === 'it' ? 'IT' : selectedStatFilter === 'bo' ? 'Business Operations' : selectedStatFilter === 'bcp' ? 'Church & Dwight BCP' : selectedStatFilter === 'month' ? 'This Month' : '';

  if (filtered.length === 0) {
    historyEl.innerHTML = filterLabel
      ? `<div class="dash-empty">No ${filterLabel} exercises found.</div>`
      : '<div class="dash-empty">No completed exercises yet. Start an exercise from the Simulations tab and click "End Exercise" to record it here.</div>';
    return;
  }

  historyEl.innerHTML = `
    <div class="dash-history-head">
      <h3>${filterLabel ? filterLabel + ' — ' : ''}Exercise History (${filtered.length})</h3>
      <button class="dash-download" onclick="downloadHistoryBundle()" title="Save every completed run as one JSON file from the local server">
        <svg viewBox="0 0 16 16" width="12" height="12"><path d="M8 2v8M4.5 7L8 10.5 11.5 7" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M2.5 12.5h11" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
        Download all
      </button>
    </div>
    <table class="dash-table">
      <thead>
        <tr>
          <th>Exercise</th>
          <th>Actions</th>
          <th>Category</th>
          <th>Date Completed</th>
          <th>Participants</th>
          <th>Notes</th>
          <th>AAR</th>
          <th>Review</th>
        </tr>
      </thead>
      <tbody>
        ${completedExercises.map(ex => {
          const liveResp = ex.live_responses || {};
          const roles = liveResp.participants || liveResp.roles || 'Not recorded';
          const dateStr = ex.completed_date || ex.completedDate || 'Unknown';
          const ceCat = _ceCatKey(ex);
          const catClass = ceCat === 'IT' ? 'it' : (ceCat === 'BO' ? 'bo' : (ceCat === 'BCP' ? 'bcp' : ''));
          const catLabel = ceCat === 'IT' ? 'IT' : (ceCat === 'BO' ? 'BO' : (ceCat === 'BCP' ? 'BCP' : (ex.category || 'N/A')));
          return `<tr>
            <td><strong>${esc(ex.name || 'Untitled')}</strong></td>
            <td class="dash-actions">
              <button class="dash-download" onclick="downloadTranscriptForExercise('${ex.id}')" title="Download the raw spoken transcription as a text file">
                <svg viewBox="0 0 16 16" width="12" height="12"><path d="M8 2v8M4.5 7L8 10.5 11.5 7" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M2.5 12.5h11" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
                Transcript
              </button>
              <button class="dash-download" onclick="openGrammarReview('${ex.id}')" title="Review grammar drafts and accept or reject them">
                Review
              </button>
              <button class="dash-delete" onclick="deleteExercise('${ex.id}')" title="Remove this run from history">
                <svg viewBox="0 0 16 16" width="12" height="12"><path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8h5.8l.6-8M4 4.5l.6 8h6.8l.6-8" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
                Delete
              </button>
            </td>
            <td><span class="dash-badge ${catClass}">${esc(catLabel)}</span></td>
            <td>${esc(dateStr)}</td>
            <td><span class="dash-roles" title="${esc(roles)}">${esc(roles.length > 40 ? roles.substring(0, 40) + '...' : roles)}</span></td>
            <td>${ex.notes ? `<button class="dash-download" onclick="downloadNotesForExercise('${ex.id}')" title="Download the exercise notes as a separate file">
              <svg viewBox="0 0 16 16" width="12" height="12"><path d="M8 2v8M4.5 7L8 10.5 11.5 7" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M2.5 12.5h11" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
              Notes
            </button>` : '<span class="dash-roles">None</span>'}</td>
            <td><button class="dash-download" onclick="downloadAARForExercise('${ex.id}')">
              <svg viewBox="0 0 16 16" width="12" height="12"><path d="M8 2v8M4.5 7L8 10.5 11.5 7" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M2.5 12.5h11" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
              Download
            </button></td>
            <td>${_reviewCellHtml(ex)}</td>
          </tr>`;
        }).join('')}
      </tbody>
    </table>
  `;
}

/* Wording for the audit badge and the modal header. */
function _auditLabel(pass) {
  return pass ? 'Audit: ready' : 'Audit: not ready';
}

/* Dashboard Review column: pending grammar drafts and audit state for one record. */
function _reviewCellHtml(ex) {
  const r = ex && ex.review;
  if (!r || !r.has_sidecar) {
    return '<span class="dash-review-none">-</span>';
  }
  const parts = [];
  if (r.stale) {
    parts.push(`<button class="dash-badge review-todo" onclick="openGrammarReview('${ex.id}')" title="The history file changed after the review. Open the review to review it again.">Review out of date</button>`);
  }
  const pending = Number(r.pending_drafts || 0);
  if (pending > 0) {
    parts.push(`<button class="dash-badge review-todo" onclick="openGrammarReview('${ex.id}')" title="Open the review to accept or reject these grammar drafts">${pending} draft${pending === 1 ? '' : 's'} to decide</button>`);
  }
  if (r.audit_pass === false) {
    const note = (r.audit_notes || []).join(' ');
    parts.push(`<span class="dash-badge review-fail" title="${esc(note || 'Audit checklist did not pass')}">${_auditLabel(false)}</span>`);
  } else if (r.audit_pass === true) {
    parts.push(`<span class="dash-badge review-ok">${_auditLabel(true)}</span>`);
  }
  if (!parts.length) return '<span class="dash-review-none">-</span>';
  return `<span class="dash-review-badges">${parts.join('')}</span>`;
}

function downloadHistoryBundle() {
  /* Pull every completed run as one JSON file from the local server. */
  const a = document.createElement('a');
  a.href = '/api/history/export';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function deleteExercise(exerciseId) {
  const exercise = completedExercises.find(e => e.id === exerciseId);
  if (!exercise) return;
  const label = exercise.name || 'this exercise';
  if (!confirm('Delete "' + label + '" from history?\n\nThe saved run and its responses are removed. This cannot be undone.')) return;
  /* Clear the browser-storage copy first, so it can never sync back to the server. */
  _saveLocalCE(_loadLocalCE().filter(e => e.id !== exerciseId));
  let serverFailed = false;
  try {
    await api('/api/completed-exercises/' + encodeURIComponent(exerciseId), { method: 'DELETE' });
  } catch (e) {
    /* "not found" means the server copy is already gone — still a successful delete.
       Any other failure is reported, but the browser copy stays removed. */
    if (!/not found/i.test(e.message || '')) serverFailed = true;
  }
  completedExercises = completedExercises.filter(e => e.id !== exerciseId);
  renderDashboard();
  if (serverFailed) showToast('Removed from browser storage, but the server could not delete it', true);
  else showToast('Deleted "' + label + '" from history');
}

async function downloadAARForExercise(exerciseId) {
  const exercise = completedExercises.find(e => e.id === exerciseId);
  if (!exercise) {
    showToast('Exercise not found', true);
    return;
  }
  try {
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: exercise.name || 'Exercise',
        slides: exercise.slides || [],
        format: 'afteraction',
        liveResponses: exercise.live_responses || null,
        transcript: exercise.transcript || [],
        injects: exercise.injects || [],
        completedDate: exercise.completed_date || exercise.completedDate,
        aarVersion: exercise.aar_version || exercise.aarVersion || 1,
        exerciseId: exercise.id || undefined,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || res.statusText);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = slug(exercise.name || 'exercise') + '-aar-' + (exercise.completed_date || exercise.completedDate || 'date') + '.doc';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('AAR downloaded: ' + exercise.name);
  } catch (e) {
    showToast('Download failed: ' + e.message, true);
  }
}

/* Raw spoken transcription of one run, as plain text. Uses the transcript
   entries kept with the history record, or falls back to the
   "Transcript (voice)" section of the saved notes. */
function rawTranscriptForExercise(exercise) {
  const entries = Array.isArray(exercise && exercise.transcript) ? exercise.transcript : [];
  const lines = [];
  entries.forEach(t => {
    const text = String((t && t.text) || '').replace(/\s+/g, ' ').trim();
    if (!text) return;
    let ts = String((t && t.ts) || '').replace('T', ' ').replace(/\.\d+Z?$/, '').replace(/Z$/, '').trim();
    const who = (t && t.speaker) ? ' (' + t.speaker + ')' : '';
    lines.push((ts ? '[' + ts + ']' : '') + who + ' ' + text);
  });
  if (lines.length) return lines.join('\n') + '\n';
  const notes = String((exercise && exercise.notes) || '');
  const m = notes.match(/^##\s*Transcript\s*\(voice\)\s*$/mi);
  if (m) {
    const rest = notes.slice(m.index + m[0].length);
    const next = rest.search(/^##\s+/m);
    const section = (next === -1 ? rest : rest.slice(0, next)).trim();
    if (section && !/^_No speech was transcribed/i.test(section)) return section + '\n';
  }
  return '';
}

function downloadTranscriptForExercise(exerciseId) {
  const exercise = completedExercises.find(e => e.id === exerciseId);
  if (!exercise) {
    showToast('Exercise not found', true);
    return;
  }
  const text = rawTranscriptForExercise(exercise);
  if (!text) {
    showToast('No spoken transcription was saved for this exercise', true);
    return;
  }
  const date = exercise.completed_date || exercise.completedDate || 'date';
  downloadTextFile(slug(exercise.name || 'exercise') + '-transcript-' + date + '.txt', text, 'text/plain;charset=utf-8');
  showToast('Transcript downloaded: ' + exercise.name);
}

function downloadNotesForExercise(exerciseId) {
  const exercise = completedExercises.find(e => e.id === exerciseId);
  if (!exercise || !exercise.notes) {
    showToast('No notes saved for this exercise', true);
    return;
  }
  const date = exercise.completed_date || exercise.completedDate || 'date';
  downloadTextFile(slug(exercise.name || 'exercise') + '-notes-' + date + '.md',
                   exercise.notes, 'text/markdown;charset=utf-8');
  showToast('Notes downloaded: ' + exercise.name);
}

/* ============================================================
   Grammar review modal (accept/reject drafts)
   ============================================================ */
let reviewState = { exerciseId: null, data: null };

async function openGrammarReview(exerciseId) {
  const modal = document.getElementById('review-modal');
  const body = document.getElementById('review-body');
  if (!modal || !body) return;
  modal.hidden = false;
  body.innerHTML = '<p>Loading review...</p>';
  try {
    const data = await api('/api/completed-exercises/' + encodeURIComponent(exerciseId) + '/review');
    reviewState = { exerciseId, data };
    renderGrammarReview();
  } catch (e) {
    body.innerHTML = '<p class="err-text">Could not load review: ' + esc(e.message) + '</p>';
  }
}

function closeGrammarReview() {
  const modal = document.getElementById('review-modal');
  if (modal) modal.hidden = true;
  reviewState = { exerciseId: null, data: null };
}

function _grammarDecisionKey(item) {
  /* Old decision entries are plain offsets; new ones are {question, offset}. */
  if (item && typeof item === 'object') {
    return { question: String(item.question || ''), offset: Number(item.offset) };
  }
  return { question: '', offset: Number(item) };
}

function _matchesKeyed(item, question, offset) {
  const k = _grammarDecisionKey(item);
  return k.question === question && k.offset === offset;
}

function _matchesLegacyOffset(item, offset) {
  const k = _grammarDecisionKey(item);
  return k.question === '' && k.offset === offset;
}

function _grammarDecisionFor(decisions, question, offset) {
  const accept = ((decisions && decisions.accept) || []).map(_grammarDecisionKey);
  const reject = ((decisions && decisions.reject) || []).map(_grammarDecisionKey);
  const q = String(question || '');
  const off = Number(offset);
  if (accept.some(d => _matchesKeyed(d, q, off))) return 'accept';
  if (reject.some(d => _matchesKeyed(d, q, off))) return 'reject';
  /* Old offset-only entries still apply to every question with that offset. */
  if (accept.some(d => _matchesLegacyOffset(d, off))) return 'accept';
  if (reject.some(d => _matchesLegacyOffset(d, off))) return 'reject';
  return '';
}

function renderGrammarReview() {
  const body = document.getElementById('review-body');
  if (!body || !reviewState.data) return;
  const sidecar = reviewState.data.sidecar || {};
  const questions = sidecar.question_reviews || [];
  const audit = sidecar.audit || {};
  const decisions = reviewState.data.decisions || {};
  const notes = audit.notes || [];
  let html = `<p class="review-audit ${audit.pass ? 'ok' : 'bad'}">${_auditLabel(audit.pass)}${notes.length ? ' - ' + esc(notes.join(' ')) : ''}</p>`;
  let pendingCount = 0;
  questions.forEach(q => {
    const pending = q.pending || [];
    if (!pending.length) return;
    pendingCount += pending.length;
    const qText = String(q.question || '');
    html += `<div class="review-q"><h3>${esc(q.question || 'Question')}</h3>`;
    html += `<p class="review-summary">${esc(q.summary || '')}</p>`;
    pending.forEach(p => {
      const d = _grammarDecisionFor(decisions, qText, Number(p.offset));
      html += `<div class="review-issue">
        <div class="review-change"><span class="review-before">${esc(p.before || '')}</span> &rarr; <span class="review-after">${esc(p.after || '')}</span></div>
        <div class="review-rule">${esc(p.rule || '')}</div>
        <div class="review-actions">
          <button class="btn small ${d === 'accept' ? 'primary' : 'ghost'}" data-q="${esc(qText)}" onclick="setGrammarDecision(this.dataset.q, ${Number(p.offset)}, 'accept')">Accept</button>
          <button class="btn small ${d === 'reject' ? 'primary' : 'ghost'}" data-q="${esc(qText)}" onclick="setGrammarDecision(this.dataset.q, ${Number(p.offset)}, 'reject')">Reject</button>
        </div>
      </div>`;
    });
    html += '</div>';
  });
  if (!pendingCount) {
    html += '<p>No grammar drafts to review for this record. Drafts appear when the grammar checker finds a correction.</p>';
  }
  html += `<div class="review-footer"><button class="btn primary small" onclick="saveGrammarDecisions()" ${pendingCount ? '' : 'disabled'}>Save decisions</button></div>`;
  body.innerHTML = html;
}

function setGrammarDecision(question, offset, decision) {
  if (!reviewState.data) return;
  const dec = reviewState.data.decisions || { accept: [], reject: [] };
  const q = String(question || '');
  const off = Number(offset);
  const isKeyed = (x) => q !== '' && _matchesKeyed(x, q, off);
  const isLegacyOff = (x) => _matchesLegacyOffset(x, off);
  const current = _grammarDecisionFor(dec, q, off);
  const wasSame = current === decision;
  const hadKeyed = (dec.accept || []).concat(dec.reject || []).some(isKeyed);
  let accept = (dec.accept || []).filter(x => !isKeyed(x));
  let reject = (dec.reject || []).filter(x => !isKeyed(x));
  if (!wasSame) {
    if (decision === 'accept') accept.push({ question: q, offset: off });
    if (decision === 'reject') reject.push({ question: q, offset: off });
  } else if (!hadKeyed) {
    /* The decision came from an old offset-only entry: clear it for this offset so a second click removes it. */
    accept = accept.filter(x => !isLegacyOff(x));
    reject = reject.filter(x => !isLegacyOff(x));
  }
  const byOffset = (a, b) => _grammarDecisionKey(a).offset - _grammarDecisionKey(b).offset;
  dec.accept = accept.sort(byOffset);
  dec.reject = reject.sort(byOffset);
  reviewState.data.decisions = dec;
  renderGrammarReview();
}

async function saveGrammarDecisions() {
  if (!reviewState.data) return;
  const dec = reviewState.data.decisions || {};
  try {
    const data = await api('/api/completed-exercises/' + encodeURIComponent(reviewState.exerciseId) + '/grammar-decisions', {
      method: 'POST',
      body: JSON.stringify({ accept: dec.accept || [], reject: dec.reject || [] }),
    });
    reviewState.data = data;
    renderGrammarReview();
    showToast('Grammar decisions saved');
    loadCompletedExercises().then(renderDashboard).catch(() => {});
  } catch (e) {
    showToast('Could not save decisions: ' + e.message, true);
  }
}

document.getElementById('review-modal') && document.getElementById('review-modal').addEventListener('click', (e) => {
  if (e.target.id === 'review-modal') closeGrammarReview();
});

function showDashboard() {
  els.scenarioLib && (els.scenarioLib.hidden = true);
  els.workspace.hidden = true;
  els.deckBar.hidden = true;
  els.emptyState.hidden = true;
  els.deckList.hidden = true;  // Hide deck list when viewing dashboard
  document.getElementById('dashboard-view').hidden = false;
  els.btnSimulations.classList.remove('active');
  els.btnDashboard.classList.add('active');
  els.btnDecks && els.btnDecks.classList.remove('active');
  loadCompletedExercises().then(() => renderDashboard());
}

init();
