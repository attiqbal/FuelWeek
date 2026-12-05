import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { useEffect, useMemo, useState } from 'react';
import { AppState, Linking, Platform, Pressable, RefreshControl, ScrollView, Share, Switch, Text, TextInput, View } from 'react-native';
import { API_URL, api, apiText, mondayOf } from '../api';
import { Item, List, money, parseCents, ShopSync } from '../shopcore';
import { Btn, C, Card, Chips, ErrorText, Field, H, Loading, Sub, s } from '../ui';

const POLL_MS = 5000;
const STORE_NAMES: Record<string, string> = { woolworths: 'Woolworths', coles: 'Coles' };

function makeSync(week: string) {
  return new ShopSync(
    { get: (k) => AsyncStorage.getItem(k), set: (k, v) => AsyncStorage.setItem(k, v) },
    (id, ops) => api(`/lists/${id}/ops`, { body: { ops: ops.map(({ list_id, ...o }) => o) } }),
    (since) => api('/lists/current', { query: since == null ? { week } : { week, since } }),
    `fuelweek.shop.list.${week}`,
  );
}

async function shareText(message: string, title: string) {
  if (Platform.OS === 'web') {
    const nav: any = (globalThis as any).navigator;
    // Copy first: it never blocks. A phone browser also gets its share sheet.
    if (nav?.clipboard) {
      await nav.clipboard.writeText(message);
      if (nav.share && nav.maxTouchPoints > 0) nav.share({ title, text: message }).catch(() => {});
      return 'Copied. Paste it anywhere.';
    }
    if (nav?.share) { try { await nav.share({ title, text: message }); return 'Shared.'; } catch { return null; } }
    return 'Sharing is not available in this browser.';
  }
  await Share.share({ message, title });
  return null;
}

function addDays(iso: string, n: number) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
}

export default function Shop() {
  const [weekOffset, setWeekOffset] = useState(0);
  const week = addDays(mondayOf(), 7 * weekOffset);
  const sync = useMemo(() => makeSync(week), [week]);
  const [, setTick] = useState(0);
  const [view, setView] = useState<'list' | 'pantry' | 'household' | 'aisles'>('list');
  const [hideTicked, setHideTicked] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [add, setAdd] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const off = sync.subscribe(() => setTick((n) => n + 1));
    sync.start();
    const t = setInterval(() => sync.tick(), POLL_MS);
    const app = AppState.addEventListener('change', (st) => { if (st === 'active') sync.tick(); });
    return () => { off(); clearInterval(t); app.remove(); };
  }, [sync]);

  const list = sync.view();
  if (view === 'pantry') return <Pantry onBack={() => { setView('list'); sync.reload(); }} />;
  if (view === 'household') return <Household onBack={() => { setView('list'); sync.reload(); }} />;
  if (view === 'aisles' && list) return <AisleOrder list={list} onBack={() => { setView('list'); sync.reload(); }} />;
  if (!list) return sync.offline ? <View style={{ padding: 16 }}><Sub>You're offline and this list hasn't been opened on this phone yet.</Sub></View> : <Loading />;

  const doAdd = () => { const t = add.trim(); if (t) { sync.op({ type: 'add', text: t }); setAdd(''); } };
  const shareLink = async () => {
    try {
      const r = await api(`/lists/${list.id}/share`, { method: 'POST' });
      const url = `${API_URL}${r.path}`;
      setMsg((await shareText(`Our shopping list (tick things off as you go): ${url}`, 'Shopping list')) ?? `Link: ${url}`);
      sync.reload();
    } catch (e: any) { setMsg(e.message); }
  };
  const sendText = async () => {
    try {
      const txt = await apiText(`/lists/${list.id}/text`);
      setMsg(await shareText(txt, 'Shopping list'));
    } catch (e: any) { setMsg(e.message); }
  };

  const c = list.counts;
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }} keyboardShouldPersistTaps="handled"
      refreshControl={<RefreshControl refreshing={busy} onRefresh={async () => { setBusy(true); await sync.reload(); setBusy(false); }} />}>
      <Chips options={[{ v: '0', l: 'This week' }, { v: '1', l: 'Next week' }]} value={String(weekOffset)} onChange={(v: string) => setWeekOffset(Number(v))} />
      <H>Shopping, week of {list.week_start}</H>
      <Sub>
        {c.checked} of {c.total} ticked
        {list.cost.priced ? ` · about ${money(list.cost.cents)} (${list.cost.priced} of ${list.cost.of} priced)` : ''}
        {list.members > 1 ? ` · shared with ${list.members - 1} other${list.members > 2 ? 's' : ''}` : ''}
      </Sub>
      {sync.offline && <Sub style={{ color: C.warn, marginTop: 4 }}>Offline. {sync.queue.length ? `${sync.queue.length} change${sync.queue.length > 1 ? 's' : ''} will send when you're back online.` : 'Showing the last copy.'}</Sub>}
      <ErrorText error={sync.error} />
      {msg && <Sub style={{ color: C.green, marginTop: 4 }} >{msg}</Sub>}

      <View style={[s.row, { marginTop: 10, gap: 8 }]}>
        <TextInput testID="shop-add" value={add} onChangeText={setAdd} onSubmitEditing={doAdd} returnKeyType="done"
          placeholder="Add an item, like 2 L milk" placeholderTextColor="#9AA49E" style={[s.input, { flex: 1 }]}
          accessibilityLabel="Add an item" />
        <Btn testID="shop-add-btn" title="Add" onPress={doAdd} />
      </View>

      <Text style={[s.label, { marginTop: 8 }]}>Where are you shopping?</Text>
      <Chips options={list.stores.map((x) => ({ v: x.id, l: x.name }))} value={list.store}
        onChange={async (v: string) => { await api('/household', { method: 'PUT', body: { store: v } }); sync.reload(); }} />

      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
        <Small testID="shop-send" title="Send as text" onPress={sendText} />
        <Small testID="shop-link" title="Share link" onPress={shareLink} />
        {list.share_token && <Small title="Open link / print" onPress={() => Linking.openURL(`${API_URL}/s/${list.share_token}`)} />}
        <Small testID="shop-hide" title={hideTicked ? 'Show ticked' : 'Hide ticked'} onPress={() => setHideTicked(!hideTicked)} />
        <Small title="Clear ticked" onPress={() => sync.op({ type: 'clear_checked' })} />
        <Small testID="shop-pantry" title="Pantry" onPress={() => setView('pantry')} />
        <Small testID="shop-household" title="Household" onPress={() => setView('household')} />
        <Small title="Aisle order" onPress={() => setView('aisles')} />
      </View>

      {!list.trips.length && (
        <Card style={{ marginTop: 12 }}>
          <Text style={{ color: C.ink }}>{list.planned_by ? 'Everything for this week is already in your pantry.' : "Nothing to buy yet. Make this week's plan in the Plan tab, or add your own items above."}</Text>
        </Card>
      )}

      {list.trips.map((t) => (
        <View key={t.date} style={{ marginTop: 14 }}>
          <Text style={{ fontSize: 16, fontWeight: '800', color: t.main ? C.ink : C.warn }}>
            {t.main ? `Main shop · ${dayName(t.date)}` : `Top-up shop · ${dayName(t.date)}`}
          </Text>
          {!t.main && <Sub>Fresh food that won't keep from the main shop.</Sub>}
          {t.aisles.map((a) => {
            const rows = a.items.filter((i) => !(hideTicked && i.checked));
            if (!rows.length) return null;
            return (
              <View key={a.aisle} style={{ marginTop: 8 }}>
                <Text style={[s.label, { textTransform: 'uppercase', letterSpacing: 0.5 }]}>{a.aisle}</Text>
                {rows.map((i) => (
                  <Row key={i.id} it={i} list={list} open={open === i.id} onToggleOpen={() => setOpen(open === i.id ? null : i.id)} sync={sync} />
                ))}
              </View>
            );
          })}
        </View>
      ))}

      {(list.staples.length > 0 || list.from_pantry.length > 0) && (
        <Card style={{ marginTop: 14 }}>
          {list.staples.length > 0 && <Sub>Always in your pantry, so not listed: {list.staples.map((x) => x.label).join(', ')}.</Sub>}
          {list.from_pantry.length > 0 && <Sub style={{ marginTop: 4 }}>Using what you have: {list.from_pantry.map((x) => x.label).join(', ')}.</Sub>}
        </Card>
      )}
      {list.removed.length > 0 && (
        <Card style={{ marginTop: 8 }}>
          <Text style={{ fontWeight: '700', color: C.ink }}>Taken off the list</Text>
          {list.removed.map((i) => (
            <View key={i.id} style={[s.row, { marginTop: 4 }]}>
              <Sub>{i.label}: {i.text}</Sub>
              <Text style={{ color: C.green }} onPress={() => sync.op({ type: 'restore', item_id: i.id })}>Put back</Text>
            </View>
          ))}
        </Card>
      )}
      {list.notes.map((n) => <Sub key={n} style={{ marginTop: 6 }}>{n}</Sub>)}
      <Sub style={{ marginTop: 6 }}>Store links open the store's own search. Woolworths and Coles don't let other apps fill your cart, so you add items there yourself.</Sub>
    </ScrollView>
  );
}

function dayName(iso: string) {
  const d = new Date(`${iso}T12:00:00`);
  return d.toLocaleDateString('en-AU', { weekday: 'long', day: 'numeric', month: 'short' });
}

function Small({ title, onPress, testID }: { title: string; onPress: () => void; testID?: string }) {
  return (
    <Pressable testID={testID} accessibilityRole="button" onPress={onPress} style={[s.chip, { borderColor: C.green }]}>
      <Text style={{ color: C.green, fontSize: 13 }}>{title}</Text>
    </Pressable>
  );
}

function Row({ it, list, open, onToggleOpen, sync }: { it: Item; list: List; open: boolean; onToggleOpen: () => void; sync: ShopSync }) {
  const [qty, setQty] = useState(it.text);
  const [note, setNote] = useState(it.user_note ?? '');
  const [price, setPrice] = useState(it.price ? (it.price.cents / 100).toFixed(2) : '');
  const [bought, setBought] = useState('');
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setQty(it.text); setNote(it.user_note ?? ''); }, [it.text, it.user_note]);
  const sub = [
    it.meals.length ? `For ${it.meals.slice(0, 3).join(', ')}${it.meals.length > 3 ? ` +${it.meals.length - 3}` : ''}` : '',
    it.user_note ?? '', it.checked_by && it.checked ? `Ticked by ${it.checked_by}` : '',
    it.stale ? 'Bought, but the new plan no longer needs it' : '',
    it.price ? `about ${money(it.price.cents)}${it.price.other_store ? ` (${it.price.store} price)` : ''}` : '',
  ].filter(Boolean).join(' · ');
  return (
    <View style={{ backgroundColor: '#fff', borderBottomWidth: 1, borderColor: C.line, paddingVertical: 8 }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 10 }}>
        <Pressable testID={`tick-${it.id}`} role="checkbox" aria-checked={it.checked} accessibilityState={{ checked: it.checked }}
          accessibilityLabel={`${it.label} ${it.text}`} hitSlop={10}
          onPress={() => it.id > 0 && sync.op({ type: 'check', item_id: it.id, checked: !it.checked })}
          style={{ width: 26, height: 26, borderRadius: 6, borderWidth: 2, borderColor: it.checked ? C.green : '#9AA49E', backgroundColor: it.checked ? C.green : '#fff', alignItems: 'center', justifyContent: 'center' }}>
          {it.checked && <Text style={{ color: '#fff', fontWeight: '800' }}>✓</Text>}
        </Pressable>
        <Pressable style={{ flex: 1 }} onPress={onToggleOpen} accessibilityRole="button" accessibilityHint="Shows more options">
          <Text style={{ color: it.checked ? C.sub : C.ink, textDecorationLine: it.checked ? 'line-through' : 'none', fontSize: 15 }}>
            {it.label}{it.text ? <Text style={{ fontWeight: '700' }}>  {it.text}</Text> : null}{it.pending ? '  ·' : ''}
          </Text>
          {!!sub && <Sub>{sub}</Sub>}
          {!!it.note && <Sub style={{ color: C.warn }}>{it.note}</Sub>}
        </Pressable>
      </View>
      {open && it.id > 0 && (
        <View style={{ marginTop: 8, marginLeft: 36 }}>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
            {Object.entries(it.links).map(([k, url]) => (
              <Small key={k} title={`Find at ${STORE_NAMES[k] ?? k}`} onPress={() => Linking.openURL(url)} />
            ))}
          </View>
          <Field testID={`qty-${it.id}`} label={it.plan_text ? `Amount (plan says ${it.plan_text})` : 'Amount'} value={qty} onChangeText={setQty}
            onBlur={() => qty !== it.text && sync.op({ type: 'edit', item_id: it.id, qty: qty === it.plan_text ? '' : qty })} />
          <Field testID={`note-${it.id}`} label="Note (brand, size…)" value={note} onChangeText={setNote}
            onBlur={() => note !== (it.user_note ?? '') && sync.op({ type: 'edit', item_id: it.id, note })} />
          <Field testID={`price-${it.id}`} label={`What you paid at ${list.stores.find((x) => x.id === list.store)?.name ?? 'this store'} ($)`} value={price}
            onChangeText={setPrice} keyboardType="decimal-pad"
            onBlur={() => {
              if (!price.trim()) return;
              const cents = parseCents(price);
              if (cents == null) { setErr('Type a price like 4.50'); return; }
              setErr(null); sync.op({ type: 'price', item_id: it.id, cents });
            }} />
          {it.ingredient && !it.checked && (
            <View style={[s.row, { gap: 8 }]}>
              <View style={{ flex: 1 }}><Field testID={`bought-${it.id}`} label="Bought a bigger pack? Size" placeholder="e.g. 1 kg" value={bought} onChangeText={setBought} /></View>
              <Small title="Tick with this size" onPress={() => { if (bought.trim()) sync.op({ type: 'check', item_id: it.id, checked: true, bought }); }} />
            </View>
          )}
          <ErrorText error={err} />
          <Text style={s.label}>Aisle</Text>
          <Chips options={list.aisles.map((a) => ({ v: a, l: a }))} value={it.aisle} onChange={(a: string) => sync.op({ type: 'edit', item_id: it.id, aisle: a })} />
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            {it.kind === 'plan' && <Small testID={`have-${it.id}`} title="Already have it" onPress={() => sync.op({ type: 'have', item_id: it.id })} />}
            <Small title="Take off the list" onPress={() => sync.op({ type: 'remove', item_id: it.id })} />
          </View>
          {it.kind === 'plan' && <Sub style={{ marginTop: 4 }}>"Already have it" adds it to your pantry, so later weeks know too.</Sub>}
        </View>
      )}
    </View>
  );
}

function Pantry({ onBack }: { onBack: () => void }) {
  const [data, setData] = useState<any>(null);
  const [text, setText] = useState('');
  const [staple, setStaple] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const run = async (fn: () => Promise<any>) => { setErr(null); try { setData(await fn()); } catch (e: any) { setErr(e.message); } };
  useEffect(() => { run(() => api('/pantry')); }, []);
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }} keyboardShouldPersistTaps="handled">
      <Btn kind="ghost" title="Back to the list" onPress={onBack} />
      <H>Pantry</H>
      <Sub>Food you already have comes off the list. Staples are things you always keep, so they're never listed.</Sub>
      <ErrorText error={err} />
      <Field testID="pantry-add" label="Add what you have" placeholder="e.g. 1 kg brown rice, 6 eggs, olive oil" value={text} onChangeText={setText} />
      <View style={[s.row, { marginBottom: 8 }]}>
        <Sub>Always have it (staple)</Sub>
        <Switch value={staple} onValueChange={setStaple} />
      </View>
      <Btn testID="pantry-add-btn" title="Add to pantry" onPress={() => { if (text.trim()) run(async () => { const r = await api('/pantry', { body: { text, staple } }); setText(''); return r; }); }} />
      {!data ? <Loading /> : (
        <>
          {data.items.length === 0 && <Sub style={{ marginTop: 8 }}>Nothing yet.</Sub>}
          {data.items.map((p: any) => <PantryRow key={p.id} p={p} onChange={(fn: any) => run(fn)} />)}
          {data.staple_suggestions.length > 0 && (
            <Card style={{ marginTop: 12 }}>
              <Text style={{ fontWeight: '700', color: C.ink }}>Usually always in the cupboard?</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
                {data.staple_suggestions.map((x: any) => (
                  <Small key={x.ingredient} title={`+ ${x.label}`} onPress={() => run(() => api('/pantry', { body: { text: x.label, staple: true } }))} />
                ))}
              </View>
            </Card>
          )}
        </>
      )}
    </ScrollView>
  );
}

function PantryRow({ p, onChange }: { p: any; onChange: (fn: () => Promise<any>) => void }) {
  const [amt, setAmt] = useState(p.amount != null ? String(p.amount) : '');
  return (
    <Card style={{ marginTop: 8 }}>
      <View style={s.row}>
        <Text style={{ fontWeight: '700', color: C.ink, flex: 1 }}>{p.name}</Text>
        <Text style={{ color: C.bad }} onPress={() => onChange(() => api(`/pantry/${p.id}`, { method: 'DELETE' }))}>Remove</Text>
      </View>
      <Sub>
        {p.text}{p.planned_text ? ` · ${p.planned_text} of it used by this week's plan` : ''}
        {p.source === 'leftover' ? ' · left over from a bigger pack' : ''}
        {p.available_from ? ` · counts from ${p.available_from}` : ''}
        {p.expires_on ? ` · use by ${p.expires_on}` : ''}
      </Sub>
      {p.expired && <Sub style={{ color: C.bad }}>Past its keep time. Check it before you use it.</Sub>}
      {!p.staple && (
        <View style={[s.row, { gap: 8, marginTop: 6 }]}>
          <TextInput value={amt} onChangeText={setAmt} placeholder={`amount (${p.unit})`} placeholderTextColor="#9AA49E" style={[s.input, { flex: 1 }]}
            accessibilityLabel={`How much ${p.name} you have`} />
          <Small title="Update" onPress={() => onChange(() => api(`/pantry/${p.id}`, { method: 'PUT', body: { amount: amt } }))} />
        </View>
      )}
      <View style={[s.row, { marginTop: 6 }]}>
        <Sub>Always have it</Sub>
        <Switch value={p.staple} onValueChange={(v) => onChange(() => api(`/pantry/${p.id}`, { method: 'PUT', body: { staple: v } }))} />
      </View>
    </Card>
  );
}

function Household({ onBack }: { onBack: () => void }) {
  const [h, setH] = useState<any>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const run = async (fn: () => Promise<any>) => { setErr(null); try { const r = await fn(); setH(r); setName(r.members.find((m: any) => m.you)?.name ?? ''); } catch (e: any) { setErr(e.message); } };
  useEffect(() => { run(() => api('/household')); }, []);
  if (!h) return <Loading />;
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }} keyboardShouldPersistTaps="handled">
      <Btn kind="ghost" title="Back to the list" onPress={onBack} />
      <H>Household</H>
      <Sub>Everyone in a household shares one list. Each person's plan is added in, and ticks show up for everyone within a few seconds.</Sub>
      <ErrorText error={err} />
      {msg && <Sub style={{ color: C.green }}>{msg}</Sub>}
      <Card style={{ marginTop: 10 }}>
        <Text style={{ color: C.ink }}>Invite code</Text>
        <Text testID="invite-code" selectable style={{ fontSize: 28, fontWeight: '800', letterSpacing: 4, color: C.green }}>{h.invite_code}</Text>
        <Btn kind="ghost" title="Send the code" onPress={async () => setMsg(await shareText(`Join my Fuelweek household so we share one shopping list. Code: ${h.invite_code}`, 'Fuelweek household'))} />
        <Sub>{h.members.length} {h.members.length === 1 ? 'person' : 'people'}: {h.members.map((m: any) => (m.you ? `${m.name ?? 'you'} (you)` : m.name ?? 'someone')).join(', ')}</Sub>
      </Card>
      <Field label="Your name (shows who ticked what)" value={name} onChangeText={setName}
        onBlur={() => run(() => api('/household', { method: 'PUT', body: { name } }))} />
      <Field testID="join-code" label="Join another household" placeholder="6-letter code" autoCapitalize="characters" value={code} onChangeText={setCode} />
      <Btn testID="join-btn" title="Join" onPress={() => { if (code.trim()) run(() => api('/household/join', { body: { code } })); }} />
      {h.members.length > 1 && <Btn kind="ghost" title="Leave this household" onPress={() => run(() => api('/household/leave', { method: 'POST' }))} />}
    </ScrollView>
  );
}

function AisleOrder({ list, onBack }: { list: List; onBack: () => void }) {
  const [order, setOrder] = useState<string[]>(list.aisles);
  const [err, setErr] = useState<string | null>(null);
  const move = (i: number, d: number) => {
    const j = i + d;
    if (j < 0 || j >= order.length) return;
    const o = [...order];
    [o[i], o[j]] = [o[j], o[i]];
    setOrder(o);
  };
  const storeName = list.stores.find((x) => x.id === list.store)?.name ?? 'your store';
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }}>
      <Btn kind="ghost" title="Back to the list" onPress={onBack} />
      <H>Aisle order at {storeName}</H>
      <Sub>Put the aisles in the order you walk them. Each store keeps its own order.</Sub>
      <ErrorText error={err} />
      {order.map((a, i) => (
        <View key={a} style={[s.row, { paddingVertical: 8, borderBottomWidth: 1, borderColor: C.line }]}>
          <Text style={{ color: C.ink }}>{a}</Text>
          <View style={{ flexDirection: 'row', gap: 16 }}>
            <Text accessibilityLabel={`Move ${a} up`} style={{ color: C.green, fontSize: 18 }} onPress={() => move(i, -1)}>↑</Text>
            <Text accessibilityLabel={`Move ${a} down`} style={{ color: C.green, fontSize: 18 }} onPress={() => move(i, 1)}>↓</Text>
          </View>
        </View>
      ))}
      <Btn title="Save order" onPress={async () => { try { await api('/household', { method: 'PUT', body: { aisles: order } }); onBack(); } catch (e: any) { setErr(e.message); } }} />
    </ScrollView>
  );
}
