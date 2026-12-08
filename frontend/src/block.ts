import { blockAxes } from './bodies';
import { deleteUserMaterial, evaluate, material, materialNote, materialOptions, saveUserMaterial, userMaterials } from './matlib';
import { clone, type Store } from './state';
import type { DesignDocument, Medium, MediumBlock, PortName, Provenance, Vec3 } from './types';
import { depthMm, silicaIndex } from './media';
import { quantityInput } from './units';
import { AXES, PROVENANCE_LABEL, axisName, el } from './util';

function defaultBlock(doc: DesignDocument): MediumBlock {
  const zs = [doc.ports.source.position_mm[2], doc.ports.target.position_mm[2]];
  const top = Math.max(...zs);
  return {
    label: 'Fused silica (기본값, 교체 필요)', index: silicaIndex(doc.wavelength_nm),
    surface_point_mm: [0, 0, +(top - 0.1).toFixed(3)], surface_normal: [0, 0, 1], thickness_mm: 1.1,
    index_source: { provenance: 'assumed', source: `Fused silica Sellmeier (Malitson 1965) at ${doc.wavelength_nm} nm; default, replace with the actual glass` },
  };
}

/** P13: the Substrate (Glass medium) as a body: material, lateral size, thickness, position, and the Lens substrate. */
export function glassCard(store: Store) {
  const doc = store.state.doc;
  const block = doc.medium_block ?? null;
  const edit = (mutate: (d: DesignDocument) => void) => {
    const next = clone(doc);
    mutate(next);
    store.set({ doc: next });
  };
  const card = el('section', { class: 'card', 'data-card': 'glass', 'data-step': '1' }, el('h3', {}, 'Substrate · Glass 매질'));
  const toggle = el('input', { type: 'checkbox', 'data-key': 'glass.enabled' }) as HTMLInputElement;
  toggle.checked = Boolean(block);
  toggle.addEventListener('change', () => edit((d) => { d.medium_block = toggle.checked ? defaultBlock(d) : null; if (!toggle.checked) delete d.medium_block; }));
  card.append(el('label', { class: 'check', title: '평면 상면을 가진 Substrate 하나. 반사면은 Port가 있는 매질 쪽에 둡니다.' }, toggle, ' Substrate 사용 (평면 상면 + 굴절률)'));
  if (!block) {
    card.append(el('div', { class: 'muted' }, 'Substrate 안에서는 발산각이 1/n로 줄어듭니다. 수직 Fiber → 상면 → 내부 반사면 → 매립 도파로 경로를 계산합니다.'));
    return card;
  }
  const setBlock = (mutate: (b: MediumBlock) => void, provenanceTouched = false) => edit((d) => {
    mutate(d.medium_block!);
    if (provenanceTouched) {
      d.medium_block!.index_source = { provenance: 'assumed', source: 'User-entered glass index' };
      delete d.medium_block!.material;
    }
  });

  // material (library or user material); the index follows the wavelength
  const mat = el('select', { 'data-key': 'glass.material' }) as HTMLSelectElement;
  materialOptions(mat, block.material ?? null, '직접 입력 (굴절률만)');
  mat.addEventListener('change', () => edit((d) => {
    const b = d.medium_block!;
    if (!mat.value) { delete b.material; return; }
    const m = material(mat.value)!;
    b.material = m.id;
    b.label = m.label;
    b.index = +evaluate(m, d.wavelength_nm).n.toFixed(6);
    b.index_source = { provenance: m.user ? 'supplied' : 'measured', source: `${m.label}: ${m.source}` };
  }));
  card.append(el('div', { class: 'field' }, el('label', {}, '재질'), mat));
  const m = material(block.material);
  if (m) card.append(el('div', { class: `muted${evaluate(m, doc.wavelength_nm).extrapolated ? ' warn' : ''}`, 'data-material-note': '' }, materialNote(m, doc.wavelength_nm)));

  const label = el('input', { type: 'text', 'data-key': 'glass.label' }) as HTMLInputElement;
  label.value = block.label ?? '';
  label.addEventListener('change', () => setBlock((b) => { b.label = label.value; }));
  card.append(el('div', { class: 'field' }, el('label', {}, '이름'), label));
  const index = quantityInput('glass.index', block.index, '', (v) => { if (v !== null) setBlock((b) => { b.index = v; }, true); });
  card.append(el('div', { class: 'field' }, el('label', {}, `굴절률 n (외부 ${doc.ambient_index}보다 커야 함)`), index));
  const prov = el('select', { 'data-key': 'glass.provenance' }) as HTMLSelectElement;
  for (const key of ['measured', 'supplied', 'simulated', 'assumed', 'synthetic'] as Provenance[]) prov.append(el('option', { value: key }, PROVENANCE_LABEL[key]));
  prov.value = block.index_source?.provenance ?? 'assumed';
  const src = el('input', { type: 'text', 'data-key': 'glass.index_source' }) as HTMLInputElement;
  src.value = block.index_source?.source ?? '';
  const commitSource = () => setBlock((b) => { b.index_source = { provenance: prov.value as Provenance, source: src.value || 'User-entered glass index' }; });
  prov.addEventListener('change', commitSource);
  src.addEventListener('change', commitSource);
  card.append(el('div', { class: 'field' }, el('label', {}, '굴절률 근거'), el('div', { class: 'pair' }, prov, src)));

  // keep the typed index as a user material (this browser only)
  const keep = el('button', { class: 'small', 'data-action': 'save-user-material', title: '이 이름과 굴절률을 이 PC의 "내 재질"로 저장합니다(저장소에는 올라가지 않음)' }, '내 재질로 저장');
  keep.addEventListener('click', () => {
    const name = (block.label || '내 재질').trim();
    const saved = saveUserMaterial(name, block.index, block.index_source?.source ?? '');
    edit((d) => { d.medium_block!.material = saved.id; });
  });
  const mine = userMaterials();
  const row = el('div', { class: 'row-buttons' }, keep);
  if (block.material?.startsWith('user:')) {
    const drop = el('button', { class: 'small' }, '이 내 재질 삭제');
    drop.addEventListener('click', () => { deleteUserMaterial(block.material!); edit((d) => { delete d.medium_block!.material; }); });
    row.append(drop);
  }
  card.append(row);
  if (mine.length) card.append(el('div', { class: 'muted' }, `내 재질 ${mine.length}개(이 브라우저에만 저장)`));

  // position and orientation
  const point = block.surface_point_mm.map((v, i) => quantityInput(`glass.surface_point.${i}`, v, 'mm', (x) => {
    if (x === null) return;
    setBlock((b) => { b.surface_point_mm = b.surface_point_mm.map((c, j) => (j === i ? x : c)) as Vec3; });
  }, { title: 'XYZ'[i] }));
  card.append(el('div', { class: 'field' }, el('label', {}, '상면 중심 XYZ [mm]'), el('div', { class: 'triple' }, ...point)));
  const normal = el('select', { 'data-key': 'glass.normal' }) as HTMLSelectElement;
  for (const name of Object.keys(AXES)) normal.append(el('option', { value: name }, name));
  normal.value = axisName(block.surface_normal) ?? '+Z';
  normal.addEventListener('change', () => setBlock((b) => { b.surface_normal = AXES[normal.value]; }));
  card.append(el('div', { class: 'field' }, el('label', {}, '상면 법선 (Substrate 밖을 향함)'), normal));

  // size: lateral (optional) and thickness
  const [u, v] = blockAxes(block.surface_normal);
  const axisName2 = (a: Vec3) => (['X', 'Y', 'Z'][a.findIndex((c) => Math.abs(c) > 0.5)] ?? 'u');
  const sizeOn = el('input', { type: 'checkbox', 'data-key': 'glass.size_on' }) as HTMLInputElement;
  sizeOn.checked = Boolean(block.size_mm);
  sizeOn.addEventListener('change', () => setBlock((b) => { if (sizeOn.checked) b.size_mm = [5, 5]; else delete b.size_mm; }));
  card.append(el('label', { class: 'check', title: '켜면 Substrate 옆면이 생깁니다. 설계 후보가 옆면 밖으로 나가면 표시하고, 같은 Family의 다른 후보를 고릅니다.' },
    sizeOn, ' 가로·세로 크기 지정 (끄면 옆으로 무한)'));
  if (block.size_mm) {
    const w = quantityInput('glass.size_mm.0', block.size_mm[0], 'mm', (x) => { if (x && x > 0) setBlock((b) => { b.size_mm = [x, b.size_mm![1]]; }); });
    const h = quantityInput('glass.size_mm.1', block.size_mm[1], 'mm', (x) => { if (x && x > 0) setBlock((b) => { b.size_mm = [b.size_mm![0], x]; }); });
    card.append(el('div', { class: 'field' }, el('label', {}, `크기 ${axisName2(u)} × ${axisName2(v)} [mm] (상면 중심 기준)`), el('div', { class: 'pair' }, w, h)));
  }
  const thickness = quantityInput('glass.thickness_mm', block.thickness_mm ?? null, 'mm', (x) => {
    if (x === null || x > 0) setBlock((b) => { b.thickness_mm = x; });
  }, { allowEmpty: true });
  card.append(el('div', { class: 'field' }, el('label', {}, '두께 [mm] (비우면 바닥 없음)'), thickness));

  // P7a lens substrate: the lens bodies stay inside this Substrate
  const link = el('input', { type: 'checkbox', 'data-key': 'glass.lens_substrate' }) as HTMLInputElement;
  const sub = doc.constraints?.substrate;
  const n = block.surface_normal;
  const top = block.surface_point_mm.reduce((s, c, i) => s + c * n[i], 0);
  link.checked = Boolean(sub && Math.abs(sub.top_mm - top) < 1e-9 && sub.thickness_mm === (block.thickness_mm ?? sub.thickness_mm));
  link.addEventListener('change', () => edit((d) => {
    d.constraints = { ...(d.constraints ?? {}) } as NonNullable<DesignDocument['constraints']>;
    if (link.checked) d.constraints.substrate = { normal: n, top_mm: +top.toFixed(6), thickness_mm: block.thickness_mm ?? 1.0 };
    else delete d.constraints.substrate;
  }));
  card.append(el('label', { class: 'check', title: '근접 Lens 몸체가 이 Substrate 안(상면~두께)에 있어야 한다는 P7a 제약으로 씁니다' }, link, ' 근접 Lens 기판 제약도 이 Substrate로'));

  const media = el('div', { class: 'media' });
  for (const name of ['source', 'target'] as PortName[]) {
    const medium: Medium = doc.ports[name].medium ?? 'ambient';
    const d = depthMm(block, doc.ports[name].position_mm);
    media.append(el('div', { class: 'chip', 'data-medium': `${name}:${medium}` },
      `${name === 'source' ? 'Source' : 'Target'}: ${medium === 'block' ? `Substrate 안 (깊이 ${d.toFixed(3)} mm)` : `외부 (상면 위 ${(-d).toFixed(3)} mm)`}`));
  }
  card.append(media, el('div', { class: 'muted' },
    'Port의 매질은 위치로 정해집니다. 외부 Port는 상면에서 굴절한 등가 Port로 바꿔 Substrate 안에서 Relay를 풉니다. '
    + '반사면은 Substrate 안(한쪽 Port가 안일 때)이나 밖(둘 다 외부일 때)에만 둡니다. Fresnel 투과는 손실 예산(P9)에서 다룹니다.'));
  return card;
}
