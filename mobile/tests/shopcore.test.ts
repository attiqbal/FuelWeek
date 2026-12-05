// Run: node --test --experimental-strip-types tests/   (Node 22.6+; Node 23.6+ needs no flag)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { applyLocal, parseCents, ShopSync, type List, type Op } from '../src/shopcore.ts';

function item(id: number, label: string, extra: Partial<any> = {}) {
  return { id, kind: 'plan', ingredient: label, label, text: '1 kg', aisle: 'Pantry', meals: [], note: null,
    user_note: null, checked: false, checked_by: null, stale: false, removed: false, edited: false, links: {},
    keeps_days: null, price: null, trip: '2026-12-06', plan_text: '1 kg', ...extra };
}
function list(version = 1, items = [item(1, 'oats'), item(2, 'rice')]): List {
  return { id: 7, week_start: '2026-12-07', version, shop_date: '2026-12-06', store: 'woolworths', stores: [], aisles: [],
    trips: [{ date: '2026-12-06', main: true, aisles: [{ aisle: 'Pantry', items }] }], removed: [], staples: [],
    from_pantry: [], notes: [], planned_by: 1, members: 1, counts: { total: items.length, checked: 0 },
    cost: { cents: 0, priced: 0, of: 0, source: '' }, share_token: null } as List;
}
function memStore() {
  const m = new Map<string, string>();
  return { m, get: async (k: string) => m.get(k) ?? null, set: async (k: string, v: string) => { m.set(k, v); } };
}

test('a tick shows at once and counts', () => {
  const l = applyLocal(list(), { op_id: 'a', list_id: 7, type: 'check', item_id: 2, checked: true });
  assert.equal(l.trips[0].aisles[0].items[1].checked, true);
  assert.deepEqual(l.counts, { total: 2, checked: 1 });
});

test('moving an aisle, removing, restoring and adding', () => {
  let l = applyLocal(list(), { op_id: 'a', list_id: 7, type: 'edit', item_id: 1, aisle: 'Bakery', note: 'big bag' });
  assert.deepEqual(l.trips[0].aisles.map((a) => a.aisle), ['Bakery', 'Pantry']);
  assert.equal(l.trips[0].aisles[0].items[0].user_note, 'big bag');
  l = applyLocal(l, { op_id: 'b', list_id: 7, type: 'remove', item_id: 2 });
  assert.equal(l.removed.length, 1);
  assert.deepEqual(l.trips[0].aisles.map((a) => a.aisle), ['Bakery']);
  l = applyLocal(l, { op_id: 'c', list_id: 7, type: 'restore', item_id: 2 });
  assert.equal(l.removed.length, 0);
  l = applyLocal(l, { op_id: 'd', list_id: 7, type: 'add', text: 'toothpaste' });
  assert.equal(l.counts.total, 3);
  assert.ok(l.trips[0].aisles.some((a) => a.items.some((i) => i.label === 'toothpaste' && i.pending)));
});

test('offline: changes wait on the phone, then send once in order', async () => {
  const store = memStore();
  let online = false;
  const sent: Op[][] = [];
  const server = { list: list(1) };
  const send = async (_id: number, ops: Op[]) => {
    if (!online) throw new TypeError('Network request failed');
    sent.push(ops);
    let l = server.list;
    for (const o of ops) l = applyLocal(l, o);
    server.list = { ...l, version: l.version + ops.length };
    return { results: ops.map((o) => ({ op_id: o.op_id, ok: true })), list: server.list };
  };
  const fetchList = async (since: number | null) => {
    if (!online) throw new TypeError('Network request failed');
    return since === server.list.version ? { unchanged: true as const, version: since } : server.list;
  };
  online = true;
  const sync = new ShopSync(store, send, fetchList);
  await sync.start();
  assert.equal(sync.list!.version, 1);

  online = false;
  await sync.op({ type: 'check', item_id: 1, checked: true });
  await sync.op({ type: 'add', text: '2 L milk' });
  assert.equal(sync.offline, true);
  assert.equal(sync.queue.length, 2);
  assert.equal(sync.view()!.counts.checked, 1); // shown even though not sent
  assert.equal(JSON.parse(store.m.get('fuelweek.shop.queue')!).length, 2); // survives the app closing

  // the app is closed and reopened, still offline: the queue and the last list come back
  const again = new ShopSync(store, send, fetchList);
  await again.start();
  assert.equal(again.queue.length, 2);
  assert.equal(again.view()!.counts.checked, 1);

  online = true;
  await again.tick();
  assert.equal(again.queue.length, 0);
  assert.equal(sent.length, 1);
  assert.deepEqual(sent[0].map((o) => o.type), ['check', 'add']);
  assert.equal(again.list!.version, 3);
  assert.equal(again.offline, false);
});

test('a refused batch is dropped with a message, not retried forever', async () => {
  const store = memStore();
  const err = Object.assign(new Error('Not found'), { status: 404 });
  const sync = new ShopSync(store, async () => { throw err; }, async () => list(1));
  await sync.start();
  await sync.op({ type: 'check', item_id: 1 });
  assert.equal(sync.queue.length, 0);
  assert.equal(sync.error, 'Not found');
});

test('household changes arrive by polling', async () => {
  let server = list(1);
  const sync = new ShopSync(memStore(), async () => { throw new Error('unused'); },
    async (since) => (since === server.version ? { unchanged: true as const, version: since } : server));
  await sync.start();
  let calls = 0;
  sync.subscribe(() => calls++);
  await sync.tick();
  assert.equal(sync.list!.version, 1);
  server = applyLocal(list(2), { op_id: 'x', list_id: 7, type: 'check', item_id: 2, checked: true });
  await sync.tick();
  assert.equal(sync.list!.version, 2);
  assert.equal(sync.view()!.counts.checked, 1);
  assert.ok(calls >= 2);
});

test('prices typed by hand', () => {
  assert.equal(parseCents('$4.50'), 450);
  assert.equal(parseCents('4.5'), 450);
  assert.equal(parseCents('12'), 1200);
  assert.equal(parseCents('abc'), null);
});
