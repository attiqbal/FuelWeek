import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';
import { Platform } from 'react-native';

// On a phone running Expo Go, talk to the API on the same computer that serves the app bundle.
function defaultBase(): string {
  if (process.env.EXPO_PUBLIC_API_URL) return process.env.EXPO_PUBLIC_API_URL;
  const host = Constants.expoConfig?.hostUri?.split(':')[0];
  if (Platform.OS !== 'web' && host) return `http://${host}:8000`;
  return 'http://localhost:8000';
}

export const API_URL = defaultBase();
const TOKEN_KEY = 'fuelweek.token';
let token: string | null = null;

export async function loadToken() {
  token = await AsyncStorage.getItem(TOKEN_KEY);
  return token;
}
export async function saveToken(t: string | null) {
  token = t;
  if (t) await AsyncStorage.setItem(TOKEN_KEY, t);
  else await AsyncStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(public status: number, public detail: any) {
    super(typeof detail === 'string' ? detail : detail?.message ?? JSON.stringify(detail));
  }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: any; query?: Record<string, any> } = {}): Promise<T> {
  const qs = opts.query ? '?' + new URLSearchParams(Object.entries(opts.query).map(([k, v]) => [k, String(v)])).toString() : '';
  const res = await fetch(API_URL + path + qs, {
    method: opts.method ?? (opts.body ? 'POST' : 'GET'),
    headers: { 'Content-Type': 'application/json', ...(token ? { 'X-Token': token } : {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? data);
  return data as T;
}

/** For endpoints that answer plain text (the list as a message). */
export async function apiText(path: string): Promise<string> {
  const res = await fetch(API_URL + path, { headers: token ? { 'X-Token': token } : {} });
  const text = await res.text();
  if (!res.ok) throw new ApiError(res.status, text);
  return text;
}

export function isoDate(d: Date): string {
  const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return z.toISOString().slice(0, 10);
}

export function nextMonday(from = new Date()): string {
  const d = new Date(from);
  const add = (8 - d.getDay()) % 7 || 7;
  d.setDate(d.getDate() + (d.getDay() === 1 ? 0 : add));
  return isoDate(d);
}

export function mondayOf(from = new Date()): string {
  const d = new Date(from);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return isoDate(d);
}
