"""The shared-list web page (/s/<token>): for people without the app. Tick, add, print.
Plain HTML and JS, no build step. Ticks made offline are queued in the browser and sent later."""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Shopping list</title>
<style>
:root{--ink:#1C2420;--sub:#5E6A63;--green:#2F7D55;--line:#E3E7E1;--bg:#F6F7F4;--warn:#B45309}
*{box-sizing:border-box}body{margin:0;font:16px/1.4 -apple-system,system-ui,Segoe UI,Roboto,sans-serif;color:var(--ink);background:var(--bg)}
main{max-width:640px;margin:0 auto;padding:16px}
h1{font-size:22px;margin:4px 0}h2{font-size:17px;margin:22px 0 4px}h3{font-size:14px;color:var(--sub);margin:14px 0 4px;text-transform:uppercase;letter-spacing:.04em}
.sub{color:var(--sub);font-size:14px}
.row{display:flex;gap:10px;align-items:flex-start;padding:10px 4px;border-bottom:1px solid var(--line);background:#fff}
.row input{width:22px;height:22px;margin-top:2px;accent-color:var(--green);flex:none}
.row label{flex:1;cursor:pointer}.done label{color:var(--sub);text-decoration:line-through}
.meta{font-size:13px;color:var(--sub)}.meta a{color:var(--green);margin-right:10px}
.bar{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}
button,.btn{font:inherit;border:1px solid var(--green);background:#fff;color:var(--green);border-radius:10px;padding:8px 12px;cursor:pointer}
button.primary{background:var(--green);color:#fff}
form{display:flex;gap:8px;margin:12px 0}form input{flex:1;font:inherit;padding:9px;border:1px solid var(--line);border-radius:10px}
#status{font-size:13px;color:var(--warn);min-height:18px}
@media print{.bar,form,#status,.meta a{display:none}body{background:#fff}.row{padding:4px 0}}
</style></head><body><main>
<h1 id="title">Shopping list</h1>
<div class="sub" id="summary">Loading…</div>
<div id="status" role="status" aria-live="polite"></div>
<form id="add"><input id="addtext" aria-label="Add an item" placeholder="Add an item, like 2 L milk" maxlength="120"><button class="primary">Add</button></form>
<div class="bar"><button id="hide" aria-pressed="false">Hide ticked</button><button onclick="window.print()">Print</button></div>
<div id="list"></div>
<p class="sub" id="foot"></p>
</main>
<script>
const base = location.pathname.replace(/\\/$/, '');
const QKEY = 'fw-queue-' + base;
let data = null, hide = false;
let queue = JSON.parse(localStorage.getItem(QKEY) || '[]');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = c => '$' + (c / 100).toFixed(2);
function save(){ localStorage.setItem(QKEY, JSON.stringify(queue)); }
function local(op){
  if (!data) return;
  for (const t of data.trips) for (const a of t.aisles) for (const i of a.items)
    if (op.type === 'check' && i.id === op.item_id) i.checked = op.checked;
}
function render(){
  if (!data) return;
  document.getElementById('title').textContent = 'Shopping list, week of ' + data.week_start;
  const c = data.counts;
  document.getElementById('summary').textContent = c.checked + ' of ' + c.total + ' ticked' +
    (data.cost.priced ? ' · about ' + money(data.cost.cents) + ' (' + data.cost.priced + ' of ' + data.cost.of + ' items priced)' : '');
  let h = '';
  for (const t of data.trips) {
    h += '<h2>' + (t.main ? 'Main shop' : 'Top-up shop') + ' · ' + esc(t.date) + '</h2>';
    for (const a of t.aisles) {
      const rows = a.items.filter(i => !(hide && i.checked));
      if (!rows.length) continue;
      h += '<h3>' + esc(a.aisle) + '</h3>';
      for (const i of rows) {
        const links = Object.entries(i.links || {}).map(([k, u]) => '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + (k === 'woolworths' ? 'Woolworths' : k === 'coles' ? 'Coles' : esc(k)) + '</a>').join('');
        h += '<div class="row' + (i.checked ? ' done' : '') + '"><input type="checkbox" id="i' + i.id + '" data-id="' + i.id + '"' + (i.checked ? ' checked' : '') + '>' +
             '<label for="i' + i.id + '">' + esc(i.label) + (i.text ? ': ' + esc(i.text) : '') + (i.user_note ? ' (' + esc(i.user_note) + ')' : '') +
             '<div class="meta">' + (i.meals.length ? 'For ' + esc(i.meals.join(', ')) + '. ' : '') + (i.note ? esc(i.note) + ' ' : '') +
             (i.checked_by ? 'Ticked by ' + esc(i.checked_by) + '. ' : '') + links + '</div></label></div>';
      }
    }
  }
  if (data.staples.length) h += '<p class="sub">Already in the pantry: ' + data.staples.map(x => esc(x.label)).join(', ') + '</p>';
  document.getElementById('list').innerHTML = h || '<p class="sub">Nothing on the list yet.</p>';
  document.getElementById('foot').textContent = (data.notes || []).join(' ');
}
async function flush(){
  while (queue.length) {
    const op = queue[0];
    try {
      const r = await fetch(base + '/ops', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(op)});
      if (r.status === 404) { document.getElementById('status').textContent = 'This link has been turned off.'; queue = []; save(); return; }
      if (!r.ok) throw new Error(r.status);
      const j = await r.json();
      queue.shift(); save();
      data = j.list;
      if (j.results[0] && !j.results[0].ok) document.getElementById('status').textContent = j.results[0].error;
    } catch (e) {
      document.getElementById('status').textContent = 'Offline: ' + queue.length + ' change(s) will send when you are back online.';
      return;
    }
  }
  document.getElementById('status').textContent = '';
  queue.forEach(local); render();
}
async function poll(){
  if (queue.length) return flush();
  try {
    const r = await fetch(base + '/data' + (data ? '?since=' + data.version : ''));
    if (r.status === 404) { document.getElementById('status').textContent = 'This link has been turned off.'; return; }
    const j = await r.json();
    if (!j.unchanged) { data = j; render(); }
    document.getElementById('status').textContent = '';
  } catch (e) { document.getElementById('status').textContent = 'Offline: showing the last copy.'; }
}
function send(op){ op.op_id = 'w' + Date.now() + Math.random().toString(36).slice(2, 8); queue.push(op); save(); local(op); render(); flush(); }
document.getElementById('list').addEventListener('change', e => {
  if (e.target.dataset.id) send({type: 'check', item_id: Number(e.target.dataset.id), checked: e.target.checked});
});
document.getElementById('add').addEventListener('submit', e => {
  e.preventDefault(); const t = document.getElementById('addtext');
  if (t.value.trim()) { send({type: 'add', text: t.value.trim()}); t.value = ''; }
});
document.getElementById('hide').addEventListener('click', e => { hide = !hide; e.target.setAttribute('aria-pressed', hide); e.target.textContent = hide ? 'Show ticked' : 'Hide ticked'; render(); });
window.addEventListener('online', flush);
poll(); setInterval(poll, 5000);
</script></body></html>
"""
