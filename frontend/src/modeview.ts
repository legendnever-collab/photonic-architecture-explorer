import type { BeamSample, Candidate } from './types';
import { el, fmt } from './util';

/** P12: one window with the mode at every station, the beam size along the path and the Target comparison. */
export interface ModeStation {
  label: string; kind: string; distance_mm?: number; radius_ts_um: [number, number]; mfd_ts_um: [number, number];
  curvature_ts_per_m: [number, number] | null; medium?: string | null;
}
export interface ModeAxis {
  axis: 't' | 's'; size_factor: number; curvature_factor: number | null; eta: number | null;
  arrival_mfd_um: number; target_mfd_um: number; arrival_curvature_per_m: number | null; target_curvature_per_m: number | null;
}
export interface ModeTrace {
  status?: string; reason?: string;
  stations: ModeStation[]; target: ModeStation;
  decomposition: { size_eta: number; curvature_eta: number | null; separable_estimate: number | null; paraxial_eta: number | null;
    final_eta: number | null; final_method: string | null; total_db: number | null; axes: ModeAxis[] };
  summary_ko: string[]; definition: string;
}

const NS = 'http://www.w3.org/2000/svg';
function s<K extends keyof SVGElementTagNameMap>(tag: K, attrs: Record<string, string | number> = {}, ...children: (Node | string)[]) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  for (const c of children) node.append(c);
  return node;
}

/** Gaussian intensity map (1/e² ellipse w_t × w_s) on a canvas; `half` is the half-width of the picture in µm. */
function modeImage(st: ModeStation, half: number, size = 96) {
  const canvas = el('canvas', { width: String(size), height: String(size), class: 'mode-map' }) as HTMLCanvasElement;
  const ctx = canvas.getContext('2d');
  if (!ctx) return canvas;
  const img = ctx.createImageData(size, size);
  const [wt, ws] = st.radius_ts_um;
  for (let j = 0; j < size; j++) {
    for (let i = 0; i < size; i++) {
      const x = ((i + 0.5) / size * 2 - 1) * half;
      const y = ((j + 0.5) / size * 2 - 1) * half;
      const v = Math.exp(-2 * (x * x / (wt * wt) + y * y / (ws * ws)));
      const o = 4 * (j * size + i);
      // white → deep blue ramp (white background)
      img.data[o] = Math.round(255 - 225 * v);
      img.data[o + 1] = Math.round(255 - 160 * v);
      img.data[o + 2] = Math.round(255 - 40 * v);
      img.data[o + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  ctx.strokeStyle = '#c0392b';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.ellipse(size / 2, size / 2, wt / half * size / 2, ws / half * size / 2, 0, 0, 2 * Math.PI);
  ctx.stroke();
  return canvas;
}

function curvText(c: number | null | undefined) {
  if (c == null) return '곡률 —';
  if (Math.abs(c) < 1e-3) return '평면 파면';
  return `${c > 0 ? '발산' : '수렴'} R ${fmt(Math.abs(1 / c) * 1e3, 3)} mm`;
}

/** Beam radius (t, s) along the unfolded path, with the element stations marked. */
function envelope(samples: BeamSample[], stations: ModeStation[], W = 560) {
  const H = 200, L = 48, R = 12, T = 24, B = 30;
  const xs = samples.map((p) => p.distance_mm);
  const ys = samples.flatMap((p) => [p.radius_t_um, p.radius_s_um]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y1 = Math.max(...ys) * 1.1;
  const X = (x: number) => L + (x - x0) / Math.max(x1 - x0, 1e-12) * (W - L - R);
  const Y = (y: number) => T + (1 - y / y1) * (H - T - B);
  const line = (key: 'radius_t_um' | 'radius_s_um', color: string, dash = '') => s('polyline', {
    points: samples.map((p) => `${X(p.distance_mm).toFixed(1)},${Y(p[key]).toFixed(1)}`).join(' '),
    fill: 'none', stroke: color, 'stroke-width': 1.6, ...(dash ? { 'stroke-dasharray': dash } : {}) });
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'mode-envelope', role: 'img', 'aria-label': 'Beam 반경 변화' });
  for (let k = 0; k <= 4; k++) {
    const y = y1 * k / 4;
    svg.append(s('line', { x1: L, x2: W - R, y1: Y(y), y2: Y(y), stroke: '#e5e7eb' }),
      s('text', { x: L - 4, y: Y(y) + 3, 'text-anchor': 'end', 'font-size': 9, fill: '#555' }, fmt(y, 3)));
  }
  const marks = stations.filter((st) => st.label.endsWith('직전') && st.distance_mm != null);
  for (const st of marks) {
    const x = X(st.distance_mm!);
    svg.append(s('line', { x1: x, x2: x, y1: T, y2: H - B, stroke: '#9ca3af', 'stroke-dasharray': '3 3' }),
      s('text', { x, y: H - B + 12, 'text-anchor': 'middle', 'font-size': 9, fill: '#374151' }, st.label.replace(' 직전', '')));
  }
  svg.append(line('radius_t_um', '#1d4ed8'), line('radius_s_um', '#dc2626', '5 3'),
    s('text', { x: L, y: H - 4, 'font-size': 9, fill: '#555' }, `광경로 ${fmt(x0, 3)} → ${fmt(x1, 3)} mm`),
    s('text', { x: 4, y: 11, 'font-size': 9, fill: '#555' }, 'w [µm]'),
    s('text', { x: W - R - 44, y: 11, 'text-anchor': 'end', 'font-size': 9, fill: '#1d4ed8' }, '— t축'),
    s('text', { x: W - R, y: 11, 'text-anchor': 'end', 'font-size': 9, fill: '#dc2626' }, '- - s축'));
  return svg;
}

/** Intensity cuts of the arriving beam and the Target mode on one scale, per axis. */
function targetCuts(arr: ModeStation, tgt: ModeStation, W = 270) {
  const H = 130, L = 8, R = 8, T = 16, B = 18;
  const out = el('div', { class: 'mode-cuts' });
  (['t', 's'] as const).forEach((axis, i) => {
    const wa = arr.radius_ts_um[i], wb = tgt.radius_ts_um[i];
    const half = 2.2 * Math.max(wa, wb);
    const X = (x: number) => L + (x / half + 1) / 2 * (W - L - R);
    const Y = (v: number) => T + (1 - v) * (H - T - B);
    const curve = (w: number) => {
      const pts: string[] = [];
      for (let k = 0; k <= 120; k++) {
        const x = -half + 2 * half * k / 120;
        pts.push(`${X(x).toFixed(1)},${Y(Math.exp(-2 * x * x / (w * w))).toFixed(1)}`);
      }
      return pts.join(' ');
    };
    out.append(s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'mode-cut', role: 'img', 'aria-label': `${axis}축 Profile` },
      s('line', { x1: L, x2: W - R, y1: Y(0), y2: Y(0), stroke: '#9ca3af' }),
      s('polyline', { points: curve(wb), fill: 'none', stroke: '#111827', 'stroke-width': 1.6 }),
      s('polyline', { points: curve(wa), fill: 'none', stroke: '#2563eb', 'stroke-width': 1.6, 'stroke-dasharray': '5 3' }),
      s('text', { x: L, y: 11, 'font-size': 10, fill: '#111827' }, `${axis}축 · 실선 Target MFD ${fmt(2 * wb, 2)} µm`),
      s('text', { x: L, y: H - 4, 'font-size': 10, fill: '#2563eb' }, `점선 도착 MFD ${fmt(2 * wa, 2)} µm · ±${fmt(half, 2)} µm`)));
  });
  return out;
}

/** Full-window view of the same content (one window for the whole mode story). */
function openModal(c: Candidate) {
  const close = el('button', { class: 'small', 'data-action': 'mode-close' }, '닫기 (Esc)');
  const overlay = el('div', { class: 'mode-modal', role: 'dialog', 'aria-label': `Mode Profile 변화 — ${c.id}` },
    el('div', { class: 'mode-modal-body' }, close, modeContent(c, true)));
  const done = () => { overlay.remove(); document.removeEventListener('keydown', onKey); };
  const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') done(); };
  close.addEventListener('click', done);
  overlay.addEventListener('click', (e) => { if (e.target === overlay) done(); });
  document.addEventListener('keydown', onKey);
  document.body.append(overlay);
}

export function modeCard(c: Candidate) {
  const open = el('button', { class: 'small', 'data-action': 'mode-open' }, '한 창에서 크게 보기');
  open.addEventListener('click', () => openModal(c));
  const card = el('section', { class: 'card', 'data-card': 'mode-trace' },
    el('div', { class: 'card-head' }, el('h3', {}, `Mode Profile 변화 — ${c.id}`), open));
  card.append(modeContent(c, false));
  return card;
}

function modeContent(c: Candidate, wide: boolean) {
  const mt = c.mode_trace;
  const card = el('div', { class: wide ? 'mode-content wide' : 'mode-content' });
  if (wide) card.append(el('h3', {}, `Mode Profile 변화 — ${c.id}`));
  if (!mt || !mt.stations) {
    card.append(el('div', { class: 'muted' }, mt?.reason ?? '이 후보에는 Mode 추적 정보가 없습니다.'));
    return card;
  }
  const all = [...mt.stations, mt.target];
  const row = el('div', { class: 'mode-row' });
  for (const st of all) {
    const half = 2.2 * Math.max(...st.radius_ts_um);
    row.append(el('figure', { class: `mode-station ${st.kind}`, 'data-station': st.kind },
      modeImage(st, half, wide ? 128 : 96),
      el('figcaption', {}, el('strong', {}, st.label), el('br'),
        `MFD ${fmt(st.mfd_ts_um[0], 3)} × ${fmt(st.mfd_ts_um[1], 3)} µm`, el('br'),
        curvText(st.curvature_ts_per_m?.[0]), el('br'), el('span', { class: 'muted' }, `창 ±${fmt(half, 3)} µm`))));
  }
  card.append(el('div', { class: 'muted' }, '각 그림은 그 위치의 1/e² Beam(빨간 타원)과 세기 분포입니다. 그림마다 창 크기가 다릅니다(아래 숫자).'), row);
  const samples = c.scene?.beam?.samples ?? [];
  if (samples.length > 1) card.append(el('h4', {}, '광경로를 따른 Beam 반경 w(t·s)'), envelope(samples, mt.stations, wide ? 1100 : 560));
  const arr = mt.stations[mt.stations.length - 1];
  card.append(el('h4', {}, 'Target 직전 도착 Beam 대 Target Port 모드 (같은 척도)'), targetCuts(arr, mt.target, wide ? 520 : 270));
  const d = mt.decomposition;
  const head = el('tr', {}, ...['축', '도착 MFD [µm]', 'Target MFD [µm]', '크기 η', '곡률 η', '축 η'].map((h) => el('th', {}, h)));
  const rows = d.axes.map((a) => el('tr', { 'data-mode-axis': a.axis }, el('td', {}, a.axis), el('td', {}, fmt(a.arrival_mfd_um, 3)),
    el('td', {}, fmt(a.target_mfd_um, 3)), el('td', {}, fmt(a.size_factor, 4)), el('td', {}, fmt(a.curvature_factor, 4)),
    el('td', {}, fmt(a.eta, 4))));
  card.append(el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
    el('div', {}, `Gaussian 추정 η ${fmt(d.separable_estimate, 4)} · 엔진 근축 η ${fmt(d.paraxial_eta, 4)} · 최종 Mode η ${fmt(d.final_eta, 4)}`
      + (d.final_method ? ` (${d.final_method})` : '') + (d.total_db != null ? ` · Total ${fmt(d.total_db, 3)} dB` : '')));
  card.append(el('h4', {}, '결과 설명'), el('ol', { class: 'mode-summary' }, ...mt.summary_ko.map((t) => el('li', {}, t))),
    el('div', { class: 'muted' }, '근축 Gaussian 모델(각 축의 1/e² 반경과 파면 곡률)입니다. 최종 η는 Field·광선·Physical Optics 검산값이며, 표의 축별 η는 원인을 나누어 보이기 위한 추정입니다.'));
  return card;
}
