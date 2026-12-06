import { clone, type Store } from './state';
import type { ArraySpec, BodyKind, BoxMm, Constraints, LensDesignSpec, LossOptions, PortBodySpec, PositionErrorKey, ShapeToleranceKey, SubstrateSpec, ToleranceKey, Vec3 } from './types';
import { el } from './util';

/** Constraint card: they can only tighten the frozen guards (incidence ≤ 70°). */
export function constraintsCard(store: Store, rerender: () => void) {
  const doc = store.state.doc;
  const c: Constraints = doc.constraints ?? {};
  const edit = (mutate: (c: Constraints) => void) => {
    const next = clone(doc);
    next.constraints = { ...(next.constraints ?? {}) };
    mutate(next.constraints);
    next.constraints.source = 'User constraints in the Workspace';
    store.set({ doc: next });
    rerender();
  };
  const card = el('section', { class: 'card', 'data-card': 'constraints' }, el('h3', {}, '공간·제작 제약'));

  const half = el('input', { type: 'checkbox', 'data-key': 'constraints.port_body_halfspace' }) as HTMLInputElement;
  half.checked = c.port_body_halfspace ?? true;
  half.addEventListener('change', () => edit((x) => { x.port_body_halfspace = half.checked; }));
  card.append(el('label', { class: 'check', title: 'Fiber·Chip 본체가 각 Port 기준면 뒤쪽 공간을 차지한다고 가정합니다' }, half,
    ' Port 몸체 고려 (끄면 모든 몸체 무시)'));

  // P4c: finite Port bodies. 'auto' = 125 µm fibre cylinder for SMF presets, half-space for chips/lasers.
  const kinds: [BodyKind, string][] = [['auto', '자동 (SMF → Fiber Ø125 µm, 그 외 → 뒤 공간 전체)'], ['fiber', 'Fiber 원통'],
    ['box', 'Chip 직육면체'], ['halfspace', '뒤 공간 전체 (P4b 이전 방식)'], ['none', '몸체 없음']];
  for (const name of ['source', 'target'] as const) {
    const spec: PortBodySpec = c.port_bodies?.[name] ?? {};
    const setBody = (mutate: (b: PortBodySpec) => void) => edit((x) => {
      const bodies = { ...(x.port_bodies ?? {}) };
      const b = { ...(bodies[name] ?? {}) };
      mutate(b);
      bodies[name] = b;
      x.port_bodies = bodies;
    });
    const kind = el('select', { 'data-key': `constraints.port_bodies.${name}.kind` },
      ...kinds.map(([value, label]) => el('option', { value }, label))) as HTMLSelectElement;
    kind.value = spec.kind ?? 'auto';
    kind.addEventListener('change', () => setBody((b) => { b.kind = kind.value as BodyKind; }));
    card.append(el('div', { class: 'field', title: '빔·반사면·Lens가 이 몸체 안으로 들어가면 후보에서 제외합니다' },
      el('label', {}, `${name === 'source' ? 'Source' : 'Target'} 몸체`), kind));
    if (spec.kind === 'fiber') {
      card.append(numberRow(`constraints.port_bodies.${name}.diameter_um`, '  Fiber 지름 [µm] (Ferrule은 1250)', spec.diameter_um ?? 125, 1,
        (v) => setBody((b) => { b.diameter_um = v; })));
    }
    if (spec.kind === 'box') {
      card.append(numberRow(`constraints.port_bodies.${name}.width_um`, '  Chip 폭 (sagittal) [µm]', spec.width_um ?? 2000, 10,
        (v) => setBody((b) => { b.width_um = v; })));
      card.append(numberRow(`constraints.port_bodies.${name}.height_um`, '  Chip 높이 (tangential) [µm]', spec.height_um ?? 2000, 10,
        (v) => setBody((b) => { b.height_um = v; })));
    }
    if (spec.kind === 'fiber' || spec.kind === 'box') {
      card.append(numberRow(`constraints.port_bodies.${name}.length_mm`, '  뒤쪽 길이 [mm] (비우면 무한)', spec.length_mm ?? null, 0.1,
        (v) => setBody((b) => { b.length_mm = v; })));
    }
  }

  card.append(numberRow('constraints.max_incidence_deg', '최대 입사각 [°] (≤ 70)', c.max_incidence_deg ?? 70, 1,
    (v) => edit((x) => { x.max_incidence_deg = v ?? 70; })));
  card.append(numberRow('constraints.min_roc', '최소 곡률반경 [mm] (비우면 제한 없음)', c.min_radius_of_curvature_mm ?? null, 0.1,
    (v) => edit((x) => { x.min_radius_of_curvature_mm = v; })));
  card.append(numberRow('constraints.clearance_um', 'Keep-out 여유 [µm]', c.clearance_um ?? 0, 1,
    (v) => edit((x) => { x.clearance_um = v ?? 0; })));

  const mode = doc.families?.lens_two_reflector ?? 'auto';
  const select = el('select', { 'data-key': 'families.lens_two_reflector' },
    ...[['auto', '자동 (Lens 없이 발산각 실패할 때만)'], ['compare', '항상 비교 (두 반사면과 함께 계산)'], ['off', '사용 안 함']]
      .map(([value, label]) => el('option', { value }, label))) as HTMLSelectElement;
  select.value = mode;
  select.addEventListener('change', () => {
    const next = clone(doc);
    next.families = { ...(next.families ?? {}), lens_two_reflector: select.value as 'auto' | 'compare' | 'off' };
    store.set({ doc: next });
    rerender();
  });
  card.append(el('div', { class: 'field', title: '비교 모드는 Lens를 붙일 수 있는 모든 Port(발산각 > 0.02 rad)에 Micro-lens를 두고 따로 계산합니다(수십 초)' },
    el('label', {}, 'Lens Family (P4)'), select));
  const rank = el('select', { 'data-key': 'families.rank' },
    ...[['mode', 'Mode η'], ['total', 'Total Coupling (Fresnel·반사면·끝면 포함)']]
      .map(([value, label]) => el('option', { value }, label))) as HTMLSelectElement;
  rank.value = doc.families?.rank ?? 'mode';
  rank.addEventListener('change', () => {
    const next = clone(doc);
    const fam = { ...(next.families ?? {}) };
    if (rank.value === 'total') fam.rank = 'total'; else delete fam.rank;
    next.families = fam;
    store.set({ doc: next });
    rerender();
  });
  card.append(el('div', { class: 'field', title: 'Family를 고를 때 쓰는 값입니다. Total Coupling은 손실 예산(아래 손실 설정)을 먼저 계산해 비교합니다' },
    el('label', {}, 'Family 순위 기준 (P11)'), rank));

  // P9: loss budget options
  const lo: LossOptions = doc.losses ?? {};
  const setLoss = (mutate: (l: LossOptions) => void) => {
    const next = clone(doc);
    const l: LossOptions = { ...(next.losses ?? {}) };
    mutate(l);
    next.losses = l;
    store.set({ doc: next });
    rerender();
  };
  const choose = (key: string, label: string, value: string, options: [string, string][], commit: (v: string) => void, title = '') => {
    const s = el('select', { 'data-key': key }, ...options.map(([v, t]) => el('option', { value: v }, t))) as HTMLSelectElement;
    s.value = value;
    s.addEventListener('change', () => commit(s.value));
    return el('div', { class: 'field', title }, el('label', {}, label), s);
  };
  card.append(el('div', { class: 'subhead' }, '손실·Total Coupling (P9)'));
  card.append(choose('losses.lens_coating', 'Lens 면', lo.lens_coating ?? 'uncoated', [['uncoated', '무코팅(Fresnel)'], ['ar', 'AR 코팅']],
    (v) => setLoss((l) => { l.lens_coating = v as 'uncoated' | 'ar'; })));
  card.append(choose('losses.block_coating', '기판·Glass 면', lo.block_coating ?? 'uncoated', [['uncoated', '무코팅(Fresnel)'], ['ar', 'AR 코팅']],
    (v) => setLoss((l) => { l.block_coating = v as 'uncoated' | 'ar'; })));
  card.append(numberRow('losses.ar_reflectance', 'AR 잔류 반사율 [%] (가정)', (lo.ar_reflectance ?? 0.0025) * 100, 0.05,
    (v) => setLoss((l) => { if (v === null) delete l.ar_reflectance; else l.ar_reflectance = v / 100; })));
  card.append(choose('losses.mirror', '반사면', lo.mirror ?? 'gold', [['gold', '금 (Johnson & Christy)'], ['silver', '은 (Johnson & Christy)'],
    ['aluminum', '알루미늄 (Rakić)'], ['ideal', '이상 반사'], ['tir', 'TIR(기판 안, 임계각 이상)']],
    (v) => setLoss((l) => { l.mirror = v as NonNullable<LossOptions['mirror']>; }), '기판 안 반사면은 임계각을 넘으면 금속 대신 TIR로 계산합니다'));
  card.append(choose('losses.port_facets', 'Port 끝면', typeof lo.port_facets === 'string' ? lo.port_facets : 'fibre',
    [['fibre', 'Fiber Port 끝면 포함(n 1.4677)'], ['none', '포함 안 함']], (v) => setLoss((l) => { l.port_facets = v as 'fibre' | 'none'; })));
  card.append(numberRow('losses.absorption.lens', 'Lens 재료 흡수 [dB/mm] (기본 0)', lo.absorption_db_per_mm?.lens ?? null, 0.01,
    (v) => setLoss((l) => { l.absorption_db_per_mm = { ...(l.absorption_db_per_mm ?? {}) }; if (v === null) delete l.absorption_db_per_mm.lens; else l.absorption_db_per_mm.lens = v; })));

  for (const [port, name] of [['source', 'Source'], ['target', 'Target']] as const) {   // P12: Edge coupler / taper
    const rec = lo.port_internal?.[port];
    card.append(numberRow(`losses.port_internal.${port}`, `${name} Port 내부 손실 [dB] (Edge coupler·Taper, 입력값)`, rec?.db ?? null, 0.01,
      (v) => setLoss((l) => {
        const pi = { ...(l.port_internal ?? {}) };
        if (v === null) delete pi[port]; else pi[port] = { ...(pi[port] ?? {}), db: v };
        delete pi[port]?.db_s; delete pi[port]?.db_t;
        if (Object.keys(pi).length) l.port_internal = pi; else delete l.port_internal;
      })));
    if (rec) {
      const src = el('input', { type: 'text', 'data-key': `losses.port_internal.${port}.source`, value: rec.source ?? '',
        placeholder: '출처(문헌·측정)' }) as HTMLInputElement;
      src.addEventListener('change', () => setLoss((l) => {
        const pi = { ...(l.port_internal ?? {}) };
        pi[port] = { ...(pi[port] ?? {}), source: src.value || undefined };
        if (!src.value) delete pi[port]!.source;
        l.port_internal = pi;
      }));
      card.append(el('div', { class: 'field', title: '엔진은 Port Mode를 끝면의 주어진 Mode로 두므로 Taper 내부 전이는 계산하지 않습니다' },
        el('label', {}, `${name} 내부 손실 출처`), src));
    }
  }

  const tol = doc.tolerances ?? {};
  const setTol = (key: ToleranceKey, v: number | null) => {
    const next = clone(doc);
    const t = { ...(next.tolerances ?? {}) };
    if (v === null) delete t[key]; else t[key] = v;
    next.tolerances = t;
    store.set({ doc: next });
    rerender();
  };
  const tolRows: [ToleranceKey, string, number][] = [
    ['mirror_translation_um', '반사면 위치 ± [µm]', 5], ['mirror_rotation_mrad', '반사면 기울기 ± [mrad]', 1],
    ['lens_translation_um', 'Lens 편심 ± [µm]', 1], ['lens_axial_um', 'Lens 축 방향 ± [µm]', 1], ['lens_rotation_mrad', 'Lens 기울기 ± [mrad]', 1],
    ['bond_translation_um', 'Active 정렬 후 고정 이동 ± [µm]', 0.2], ['bond_rotation_mrad', 'Active 정렬 후 고정 기울기 ± [mrad]', 0.05]];
  card.append(el('div', { class: 'subhead' }, '정렬 공차 (P4b, 가정값)'));
  for (const [key, label, fallback] of tolRows) {
    card.append(numberRow(`tolerances.${key}`, label, tol[key] ?? fallback, key.endsWith('mrad') ? 0.01 : 0.1, (v) => setTol(key, v)));
  }

  // P6a: multi-channel array around the designed (centre) channel
  const arr = doc.array ?? null;
  const setArray = (mutate: (a: ArraySpec) => void) => {
    const next = clone(doc);
    const a: ArraySpec = { ...(next.array ?? { channels: 4, pitch_um: 250 }) };
    mutate(a);
    next.array = a;
    store.set({ doc: next });
    rerender();
  };
  card.append(el('div', { class: 'subhead' }, '다채널 배열 (P6a 1D · P8 행 × 열)'));
  const arrayToggle = el('input', { type: 'checkbox', 'data-key': 'array.on' }) as HTMLInputElement;
  arrayToggle.checked = Boolean(arr);
  arrayToggle.addEventListener('change', () => {
    const next = clone(doc);
    next.array = arrayToggle.checked ? { channels: 4, pitch_um: 250 } : null;
    if (!arrayToggle.checked) delete next.array;
    store.set({ doc: next });
    rerender();
  });
  card.append(el('label', { class: 'check', title: '설계한 후보를 가운데 채널로 보고, 채널을 Source Sagittal 축 방향으로 pitch만큼 늘어놓아 공유 광학·채널별 광학을 평가합니다' },
    arrayToggle, ' 배열로 평가'));
  if (arr) {
    card.append(numberRow('array.channels', '채널 수', arr.channels, 1, (v) => setArray((a) => { a.channels = Math.round(v ?? 4); })));
    card.append(numberRow('array.pitch_um', 'Source pitch [µm]', arr.pitch_um, 1, (v) => setArray((a) => { a.pitch_um = v ?? 250; })));
    card.append(numberRow('array.target_pitch_um', 'Target pitch [µm] (비우면 같음)', arr.target_pitch_um ?? null, 1,
      (v) => setArray((a) => { if (v === null) delete a.target_pitch_um; else a.target_pitch_um = v; })));
    // P8: rows × columns (e.g. 48 channels as 1×48, 2×24, 6×8) and the position-error Monte Carlo
    card.append(numberRow('array.rows', '행 수 (P8, 1이면 1D)', arr.rows ?? 1, 1, (v) => setArray((a) => {
      const r = Math.max(1, Math.round(v ?? 1));
      if (r > 1) a.rows = r; else { delete a.rows; delete a.row_pitch_um; }
    })));
    if ((arr.rows ?? 1) > 1) {
      card.append(numberRow('array.row_pitch_um', '행 pitch [µm] (비우면 열 pitch)', arr.row_pitch_um ?? null, 1,
        (v) => setArray((a) => { if (v === null) delete a.row_pitch_um; else a.row_pitch_um = v; })));
    }
    card.append(el('div', { class: 'muted' }, `채널 ${(arr.rows ?? 1) * arr.channels}개 (최대 64). 행은 진행 방향 × 열 방향 축으로 쌓입니다.`));
    const pe = arr.position_errors ?? {};
    const peRows: [PositionErrorKey, string, number][] = [['source_channel_um', 'Source 채널 위치 σ [µm]', 0.3],
      ['lens_channel_um', 'Lens 배열 채널 위치 σ [µm]', 0.1], ['target_channel_um', 'Target 채널 위치 σ [µm]', 0.05],
      ['array_shift_um', 'Source 배열 횡이동 σ [µm]', 0.5], ['array_axial_um', 'Source 배열 축방향 σ [µm]', 1.0],
      ['array_rotation_mrad', 'Source 배열 회전 σ [mrad]', 0.2]];
    const peBox = el('details', { 'data-key': 'array.position_errors' }, el('summary', {}, '배열 위치 오차 σ (근접 Lens 배열 Monte Carlo, 기본값은 가정)'));
    for (const [key, label, fallback] of peRows) {
      peBox.append(numberRow(`array.position_errors.${key}`, label, pe[key] ?? fallback, key.endsWith('mrad') ? 0.01 : 0.01,
        (v) => setArray((a) => { a.position_errors = { ...(a.position_errors ?? {}) }; if (v === null) delete a.position_errors[key]; else a.position_errors[key] = v; })));
    }
    card.append(peBox);
  }

  // P7a: close lenses (lens size from the pitch or a maximum diameter) and the substrate they must stay inside
  const ld = doc.lens_design ?? null;
  const setLens = (mutate: (l: LensDesignSpec) => void) => {
    const next = clone(doc);
    const l: LensDesignSpec = { ...(next.lens_design ?? {}) };
    mutate(l);
    next.lens_design = l;
    store.set({ doc: next });
    rerender();
  };
  card.append(el('div', { class: 'subhead' }, '근접 Lens (P7a)'));
  const lensToggle = el('input', { type: 'checkbox', 'data-key': 'lens_design.on' }) as HTMLInputElement;
  lensToggle.checked = Boolean(ld);
  lensToggle.addEventListener('change', () => {
    const next = clone(doc);
    if (lensToggle.checked) next.lens_design = { max_diameter_um: null };
    else delete next.lens_design;
    store.set({ doc: next });
    rerender();
  });
  card.append(el('label', { class: 'check', title: '두 Port가 한 축 위에 있을 때, Port 끝면 가까이 두는 소형 Lens(기판 면 Lens·독립 Lens·끝면 접합 Lens)를 설계합니다. 배열 pitch가 있으면 Lens 지름은 0.9 × pitch 이하입니다' },
    lensToggle, ' Lens 크기 제한'));
  if (ld) {
    card.append(numberRow('lens_design.max_diameter_um', 'Lens 최대 지름 [µm] (비우면 pitch로)', ld.max_diameter_um ?? null, 1,
      (v) => setLens((l) => { l.max_diameter_um = v; })));
    card.append(numberRow('lens_design.max_thickness_um', 'Lens 최대 두께 [µm]', ld.max_thickness_um ?? 1000, 1,
      (v) => setLens((l) => { l.max_thickness_um = v; })));
    card.append(numberRow('lens_design.aperture_margin', 'Aperture 여유 (× 2.63 w, 1.0–2.0)', ld.aperture_margin ?? 1.15, 0.05,
      (v) => setLens((l) => { l.aperture_margin = v ?? 1.15; })));
    const fab = el('input', { type: 'checkbox', 'data-key': 'lens_design.fabrication' }) as HTMLInputElement;
    fab.checked = Boolean(ld.fabrication);
    fab.addEventListener('change', () => setLens((l) => { if (fab.checked) l.fabrication = 'all'; else delete l.fabrication; }));
    card.append(el('label', { class: 'check', title: '유리 MLA, 폴리머 3D 프린트·NIL, Fiber 끝 GRIN, Si, Glass molding, Glass injection molding의 재료·형태·제약으로 각각 설계해 비교합니다(수 분)' },
      fab, ' 제조 방식 7종 비교 (P7b)'));
    card.append(numberRow('lens_design.material_index', 'Lens 재료 굴절률 (비우면 자동 선택)', ld.material_index ?? null, 0.001,
      (v) => setLens((l) => { if (v == null) { delete l.material_index; delete l.material_label; delete l.material_source; } else l.material_index = v; })));
    card.append(el('div', { class: 'subhead', title: '선택 후보의 Lens 형상을 바꿔 근접장 Field 검산을 다시 돌립니다(± 균일 분포, 가정 공차)' },
      'Lens 형상 공차 (P12, ± 가정)'));
    const st = ld.shape_tolerances ?? {};
    const shapeRows: [ShapeToleranceKey, string, number, number][] = [
      ['radius_pct', '곡률 반경 ± [%]', 1.0, 0.1], ['conic', 'Conic ±', 0.05, 0.01], ['vertex_um', '두께·높이 ± [µm]', 1.0, 0.1],
      ['form_pv_um', '형상 오차 PV ± [µm] (r⁴)', 0.3, 0.05], ['shrinkage_pct', '등방 수축 ± [%] (0 = 보정됨)', 0.0, 0.1]];
    for (const [key, label, dflt, step] of shapeRows) {
      card.append(numberRow(`lens_design.shape_tolerances.${key}`, label, st[key] ?? dflt, step, (v) => setLens((l) => {
        const t = { ...(l.shape_tolerances ?? {}) };
        if (v === null) delete t[key]; else t[key] = v;
        if (Object.keys(t).length) l.shape_tolerances = t; else delete l.shape_tolerances;
      })));
    }
    const forms: [NonNullable<LensDesignSpec['forms']>[number], string][] = [['singlet', '독립 Lens'], ['surface', '기판 면 Lens'], ['bonded', '끝면 접합 Lens'],
      ['grin', 'GRIN Fiber Lens'], ['none', 'Lens 없는 Port (반대쪽 접합 Lens 하나로 결상)']];
    const defaults: NonNullable<LensDesignSpec['forms']> = ['singlet', 'surface', 'bonded'];   // the engine's default forms
    const chosen = ld.forms ?? defaults;
    for (const [key, label] of forms) {
      const box = el('input', { type: 'checkbox', 'data-key': `lens_design.forms.${key}` }) as HTMLInputElement;
      box.checked = chosen.includes(key);
      box.addEventListener('change', () => setLens((l) => {
        const now = new Set(l.forms ?? defaults);
        if (box.checked) now.add(key); else now.delete(key);
        l.forms = now.size ? [...now] : undefined;
      }));
      card.append(el('label', { class: 'check' }, box, ` ${label}`));
    }
  }
  const sub = c.substrate ?? null;
  const setSub = (mutate: (s: SubstrateSpec) => void) => edit((x) => {
    const s: SubstrateSpec = { ...(x.substrate ?? { normal: [0, 0, 1], top_mm: 0.5, thickness_mm: 1.0 }) };
    mutate(s);
    x.substrate = s;
  });
  const subToggle = el('input', { type: 'checkbox', 'data-key': 'constraints.substrate.on' }) as HTMLInputElement;
  subToggle.checked = Boolean(sub);
  subToggle.addEventListener('change', () => edit((x) => {
    if (subToggle.checked) x.substrate = { normal: [0, 0, 1], top_mm: 0.5, thickness_mm: 1.0 };
    else delete x.substrate;
  }));
  card.append(el('label', { class: 'check', title: 'Lens 몸체(배열의 모든 채널)가 기판 상면과 하면 사이, Cavity가 있으면 그 안에 있어야 합니다' },
    subToggle, ' 기판 두께(1T) 안에 Lens'));
  if (sub) {
    card.append(numberRow('constraints.substrate.top_mm', '기판 상면 높이 Z [mm]', sub.top_mm, 0.01, (v) => setSub((s) => { s.top_mm = v ?? 0; })));
    card.append(numberRow('constraints.substrate.thickness_mm', '기판 두께 [mm]', sub.thickness_mm, 0.01, (v) => setSub((s) => { s.thickness_mm = v ?? 1.0; })));
    const cavToggle = el('input', { type: 'checkbox', 'data-key': 'constraints.substrate.cavity_on' }) as HTMLInputElement;
    cavToggle.checked = Boolean(sub.cavity_mm);
    cavToggle.addEventListener('change', () => setSub((s) => { s.cavity_mm = cavToggle.checked ? defaultEnvelope(store) : null; }));
    card.append(el('label', { class: 'check' }, cavToggle, ' Cavity(이 박스 안에 Lens)'));
    if (sub.cavity_mm) card.append(boxEditor('constraints.substrate.cavity', sub.cavity_mm, (box) => setSub((s) => { s.cavity_mm = box; })));
  }

  const envToggle = el('input', { type: 'checkbox', 'data-key': 'constraints.envelope_on' }) as HTMLInputElement;
  envToggle.checked = Boolean(c.envelope_mm);
  envToggle.addEventListener('change', () => edit((x) => { x.envelope_mm = envToggle.checked ? defaultEnvelope(store) : null; }));
  card.append(el('label', { class: 'check' }, envToggle, ' Package Envelope(이 박스 안에 반사면·광로)'));
  if (c.envelope_mm) card.append(boxEditor('constraints.envelope', c.envelope_mm, (box) => edit((x) => { x.envelope_mm = box; })));

  const keepouts = c.keepouts_mm ?? [];
  keepouts.forEach((box, i) => {
    const remove = el('button', { class: 'small', title: '삭제' }, '×');
    remove.addEventListener('click', () => edit((x) => { x.keepouts_mm = keepouts.filter((_, j) => j !== i); }));
    const label = el('input', { type: 'text', 'data-key': `constraints.keepout.${i}.label` }) as HTMLInputElement;
    label.value = box.label ?? `Keep-out ${i + 1}`;
    label.addEventListener('change', () => edit((x) => { x.keepouts_mm = keepouts.map((k, j) => (j === i ? { ...k, label: label.value } : k)); }));
    card.append(el('div', { class: 'keepout' }, el('div', { class: 'keepout-head' }, label, remove),
      boxEditor(`constraints.keepout.${i}`, box, (b) => edit((x) => { x.keepouts_mm = keepouts.map((k, j) => (j === i ? { ...b, label: k.label } : k)); }))));
  });
  const add = el('button', { class: 'small', 'data-action': 'add-keepout' }, '+ Keep-out 박스');
  add.addEventListener('click', () => edit((x) => { x.keepouts_mm = [...keepouts, defaultKeepout(store, keepouts.length)]; }));
  card.append(add, el('div', { class: 'muted' }, '제약은 Frozen Guard를 완화하지 않고 더 좁히기만 합니다. Envelope·Keep-out은 Engine Package 검사에도 그대로 전달됩니다.'));
  return card;
}

function numberRow(key: string, label: string, value: number | null, step: number, commit: (v: number | null) => void) {
  const input = el('input', { type: 'number', step: String(step), 'data-key': key }) as HTMLInputElement;
  input.value = value === null ? '' : String(value);
  input.addEventListener('change', () => {
    if (input.value.trim() === '') return commit(null);
    const v = Number(input.value);
    if (Number.isFinite(v)) commit(v);
  });
  return el('div', { class: 'field' }, el('label', {}, label), input);
}

function boxEditor(key: string, box: BoxMm, commit: (b: BoxMm) => void) {
  const row = (which: 'min' | 'max') => {
    const inputs = box[which].map((v, i) => {
      const input = el('input', { type: 'number', step: '0.05', 'data-key': `${key}.${which}.${i}`, title: 'XYZ'[i] }) as HTMLInputElement;
      input.value = String(v);
      input.addEventListener('change', () => {
        const next = inputs.map((x) => Number(x.value)) as Vec3;
        if (next.every(Number.isFinite)) commit({ ...box, [which]: next });
      });
      return input;
    });
    return el('div', { class: 'field' }, el('label', {}, `${which === 'min' ? '최소' : '최대'} XYZ [mm]`), el('div', { class: 'triple' }, ...inputs));
  };
  return el('div', { class: 'box-editor' }, row('min'), row('max'));
}

function bounds(store: Store): { lo: Vec3; hi: Vec3 } {
  const p = [store.state.doc.ports.source.position_mm, store.state.doc.ports.target.position_mm];
  const lo = [0, 1, 2].map((i) => Math.min(p[0][i], p[1][i])) as Vec3;
  const hi = [0, 1, 2].map((i) => Math.max(p[0][i], p[1][i])) as Vec3;
  return { lo, hi };
}

function defaultEnvelope(store: Store): BoxMm {
  const { lo, hi } = bounds(store);
  const pad = Math.max(0.5, Math.max(...hi.map((h, i) => h - lo[i])) * 0.25);
  return { min: lo.map((v) => +(v - pad).toFixed(3)) as Vec3, max: hi.map((v) => +(v + pad).toFixed(3)) as Vec3 };
}

function defaultKeepout(store: Store, index: number): BoxMm {
  const { lo, hi } = bounds(store);
  const mid = lo.map((v, i) => (v + hi[i]) / 2);
  const half = 0.15;
  return { label: `Keep-out ${index + 1}`, min: mid.map((v) => +(v - half).toFixed(3)) as Vec3, max: mid.map((v) => +(v + half).toFixed(3)) as Vec3 };
}
