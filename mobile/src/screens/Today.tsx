import React, { useCallback, useEffect, useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { api, isoDate } from '../api';
import { C, Card, ErrorText, H, Loading, Sub, s } from '../ui';

export default function Today() {
  const day = isoDate(new Date());
  const [nudges, setNudges] = useState<any>(null);
  const [log, setLog] = useState<any>(null);
  const [plan, setPlan] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true); setError(null);
    try {
      const [n, l] = await Promise.all([api('/nudges', { query: { day } }), api('/log', { query: { day } })]);
      setNudges(n); setLog(l);
      try { setPlan(await api('/plans/current', { query: { day } })); } catch { setPlan(null); }
    } catch (e: any) { setError(e.message); }
    setBusy(false);
  }, [day]);
  useEffect(() => { load(); }, [load]);

  if (!nudges && !error) return <Loading />;
  const today = plan?.days?.find((d: any) => d.date === day);
  const w = nudges?.weather;
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }} refreshControl={<RefreshControl refreshing={busy} onRefresh={load} />}>
      <ErrorText error={error} />
      <H>Today</H>
      {w ? <Sub>Forecast {Math.round(w.max_c)}°C / {Math.round(w.min_c)}°C, rain {w.rain_pct ?? '-'}%, UV {w.uv ?? '-'} (Open-Meteo)</Sub> : <Sub>No forecast yet</Sub>}
      {log && (
        <Card style={{ marginTop: 10 }}>
          <View style={s.row}>
            <Text style={{ fontSize: 22, fontWeight: '700', color: C.ink }} testID="eaten-kj">{log.energy.kj.toLocaleString()} kJ</Text>
            <Sub>of about {log.targets.kj.toLocaleString()} kJ ({log.targets.kcal} kcal)</Sub>
          </View>
          <Sub>{log.energy.kcal} kcal · protein {Math.round(log.totals.protein_g ?? 0)} g of {log.targets.protein_g[0]}–{log.targets.protein_g[1]} g</Sub>
        </Card>
      )}
      {nudges?.nudges.map((n: any, i: number) => (
        <Card key={i}>
          <Text style={{ fontWeight: '700', color: C.ink }}>{n.title}</Text>
          <Sub>{n.body}</Sub>
        </Card>
      ))}
      {today && (
        <>
          <H>Planned meals</H>
          {today.meals.map((m: any) => (
            <Card key={m.time + m.recipe_id}>
              <View style={s.row}><Text style={{ fontWeight: '600' }}>{m.time} · {m.name}</Text><Sub>{Math.round(m.totals.kcal / 10) * 10} kcal</Sub></View>
            </Card>
          ))}
        </>
      )}
    </ScrollView>
  );
}
