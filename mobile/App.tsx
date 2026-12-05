import { StatusBar } from 'expo-status-bar';
import React, { useEffect, useState } from 'react';
import { Pressable, SafeAreaView, Text, View } from 'react-native';
import { api, API_URL, loadToken, saveToken } from './src/api';
import Plan from './src/screens/Plan';
import Setup from './src/screens/Setup';
import Shop from './src/screens/Shop';
import Today from './src/screens/Today';
import Track from './src/screens/Track';
import { Btn, C, Card, Loading, Sub } from './src/ui';

type Tab = 'today' | 'plan' | 'shop' | 'track' | 'me';

export default function App() {
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>('today');
  const [me, setMe] = useState<any>(null);

  useEffect(() => { loadToken().then((t) => { setToken(t); setReady(true); }); }, []);
  useEffect(() => { if (token && tab === 'me') api('/me').then(setMe).catch(() => {}); }, [token, tab]);

  if (!ready) return <Loading />;
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }}>
      <StatusBar style="dark" />
      <View style={{ paddingHorizontal: 16, paddingTop: 12 }}>
        <Text style={{ fontSize: 22, fontWeight: '800', color: C.green }}>Fuelweek</Text>
      </View>
      <View style={{ flex: 1 }}>
        {!token ? (
          <Setup onDone={() => loadToken().then(setToken)} />
        ) : tab === 'today' ? <Today /> : tab === 'plan' ? <Plan onShop={() => setTab('shop')} /> : tab === 'shop' ? <Shop /> : tab === 'track' ? <Track /> : (
          me ? (
            <View style={{ padding: 16 }}>
              <Card>
                <Text style={{ fontWeight: '700' }}>Daily targets (draft)</Text>
                <Sub>About {me.targets.kj.toLocaleString()} kJ ({me.targets.kcal} kcal), protein {me.targets.protein_g[0]}–{me.targets.protein_g[1]} g, fibre {me.targets.fibre_g} g, sodium under {me.targets.sodium_mg_max} mg.</Sub>
                <Sub>{me.targets.note}</Sub>
                <Sub>Plus: {me.plus ? 'on' : 'off'}</Sub>
              </Card>
              <Setup existing={me.profile} onDone={() => api('/me').then(setMe)} />
              <Btn kind="ghost" title="Sign out" onPress={() => saveToken(null).then(() => setToken(null))} />
              <Sub>API: {API_URL}</Sub>
            </View>
          ) : <Loading />
        )}
      </View>
      {token && (
        <View style={{ flexDirection: 'row', borderTopWidth: 1, borderColor: C.line, backgroundColor: '#fff' }}>
          {(['today', 'plan', 'shop', 'track', 'me'] as Tab[]).map((t) => (
            <Pressable key={t} testID={`tab-${t}`} accessibilityRole="tab" onPress={() => setTab(t)} style={{ flex: 1, padding: 14, alignItems: 'center' }}>
              <Text style={{ color: tab === t ? C.green : C.sub, fontWeight: tab === t ? '700' : '400' }}>{t === 'me' ? 'Profile' : t[0].toUpperCase() + t.slice(1)}</Text>
            </Pressable>
          ))}
        </View>
      )}
    </SafeAreaView>
  );
}
