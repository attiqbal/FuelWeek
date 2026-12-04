import React from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, ViewStyle } from 'react-native';

export const C = { bg: '#F6F7F4', card: '#FFFFFF', ink: '#1C2420', sub: '#5E6A63', green: '#2F7D55', line: '#E3E7E1', warn: '#B45309', bad: '#B42318' };

export function Card({ children, style }: { children: React.ReactNode; style?: ViewStyle }) {
  return <View style={[s.card, style]}>{children}</View>;
}
export function H({ children }: { children: React.ReactNode }) {
  return <Text style={s.h}>{children}</Text>;
}
export function Sub({ children, style }: { children: React.ReactNode; style?: any }) {
  return <Text style={[s.sub, style]}>{children}</Text>;
}
export function Btn({ title, onPress, kind = 'primary', disabled, testID }: { title: string; onPress: () => void; kind?: 'primary' | 'ghost'; disabled?: boolean; testID?: string }) {
  return (
    <Pressable testID={testID} accessibilityRole="button" onPress={onPress} disabled={disabled}
      style={[s.btn, kind === 'ghost' && s.ghost, disabled && { opacity: 0.5 }]}>
      <Text style={[s.btnText, kind === 'ghost' && { color: C.green }]}>{title}</Text>
    </Pressable>
  );
}
export function Field({ label, ...props }: { label: string } & React.ComponentProps<typeof TextInput>) {
  return (
    <View style={{ marginBottom: 10 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput placeholderTextColor="#9AA49E" style={s.input} {...props} />
    </View>
  );
}
export function Chips<T extends string>({ options, value, onChange, multi }: { options: { v: T; l: string }[]; value: T | T[]; onChange: (v: any) => void; multi?: boolean }) {
  const sel = (v: T) => (multi ? (value as T[]).includes(v) : value === v);
  return (
    <View style={s.chips}>
      {options.map((o) => (
        <Pressable key={o.v} accessibilityRole="button" onPress={() => {
          if (!multi) return onChange(o.v);
          const cur = value as T[];
          onChange(cur.includes(o.v) ? cur.filter((x) => x !== o.v) : [...cur, o.v]);
        }} style={[s.chip, sel(o.v) && s.chipOn]}>
          <Text style={[s.chipText, sel(o.v) && { color: '#fff' }]}>{o.l}</Text>
        </Pressable>
      ))}
    </View>
  );
}
export function Loading() {
  return <ActivityIndicator style={{ margin: 24 }} color={C.green} />;
}
export function ErrorText({ error }: { error: string | null }) {
  return error ? <Text style={{ color: C.bad, marginVertical: 8 }}>{error}</Text> : null;
}

export const s = StyleSheet.create({
  card: { backgroundColor: C.card, borderRadius: 14, padding: 14, marginBottom: 12, borderWidth: 1, borderColor: C.line },
  h: { fontSize: 18, fontWeight: '700', color: C.ink, marginBottom: 6 },
  sub: { color: C.sub, fontSize: 13, lineHeight: 18 },
  btn: { backgroundColor: C.green, paddingVertical: 12, paddingHorizontal: 16, borderRadius: 12, alignItems: 'center', marginVertical: 6 },
  ghost: { backgroundColor: 'transparent', borderWidth: 1, borderColor: C.green },
  btnText: { color: '#fff', fontWeight: '700' },
  label: { color: C.sub, fontSize: 12, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: C.line, borderRadius: 10, padding: 10, backgroundColor: '#fff', color: C.ink },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 10 },
  chip: { borderWidth: 1, borderColor: C.line, borderRadius: 16, paddingVertical: 6, paddingHorizontal: 10, backgroundColor: '#fff' },
  chipOn: { backgroundColor: C.green, borderColor: C.green },
  chipText: { color: C.ink, fontSize: 13 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
});
