import { api } from './api';
import type { Store } from './state';
import type { Candidate, DesignDocument, Vec3 } from './types';
import { quantityInput } from './units';
import { el, fmt } from './util';

/** P13: move designed elements and re-evaluate (G1); re-position one element to compensate (G2). */
const draft: Record<string, { t: Vec3; r: [number, number] }> = {};
let draftFor = '';

export function editCard(store: Store, c: Candidate) {
  const key = `${store.state.resultFor?.length ?? 0}|${c.id}`;
  if (draftFor !== key) { for (const k of Object.keys(draft)) delete draft[k]; draftFor = key; }
  const close = c.family === 'close_lens';
  const ids = [...c.scene.mirrors.map((m) => m.id), ...(c.scene.lenses ?? []).map((l) => l.id)];
  const card = el('section', { class: 'card', 'data-card': 'edit', 'data-advanced': '' }, el('h3', {}, `요소 옮겨 다시 평가 — ${c.id}`));
  if (!ids.length) {
    card.append(el('div', { class: 'muted' }, '옮길 반사면·Lens가 없는 후보입니다.'));
    return card;
  }
  card.append(el('div', { class: 'muted' }, close
    ? '근접 Lens는 축 방향 이동(z)을 근접장 Field 검산으로 다시 계산합니다. 옆 이동·기울기는 배열 Monte Carlo(P8)에서 봅니다.'
    : '반사면 이동은 세계 X·Y·Z [µm], 기울기는 반사면 면 안의 두 축 [mrad]입니다. Lens 이동은 옆 1·옆 2·축 [µm]입니다. '
      + '옮긴 요소로 중심 광선을 정확히 다시 추적해 Target에서의 위치·각 어긋남을 Gaussian Overlap 손실로 바꿉니다(초점·크기 변화 제외).'));
  const table = el('table', { class: 'grid-table compact' });
  table.append(el('tr', {}, ...['요소', '이동 1', '이동 2', '이동 3', '기울기 1', '기울기 2'].map((h) => el('th', {}, h))));
  for (const id of ids) {
    const d = draft[id] ?? (draft[id] = { t: [0, 0, 0], r: [0, 0] });
    const lens = id.startsWith('L');
    const tIn = d.t.map((v, i) => {
      const input = quantityInput(`edit.${id}.t${i}`, v, 'um', (x) => { d.t[i] = x ?? 0; }, { title: lens ? ['옆 1', '옆 2', '축'][i] : 'XYZ'[i] });
      if (close && i < 2) input.setAttribute('disabled', '');
      return el('td', {}, input);
    });
    const rIn = d.r.map((v, i) => {
      const input = quantityInput(`edit.${id}.r${i}`, v, 'mrad', (x) => { d.r[i] = x ?? 0; });
      if (close) input.setAttribute('disabled', '');
      return el('td', {}, input);
    });
    table.append(el('tr', { 'data-edit-row': id }, el('td', {}, id), ...tIn, ...rIn));
  }
  card.append(table);
  const comp = el('select', { 'data-key': 'edit.compensator' }) as HTMLSelectElement;
  comp.append(el('option', { value: '' }, '보정 없음'));
  if (!close) for (const id of ids) comp.append(el('option', { value: id }, `${id}의 위치·기울기로 보정`));
  const run = el('button', { class: 'small primary', 'data-action': 'evaluate' }, '다시 평가');
  const reset = el('button', { class: 'small' }, '이동 0으로');
  reset.addEventListener('click', () => { for (const k of Object.keys(draft)) delete draft[k]; store.set({ evaluation: null }); });
  run.addEventListener('click', async () => {
    const doc = store.state.resultFor ? JSON.parse(store.state.resultFor) as DesignDocument : store.state.doc;
    const moves = ids.map((id) => ({ body: id, translation_um: draft[id].t, rotation_mrad: draft[id].r }))
      .filter((m) => m.translation_um.some((v) => v) || m.rotation_mrad.some((v) => v));
    run.setAttribute('disabled', '');
    run.textContent = '계산 중…';
    try {
      store.set({ evaluation: await api.evaluate(doc, c.id, moves, comp.value || null) });
    } catch (e) {
      store.set({ evaluation: { status: 'Error', reason: String(e) } });
    }
  });
  card.append(el('div', { class: 'row-buttons' }, comp, run, reset));
  const ev = store.state.evaluation;
  if (ev) {
    const out = el('div', { class: 'evaluation', 'data-evaluation': ev.status });
    if (ev.status !== 'Computed') out.append(el('div', { class: 'warn' }, `계산 안 됨: ${ev.reason ?? ev.status}`));
    else {
      const rows: [string, string][] = [];
      if (ev.chief_loss_db !== undefined) rows.push(['중심 광선 어긋남 손실 (정확 추적)', ev.chief_loss_db === null ? `계산 안 됨 (${ev.reason ?? ''})` : `${fmt(ev.chief_loss_db, 4)} dB`]);
      if (ev.chief_error) rows.push(['Target에서 위치·각 어긋남', `${ev.chief_error.offset_um.map((v) => fmt(v, 3)).join(', ')} µm · ${ev.chief_error.tilt_mrad.map((v) => fmt(v, 3)).join(', ')} mrad`]);
      if (ev.linear_loss_db !== undefined) rows.push(['같은 이동의 선형 모델(공차 분석) 손실', `${fmt(ev.linear_loss_db, 4)} dB`]);
      if (ev.ray_check) rows.push(['광선 검산 η 변화', ev.ray_check.status === 'Computed' && ev.ray_check.loss_db !== undefined
        ? `${fmt(ev.ray_check.nominal_eta, 5)} → ${fmt(ev.ray_check.moved_eta, 5)} (${fmt(ev.ray_check.loss_db, 4)} dB, 초점 변화 포함)`
        : `${ev.ray_check.status}${ev.ray_check.reason ? ` · ${ev.ray_check.reason}` : ''}`]);
      if (ev.field_check) rows.push(['근접장 Field 검산 η 변화', ev.field_check.moved_eta == null ? '계산 안 됨'
        : `${fmt(ev.field_check.nominal_eta, 5)} → ${fmt(ev.field_check.moved_eta, 5)} (${fmt(ev.field_check.loss_db, 4)} dB)`]);
      if (ev.compensation) {
        const k = ev.compensation;
        rows.push([`${k.body} 보정 이동`, `${k.translation_um.map((v) => fmt(v, 3)).join(', ')} µm · ${k.rotation_mrad.map((v) => fmt(v, 3)).join(', ')} mrad`]);
        rows.push(['보정 후 손실 (정확 추적)', k.chief_loss_db === null ? '계산 안 됨' : `${fmt(k.chief_loss_db, 5)} dB`]);
      }
      const t = el('table', { class: 'grid-table compact' });
      for (const [a, b] of rows) t.append(el('tr', {}, el('th', {}, a), el('td', {}, b)));
      out.append(t);
      if (ev.compensation) out.append(el('div', { class: 'muted' }, ev.compensation.note));
    }
    card.append(out);
  }
  return card;
}

/** P13: compare the selected candidate with another one (G3); the other is drawn in orange in 3D and 2D. */
export function compareCard(store: Store, selected: Candidate, all: Candidate[]) {
  const others = all.filter((c) => c.id !== selected.id && c.scene);
  const card = el('section', { class: 'card', 'data-card': 'compare' }, el('h3', {}, '후보 비교'));
  if (!others.length) {
    card.append(el('div', { class: 'muted' }, '비교할 다른 후보가 없습니다.'));
    return card;
  }
  const pick = el('select', { 'data-key': 'compare.candidate' }) as HTMLSelectElement;
  pick.append(el('option', { value: '' }, '비교할 후보 선택…'));
  for (const c of others) pick.append(el('option', { value: c.id }, `${c.rank}. ${c.id}`));
  pick.value = store.state.compare && others.some((c) => c.id === store.state.compare) ? store.state.compare : '';
  pick.addEventListener('change', () => store.set({ compare: pick.value || null }));
  card.append(pick);
  const other = others.find((c) => c.id === pick.value);
  if (!other) return card;
  const pathLength = (c: Candidate) => c.scene.path.segments.reduce((s, x) => s + x.length_mm, 0);
  const eta = (c: Candidate) => c.metrics.corrected_nonparaxial_overlap ?? c.metrics.nonparaxial_overlap ?? c.metrics.normalized_mode_overlap;
  const total = (c: Candidate) => c.loss_budget?.total_db?.average;
  const roc = (c: Candidate) => c.scene.mirrors.map((m) => m.radius_of_curvature_ts_mm.map((r) => (r === null ? '∞' : fmt(r, 2))).join('/')).join(' · ') || '—';
  const rows: [string, (c: Candidate) => string][] = [
    ['Family', (c) => c.family],
    ['Mode η', (c) => fmt(eta(c), 4)],
    ['Total [dB]', (c) => fmt(total(c) ?? null, 3)],
    ['광경로 길이 [mm]', (c) => fmt(pathLength(c), 4)],
    ['반사면 · Lens 수', (c) => `${c.scene.mirrors.length} · ${(c.scene.lenses ?? []).length}`],
    ['반사면 곡률 반경 t/s [mm]', roc],
    ['정렬 공차 p90 [dB]', (c) => fmt(c.alignment?.passive?.p90_db ?? null, 3)],
    ['Substrate 범위', (c) => (c.substrate_check ? (c.substrate_check.status === 'Pass' ? '안' : `밖: ${c.substrate_check.problems[0]}`) : '—')],
  ];
  const t = el('table', { class: 'grid-table compact', 'data-compare': other.id });
  t.append(el('tr', {}, el('th', {}, ''), el('th', {}, `선택 ${selected.id}`), el('th', { class: 'compare-col' }, `비교 ${other.id}`)));
  for (const [label, f] of rows) t.append(el('tr', {}, el('th', {}, label), el('td', {}, f(selected)), el('td', {}, f(other))));
  card.append(t, el('div', { class: 'muted' }, '비교 후보는 3D·2D에 주황색으로 겹쳐 그립니다.'));
  return card;
}

/** P13: a candidate that leaves the finite Substrate. */
export function substrateNote(c: Candidate) {
  const s = c.substrate_check;
  if (!s) return null;
  if (s.status === 'Pass') return el('div', { class: 'card ok-note', 'data-substrate-check': 'Pass' }, `Substrate ${s.size_mm.map((v) => fmt(v, 3)).join(' × ')} mm 안에 들어갑니다.`);
  return el('div', { class: 'card warn-note', 'data-substrate-check': 'Fail' },
    el('strong', {}, `Substrate 밖: `), s.problems.join(' · '), s.note ? el('div', { class: 'muted' }, s.note) : '');
}
