import { CameraView, useCameraPermissions } from 'expo-camera';
import React, { useEffect, useState } from 'react';
import { Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { ApiError, api, isoDate } from '../api';
import { Btn, C, Card, Chips, ErrorText, Field, H, Sub, s } from '../ui';

type Pick = { kind: 'food' | 'barcode'; id: string; name: string; source: string; serving_g?: number | null };

export default function Track() {
  const day = isoDate(new Date());
  const [q, setQ] = useState('');
  const [results, setResults] = useState<any[]>([]);
  const [pick, setPick] = useState<Pick | null>(null);
  const [grams, setGrams] = useState('100');
  const [meal, setMeal] = useState('snack');
  const [log, setLog] = useState<any>(null);
  const [code, setCode] = useState('');
  const [scanning, setScanning] = useState(false);
  const [label, setLabel] = useState<{ code: string; name: string; kj: string; protein: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [perm, requestPerm] = useCameraPermissions();

  const refresh = () => api('/log', { query: { day } }).then(setLog).catch((e) => setError(e.message));
  useEffect(() => { refresh(); }, []);

  async function search() {
    setError(null);
    try { setResults(await api('/foods/search', { query: { q } })); } catch (e: any) { setError(e.message); }
  }

  async function lookup(c: string) {
    setError(null); setScanning(false);
    try {
      const p = await api(`/barcode/${encodeURIComponent(c)}`);
      setPick({ kind: 'barcode', id: p.barcode, name: `${p.name}${p.brand ? ` (${p.brand})` : ''}`, source: p.source, serving_g: p.serving_g });
      if (p.serving_g) setGrams(String(p.serving_g));
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 404) setLabel({ code: c, name: '', kj: '', protein: '' });
      else setError(e.message);
    }
  }

  async function saveLabel() {
    if (!label) return;
    try {
      const p = await api(`/barcode/${label.code}/label`, { body: { name: label.name, energy_kj_100g: Number(label.kj), protein_g_100g: Number(label.protein) } });
      setLabel(null);
      setPick({ kind: 'barcode', id: p.barcode, name: p.name, source: p.source });
    } catch (e: any) { setError(e.message); }
  }

  async function add() {
    if (!pick) return;
    try {
      await api('/log', { body: { day, meal, grams: Number(grams), ...(pick.kind === 'food' ? { food_key: pick.id } : { barcode: pick.id }) } });
      setPick(null); setResults([]); setQ(''); refresh();
    } catch (e: any) { setError(e.message); }
  }

  return (
    <ScrollView contentContainerStyle={{ padding: 16 }} keyboardShouldPersistTaps="handled">
      <H>Track (free)</H>
      <ErrorText error={error} />
      <Card>
        <Field label="Search Australian foods (AFCD)" value={q} onChangeText={setQ} onSubmitEditing={search} placeholder="e.g. banana raw" testID="food-q" />
        <Btn testID="food-search" title="Search" onPress={search} disabled={q.length < 2} />
        {results.map((f) => (
          <Pressable key={f.key} onPress={() => setPick({ kind: 'food', id: f.key, name: f.name, source: `AFCD ${f.key}` })} style={{ paddingVertical: 6, borderTopWidth: 1, borderColor: C.line }}>
            <Text style={{ color: C.ink }}>{f.name}</Text>
            <Sub>{f.energy.kj} kJ / {f.energy.kcal} kcal per {f.per} · AFCD {f.key}</Sub>
          </Pressable>
        ))}
      </Card>
      <Card>
        <Field label="Barcode" value={code} onChangeText={setCode} keyboardType="number-pad" testID="barcode" />
        <Btn testID="barcode-lookup" title="Look up barcode" onPress={() => lookup(code)} disabled={code.length < 6} />
        {Platform.OS !== 'web' && (
          <Btn kind="ghost" title={scanning ? 'Close camera' : 'Scan with camera'} onPress={async () => {
            if (!perm?.granted) { const r = await requestPerm(); if (!r.granted) return setError('Camera permission is needed to scan.'); }
            setScanning(!scanning);
          }} />
        )}
        {scanning && (
          <CameraView style={{ height: 240, borderRadius: 12 }} facing="back"
            barcodeScannerSettings={{ barcodeTypes: ['ean13', 'ean8', 'upc_a', 'upc_e'] }}
            onBarcodeScanned={({ data }) => { setCode(data); lookup(data); }} />
        )}
      </Card>
      {label && (
        <Card>
          <H>Not found: enter the label</H>
          <Sub>Copy these from the pack's nutrition information panel (per 100 g).</Sub>
          <Field label="Product name" value={label.name} onChangeText={(v) => setLabel({ ...label, name: v })} />
          <Field label="Energy per 100 g (kJ)" keyboardType="decimal-pad" value={label.kj} onChangeText={(v) => setLabel({ ...label, kj: v })} />
          <Field label="Protein per 100 g (g)" keyboardType="decimal-pad" value={label.protein} onChangeText={(v) => setLabel({ ...label, protein: v })} />
          <Btn title="Save label" onPress={saveLabel} disabled={!label.name || !label.kj || !label.protein} />
        </Card>
      )}
      {pick && (
        <Card style={{ borderColor: C.green }}>
          <Text style={{ fontWeight: '700' }} testID="picked">{pick.name}</Text>
          <Sub>Source: {pick.source}</Sub>
          <Field label="Grams" keyboardType="decimal-pad" value={grams} onChangeText={setGrams} testID="grams" />
          <Chips options={['breakfast', 'lunch', 'dinner', 'snack'].map((v) => ({ v, l: v }))} value={meal} onChange={setMeal} />
          <Btn testID="add-log" title="Add" onPress={add} />
        </Card>
      )}
      {log && (
        <Card>
          <View style={s.row}><Text style={{ fontWeight: '700' }}>Today</Text><Sub>{log.energy.kj} kJ · {log.energy.kcal} kcal</Sub></View>
          {log.entries.map((e: any) => (
            <View key={e.id} style={[s.row, { paddingVertical: 4 }]}>
              <Sub style={{ flex: 1 }}>{e.meal}: {e.grams} g {e.name} ({e.source})</Sub>
              <Text style={{ color: C.bad }} onPress={() => api(`/log/${e.id}`, { method: 'DELETE' }).then(refresh)}>Remove</Text>
            </View>
          ))}
        </Card>
      )}
    </ScrollView>
  );
}
