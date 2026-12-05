import React, { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { api, saveToken } from '../api';
import { Btn, C, Card, Chips, ErrorText, Field, H, Sub } from '../ui';

const DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'] as const;
const ALLERGIES = ['gluten', 'dairy', 'egg', 'peanut', 'tree_nut', 'fish', 'shellfish', 'soy', 'sesame'];

export default function Setup({ onDone, existing }: { onDone: () => void; existing?: any }) {
  const p = existing ?? {};
  const [sex, setSex] = useState(p.sex ?? 'female');
  const [age, setAge] = useState(String(p.age ?? ''));
  const [height, setHeight] = useState(String(p.height_cm ?? ''));
  const [weight, setWeight] = useState(String(p.weight_kg ?? ''));
  const [activity, setActivity] = useState(p.activity ?? 'light');
  const [goal, setGoal] = useState(p.goal ?? 'lose');
  const [pattern, setPattern] = useState(p.pattern ?? 'omnivore');
  const [allergies, setAllergies] = useState<string[]>(p.allergies ?? []);
  const [training, setTraining] = useState<string[]>(Object.keys(p.training ?? { mon: 60, wed: 45, sat: 60 }));
  const [minutes, setMinutes] = useState('60');
  const [city, setCity] = useState(p.city ?? 'Sydney');
  const [cities, setCities] = useState<string[]>(['Sydney']);
  const [flags, setFlags] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [referral, setReferral] = useState<string | null>(null);
  const [planWarning, setPlanWarning] = useState<string | null>(null);

  useEffect(() => { api('/cities').then((c) => setCities(c.map((x: any) => x.name))).catch((e) => setError(`Can't reach the API: ${e.message}`)); }, []);

  async function save() {
    setError(null);
    const body = {
      sex, age: Number(age), height_cm: Number(height), weight_kg: Number(weight), activity, goal, pattern, allergies, city,
      training: Object.fromEntries(training.map((d) => [d, Number(minutes) || 60])),
      pregnant_or_breastfeeding: flags.includes('preg'), eating_disorder: flags.includes('ed'),
      diabetes_meds: flags.includes('diab'), kidney_or_medical_diet: flags.includes('med'),
    };
    try {
      if (existing) {
        const r = await api('/me/profile', { method: 'PUT', body });
        if (r.referral.length) { setReferral(r.referral_message); return; }
        if (r.plan_warning) { setPlanWarning(r.plan_warning); return; }
        onDone();
      } else {
        const r = await api('/users', { body });
        await saveToken(r.token);
        if (r.referral.length) { setReferral(r.referral_message); return; }
        if (r.plan_warning) { setPlanWarning(r.plan_warning); return; }
        onDone();
      }
    } catch (e: any) { setError(e.message); }
  }

  if (referral) {
    return (
      <Card><H>Thanks for setting up</H><Sub>{referral}</Sub><Btn title="Continue to tracking" onPress={onDone} /></Card>
    );
  }
  if (planWarning) {
    return (
      <Card><H>Saved</H><Sub testID="plan-warning">{planWarning}</Sub><Btn title="Continue" onPress={onDone} /></Card>
    );
  }
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }}>
      <H>{existing ? 'Your details' : 'Set up Fuelweek'}</H>
      <Card>
        <Chips options={[{ v: 'female', l: 'Female' }, { v: 'male', l: 'Male' }]} value={sex} onChange={setSex} />
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <View style={{ flex: 1 }}><Field label="Age" keyboardType="number-pad" value={age} onChangeText={setAge} testID="age" /></View>
          <View style={{ flex: 1 }}><Field label="Height (cm)" keyboardType="number-pad" value={height} onChangeText={setHeight} testID="height" /></View>
          <View style={{ flex: 1 }}><Field label="Weight (kg)" keyboardType="decimal-pad" value={weight} onChangeText={setWeight} testID="weight" /></View>
        </View>
        <Sub>Goal</Sub>
        <Chips options={[{ v: 'lose', l: 'Lose weight' }, { v: 'maintain', l: 'Maintain' }, { v: 'gain', l: 'Build muscle' }]} value={goal} onChange={setGoal} />
        <Sub>Day-to-day activity (not counting workouts)</Sub>
        <Chips options={[{ v: 'sedentary', l: 'Desk' }, { v: 'light', l: 'Light' }, { v: 'moderate', l: 'On my feet' }, { v: 'active', l: 'Physical job' }]} value={activity} onChange={setActivity} />
      </Card>
      <Card>
        <Sub>Training days</Sub>
        <Chips multi options={DAYS.map((d) => ({ v: d, l: d[0].toUpperCase() + d.slice(1) }))} value={training} onChange={setTraining} />
        <Field label="Minutes per session" keyboardType="number-pad" value={minutes} onChangeText={setMinutes} />
        <Sub>City (for your forecast)</Sub>
        <Chips options={cities.map((c) => ({ v: c, l: c }))} value={city} onChange={setCity} />
      </Card>
      <Card>
        <Sub>How you eat</Sub>
        <Chips options={['omnivore', 'vegetarian', 'vegan', 'pescatarian', 'halal'].map((v) => ({ v, l: v[0].toUpperCase() + v.slice(1) }))} value={pattern} onChange={setPattern} />
        <Sub>Allergies (always left out)</Sub>
        <Chips multi options={ALLERGIES.map((v) => ({ v, l: v.replace('_', ' ') }))} value={allergies} onChange={setAllergies} />
        <Sub>Do any of these apply?</Sub>
        <Chips multi options={[{ v: 'preg', l: 'Pregnant or breastfeeding' }, { v: 'ed', l: 'Eating disorder, now or before' }, { v: 'diab', l: 'Diabetes on insulin' }, { v: 'med', l: 'Kidney disease or prescribed diet' }]} value={flags} onChange={setFlags} />
      </Card>
      <ErrorText error={error} />
      <Btn testID="save-profile" title={existing ? 'Save' : 'Create my account'} onPress={save} disabled={!age || !height || !weight} />
      <Text style={{ color: C.sub, fontSize: 11, marginTop: 8 }}>Fuelweek is not a dietitian and doesn't replace one. Targets are drafts pending review by an Accredited Practising Dietitian.</Text>
    </ScrollView>
  );
}
