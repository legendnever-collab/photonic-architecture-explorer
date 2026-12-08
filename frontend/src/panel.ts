import { glassCard } from './block';
import { constraintsCard } from './constraints';
import { prefs, setPrefs } from './persist';
import { bodiesCard, measureCard, outlinerCard, placementCard, portPlacement } from './scenecards';
import { quantityInput, type Unit } from './units';
import { clone, type Store } from './state';
import type { DesignDocument, PortName, PortScene, PortSpec, Preset, Vec3 } from './types';
import { AXES, PROVENANCE_LABEL, axisName, dot, el, fmt, norm } from './util';

const PORT_TITLE: Record<PortName, string> = { source: 'Source Port', target: 'Target Port' };
const PORT_HINT: Record<PortName, string> = {
  source: 'direction = 빛이 나가는 방향',
  target: 'direction = 도착하는 빛의 진행 방향',
};

/** Left panel: every Port quantity, its provenance and the per-Port guard from /api/preview. */
export class InputPanel {
  private note = '';

  constructor(private root: HTMLElement, private store: Store) {
    store.subscribe((_, changed) => {
      if (changed.has('doc') || changed.has('preview') || changed.has('presets') || changed.has('activePort') || changed.has('selection')
        || changed.has('hidden') || changed.has('locked') || changed.has('measure') || changed.has('result') || changed.has('selected')) this.render();
    });
  }

  private edit(mutate: (doc: DesignDocument) => void) {
    const doc = clone(this.store.state.doc);
    mutate(doc);
    this.store.set({ doc });
  }

  private editPort(name: PortName, mutate: (port: PortSpec) => void) {
    this.edit((doc) => mutate(doc.ports[name]));
  }

  render() {
    const active = document.activeElement as HTMLElement | null;
    const focusKey = active?.dataset?.key ?? null;
    const scroll = this.root.scrollTop;
    const { doc, preview } = this.store.state;
    if (!doc) return;
    this.root.replaceChildren();
    if (!prefs().guideDismissed) this.root.append(this.guide());
    this.root.append(this.steps());
    const issues = preview?.status === 'Invalid' ? preview.issues ?? [] : [];
    const common = el('section', { class: 'card', 'data-step': '1' }, el('h3', {}, '공통'));
    common.append(
      this.number('wavelength_nm', '파장 [nm]', doc.wavelength_nm, (v) => this.edit((d) => { d.wavelength_nm = v; }), 1),
      this.number('ambient_index', '외부 매질 굴절률 n', doc.ambient_index, (v) => this.edit((d) => { d.ambient_index = v; }), 0.0001),
    );
    if (issues.length) this.root.append(this.issuesCard(issues));
    if (this.note) this.root.append(el('div', { class: 'note' }, this.note));
    this.root.append(el('h2', { class: 'step-title', 'data-step-title': '1' }, '① 물체·재질'), common, outlinerCard(this.store),
      glassCard(this.store), bodiesCard(this.store));
    this.root.append(el('h2', { class: 'step-title', 'data-step-title': '2' }, '② Port'));
    for (const name of ['source', 'target'] as PortName[]) {
      const scene = preview?.ports?.ports.find((p) => p.name === name) ?? null;
      this.root.append(this.port(name, doc.ports[name], scene));
    }
    this.root.append(placementCard(this.store), measureCard(this.store));
    this.root.append(el('h2', { class: 'step-title', 'data-step-title': '3' }, '③ 제약·설정'), constraintsCard(this.store, () => {}));
    if (focusKey) (this.root.querySelector(`[data-key="${focusKey}"]`) as HTMLElement | null)?.focus();
    this.root.scrollTop = scroll;
  }

  /** P13 first-run guide (a banner, not a modal; it never blocks the page). */
  private guide() {
    const close = el('button', { class: 'small', 'data-action': 'guide-close' }, '닫기');
    close.addEventListener('click', () => { setPrefs({ guideDismissed: true }); this.render(); });
    return el('section', { class: 'card guide', 'data-card': 'guide' },
      el('div', { class: 'card-head' }, el('h3', {}, '처음 쓰는 순서'), close),
      el('ol', {},
        el('li', {}, '① Substrate 재질·크기와 물체(PIC chip, FAU 등)를 놓습니다. 3D에서 선택해 끌거나 숫자로 입력합니다.'),
        el('li', {}, '② Source·Target Port를 Preset으로 고르고, "배치 도구"로 물체 면에 붙이거나 끌어서 놓습니다.'),
        el('li', {}, '③ 필요하면 공간 제약·Lens·손실 설정을 바꿉니다(고급 모드).'),
        el('li', {}, '④ Design(Ctrl+Enter)을 누릅니다. 진행률이 보이고 취소할 수 있습니다.'),
        el('li', {}, '⑤ 오른쪽에서 후보를 고르고, 요소를 옮겨 다시 평가하거나 다른 후보와 비교합니다.')),
      el('div', { class: 'muted' }, '단축키: Ctrl+Z 되돌리기 · Ctrl+Y 다시 하기 · W 이동/E 회전 · Delete 물체 삭제 · Ctrl+D 복제 · F 화면 맞춤 · ? 도움말'));
  }

  /** P13 step bar: jumps to each step; a step with a problem is marked. */
  private steps() {
    const { doc, preview } = this.store.state;
    const portFail = (preview?.ports?.ports ?? []).some((p) => p.divergence_guard.status === 'Fail');
    const invalid = preview?.status === 'Invalid';
    const designed = Boolean(this.store.currentResult);
    const items: [string, string, string][] = [
      ['1', '① 물체·재질', invalid && (preview?.issues ?? []).some((i) => /medium_block|bodies/.test(i.path)) ? 'bad' : doc.medium_block || doc.bodies?.length ? 'ok' : ''],
      ['2', '② Port', invalid && (preview?.issues ?? []).some((i) => i.path.startsWith('ports')) ? 'bad' : portFail ? 'warn' : 'ok'],
      ['3', '③ 제약', invalid && (preview?.issues ?? []).some((i) => /constraints|array|lens_design|losses|tolerances/.test(i.path)) ? 'bad' : ''],
      ['4', '④ 설계', designed ? 'ok' : ''],
      ['5', '⑤ 결과', designed ? 'ok' : ''],
    ];
    const bar = el('nav', { class: 'steps', 'data-steps': '' });
    for (const [id, label, state] of items) {
      const b = el('button', { class: `step ${state}`, 'data-step-button': id }, label);
      b.addEventListener('click', () => {
        if (id === '4') return (document.getElementById('design') as HTMLButtonElement | null)?.focus();
        if (id === '5') return document.querySelector('aside.right')?.scrollTo({ top: 0, behavior: 'smooth' });
        this.root.querySelector(`[data-step-title="${id}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
      bar.append(b);
    }
    return bar;
  }

  /** P13: input errors in words, each linked to its field. */
  private issuesCard(issues: { path: string; message: string }[]) {
    const card = el('section', { class: 'card issues', 'data-card': 'issues' }, el('h3', {}, `입력 오류 ${issues.length}개 (누르면 해당 칸으로)`));
    for (const i of issues) {
      const key = this.issueKey(i.path);
      const row = el('div', { class: 'issue', title: i.path, 'data-issue-path': i.path }, `${this.issueName(i.path, key)}: ${i.message}`);
      row.addEventListener('click', () => {
        const target = key ? (this.root.querySelector(`[data-key="${key}"]`) ?? this.root.querySelector(`[data-key^="${key}"]`)) as HTMLElement | null : null;
        if (!target) return;
        target.closest('details')?.setAttribute('open', '');
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        target.focus();
        target.classList.add('flash');
        window.setTimeout(() => target.classList.remove('flash'), 1500);
      });
      card.append(row);
    }
    return card;
  }

  private issueKey(path: string): string | null {
    const m = path.match(/^ports\.(source|target)\.([a-z_]+)/);
    if (m) {
      const [, port, field] = m;
      const map: Record<string, string> = { position_mm: 'position_mm.0', medium: 'position_mm.0', direction: 'direction', sagittal_axis: 'sagittal_axis',
        mfd_um: 'mfd_t', wavefront_curvature_per_m: 'curv_t', attach: 'attach.body' };
      return `${port}.${map[field] ?? field}`;
    }
    if (path === 'wavelength_nm' || path === 'ambient_index') return path;
    const b = path.match(/^medium_block\.?([a-z_]*)/);
    if (b) return ({ index: 'glass.index', size_mm: 'glass.size_mm.0', thickness_mm: 'glass.thickness_mm', surface_point_mm: 'glass.surface_point.0',
      surface_normal: 'glass.normal', index_source: 'glass.index_source' } as Record<string, string>)[b[1]] ?? 'glass.enabled';
    const body = path.match(/^bodies\[(\d+)\]\.?([a-z_]*)/);
    if (body) {
      const id = this.store.state.doc.bodies?.[Number(body[1])]?.id;
      if (!id) return null;
      return `body.${id}.${({ center_mm: 'center.0', size_mm: 'size.0' } as Record<string, string>)[body[2]] ?? body[2] ?? 'label'}`;
    }
    const top = path.split(/[.[]/)[0];
    return ['constraints', 'array', 'lens_design', 'losses', 'tolerances'].includes(top) ? path.replace(/\[(\d+)\]/g, '.$1') : null;
  }

  private issueName(path: string, key: string | null): string {
    const input = key ? this.root.querySelector(`[data-key="${key}"]`) ?? this.root.querySelector(`[data-key^="${key}"]`) : null;
    const label = input?.closest('.field')?.querySelector('label')?.textContent;
    const where = path.startsWith('ports.source') ? 'Source ' : path.startsWith('ports.target') ? 'Target ' : '';
    return label ? `${where}${label}` : path;
  }

  private port(name: PortName, port: PortSpec, scene: PortScene | null) {
    const { presets, activePort, doc } = this.store.state;
    const card = el('section', { class: `card port${activePort === name ? ' active' : ''}`, 'data-port': name, 'data-step': '2' });
    const pick = el('button', { class: 'small', title: '3D 화면에서 이 Port를 끌어 옮깁니다' }, activePort === name ? '이동 중' : '3D에서 이동');
    pick.addEventListener('click', () => this.store.set({ activePort: activePort === name ? null : name }));
    card.append(el('div', { class: 'card-head' }, el('h3', {}, PORT_TITLE[name]), pick));

    // Preset
    const select = el('select', { 'data-key': `${name}.preset` }) as HTMLSelectElement;
    select.append(el('option', { value: '' }, '직접 입력'));
    for (const p of presets) select.append(el('option', { value: p.id }, `${p.label} · ${p.wavelength_nm} nm`));
    select.value = port.preset ?? '';
    select.addEventListener('change', () => {
      const preset = presets.find((p) => p.id === select.value);
      if (preset) this.applyPreset(name, preset, 'vertical');
      else this.editPort(name, (p) => { p.preset = null; });
    });
    card.append(this.row('Preset', select));
    const preset = presets.find((p) => p.id === port.preset);
    if (preset && Math.abs(preset.wavelength_nm - doc.wavelength_nm) > 0.5) {
      card.append(el('div', { class: 'warn' }, `Preset 파장 ${preset.wavelength_nm} nm ≠ 문서 파장 ${doc.wavelength_nm} nm`));
    }

    card.append(this.vector(`${name}.position_mm`, 'Position [mm]', port.position_mm,
      (v) => this.editPort(name, (p) => { p.position_mm = v; delete p.attach; p.evidence.placement = { provenance: 'assumed', source: 'User placement' }; }), 0.01));
    card.append(portPlacement(this.store, name));
    card.append(this.axisChoice(name, 'direction', `Direction (${PORT_HINT[name]})`, port.direction, null));
    card.append(this.axisChoice(name, 'sagittal_axis', 'Sagittal 축 s (t = s × d)', port.sagittal_axis, port.direction));

    const mfd = el('div', { class: 'pair' },
      this.number(`${name}.mfd_t`, 'MFD t [µm]', port.mfd_um[0], (v) => this.editMode(name, 0, v), 0.1),
      this.number(`${name}.mfd_s`, 'MFD s [µm]', port.mfd_um[1], (v) => this.editMode(name, 1, v), 0.1));
    const curvature = el('div', { class: 'pair' },
      this.number(`${name}.curv_t`, '1/R t [1/m]', port.wavefront_curvature_per_m[0], (v) => this.editPhase(name, 0, v), 1),
      this.number(`${name}.curv_s`, '1/R s [1/m]', port.wavefront_curvature_per_m[1], (v) => this.editPhase(name, 1, v), 1));
    card.append(mfd, curvature);
    if (preset) {
      const map = el('select', { 'data-key': `${name}.taxis` }) as HTMLSelectElement;
      map.append(el('option', { value: 'vertical' }, 't = vertical (기판 수직)'), el('option', { value: 'lateral' }, 't = lateral (기판 면내)'));
      map.value = Math.abs(port.mfd_um[0] - preset.mfd_vertical_um) < 1e-9 ? 'vertical' : 'lateral';
      map.addEventListener('change', () => this.applyPreset(name, preset, map.value as 'vertical' | 'lateral'));
      card.append(this.row('문헌 축 대응', map));
    }

    const chips = el('div', { class: 'chips' });
    for (const key of ['placement', 'mode', 'phase'] as const) {
      const ev = port.evidence[key];
      const label = { placement: '배치', mode: 'Mode', phase: 'Phase' }[key];
      chips.append(el('span', { class: `chip prov-${ev?.provenance ?? 'assumed'}`, title: ev?.source ?? '사용자 입력' },
        `${label}: ${PROVENANCE_LABEL[ev?.provenance ?? 'assumed']}`));
    }
    card.append(chips);
    if (scene) card.append(this.guard(scene));
    return card;
  }

  private guard(scene: PortScene) {
    const g = scene.divergence_guard;
    const pass = g.status === 'Pass';
    return el('div', { class: `guard ${pass ? 'pass' : 'fail'}`, 'data-guard': scene.name },
      el('strong', {}, `발산각 Guard ${pass ? 'Pass' : 'Fail'}`),
      ` · ${fmt(g.max_divergence_rad, 3)} / ${g.limit_rad} rad · 통과 최소 MFD ${fmt(g.min_waist_mfd_um, 2)} µm`,
      el('div', { class: 'muted' }, `Waist ${scene.mode.map((m) => fmt(2 * m.waist_radius_um, 2)).join(' × ')} µm · Rayleigh ${scene.mode.map((m) => fmt(m.rayleigh_range_mm, 3)).join(' / ')} mm`));
  }

  private applyPreset(name: PortName, preset: Preset, tIs: 'vertical' | 'lateral') {
    this.editPort(name, (p) => {
      p.preset = preset.id;
      p.label = preset.label;
      p.mfd_um = tIs === 'vertical' ? [preset.mfd_vertical_um, preset.mfd_lateral_um] : [preset.mfd_lateral_um, preset.mfd_vertical_um];
      p.wavefront_curvature_per_m = [0, 0];
      p.evidence.mode = { provenance: preset.mode_provenance, source: `${preset.source} · t=${tIs} axis (${preset.axis_note})` };
      p.evidence.phase = { provenance: preset.mode_provenance === 'synthetic' ? 'synthetic' : 'assumed', source: preset.phase_note };
    });
  }

  private editMode(name: PortName, index: 0 | 1, value: number) {
    this.editPort(name, (p) => {
      p.mfd_um[index] = value;
      p.preset = null;
      p.evidence.mode = { provenance: 'assumed', source: `User-edited MFD${p.label ? ` (started from ${p.label})` : ''}` };
    });
  }

  private editPhase(name: PortName, index: 0 | 1, value: number) {
    this.editPort(name, (p) => {
      p.wavefront_curvature_per_m[index] = value;
      p.evidence.phase = { provenance: 'assumed', source: 'User-edited wavefront curvature' };
    });
  }

  private axisChoice(name: PortName, key: 'direction' | 'sagittal_axis', label: string, value: Vec3, perpendicularTo: Vec3 | null) {
    const wrap = el('div', { class: 'field' }, el('label', {}, label));
    const select = el('select', { 'data-key': `${name}.${key}` }) as HTMLSelectElement;
    for (const [axis, v] of Object.entries(AXES)) {
      if (perpendicularTo && Math.abs(dot(v, perpendicularTo)) > 1e-12) continue;
      select.append(el('option', { value: axis }, axis));
    }
    select.append(el('option', { value: 'custom' }, '직접 입력 (벡터)'));
    const current = axisName(value);
    select.value = current && select.querySelector(`option[value="${current}"]`) ? current : 'custom';
    select.addEventListener('change', () => {
      if (select.value === 'custom') return this.render();
      const axis = AXES[select.value];
      this.note = '';
      this.editPort(name, (p) => {
        p[key] = [...axis] as Vec3;
        p.evidence.placement = { provenance: 'assumed', source: 'User placement' };
        if (key === 'direction' && Math.abs(dot(p.sagittal_axis, axis)) > 1e-12) {
          const replacement = Object.entries(AXES).find(([, v]) => Math.abs(dot(v, axis)) < 1e-12)!;
          p.sagittal_axis = [...replacement[1]] as Vec3;
          this.note = `${PORT_TITLE[name]}: direction과 수직이 되도록 Sagittal 축을 ${replacement[0]}로 바꿨습니다.`;
        }
      });
    });
    wrap.append(select);
    if (select.value === 'custom') {
      wrap.append(this.vector(`${name}.${key}.custom`, '', value, (v) => this.editPort(name, (p) => { p[key] = v; }), 0.001));
      const n = norm(value);
      const normalize = el('button', { class: 'small', title: '엔진은 자동 정규화하지 않습니다. 버튼을 누르면 입력값을 단위 벡터로 바꿉니다.' }, `정규화 (|v| = ${fmt(n, 6)})`);
      normalize.addEventListener('click', () => this.editPort(name, (p) => { p[key] = value.map((c) => c / n) as Vec3; }));
      wrap.append(normalize);
    }
    return wrap;
  }

  private number(key: string, label: string, value: number, commit: (v: number) => void, _step: number) {
    const unit: Unit = /\[nm\]/.test(label) ? 'nm' : /\[µm\]/.test(label) ? 'um' : /\[mm\]/.test(label) ? 'mm' : '';
    const input = quantityInput(key, value, unit, (v) => { if (v !== null) commit(v); });
    return el('div', { class: 'field' }, el('label', {}, label), input);
  }

  private vector(key: string, label: string, value: Vec3, commit: (v: Vec3) => void, _step: number) {
    const unit: Unit = /\[mm\]/.test(label) ? 'mm' : '';
    const inputs = value.map((c, i) => quantityInput(`${key}.${i}`, c, unit, (x) => {
      if (x === null) return;
      commit(value.map((v, j) => (j === i ? x : v)) as Vec3);
    }, { title: 'XYZ'[i] }));
    return el('div', { class: 'field' }, ...(label ? [el('label', {}, label)] : []), el('div', { class: 'triple' }, ...inputs));
  }

  private row(label: string, control: HTMLElement) {
    return el('div', { class: 'field' }, el('label', {}, label), control);
  }
}
