import { BODY_PRESETS, FACES, FACE_LABEL, SUBSTRATE_FACE_LABEL, add, bodyBox, dot, faceFrame, len, mul, namedPoints, newBodyId,
  placementIssues, placementSummary, sub, unitv } from './bodies';
import { materialOptions } from './matlib';
import { clone, type Store } from './state';
import type { Body, DesignDocument, Face, PortAttach, PortName, Vec3 } from './types';
import { quantityInput } from './units';
import { el, fmt } from './util';

const editDoc = (store: Store, mutate: (d: DesignDocument) => void) => {
  const next = clone(store.state.doc);
  mutate(next);
  store.set({ doc: next });
};

/** P13 scene list: Ports, Substrate, bodies and the designed elements; select, hide, lock. */
export function outlinerCard(store: Store) {
  const { doc, selection } = store.state;
  const card = el('section', { class: 'card outliner', 'data-card': 'outliner', 'data-step': '1' }, el('h3', {}, '장면 목록'));
  const rows: { id: string; sel: { kind: 'port' | 'body' | 'substrate' | 'element'; id: string }; label: string; sub: string; lockable: boolean }[] = [
    { id: 'source', sel: { kind: 'port', id: 'source' }, label: 'Source Port', sub: doc.ports.source.label || '', lockable: true },
    { id: 'target', sel: { kind: 'port', id: 'target' }, label: 'Target Port', sub: doc.ports.target.label || '', lockable: true },
  ];
  if (doc.medium_block) rows.push({ id: 'substrate', sel: { kind: 'substrate', id: 'substrate' }, label: 'Substrate', sub: doc.medium_block.label ?? '', lockable: true });
  for (const b of doc.bodies ?? []) rows.push({ id: `body:${b.id}`, sel: { kind: 'body', id: b.id }, label: b.label || b.id,
    sub: `${b.kind === 'box' ? '상자' : '원기둥'} · ${(b.role ?? 'keepout') === 'keepout' ? 'Keep-out' : '참고'}`, lockable: true });
  const cand = store.selectedCandidate;
  for (const m of cand?.scene.mirrors ?? []) rows.push({ id: `el:${m.id}`, sel: { kind: 'element', id: m.id }, label: m.id, sub: '설계된 반사면', lockable: false });
  for (const l of cand?.scene.lenses ?? []) rows.push({ id: `el:${l.id}`, sel: { kind: 'element', id: l.id }, label: l.id, sub: '설계된 Lens', lockable: false });
  const list = el('div', { class: 'outline-list' });
  for (const r of rows) {
    const active = selection && selection.kind === r.sel.kind && selection.id === r.sel.id;
    const hidden = store.isHidden(r.id), locked = store.isLocked(r.id);
    const item = el('div', { class: `outline-item${active ? ' active' : ''}${hidden ? ' hidden' : ''}`, 'data-outline': r.id });
    const name = el('button', { class: 'link', title: '선택: 3D에서 끌어 옮길 수 있습니다' }, r.label);
    name.addEventListener('click', () => store.set({ selection: active ? null : r.sel, activePort: r.sel.kind === 'port' && !active ? r.sel.id as PortName : null }));
    const eye = el('button', { class: 'icon', title: hidden ? '보이기' : '숨기기', 'data-action': 'toggle-hidden' }, hidden ? '◌' : '●');
    eye.addEventListener('click', () => toggleFlag(store, r.id, 'hidden'));
    item.append(name, el('span', { class: 'muted' }, r.sub), eye);
    if (r.lockable) {
      const lock = el('button', { class: 'icon', title: locked ? '잠금 풀기' : '잠그기(끌어 옮기지 않음)', 'data-action': 'toggle-locked' }, locked ? '🔒' : '🔓');
      lock.addEventListener('click', () => toggleFlag(store, r.id, 'locked'));
      item.append(lock);
    }
    list.append(item);
  }
  card.append(list);
  return card;
}

function toggleFlag(store: Store, id: string, flag: 'hidden' | 'locked') {
  if (id.startsWith('body:')) {
    const bid = id.slice(5);
    editDoc(store, (d) => {
      const b = d.bodies!.find((x) => x.id === bid)!;
      if (b[flag]) delete b[flag]; else b[flag] = true;
    });
    return;
  }
  if (id.startsWith('el:')) {
    const list = new Set(store.state.hidden ?? []);
    if (list.has(id)) list.delete(id); else list.add(id);
    store.set({ hidden: [...list] });
    return;
  }
  const list = new Set(store.state[flag] ?? []);
  if (list.has(id)) list.delete(id); else list.add(id);
  store.set({ [flag]: [...list] } as Partial<typeof store.state>);
}

/** P13 bodies: PIC chip, FAU block, fibre, lid … as boxes or cylinders, keep-out or reference. */
export function bodiesCard(store: Store) {
  const { doc, selection } = store.state;
  const card = el('section', { class: 'card', 'data-card': 'bodies', 'data-step': '1' }, el('h3', {}, '물체 (Package)'));
  const presets = el('select', { 'data-key': 'bodies.add' }) as HTMLSelectElement;
  presets.append(el('option', { value: '' }, '+ 물체 추가…'));
  for (const p of BODY_PRESETS) presets.append(el('option', { value: p.key }, p.label));
  presets.addEventListener('change', () => {
    const p = BODY_PRESETS.find((x) => x.key === presets.value);
    if (!p) return;
    const center = defaultCenter(doc);
    const id = newBodyId(doc, p.body.label);
    editDoc(store, (d) => { d.bodies = [...(d.bodies ?? []), { ...clone(p.body), id, center_mm: center } as Body]; });
    store.set({ selection: { kind: 'body', id }, activePort: null });
  });
  card.append(el('div', { class: 'field' }, presets));
  const bodies = doc.bodies ?? [];
  if (!bodies.length) {
    card.append(el('div', { class: 'muted' }, 'PIC chip·FAU·Fiber·Lid 같은 물체를 놓으면 반사면·Lens와 광경로가 그 물체를 피하도록 설계합니다(Keep-out). '
      + 'Port가 들어 있는 물체는 그 Port의 몸체로 보고 Keep-out에서 뺍니다. "참고" 물체는 그리기만 합니다.'));
    return card;
  }
  for (const [i, b] of bodies.entries()) {
    const active = selection?.kind === 'body' && selection.id === b.id;
    const box = el('details', { class: `body-item${active ? ' active' : ''}`, 'data-body': b.id });
    (box as HTMLDetailsElement).open = active || bodies.length === 1;
    const set = (mutate: (x: Body) => void) => editDoc(store, (d) => mutate(d.bodies![i]));
    box.append(el('summary', {}, `${b.label || b.id} · ${b.kind === 'box' ? '상자' : '원기둥'} ${b.size_mm.map((v) => fmt(v, 3)).join('×')} mm`));
    const label = el('input', { type: 'text', 'data-key': `body.${b.id}.label`, value: b.label ?? '' }) as HTMLInputElement;
    label.addEventListener('change', () => set((x) => { x.label = label.value; }));
    box.append(el('div', { class: 'field' }, el('label', {}, '이름'), label));
    const center = b.center_mm.map((v, k) => quantityInput(`body.${b.id}.center.${k}`, v, 'mm', (x) => {
      if (x !== null) set((y) => { y.center_mm[k] = x; });
    }, { title: 'XYZ'[k] }));
    box.append(el('div', { class: 'field' }, el('label', {}, '중심 XYZ [mm]'), el('div', { class: 'triple' }, ...center)));
    const sizeLabels = b.kind === 'cylinder' ? ['지름', '(지름)', '길이'] : ['X', 'Y', 'Z'];
    const size = b.size_mm.map((v, k) => quantityInput(`body.${b.id}.size.${k}`, v, 'mm', (x) => {
      if (x !== null && x > 0) set((y) => { y.size_mm[k] = x; if (y.kind === 'cylinder' && k < 2) y.size_mm[1 - k] = x; });
    }, { title: sizeLabels[k] }));
    if (b.kind === 'cylinder') size[1].setAttribute('disabled', '');
    box.append(el('div', { class: 'field' }, el('label', {}, b.kind === 'cylinder' ? '지름 · (지름) · 길이 [mm]' : '크기 X × Y × Z [mm]'), el('div', { class: 'triple' }, ...size)));
    if (b.kind === 'cylinder') {
      const axis = el('select', { 'data-key': `body.${b.id}.axis` }) as HTMLSelectElement;
      for (const a of ['x', 'y', 'z']) axis.append(el('option', { value: a }, `${a.toUpperCase()}축`));
      axis.value = b.axis ?? 'z';
      axis.addEventListener('change', () => set((x) => { x.axis = axis.value as 'x' | 'y' | 'z'; }));
      box.append(el('div', { class: 'field' }, el('label', {}, '원기둥 축'), axis));
    }
    const role = el('select', { 'data-key': `body.${b.id}.role` }) as HTMLSelectElement;
    role.append(el('option', { value: 'keepout' }, 'Keep-out (설계가 피함)'), el('option', { value: 'reference' }, '참고 (그리기만)'));
    role.value = b.role ?? 'keepout';
    role.addEventListener('change', () => set((x) => { x.role = role.value as 'keepout' | 'reference'; }));
    const mat = el('select', { 'data-key': `body.${b.id}.material` }) as HTMLSelectElement;
    materialOptions(mat, b.material ?? null, '재질 없음');
    mat.addEventListener('change', () => set((x) => { if (mat.value) x.material = mat.value; else delete x.material; }));
    box.append(el('div', { class: 'field' }, el('label', {}, '역할'), role), el('div', { class: 'field' }, el('label', {}, '재질 (표시용)'), mat));
    const dup = el('button', { class: 'small', 'data-action': 'duplicate-body', title: 'Ctrl+D' }, '복제');
    dup.addEventListener('click', () => duplicateBody(store, b.id));
    const del = el('button', { class: 'small danger', 'data-action': 'delete-body', title: 'Delete' }, '삭제');
    del.addEventListener('click', () => deleteBody(store, b.id));
    const pick = el('button', { class: 'small' }, active ? '선택됨' : '3D에서 선택');
    pick.addEventListener('click', () => store.set({ selection: active ? null : { kind: 'body', id: b.id }, activePort: null }));
    const bb = bodyBox(b);
    box.append(el('div', { class: 'row-buttons' }, pick, dup, del),
      el('div', { class: 'muted' }, `범위 X ${fmt(bb.min[0], 3)}~${fmt(bb.max[0], 3)}, Y ${fmt(bb.min[1], 3)}~${fmt(bb.max[1], 3)}, Z ${fmt(bb.min[2], 3)}~${fmt(bb.max[2], 3)} mm`));
    card.append(box);
  }
  return card;
}

function defaultCenter(doc: DesignDocument): Vec3 {
  const s = doc.ports.source.position_mm, t = doc.ports.target.position_mm;
  return [0, 1, 2].map((i) => +((s[i] + t[i]) / 2).toFixed(3)) as Vec3;
}

export function duplicateBody(store: Store, id: string) {
  const b = store.state.doc.bodies?.find((x) => x.id === id);
  if (!b) return;
  const copyId = newBodyId(store.state.doc, b.label || b.id);
  editDoc(store, (d) => {
    const copy: Body = { ...clone(b), id: copyId, label: `${b.label || b.id} 복사`, center_mm: add(b.center_mm, [b.size_mm[0] * 1.2, 0, 0]) };
    d.bodies = [...(d.bodies ?? []), copy];
  });
  store.set({ selection: { kind: 'body', id: copyId } });
}

export function deleteBody(store: Store, id: string) {
  editDoc(store, (d) => {
    d.bodies = (d.bodies ?? []).filter((b) => b.id !== id);
    if (!d.bodies.length) delete d.bodies;
    for (const name of ['source', 'target'] as PortName[]) if (d.ports[name].attach?.body === id) delete d.ports[name].attach;
  });
  if (store.state.selection?.id === id) store.set({ selection: null });
}

/** P13 Port placement tools inside a Port card: attach to a face, direction by angles, move relative to a point. */
export function portPlacement(store: Store, name: PortName) {
  const doc = store.state.doc;
  const port = doc.ports[name];
  const wrap = el('details', { class: 'placement', 'data-placement': name });
  (wrap as HTMLDetailsElement).open = Boolean(port.attach);
  wrap.append(el('summary', {}, port.attach ? `물체 면에 붙음: ${attachLabel(doc, port.attach)}` : '배치 도구 (면에 붙이기 · 각도 · 상대 이동)'));
  const set = (mutate: (d: DesignDocument) => void) => editDoc(store, mutate);

  // attach to a face
  const targets: [string, string][] = [];
  if (doc.medium_block) targets.push(['substrate', 'Substrate']);
  for (const b of doc.bodies ?? []) targets.push([b.id, b.label || b.id]);
  const bodySel = el('select', { 'data-key': `${name}.attach.body` }) as HTMLSelectElement;
  bodySel.append(el('option', { value: '' }, '붙이지 않음 (자유 배치)'));
  for (const [id, label] of targets) bodySel.append(el('option', { value: id }, label));
  bodySel.value = port.attach?.body ?? '';
  const a = port.attach;
  bodySel.addEventListener('change', () => set((d) => {
    if (!bodySel.value) { delete d.ports[name].attach; return; }
    const face: Face = bodySel.value === 'substrate' ? '+z' : (name === 'source' ? '+x' : '-x');
    d.ports[name].attach = { body: bodySel.value, face, u_mm: 0, v_mm: 0, standoff_um: 0, direction: 'out' };
  }));
  wrap.append(el('div', { class: 'field' }, el('label', {}, '물체 면에 붙이기'), bodySel));
  if (!targets.length) wrap.append(el('div', { class: 'muted' }, 'Substrate를 켜거나 물체를 추가하면 그 면에 붙일 수 있습니다.'));
  if (a) {
    const faceSel = el('select', { 'data-key': `${name}.attach.face` }) as HTMLSelectElement;
    for (const f of FACES) {
      const ok = faceFrame(doc, a.body, f) !== null;
      const option = el('option', { value: f }, (a.body === 'substrate' ? SUBSTRATE_FACE_LABEL : FACE_LABEL)[f]) as HTMLOptionElement;
      if (!ok) option.disabled = true;
      faceSel.append(option);
    }
    faceSel.value = a.face;
    faceSel.addEventListener('change', () => set((d) => { d.ports[name].attach!.face = faceSel.value as Face; }));
    const dir = el('select', { 'data-key': `${name}.attach.direction` }) as HTMLSelectElement;
    dir.append(el('option', { value: 'out' }, '면에서 밖으로 (법선 방향)'), el('option', { value: 'in' }, '면 안쪽으로'));
    dir.value = a.direction;
    dir.addEventListener('change', () => set((d) => { d.ports[name].attach!.direction = dir.value as 'out' | 'in'; }));
    const frame = faceFrame(doc, a.body, a.face);
    const uLabel = frame ? axisWord(frame.u) : 'u', vLabel = frame ? axisWord(frame.v) : 'v';
    const u = quantityInput(`${name}.attach.u_mm`, a.u_mm, 'mm', (x) => { if (x !== null) set((d) => { d.ports[name].attach!.u_mm = x; }); }, { title: `면 중심에서 ${uLabel} 방향` });
    const v = quantityInput(`${name}.attach.v_mm`, a.v_mm, 'mm', (x) => { if (x !== null) set((d) => { d.ports[name].attach!.v_mm = x; }); }, { title: `면 중심에서 ${vLabel} 방향` });
    const st = quantityInput(`${name}.attach.standoff_um`, a.standoff_um, 'um', (x) => { if (x !== null) set((d) => { d.ports[name].attach!.standoff_um = x; }); }, { title: '면에서 법선 방향 거리(음수면 안쪽)' });
    wrap.append(el('div', { class: 'field' }, el('label', {}, '면'), faceSel),
      el('div', { class: 'field' }, el('label', {}, `면 중심에서 ${uLabel} · ${vLabel} [mm]`), el('div', { class: 'pair' }, u, v)),
      el('div', { class: 'field' }, el('label', {}, '면에서 떨어진 거리 [µm] (−: 안쪽)'), st),
      el('div', { class: 'field' }, el('label', {}, 'Port 방향'), dir));
    if (frame && Number.isFinite(frame.size[0])) {
      const inside = Math.abs(a.u_mm) <= frame.size[0] / 2 && Math.abs(a.v_mm) <= frame.size[1] / 2;
      wrap.append(el('div', { class: inside ? 'muted' : 'warn' }, `면 크기 ${fmt(frame.size[0], 3)} × ${fmt(frame.size[1], 3)} mm${inside ? '' : ' · Port가 면 밖에 있습니다'}`));
    }
    wrap.append(el('div', { class: 'muted' }, '붙인 Port는 물체를 옮기거나 크기를 바꾸면 함께 움직입니다. 위치를 직접 입력하거나 끌면 붙임이 풀립니다.'));
  }

  // direction by angles (azimuth in XY from +X, elevation from the XY plane)
  const d = unitv(port.direction);
  const az = Math.atan2(d[1], d[0]) * 180 / Math.PI;
  const elv = Math.asin(Math.max(-1, Math.min(1, d[2]))) * 180 / Math.PI;
  const setAngles = (azDeg: number, elDeg: number) => set((doc2) => {
    const p = doc2.ports[name];
    const a2 = azDeg * Math.PI / 180, e2 = elDeg * Math.PI / 180;
    const nd: Vec3 = [Math.cos(e2) * Math.cos(a2), Math.cos(e2) * Math.sin(a2), Math.sin(e2)].map((c) => (Math.abs(c) < 1e-12 ? 0 : +c.toPrecision(12))) as Vec3;
    let s = sub(p.sagittal_axis, mul(nd, dot(p.sagittal_axis, nd)));
    if (len(s) < 1e-6) s = Math.abs(nd[2]) < 0.9 ? [-nd[1], nd[0], 0] : [1, 0, 0];
    s = unitv(sub(s, mul(nd, dot(s, nd))));
    p.direction = nd;
    p.sagittal_axis = s.map((c) => (Math.abs(c) < 1e-12 ? 0 : +c.toPrecision(12))) as Vec3;
    delete p.attach;
    p.evidence.placement = { provenance: 'assumed', source: 'User placement (direction angles)' };
  });
  const azIn = quantityInput(`${name}.angle.azimuth`, +az.toFixed(4), 'deg', (x) => { if (x !== null) setAngles(x, elv); }, { title: 'XY 평면에서 +X 기준 방위각' });
  const elIn = quantityInput(`${name}.angle.elevation`, +elv.toFixed(4), 'deg', (x) => { if (x !== null) setAngles(az, x); }, { title: 'XY 평면에서 위(+Z)로 기운 각' });
  wrap.append(el('div', { class: 'field' }, el('label', {}, '방향 각도: 방위각 · 고도각 [°]'), el('div', { class: 'pair' }, azIn, elIn)));

  // move relative to a reference point
  const refs = namedPoints(doc, []).filter((p) => p.id !== name);
  const ref = el('select', { 'data-key': `${name}.relative.ref` }) as HTMLSelectElement;
  for (const p of refs) ref.append(el('option', { value: p.id }, p.label));
  const offsets: Vec3 = [0, 0, 0];
  const at = refs[0]?.at ?? [0, 0, 0];
  const cur = sub(port.position_mm, at);
  cur.forEach((c, i) => { offsets[i] = +c.toFixed(6); });
  const offIn = offsets.map((c, i) => quantityInput(`${name}.relative.${i}`, c, 'mm', () => undefined, { title: 'XYZ'[i] }));
  const updateOffsets = () => {
    const base = refs.find((p) => p.id === ref.value)?.at ?? [0, 0, 0];
    const now = sub(store.state.doc.ports[name].position_mm, base);
    offIn.forEach((input, i) => { input.value = String(+now[i].toFixed(6)); });
  };
  ref.addEventListener('change', updateOffsets);
  const apply = el('button', { class: 'small', 'data-action': `${name}-relative-apply` }, '적용');
  apply.addEventListener('click', () => {
    const base = refs.find((p) => p.id === ref.value)?.at ?? [0, 0, 0];
    const off = offIn.map((input) => Number(input.value.replace(/[^\d.eE+-]/g, ''))) as Vec3;
    if (!off.every(Number.isFinite)) return;
    set((doc2) => {
      doc2.ports[name].position_mm = add(base, off).map((c) => +c.toPrecision(12)) as Vec3;
      delete doc2.ports[name].attach;
      doc2.ports[name].evidence.placement = { provenance: 'assumed', source: `User placement (relative to ${ref.value})` };
    });
  });
  wrap.append(el('div', { class: 'field' }, el('label', {}, '기준점에서의 위치 [mm]'), ref), el('div', { class: 'triple' }, ...offIn), el('div', { class: 'row-buttons' }, apply));
  return wrap;
}

function axisWord(v: Vec3) {
  const k = v.findIndex((c) => Math.abs(c) > 0.99);
  return k >= 0 ? `${v[k] > 0 ? '+' : '−'}${'XYZ'[k]}` : 'u';
}

function attachLabel(doc: DesignDocument, a: PortAttach) {
  const body = a.body === 'substrate' ? 'Substrate' : (doc.bodies ?? []).find((b) => b.id === a.body)?.label ?? a.body;
  return `${body} ${(a.body === 'substrate' ? SUBSTRATE_FACE_LABEL : FACE_LABEL)[a.face]}`;
}

/** P13 placement check and summary (live). */
export function placementCard(store: Store) {
  const { doc, preview } = store.state;
  const issues = placementIssues(doc);
  const s = placementSummary(doc);
  const card = el('section', { class: 'card', 'data-card': 'placement', 'data-step': '2' }, el('h3', {}, '배치 점검'));
  const list = el('ul', { class: 'issues-list' });
  for (const i of issues) {
    const li = el('li', { class: i.level, 'data-placement-issue': i.level }, i.text);
    li.addEventListener('click', () => {
      const id = i.ids.find((x) => x !== 'source' && x !== 'target');
      if (id && id !== 'substrate') store.set({ selection: { kind: 'body', id } });
    });
    list.append(li);
  }
  const guards = (preview?.ports?.ports ?? []).filter((p) => p.divergence_guard.status === 'Fail');
  for (const g of guards) list.append(el('li', { class: 'warn' }, `${g.name === 'source' ? 'Source' : 'Target'} 발산각 ${fmt(g.divergence_guard.max_divergence_rad, 3)} rad > ${g.divergence_guard.limit_rad}: 반사면만으로는 근축 설계가 어렵습니다(Lens Family·근접 Lens 검토)`));
  if (!list.children.length) list.append(el('li', { class: 'ok' }, '막힘·겹침 없음'));
  card.append(list);
  const t = el('table', { class: 'grid-table compact' });
  const row = (k: string, v: string) => t.append(el('tr', {}, el('th', {}, k), el('td', {}, v)));
  row('Port 사이 거리', `${fmt(s.distance, 4)} mm (Δ ${s.delta.map((c) => fmt(c, 3)).join(', ')})`);
  row('필요한 꺾임', `${fmt(s.deviation, 2)}° (Source 방향 → Target 방향)`);
  row('Source 축 기준', `앞 ${fmt(s.along, 4)} mm · 옆 ${fmt(s.lateral, 4)} mm`);
  if (s.crossing) row('Source 축이 Substrate 상면을 지나는 점', s.crossing.map((c) => fmt(c, 4)).join(', ') + ' mm');
  card.append(t, el('div', { class: 'muted' }, '설계 전 빠른 점검입니다. 실제 광경로의 Keep-out 검사는 설계에서 다시 합니다.'));
  return card;
}

/** P13 measuring tool: distance and angle between two named points. */
export function measureCard(store: Store) {
  const { doc, measure } = store.state;
  const cand = store.selectedCandidate;
  const elements = [...(cand?.scene.mirrors ?? []).map((m) => ({ id: m.id, at: m.vertex_mm })),
    ...(cand?.scene.lenses ?? []).map((l) => ({ id: l.id, at: l.curved_vertex_mm }))];
  const points = namedPoints(doc, elements);
  const card = el('section', { class: 'card', 'data-card': 'measure', 'data-step': '2' }, el('h3', {}, '측정'));
  const pick = (key: 'a' | 'b', value: string) => {
    const s = el('select', { 'data-key': `measure.${key}` }) as HTMLSelectElement;
    for (const p of points) s.append(el('option', { value: p.id }, p.label));
    s.value = points.some((p) => p.id === value) ? value : points[key === 'a' ? 0 : 1]?.id ?? '';
    s.addEventListener('change', () => store.set({ measure: { a: key === 'a' ? s.value : sa.value, b: key === 'b' ? s.value : sb.value } }));
    return s;
  };
  const sa = pick('a', measure?.a ?? 'source');
  const sb = pick('b', measure?.b ?? 'target');
  card.append(el('div', { class: 'pair' }, sa, sb));
  const A = points.find((p) => p.id === sa.value), B = points.find((p) => p.id === sb.value);
  if (A && B) {
    const d = sub(B.at, A.at);
    const lines = [`거리 ${fmt(len(d), 5)} mm`, `ΔX ${fmt(d[0], 4)} · ΔY ${fmt(d[1], 4)} · ΔZ ${fmt(d[2], 4)} mm`];
    if (A.dir && B.dir) lines.push(`방향 사이 각 ${fmt(Math.acos(Math.max(-1, Math.min(1, dot(unitv(A.dir), unitv(B.dir))))) * 180 / Math.PI, 3)}°`);
    if (A.dir) lines.push(`${A.label} 방향으로 ${fmt(dot(d, unitv(A.dir)), 4)} mm`);
    card.append(el('div', { 'data-measure': '' }, ...lines.map((x) => el('div', {}, x))));
    const show = el('label', { class: 'check' });
    const box = el('input', { type: 'checkbox', 'data-key': 'measure.show' }) as HTMLInputElement;
    box.checked = Boolean(measure);
    box.addEventListener('change', () => store.set({ measure: box.checked ? { a: sa.value, b: sb.value } : null }));
    show.append(box, ' 3D·2D에 측정선 표시');
    card.append(show);
  }
  return card;
}

/** Where the measuring line is drawn (null when off). */
export function measureLine(store: Store): [Vec3, Vec3, string] | null {
  const m = store.state.measure;
  if (!m) return null;
  const cand = store.selectedCandidate;
  const elements = [...(cand?.scene.mirrors ?? []).map((x) => ({ id: x.id, at: x.vertex_mm })),
    ...(cand?.scene.lenses ?? []).map((l) => ({ id: l.id, at: l.curved_vertex_mm }))];
  const points = namedPoints(store.state.doc, elements);
  const A = points.find((p) => p.id === m.a), B = points.find((p) => p.id === m.b);
  return A && B ? [A.at, B.at, `${fmt(len(sub(B.at, A.at)), 4)} mm`] : null;
}
