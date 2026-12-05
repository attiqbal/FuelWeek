import React, { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { ApiError, api, isoDate, mondayOf } from '../api';
import { Btn, C, Card, Chips, ErrorText, H, Loading, Sub, s } from '../ui';

const KINDS = [
  { v: 'skip_training', l: "Can't train" },
  { v: 'add_training', l: 'Extra session' },
  { v: 'eating_out', l: 'Dinner out' },
  { v: 'late_shift', l: 'Late shift' },
];

export default function Plan() {
  const [plan, setPlan] = useState<any>(null);
  const [needPlus, setNeedPlus] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [changeDay, setChangeDay] = useState<string | null>(null);
  const [kind, setKind] = useState('eating_out');
  const [shop, setShop] = useState<any>(null);
  const [got, setGot] = useState<Record<string, boolean>>({});
  const start = mondayOf();

  async function load() {
    setError(null);
    try { setPlan(await api('/plans/current', { query: { day: isoDate(new Date()) } })); }
    catch (e: any) {
      if (e instanceof ApiError && e.status === 402) setNeedPlus(true);
      else if (!(e instanceof ApiError && e.status === 404)) setError(e.message);
    }
  }
  useEffect(() => { load(); }, []);

  async function run(fn: () => Promise<any>) {
    setBusy(true); setError(null);
    try { setPlan(await fn()); setShop(null); } catch (e: any) { setError(e.message); }
    setBusy(false);
  }

  if (needPlus) {
    return (
      <View style={{ padding: 16 }}>
        <Card>
          <H>Weekly plans are part of Plus</H>
          <Sub>A$12.99 a month or A$79.99 a year, 14 days free. Tracking, barcode scanning and daily nudges stay free.</Sub>
          <Btn testID="start-trial" title="Start free trial (test mode)" onPress={async () => { await api('/me/plus', { method: 'POST' }); setNeedPlus(false); load(); }} />
          <Sub>Test mode: payments aren't connected yet, this just switches Plus on.</Sub>
        </Card>
      </View>
    );
  }
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }}>
      <ErrorText error={error} />
      {!plan && (
        <Card>
          <H>Plan this week</H>
          <Sub>Builds 7 days from your targets, training days and the real forecast for your city.</Sub>
          <Btn testID="make-plan" title={busy ? 'Planning…' : `Make my plan (week of ${start})`} disabled={busy} onPress={() => run(() => api('/plans', { body: { start } }))} />
        </Card>
      )}
      {busy && <Loading />}
      {plan && (
        <>
          <H>Week of {plan.start}</H>
          <Sub>Average {plan.week.avg_kcal} kcal and {plan.week.avg_protein_g} g protein a day. Serves a day: veg {plan.week.avg_serves.veg}, fruit {plan.week.avg_serves.fruit}, grains {plan.week.avg_serves.grain}, protein foods {plan.week.avg_serves.protein}, dairy {plan.week.avg_serves.dairy}.</Sub>
          {plan.diff && (
            <Card style={{ marginTop: 10, borderColor: C.green }}>
              <Text style={{ fontWeight: '700' }}>What changed</Text>
              {plan.diff.map((d: any) => (
                <Sub key={d.date}>{d.date}: {d.before?.kcal} → {d.after.kcal} kcal. {d.meals_after.join(', ')}</Sub>
              ))}
            </Card>
          )}
          <Btn testID="shopping" kind="ghost" title={shop ? 'Hide shopping list' : 'Shopping list'} onPress={async () => {
            if (shop) { setShop(null); return; }
            try { setShop(await api(`/plans/${plan.id}/shopping`)); } catch (e: any) { setError(e.message); }
          }} />
          {shop && (
            <Card>
              <H>Shop on {shop.shop_date}</H>
              <Sub>Grouped by aisle. Quickest-to-spoil food is planned early in the week.</Sub>
              {shop.main.map((a: any) => (
                <View key={a.aisle} style={{ marginTop: 8 }}>
                  <Text style={{ fontWeight: '700', color: C.ink }}>{a.aisle}</Text>
                  {a.items.map((it: any) => {
                    const k = `main-${it.ingredient}`;
                    return (
                      <Text key={k} onPress={() => setGot({ ...got, [k]: !got[k] })} style={{ color: got[k] ? C.sub : C.ink, textDecorationLine: got[k] ? 'line-through' : 'none', marginTop: 3 }}>
                        {got[k] ? '☑' : '☐'} {it.label}: {it.text}{it.note ? ` (${it.note})` : ''}
                      </Text>
                    );
                  })}
                </View>
              ))}
              {shop.top_ups.map((t: any) => (
                <View key={t.date} style={{ marginTop: 10 }}>
                  <Text style={{ fontWeight: '700', color: C.warn }}>Top-up shop on {t.date}</Text>
                  {t.items.map((it: any) => {
                    const k = `${t.date}-${it.ingredient}`;
                    return (
                      <Text key={k} onPress={() => setGot({ ...got, [k]: !got[k] })} style={{ color: got[k] ? C.sub : C.ink, textDecorationLine: got[k] ? 'line-through' : 'none', marginTop: 3 }}>
                        {got[k] ? '☑' : '☐'} {it.label}: {it.text}
                      </Text>
                    );
                  })}
                </View>
              ))}
              {shop.notes.map((n: string) => <Sub key={n} style={{ marginTop: 6 }}>{n}</Sub>)}
            </Card>
          )}
          {plan.days.map((d: any) => (
            <Card key={d.date}>
              <View style={s.row}>
                <Text style={{ fontWeight: '700', color: C.ink }} onPress={() => setOpen(open === d.date ? null : d.date)}>
                  {d.weekday.toUpperCase()} {d.date.slice(5)} {d.training_min ? `· train ${d.training_min} min` : ''} {d.weather ? `· ${Math.round(d.weather.max_c)}°C` : ''}
                </Text>
                <Sub>{d.energy.kj.toLocaleString()} kJ · {d.energy.kcal} kcal · {d.protein_g} g</Sub>
              </View>
              {d.meals.map((m: any) => (
                <View key={m.time + m.recipe_id} style={{ marginTop: 6 }}>
                  <Text style={{ color: C.ink }}>{m.time} {m.name}{m.no_cook ? ' (no cook)' : ''}</Text>
                  {open === d.date && m.items.map((i: any) => (
                    <Sub key={i.ingredient}>  {i.grams} g {i.label}: {Math.round(i.nutrients.kcal)} kcal, {i.nutrients.protein_g.toFixed(1)} g protein · AFCD {i.afcd_key}</Sub>
                  ))}
                </View>
              ))}
              {d.notes.map((n: string, i: number) => <Sub key={i} style={{ color: C.warn, marginTop: 4 }}>{n}</Sub>)}
              <Btn kind="ghost" title="My day changed" onPress={() => setChangeDay(d.date)} />
              {changeDay === d.date && (
                <View>
                  <Chips options={KINDS} value={kind} onChange={setKind} />
                  <Btn testID={`apply-${d.date}`} title="Re-plan from this day" onPress={() => { setChangeDay(null); run(() => api(`/plans/${plan.id}/changes`, { body: { day: d.date, kind, minutes: 60 } })); }} />
                </View>
              )}
            </Card>
          ))}
          <Card>
            <Text style={{ fontWeight: '700' }}>Checks</Text>
            {plan.checks.map((c: any) => <Sub key={c.check} style={{ color: c.ok ? C.green : C.warn }}>{c.ok ? '✓' : '!'} {c.check}{c.detail && !c.ok ? `: ${c.detail}` : ''}</Sub>)}
            {plan.notes.map((n: string) => <Sub key={n}>{n}</Sub>)}
          </Card>
          <Btn kind="ghost" title="Make a fresh plan" onPress={() => run(() => api('/plans', { body: { start: plan.start } }))} />
        </>
      )}
    </ScrollView>
  );
}
