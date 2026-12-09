import type { DesignDocument } from './types';

/** P13: browser-local autosave, recent files and user templates. Nothing leaves this browser. All storage access is
 * guarded: with storage off (private mode, policy) the app works without these conveniences. */
const AUTOSAVE = 'pae.autosave.v1';
const RECENT = 'pae.recent.v1';
const TEMPLATES = 'pae.templates.v1';
const PREFS = 'pae.prefs.v1';
const RECENT_LIMIT = 8;

function read<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch { return fallback; }
}

function write(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; }
}

export interface Saved { name: string; savedAt: string; doc: DesignDocument }

let timer = 0;
export function autosave(doc: DesignDocument) {
  window.clearTimeout(timer);
  timer = window.setTimeout(() => write(AUTOSAVE, { name: doc.title, savedAt: new Date().toISOString(), doc }), 600);
}

export function lastAutosave(): Saved | null {
  return read<Saved | null>(AUTOSAVE, null);
}

export function clearAutosave() {
  try { localStorage.removeItem(AUTOSAVE); } catch { /* ignore */ }
}

export function addRecent(name: string, doc: DesignDocument) {
  const list = read<Saved[]>(RECENT, []).filter((r) => r.name !== name);
  list.unshift({ name, savedAt: new Date().toISOString(), doc });
  write(RECENT, list.slice(0, RECENT_LIMIT));
}

export function recent(): Saved[] { return read<Saved[]>(RECENT, []); }

export function templates(): Saved[] { return read<Saved[]>(TEMPLATES, []); }

export function saveTemplate(name: string, doc: DesignDocument) {
  const list = templates().filter((t) => t.name !== name);
  list.push({ name, savedAt: new Date().toISOString(), doc });
  return write(TEMPLATES, list);
}

export function deleteTemplate(name: string) {
  write(TEMPLATES, templates().filter((t) => t.name !== name));
}

export interface Prefs { advanced?: boolean; guideDismissed?: boolean; snapUm?: number; snapDeg?: number; durations?: Record<string, number> }
export function prefs(): Prefs { return read<Prefs>(PREFS, {}); }
export function setPrefs(patch: Prefs) { write(PREFS, { ...prefs(), ...patch }); }

/** Last design duration for a document title (shown as the expected time). */
export function rememberDuration(key: string, seconds: number) {
  const p = prefs();
  setPrefs({ durations: { ...(p.durations ?? {}), [key]: seconds } });
}
export function expectedDuration(key: string): number | null { return prefs().durations?.[key] ?? null; }
