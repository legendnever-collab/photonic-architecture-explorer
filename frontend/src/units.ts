import { el } from './util';

/** P13: number inputs that also take units ("125um", "0.5 mm", "3µm", "1550nm", "2 mrad"). */
export type Unit = 'mm' | 'um' | 'nm' | 'm' | 'deg' | 'mrad' | '';

const TO_M: Record<string, number> = { m: 1, mm: 1e-3, um: 1e-6, 'µm': 1e-6, 'μm': 1e-6, nm: 1e-9 };
const ANGLE: Record<string, number> = { deg: 1, '°': 1, mrad: 180 / Math.PI / 1000, rad: 180 / Math.PI };

/** Parse a typed value into `unit`. Returns null for an empty or unreadable entry. */
export function parseQuantity(text: string, unit: Unit): number | null {
  const raw = text.trim().replace(/,/g, '.').replace(/\s+/g, '');
  if (raw === '') return null;
  const m = raw.match(/^([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)([a-zA-Zµμ°]*)$/i);
  if (!m) return null;
  const value = Number(m[1]);
  const given = m[2].toLowerCase().replace('μ', 'µ');
  if (!Number.isFinite(value)) return null;
  if (!given) return value;
  if (unit in TO_M || unit === 'um') {
    const from = TO_M[given === 'u' ? 'um' : given];
    const to = TO_M[unit];
    if (from === undefined || to === undefined) return null;
    return value * from / to;
  }
  if (unit === 'deg' || unit === 'mrad') {
    const from = ANGLE[given];
    if (from === undefined) return null;
    return unit === 'deg' ? value * from : (value * from) * Math.PI / 180 * 1000;
  }
  return null;
}

const show = (v: number | null) => (v === null || v === undefined || !Number.isFinite(v) ? '' : String(+v.toPrecision(12)));

/** A text input that commits a number in `unit` (typed units are converted); an unreadable entry is put back. */
export function quantityInput(key: string, value: number | null, unit: Unit, commit: (v: number | null) => void,
  opts: { title?: string; allowEmpty?: boolean } = {}) {
  const input = el('input', { type: 'text', inputmode: 'decimal', 'data-key': key, 'data-unit': unit,
    title: opts.title ?? (unit ? `단위 ${unit === 'um' ? 'µm' : unit} (다른 단위도 입력 가능: 125um, 0.5mm)` : '') }) as HTMLInputElement;
  input.value = show(value);
  input.addEventListener('change', () => {
    const v = parseQuantity(input.value, unit);
    if (input.value.trim() === '' && opts.allowEmpty) return commit(null);
    if (v === null) {
      input.classList.add('bad');
      window.setTimeout(() => input.classList.remove('bad'), 900);
      input.value = show(value);
      return;
    }
    commit(v);
  });
  return input;
}

export const UNIT_LABEL: Record<Unit, string> = { mm: 'mm', um: 'µm', nm: 'nm', m: 'm', deg: '°', mrad: 'mrad', '': '' };
