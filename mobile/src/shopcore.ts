// Shopping list sync, with no React Native imports so it can be tested with plain Node.
//
// Every change is an "op" with its own id. Ops are applied to the screen at once, saved to the
// phone, and sent to the server in order. If the phone is offline they wait and are sent later;
// the server ignores an op id it has already applied, so resending after a lost reply is safe.

export type Item = {
  id: number; kind: 'plan' | 'own'; ingredient: string | null; label: string; text: string; aisle: string;
  meals: string[]; note: string | null; user_note: string | null; checked: boolean; checked_by: string | null;
  stale: boolean; removed: boolean; edited: boolean; links: Record<string, string>; keeps_days: number | null;
  price: { cents: number; store: string; other_store: boolean } | null; trip: string; plan_text: string | null;
  pending?: boolean;
};
export type Trip = { date: string; main: boolean; aisles: { aisle: string; items: Item[] }[] };
export type List = {
  id: number; week_start: string; version: number; shop_date: string; store: string;
  stores: { id: string; name: string; search: boolean }[]; aisles: string[]; trips: Trip[]; removed: Item[];
  staples: { ingredient: string; label: string; meals: string[] }[];
  from_pantry: { ingredient: string; label: string; grams_eaten: number }[];
  notes: string[]; planned_by: number; members: number;
  counts: { total: number; checked: number };
  cost: { cents: number; priced: number; of: number; source: string }; share_token: string | null;
};
export type Op = { op_id: string; list_id: number; type: string; [k: string]: any };

export interface Store { get(key: string): Promise<string | null>; set(key: string, value: string): Promise<void>; }
export type Send = (listId: number, ops: Op[]) => Promise<{ results: any[]; list: List }>;
export type Fetch = (since: number | null) => Promise<List | { unchanged: true; version: number }>;

let seq = 0;
export function newOpId(): string {
  seq = (seq + 1) % 1e6;
  return `m${Date.now().toString(36)}${seq.toString(36)}${Math.random().toString(36).slice(2, 7)}`;
}

function allItems(l: List): Item[] {
  return l.trips.flatMap((t) => t.aisles.flatMap((a) => a.items));
}

function recount(l: List): List {
  const live = allItems(l);
  return { ...l, counts: { total: live.length, checked: live.filter((i) => i.checked).length } };
}

/** The list as it will look once the server has the op: shown straight away. */
export function applyLocal(list: List, op: Op): List {
  const l: List = JSON.parse(JSON.stringify(list));
  const find = (id: number) => allItems(l).find((i) => i.id === id) ?? l.removed.find((i) => i.id === id);
  const drop = (id: number) => {
    for (const t of l.trips) for (const a of t.aisles) a.items = a.items.filter((i) => i.id !== id);
    for (const t of l.trips) t.aisles = t.aisles.filter((a) => a.items.length);
    l.trips = l.trips.filter((t) => t.aisles.length);
  };
  switch (op.type) {
    case 'check': {
      const it = find(op.item_id);
      if (it) { it.checked = op.checked !== false; it.checked_by = it.checked ? 'You' : null; it.pending = true; }
      break;
    }
    case 'edit': {
      const it = find(op.item_id);
      if (!it) break;
      if ('qty' in op) { it.text = op.qty || it.plan_text || it.text; it.edited = true; }
      if ('note' in op) it.user_note = op.note || null;
      if ('aisle' in op && op.aisle && op.aisle !== it.aisle) {
        drop(it.id);
        it.aisle = op.aisle;
        placeInto(l, it);
      }
      it.pending = true;
      break;
    }
    case 'remove':
    case 'have': {
      const it = find(op.item_id);
      if (it && !it.removed) { drop(it.id); if (op.type === 'remove' && it.kind === 'plan') l.removed.push({ ...it, removed: true }); }
      break;
    }
    case 'restore': {
      const it = l.removed.find((i) => i.id === op.item_id);
      if (it) { l.removed = l.removed.filter((i) => i.id !== it.id); placeInto(l, { ...it, removed: false, pending: true }); }
      break;
    }
    case 'add': {
      const temp: Item = {
        id: -Math.floor(Math.random() * 1e9), kind: 'own', ingredient: null, label: String(op.text), text: '',
        aisle: 'Just added', meals: [], note: null, user_note: null, checked: false, checked_by: null, stale: false,
        removed: false, edited: false, links: {}, keeps_days: null, price: null, trip: l.shop_date, plan_text: null,
        pending: true,
      };
      placeInto(l, temp);
      break;
    }
    case 'clear_checked':
      for (const it of allItems(l).filter((i) => i.checked)) drop(it.id);
      break;
    case 'uncheck_all':
      for (const it of allItems(l)) { it.checked = false; it.checked_by = null; }
      break;
  }
  return recount(l);
}

function placeInto(l: List, it: Item) {
  let t = l.trips.find((x) => x.date === it.trip) ?? l.trips.find((x) => x.main);
  if (!t) { t = { date: l.shop_date, main: true, aisles: [] }; l.trips.unshift(t); }
  let a = t.aisles.find((x) => x.aisle === it.aisle);
  if (!a) { a = { aisle: it.aisle, items: [] }; t.aisles.unshift(a); }
  a.items.push(it);
}

const QUEUE = 'fuelweek.shop.queue';
const CACHE = 'fuelweek.shop.list';

/** Keeps the list in step with the server and the household. */
export class ShopSync {
  list: List | null = null;
  queue: Op[] = [];
  offline = false;
  error: string | null = null;
  private busy = false;
  private listeners = new Set<() => void>();

  private store: Store;
  private send: Send;
  private fetchList: Fetch;
  private cacheKey: string;

  /** cacheKey: one cached copy per week, so next week's list never shows as this week's. */
  constructor(store: Store, send: Send, fetchList: Fetch, cacheKey = CACHE) {
    this.store = store;
    this.send = send;
    this.fetchList = fetchList;
    this.cacheKey = cacheKey;
  }

  subscribe(fn: () => void) { this.listeners.add(fn); return () => { this.listeners.delete(fn); }; }
  private emit() { for (const fn of this.listeners) fn(); }

  /** What the screen shows: the server's list with any unsent changes on top. */
  view(): List | null {
    if (!this.list) return null;
    return this.queue.filter((o) => o.list_id === this.list!.id).reduce(applyLocal, this.list);
  }

  async start() {
    const [q, c] = await Promise.all([this.store.get(QUEUE), this.store.get(this.cacheKey)]);
    this.queue = q ? JSON.parse(q) : [];
    if (c && !this.list) this.list = JSON.parse(c);
    this.emit();
    await this.tick();
  }

  /** Call every few seconds while the screen is open, and when the app comes back online. */
  async tick() {
    if (this.queue.length) return this.flush();
    try {
      const r = await this.fetchList(this.list ? this.list.version : null);
      this.offline = false;
      if (!('unchanged' in r)) await this.setList(r);
      else this.emit();
    } catch (e: any) {
      this.markError(e);
    }
  }

  /** Load a fresh copy whatever the version (pull to refresh, store change). */
  async reload() {
    if (this.queue.length) await this.flush();
    try { const r = await this.fetchList(null); if (!('unchanged' in r)) await this.setList(r); this.offline = false; }
    catch (e: any) { this.markError(e); }
  }

  async op(o: Omit<Op, 'op_id' | 'list_id'>) {
    if (!this.list) return;
    this.queue.push({ ...o, op_id: newOpId(), list_id: this.list.id } as Op);
    await this.store.set(QUEUE, JSON.stringify(this.queue));
    this.emit();
    await this.flush();
  }

  async flush() {
    if (this.busy || !this.queue.length) return;
    this.busy = true;
    try {
      while (this.queue.length) {
        const listId = this.queue[0].list_id;
        const batch = this.queue.filter((o) => o.list_id === listId);
        let r;
        try {
          r = await this.send(listId, batch);
        } catch (e: any) {
          if (e?.status && e.status >= 400 && e.status < 500 && e.status !== 408 && e.status !== 429) {
            // the server refused the whole batch (list gone, signed out): drop it rather than retry forever
            this.error = e.message ?? 'Some changes could not be saved.';
            this.queue = this.queue.filter((o) => o.list_id !== listId);
            await this.store.set(QUEUE, JSON.stringify(this.queue));
            continue;
          }
          this.markError(e);
          return;
        }
        const sent = new Set(batch.map((o) => o.op_id));
        this.queue = this.queue.filter((o) => !sent.has(o.op_id));
        await this.store.set(QUEUE, JSON.stringify(this.queue));
        const failed = r.results.filter((x: any) => !x.ok);
        this.error = failed.length ? failed.map((x: any) => x.error).join(' ') : null;
        this.offline = false;
        await this.setList(r.list);
      }
    } finally {
      this.busy = false;
      this.emit();
    }
  }

  private async setList(l: List) {
    this.list = l;
    await this.store.set(this.cacheKey, JSON.stringify(l));
    this.emit();
  }

  private markError(e: any) {
    if (e?.status) this.error = e.message;
    else this.offline = true; // no answer at all: no signal, or the server is down
    this.emit();
  }
}

/** Money as the person reads it. */
export function money(cents: number): string {
  return `$${(cents / 100).toFixed(2)}`;
}

/** "$4.50" or "4.5" -> 450 cents, or null. */
export function parseCents(text: string): number | null {
  const m = text.replace(/[$\s]/g, '').match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!m) return null;
  return Number(m[1]) * 100 + (m[2] ? Number(m[2].padEnd(2, '0')) : 0);
}
