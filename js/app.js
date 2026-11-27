(() => {
const $ = s => document.querySelector(s), PAGE = 50;
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k === 'class' ? n.className = v : k.startsWith('on') ? n.addEventListener(k.slice(2), v) : n.setAttribute(k, v);
  kids.flat().forEach(c => c != null && n.append(c.nodeType ? c : document.createTextNode(c)));
  return n;
};
const fmt = n => n == null ? '' : n.toLocaleString('en-IN');
const compact = n => n >= 1e9 ? (n / 1e9).toFixed(2) + 'B' : n >= 1e7 ? (n / 1e7).toFixed(2) + ' Cr' : n >= 1e5 ? (n / 1e5).toFixed(2) + ' L' : n >= 1e4 ? (n / 1e3).toFixed(1) + 'k' : fmt(n);
const safeUrl = u => /^https?:\/\//i.test(u) ? u : (/^[\w.-]+\.[a-z]{2,}/i.test(u || '') ? 'https://' + u : null);
const pretty = k => k.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());

/* ---------- cell rendering ---------- */
function cell(v, type) {
  if (v == null || v === '') return el('td', { class: type === 'num' || type === 'money' ? 'n' : '' }, '—');
  switch (type) {
    case 'num': return el('td', { class: 'n' }, fmt(v));
    case 'money': return el('td', { class: 'n' }, '₹' + fmt(v));
    case 'bool': return el('td', {}, v ? '✓' : '—');
    case 'badge': return el('td', {}, el('span', { class: 'badge b-' + String(v).toLowerCase().replace(/\W+/g, '-') }, v));
    case 'list': return el('td', {}, v.slice(0, 2).map(x => el('span', { class: 'chip' }, x)), v.length > 2 ? el('span', { class: 'muted' }, '+' + (v.length - 2)) : null);
    case 'date': return el('td', {}, String(v).slice(0, 16));
    case 'url': { const u = safeUrl(v); return el('td', {}, u ? el('a', { href: u, target: '_blank', rel: 'noopener noreferrer', onclick: e => e.stopPropagation() }, 'open ↗') : v); }
    default: return el('td', { title: String(v) }, String(v));
  }
}

/* ---------- drawer ---------- */
function openDrawer(title, row) {
  $('#dtitle').textContent = title;
  const dl = el('dl');
  const put = (k, v) => {
    if (v == null || v === '') return;
    let out;
    if (Array.isArray(v)) out = v.every(x => typeof x !== 'object') ? v.join(', ') : el('pre', {}, JSON.stringify(v, null, 2));
    else if (typeof v === 'object') { out = el('div'); Object.entries(v).forEach(([a, b]) => out.append(el('div', {}, el('b', {}, pretty(a) + ': '), String(b)))); }
    else if (typeof v === 'boolean') out = v ? 'Yes' : 'No';
    else if (typeof v === 'number') out = fmt(v);
    else { const u = /^https?:\/\//.test(v) && safeUrl(v); out = u ? el('a', { href: u, target: '_blank', rel: 'noopener noreferrer' }, v) : v; }
    dl.append(el('dt', {}, pretty(k)), el('dd', {}, out));
  };
  Object.entries(row).forEach(([k, v]) => put(k, v));
  $('#dbody').replaceChildren(dl); $('#drawer').hidden = false;
}
$('#dclose').onclick = () => $('#drawer').hidden = true;
$('#drawer .scrim').onclick = () => $('#drawer').hidden = true;
document.addEventListener('keydown', e => e.key === 'Escape' && ($('#drawer').hidden = true));

/* ---------- overview ---------- */
const bars = (title, data, withExtra) => {
  const max = Math.max(...data.map(d => d.value), 1);
  return el('div', { class: 'card' }, el('h3', {}, title), data.map(d => el('div', { class: 'bar', title: withExtra && d.extra ? compact(d.extra) + ' followers' : '' },
    el('label', {}, d.label), el('div', {}, el('i', { style: `width:${Math.max(d.value / max * 100, 1.5)}%` })), el('em', {}, fmt(d.value)))));
};
function overview(man) {
  const s = man.stats, K = Object.fromEntries(s.kpis), cap = { Influencers: 'registered creators', Brands: 'advertisers', Campaigns: 'created by brands', 'Total reach': 'combined followers' };
  const total = Object.values(man.collections).reduce((a, c) => a + c.count, 0);
  return el('div', {},
    el('h1', {}, 'Overview'), el('div', { class: 'muted' }, `${fmt(total)} records, cleaned from ${man.source}. Pick a section on the left to browse the details.`),
    man.masked ? el('div', { class: 'banner' }, '🔒 Emails and phone numbers are masked in this build.') : null,
    el('div', { class: 'kpis' }, Object.keys(cap).map(l => el('div', { class: 'card kpi' }, el('span', {}, l), el('b', { title: fmt(K[l]) }, compact(K[l])), el('small', {}, cap[l])))),
    el('div', { class: 'grid' }, bars('Where influencers are active', s.platforms.slice(0, 6)), bars('Most common categories', s.categories.slice(0, 6)),
      bars('Top states', s.states.slice(0, 6)), bars('Campaigns by status', s.campaign_status)));
}

/* ---------- collection table ---------- */
async function collectionView(name, man) {
  const meta = man.collections[name], rows = await DataStore.load(name);
  let q = '', sortKey = null, dir = 1, page = 0, view = rows, showAll = false; const fil = {};
  const cols = () => showAll ? meta.columns : meta.columns.filter(c => c.core);
  const hay = new WeakMap(), hayOf = r => hay.get(r) || (hay.set(r, Object.values(r).map(v => typeof v === 'object' ? JSON.stringify(v) : String(v)).join(' ').toLowerCase()), hay.get(r));
  const table = el('div'), info = el('span'), prev = el('button', {}, '← Prev'), next = el('button', {}, 'Next →');
  const search = el('input', { type: 'search', placeholder: `Search ${fmt(rows.length)} ${meta.label.toLowerCase()}…` });
  function refresh() {
    const terms = q.split(/\s+/).filter(Boolean);
    view = rows.filter(r => terms.every(t => hayOf(r).includes(t)) && Object.entries(fil).every(([k, v]) => !v || (Array.isArray(r[k]) ? r[k].includes(v) : r[k] === v)));
    if (sortKey) { const t = meta.columns.find(c => c.key === sortKey).type, num = t === 'num' || t === 'money';
      view.sort((a, b) => { const x = a[sortKey], y = b[sortKey]; if (x == null) return 1; if (y == null) return -1; return dir * (num ? x - y : String(x).localeCompare(String(y))); }); }
    page = Math.min(page, Math.max(0, Math.ceil(view.length / PAGE) - 1)); draw();
  }
  function draw() {
    const slice = view.slice(page * PAGE, page * PAGE + PAGE);
    table.replaceChildren(el('div', { class: 'wrap' }, el('table', {},
      el('thead', {}, el('tr', {}, cols().map(c => el('th', { onclick: () => { dir = sortKey === c.key ? -dir : 1; sortKey = c.key; refresh(); } }, c.label + (sortKey === c.key ? (dir > 0 ? ' ▲' : ' ▼') : ''))))),
      el('tbody', {}, slice.map(r => el('tr', { onclick: () => openDrawer(String(r[meta.primary] ?? name), r) }, cols().map(c => cell(r[c.key], c.type))))))));
    if (!view.length) table.append(el('p', { class: 'muted' }, 'No matching records.'));
    info.textContent = view.length ? `${fmt(page * PAGE + 1)}–${fmt(Math.min(view.length, page * PAGE + PAGE))} of ${fmt(view.length)}` : '0 results';
    prev.disabled = page === 0; next.disabled = (page + 1) * PAGE >= view.length;
  }
  let t; search.oninput = () => { clearTimeout(t); t = setTimeout(() => { q = search.value.trim().toLowerCase(); page = 0; refresh(); }, 180); };
  prev.onclick = () => { page--; draw(); }; next.onclick = () => { page++; draw(); };
  const csv = () => {
    const esc = v => { v = v == null ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
    const keys = [...new Set(rows.flatMap(r => Object.keys(r)))];
    const blob = new Blob(['\ufeff' + [keys.join(','), ...view.map(r => keys.map(k => esc(r[k])).join(','))].join('\n')], { type: 'text/csv' });
    el('a', { href: URL.createObjectURL(blob), download: name + '.csv' }).click();
  };
  const hidden = meta.columns.length - meta.columns.filter(c => c.core).length;
  const colBtn = hidden ? el('button', { onclick: () => { showAll = !showAll; colBtn.textContent = showAll ? 'Show key columns' : `Show all ${meta.columns.length} columns`; draw(); } }, `Show all ${meta.columns.length} columns`) : null;
  const selects = (meta.filters || []).map(k => {
    const cnt = {}; rows.forEach(r => [].concat(r[k] ?? []).forEach(v => cnt[v] = (cnt[v] || 0) + 1));
    const s = el('select', { onchange: () => { fil[k] = s.value; page = 0; refresh(); } }, el('option', { value: '' }, 'All ' + pretty(k).toLowerCase()),
      Object.entries(cnt).sort((x, y) => y[1] - x[1]).slice(0, 60).map(([v, n]) => el('option', { value: v }, `${v} (${fmt(n)})`)));
    return s;
  });
  refresh();
  return el('div', {}, el('h1', {}, meta.label), el('div', { class: 'muted' }, meta.description),
    el('div', { class: 'tools' }, search, selects, colBtn, el('button', { onclick: csv }, '⬇ CSV (filtered)'), el('a', { href: meta.file, download: name + '.json' }, el('button', {}, '⬇ JSON'))),
    table, el('div', { class: 'pager' }, info, prev, next));
}

/* ---------- shell / routing ---------- */
async function route(man) {
  const name = decodeURIComponent(location.hash.replace(/^#\/?/, '')) || '';
  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('on', a.dataset.k === name));
  $('#side').classList.remove('open'); $('#drawer').hidden = true;
  const main = $('#main');
  try { main.replaceChildren(name && man.collections[name] ? await collectionView(name, man) : overview(man)); scrollTo(0, 0); }
  catch (e) { main.replaceChildren(el('div', { class: 'card' }, el('b', {}, 'Could not load data. '), e.message, el('p', { class: 'muted' }, 'Opening index.html straight from disk blocks fetch(). Run:  python -m http.server  and visit http://localhost:8000, or host it on GitHub Pages.'))); }
}
DataStore.manifest().then(man => {
  $('#meta').textContent = man.masked ? 'contacts masked' : 'full data';
  const nav = $('#nav');
  nav.append(el('a', { href: '#/', 'data-k': '' }, 'Overview'));
  man.groups.forEach((g, i) => {
    const box = i < 2 ? nav : el('details', {}, el('summary', {}, g.label));
    if (i < 2) box.append(el('div', { class: 'grp' }, g.label)); else nav.append(box);
    g.collections.forEach(k => box.append(el('a', { href: '#/' + k, 'data-k': k }, man.collections[k].label, el('span', {}, fmt(man.collections[k].count)))));
  });
  addEventListener('hashchange', () => route(man)); route(man);
}).catch(e => $('#main').replaceChildren(el('div', { class: 'card' }, e.message, el('p', { class: 'muted' }, 'Run build.py first, then serve this folder over http (e.g. python -m http.server).'))));
$('#menu').onclick = () => $('#side').classList.toggle('open');
$('#theme').onclick = () => { const d = document.documentElement, dark = getComputedStyle(d).getPropertyValue('--bg').trim() === '#0f1117'; d.dataset.theme = dark ? 'light' : 'dark'; };
})();
