import { api } from './api';
import type { Store } from './state';
import type { AlignmentStats, ArrayReview, ArrayTolerance, Candidate, ChannelBudget, LossBudget, PortFieldInfo, FabricationReview, FabricationSide, NonparaxialStudy, Result } from './types';

type LensReview = NonNullable<Result['lens_review']>;
import { STATUS_LABEL, el, fmt, nextStep, reasonLabel, familyLabel } from './util';
import { modeCard } from './modeview';
import { compareCard, editCard, substrateNote } from './editcards';
import { expectedDuration } from './persist';

const TITLES: Record<string, string> = {
  '비근축 η': '이차곡면 처방을 근축 근사 없이(각스펙트럼 + 실제 곡면 광선) 계산한 Scalar Overlap',
  '보정 곡면 η': '3·4차 Sag(Coma 보정)를 더한 곡면의 비근축 Overlap. 근축 설계(꼭짓점·법선·곡률)는 그대로',
};

const STATUS_TEXT: Record<string, string> = {
  Computed: '후보 생성', Fail: '후보 없음', Uncomputed: '미계산', Invalid: '입력 오류', Preview: 'Preview',
};

/** Right panel: verdict, candidate comparison, selected-candidate detail and honest limits. */
export class ResultsPanel {
  constructor(private root: HTMLElement, private store: Store) {
    store.subscribe((_, changed) => {
      if (changed.has('result') || changed.has('selected') || changed.has('doc') || changed.has('busy') || changed.has('error')
        || changed.has('whatif') || changed.has('whatifBusy') || changed.has('job') || changed.has('evaluation') || changed.has('compare')) this.render();
    });
  }

  render() {
    const { result, busy, error } = this.store.state;
    const current = this.store.currentResult;
    this.root.replaceChildren();
    if (busy) { this.root.append(this.progress()); return; }   // P13: the previous result is hidden while a design runs
    if (error) this.root.append(el('div', { class: 'card issues' }, `오류: ${error}`));
    if (!result) {
      this.root.append(el('div', { class: 'card muted' }, 'Port를 배치하고 Design을 누르면 후보가 여기에 나타납니다. 3D 화면에서 Port를 더블클릭하면 끌어서 옮길 수 있습니다.'));
      return;
    }
    if (!current) {
      this.root.append(el('div', { class: 'card stale' }, '입력이 바뀌었습니다. 표시 중인 결과는 이전 입력의 것이라 도면에서 숨겼습니다. Design을 다시 실행하세요.'));
      return;
    }
    this.root.append(this.verdict(current));
    if (current.crossing) this.root.append(this.crossing(current));
    if (current.candidates.length) {
      this.root.append(this.table(current.candidates));
      const selected = this.store.selectedCandidate;
      if (selected && (selected.family === 'exact' || selected.family === 'near_match' || selected.family === 'single_reflector')) this.root.append(this.detail(selected));
    }
    if ((current.families ?? []).length > 1) this.root.append(this.familyCard(current.families!));
    if (current.lens_review) this.root.append(this.lensReview(current.lens_review));
    const chosen = this.store.selectedCandidate;
    if (chosen && !['exact', 'near_match', 'direct_free'].includes(chosen.family)) this.root.append(this.lensDetail(chosen));
    if (chosen?.family === 'direct_free') this.root.append(el('section', { class: 'card', 'data-detail': chosen.id }, el('h3', {}, `${chosen.id} 상세`),
      el('div', { class: 'muted' }, `두 Port가 한 축 위에 있어 소자 없이 ${fmt(chosen.metrics.total_path_mm, 3)} mm를 자유 전파합니다. `
        + `Overlap η ${fmt(chosen.metrics.normalized_mode_overlap, 4)}(정확한 Gaussian, 축 회전 포함). 거리가 짧을수록 η가 1에 가깝고, 길면 직결 Lens 쌍을 봅니다.`)));
    if (chosen) { const note = substrateNote(chosen); if (note) this.root.append(note); }   // P13: finite Substrate
    if (chosen?.scene) this.root.append(compareCard(this.store, chosen, current.candidates));   // P13: G3
    if (chosen?.scene) this.root.append(editCard(this.store, chosen));                         // P13: G1, G2
    if (chosen?.scene) this.root.append(modeCard(chosen));   // P12: mode stations and the Korean explanation
    if (chosen?.loss_budget) this.root.append(this.lossCard(chosen, chosen.loss_budget));
    if (chosen?.lens_shape) this.root.append(advanced(this.shapeCard(chosen)));   // P12
    if (chosen?.alignment) this.root.append(advanced(this.alignmentCard(chosen)));
    if (current.array) this.root.append(this.arrayCard(current.array));
    if (current.fabrication) this.root.append(advanced(this.fabricationCard(current.fabrication)));
    if (current.port_fields && Object.keys(current.port_fields).length) this.root.append(this.portFieldCard(current.port_fields));
    if (current.nonparaxial_study?.cases?.length) this.root.append(advanced(this.study(current.nonparaxial_study)));
    if (current.status === 'Fail' && this.store.state.doc.medium_block) this.root.append(this.whatifCard());
    if (current.search?.screening_counts) {
      this.root.append(this.rejections(current.search.screening_counts, current.search.grid_points, current.search.elapsed_seconds));
    }
    this.root.append(this.limits(current));
  }

  private verdict(result: Result) {
    const card = el('section', { class: 'card', 'data-result-status': result.status },
      el('div', { class: 'card-head' }, el('h3', {}, '결과'), el('span', { class: `status ${result.status}` }, `${result.status} · ${STATUS_TEXT[result.status] ?? ''}`)),
      el('div', {}, reasonLabel(result.reason)));
    const guidance = result.guidance ?? [];
    if (guidance.length) {
      card.append(el('div', { class: 'next' }, el('strong', {}, '해석과 다음 단계'),
        el('ul', { class: 'guidance' }, ...guidance.map((g) => el('li', { 'data-guidance': g.kind },
          ...(g.phase ? [el('span', { class: 'phase' }, `[${g.phase}] `)] : []), g.message)))));
    } else {
      const step = nextStep(result.reason);
      if (step) card.append(el('div', { class: 'next' }, el('strong', {}, '다음 단계 '), step));
    }
    for (const issue of result.issues ?? []) card.append(el('div', { class: 'issue' }, `${issue.path}: ${issue.message}`));
    card.append(el('div', { class: 'muted mono' }, `입력 SHA-256 ${result.document_sha256?.slice(0, 16) ?? '—'}…`));
    return card;
  }

  private crossing(result: Result) {
    const x = result.crossing!;
    const block = this.store.state.doc.medium_block;
    const t = x.fresnel_transmission_uncoated;
    return el('section', { class: 'card', 'data-crossing': x.side },
      el('h3', {}, `Glass 상면 통과 (${x.side === 'source' ? 'Source 쪽' : 'Target 쪽'})`),
      el('div', {}, `${block?.label || 'Glass'} n ${block?.index ?? '—'} · 외부 구간 ${fmt(x.ambient_length_mm, 4)} mm · 입사각 ${fmt(x.incidence_deg, 2)}° → 굴절각 ${fmt(x.refraction_deg, 2)}°`),
      el('div', {}, `q 배율 t/s ${x.q_scale_ts.map((v) => fmt(v, 4)).join(' / ')} (Coddington) · 무코팅 Fresnel 투과 s ${fmt(t.s, 4)} / p ${fmt(t.p, 4)}`),
      el('div', { class: 'muted' }, 'Relay는 상면 바로 안쪽의 등가 Port에서 Glass 굴절률로 풉니다. Fresnel 투과는 평면파 참고값이며 η나 Total Coupling에 넣지 않습니다(AR Coating 미반영).'));
  }

  private study(study: NonparaxialStudy) {
    const head = el('tr', {}, ...['a [mm]', 'c [mm]', '광경로 [mm]', '3w·|κ|', '입사각 [°]', '근축 η', '비근축 η', '수렴'].map((h) => el('th', {}, h)));
    const rows = study.cases.map((x) => el('tr', { 'data-study': '' },
      el('td', {}, fmt(x.a_mm, 3)), el('td', {}, fmt(x.c_mm, 3)), el('td', {}, fmt(x.total_path_mm, 3)),
      el('td', {}, fmt(x.max_3w_footprint_curvature, 3)), el('td', {}, x.incidence_deg.map((v) => fmt(v, 1)).join(' / ')),
      el('td', {}, fmt(x.paraxial_overlap, 4)), el('td', { class: 'warn' }, fmt(x.nonparaxial_overlap, 4)),
      el('td', {}, x.nonparaxial_status === 'Computed' ? '예' : x.nonparaxial_status === 'Outside domain' ? '검산 범위 밖(허리 근처)' : '격자 변화 > 1e-4')));
    return el('section', { class: 'card', 'data-card': 'nonparaxial-study' }, el('h3', {}, 'Guard 밖 비근축 검산 (후보 아님)'),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
      el('div', { class: 'muted' }, 'Frozen Guard를 끈 근축 Exact 설계를 비근축 Scalar로 다시 계산했습니다. Aperture는 1e-6 Power 꼬리 반경(2.63 w)입니다. '
        + '후보로 채택하지 않으며, 다른 Family나 Guard 재검토(사용자 승인)를 판단하는 근거입니다.'));
  }

  /** P4b Glass placement what-if (opt-in, tens of seconds). */
  private whatifCard() {
    const { doc, whatif, whatifFor, whatifBusy } = this.store.state;
    const key = JSON.stringify(doc);
    const card = el('section', { class: 'card', 'data-card': 'whatif' }, el('h3', {}, 'Glass 배치 What-if'));
    const button = el('button', { class: 'small', 'data-action': 'whatif', ...(whatifBusy ? { disabled: '' } : {}) },
      whatifBusy ? '계산 중… (수십 초)' : 'What-if 계산 (수십 초)') as HTMLButtonElement;
    button.addEventListener('click', async () => {
      this.store.set({ whatifBusy: true });
      try {
        const out = await api.whatif(doc);
        this.store.set({ whatif: out, whatifFor: key, whatifBusy: false });
      } catch (e) {
        this.store.set({ whatifBusy: false, error: String(e) });
      }
    });
    card.append(el('div', { class: 'muted' }, '가정한 배치(Glass 두께, 도파로 매립 깊이, Fiber 높이)를 하나씩 바꿔 후보가 처음 나오는 값을 찾습니다.'), button);
    const study = whatifFor === key ? whatif?.whatif : null;
    if (study) {
      const head = el('tr', {}, ...['바꾼 항목', '현재 [mm]', '후보가 나온 값 [mm]', '후보', '시도한 값'].map((h) => el('th', {}, h)));
      const rows = study.rows.map((r) => el('tr', { 'data-whatif-row': r.parameter, 'data-found': r.found_mm === null ? '' : String(r.found_mm) },
        el('td', {}, r.label), el('td', {}, fmt(r.original_mm, 3)),
        el('td', { class: r.found_mm === null ? 'warn' : 'good' }, r.found_mm === null ? (r.status === 'Time limit' ? '시간 초과' : '찾지 못함') : fmt(r.found_mm, 3)),
        el('td', {}, r.candidates ? `${r.candidates} (${r.family === 'exact' ? 'Exact' : 'Near-match'})` : '—'),
        el('td', {}, r.tried_mm.map((t) => `${fmt(t.value_mm, 3)}: ${t.result === 'Fail' ? '실패' : t.result.replace(' candidates', '개')}`).join(' · '))));
      card.append(el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
        el('div', { class: 'muted' }, `${study.meaning} (${fmt(study.elapsed_seconds, 1)} s, 격자 ${study.grid}²)`));
    }
    return card;
  }

  /** P4b simultaneous placement errors: passive assembly and active alignment (chief-ray linear model). */
  private alignmentCard(c: Candidate) {
    const a = c.alignment!;
    if (!a.passive) return el('section', { class: 'card', 'data-card': 'alignment' }, el('h3', {}, '정렬 공차'), el('div', { class: 'muted' }, `계산하지 않음: ${a.reason ?? ''}`));
    const pct = (v: number) => `${fmt(100 * v, 1)} %`;
    const row = (label: string, s: AlignmentStats, extra: string, attrs: Record<string, string> = {}) => el('tr', attrs, el('td', {}, label),
      el('td', {}, fmt(s.median_db, 2)), el('td', { class: s.p90_db > 1 ? 'warn' : 'good' }, fmt(s.p90_db, 2)), el('td', {}, fmt(s.p99_db, 2)),
      el('td', {}, pct(s.yield_1db)), el('td', {}, extra));
    const head = el('tr', {}, ...['조립', '중앙값 [dB]', '90 % [dB]', '99 % [dB]', '1 dB 이내', '보정량(최대)'].map((h) => el('th', {}, h)));
    const rows = [row('Passive(모두 공차 안 무작위)', a.passive, '—', { 'data-alignment-passive': String(a.passive.p90_db) })];
    a.active.forEach((o, i) => rows.push(row(`Active: ${o.body} ${o.dofs === 'translation' ? '위치' : '기울기'}${o.practical ? '' : ' (범위 밖)'}`, o,
      `${o.max_travel.map((v) => fmt(v, 1)).join(' / ')} ${o.travel_unit === 'um' ? 'µm' : 'mrad'}`,
      i === 0 && a.best_compensator ? { 'data-alignment-best': String(o.p90_db) } : {})));
    const worst = [...a.single].sort((x, y) => y.loss_db - x.loss_db).slice(0, 4)
      .map((s) => `${s.body} ${s.dof} ±${fmt(s.tolerance, 2)} ${s.unit === 'um' ? 'µm' : 'mrad'} → ${fmt(s.loss_db, 2)} dB`).join(' · ');
    return el('section', { class: 'card', 'data-card': 'alignment' }, el('h3', {}, `정렬 공차 — ${c.id}`),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
      el('div', { class: 'muted' }, `가장 민감한 단일 오차: ${worst}`),
      el('div', { class: 'muted' }, `모델: 주광선 Jacobian + Gaussian 위치·각도 어긋남의 정확한 Overlap(크기·초점 변화 제외). 모든 소자의 5자유도를 공차 안에서 독립 균일 분포로 ${a.samples}회 추출. `
        + `Active는 한 소자의 위치(3) 또는 기울기(2)를 최적값으로 맞춘 뒤 고정 이동(±${fmt(a.tolerances.bond_translation_um, 2)} µm, ±${fmt(a.tolerances.bond_rotation_mrad, 2)} mrad)을 더한 결과. `
        + `보정량이 ${fmt(a.active_range.translation_um, 0)} µm 또는 ${fmt(a.active_range.rotation_mrad, 0)} mrad를 넘으면 범위 밖으로 표시합니다. 공차 값은 왼쪽 카드에서 바꿉니다(가정값).`));
  }

  /** P4 Family comparison and the automatic choice. */
  /** P6a: the design replicated as an N-channel array (shared optics vs one copy per channel). */
  private arrayCard(a: ArrayReview) {
    const shape = (a.rows ?? 1) > 1 ? `${a.rows} × ${a.columns ?? a.channels / (a.rows ?? 1)} = ${a.channels}채널, pitch ${fmt(a.pitch_um, 0)} × ${fmt(a.row_pitch_um ?? a.pitch_um, 0)} µm`
      : `${a.channels}채널, pitch ${fmt(a.pitch_um, 0)} µm`;
    const card = el('section', { class: 'card', 'data-card': 'array' }, el('h3', {}, `다채널 배열 — ${shape}`));
    if (a.status !== 'Computed') {
      card.append(el('div', { class: 'muted' }, `계산하지 않음: ${a.reason ?? ''}`));
      return card;
    }
    const label: Record<string, string> = { shared: '공유 광학(지정 Target 배열)', shared_matched: '공유 광학(Target을 결상 위치에 둘 때)', per_channel: '채널별 광학(소자 배열)' };
    const recommended = a.recommended_candidate_id ?? a.candidate_id;
    const go = el('button', { 'data-select-candidate': recommended ?? '' }, '이 후보 보기') as HTMLButtonElement;
    go.addEventListener('click', () => this.store.set({ selected: recommended ?? null }));
    card.append(el('div', { 'data-array-summary': '' },
      el('b', {}, `추천 후보 ${recommended} · 최악 채널 η ${fmt(a.score ?? null, 4)} · ${label[a.better ?? ''] ?? a.better}`), ' ', go));
    const head = el('tr', {}, ...['후보', 'Family', '가운데 η', '공유 최악 η', '공유(결상 위치) 최악 η', '배율', '주광선 최대 각 [mrad]', '채널 순서', '채널별 η(pitch로 자름)', '소자 최대 폭 [µm]'].map((h) => el('th', {}, h)));
    const rows = (a.candidates ?? []).map((r) => el('tr', { class: r.candidate_id === recommended ? 'selected' : '', 'data-array-candidate': r.candidate_id },
      el('td', {}, r.candidate_id), el('td', {}, r.family ? familyLabel(r.family) : '—'), el('td', {}, fmt(r.centre_eta ?? null, 4)),
      el('td', {}, fmt(r.shared_worst_eta ?? null, 4)), el('td', {}, fmt(r.shared_matched_worst_eta ?? null, 4)),
      el('td', {}, fmt(r.magnification ?? null, 3)), el('td', {}, fmt(r.max_chief_angle_mrad ?? null, 1)),
      el('td', {}, r.channel_order === 'reversed' ? '뒤집힘' : r.channel_order === 'same' ? '같음' : r.channel_order ?? '—'),
      el('td', { class: (r.per_channel_eta ?? 0) >= 0.95 ? '' : 'warn' }, fmt(r.per_channel_eta ?? null, 4)), el('td', {}, fmt(r.widest_element_um ?? null, 0))));
    card.append(el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)));
    if (a.shared) {
      const chHead = el('tr', {}, ...['채널', '위치 [µm]', '→ Target 채널', 'η(공유)', 'Clip', '결상 위치 [µm]', '주광선 각 [mrad]', 'η(결상 위치)'].map((h) => el('th', {}, h)));
      const chRows = a.shared.channels.map((r) => el('tr', { 'data-array-channel': String(r.channel) }, el('td', {}, String(r.channel)), el('td', {}, fmt(r.offset_um, 1)),
        el('td', {}, String(r.target_channel)), el('td', {}, fmt(r.eta_total, 4)), el('td', {}, fmt(r.clipped, 4)),
        el('td', {}, fmt(r.landing_um ?? null, 1)), el('td', {}, fmt(r.chief_angle_mrad ?? null, 2)), el('td', {}, fmt(r.eta_matched, 4))));
      card.append(el('div', { class: 'subhead' }, `${a.candidate_id} 채널별 (공유 광학)`),
        el('table', { class: 'grid-table' }, el('thead', {}, chHead), el('tbody', {}, ...chRows)));
      const xt = a.shared.crosstalk.map((x) => `${x.from}→${x.to}: ${x.db == null ? '—' : fmt(x.db, 1) + ' dB'}`).join(', ');
      card.append(el('div', { class: 'muted' }, a.shared.magnification == null
        ? '공유 광학: 축 밖 채널의 광선이 넓힌 소자(가운데 채널용 비구면 Lens 등)를 통과하지 못해 계산되지 않습니다. 이 후보는 공유 광학으로 쓸 수 없습니다.'
        : `공유 광학: 결상 배율 ${fmt(a.shared.magnification, 3)}${a.shared.image_inverted ? '(뒤집힘)' : ''}, `
          + `Target pitch가 ${fmt(a.shared.implied_target_pitch_um, 1)} µm면 결상 위치와 맞음. 인접 채널 Crosstalk ${xt || '—'}.`));
    }
    if (a.per_channel) {
      const p = a.per_channel;
      card.append(el('div', { class: 'muted' }, p.valid
        ? `채널별 광학: 가장 넓은 소자 ${fmt(p.widest_element_um, 0)} µm(pitch ${fmt(p.pitch_um, 0)} µm${p.fits ? ' 안' : ' 초과'}). `
          + `pitch로 자른 η ${fmt(p.eta ?? null, 4)}, 잘림 손실 ${fmt(p.clip_loss_db ?? null, 2)} dB, 이웃 소자로 새는 빛 ${p.spill_db == null ? '—' : fmt(p.spill_db, 1) + ' dB'}(상한).`
        : `채널별 광학: ${p.reason ?? ''}`));
    }
    if (a.kind === 'close_lens') {
      card.append(el('div', { 'data-array-crosstalk': '' }, `근접 Lens 배열: 모든 채널이 같은 광학(공칭 η 동일). 이웃 Lens로 들어가는 빛 상한 `
        + `${a.crosstalk_bound_db == null ? '—' : fmt(a.crosstalk_bound_db, 1) + ' dB'} (Target 쪽은 Source Lens 테두리 회절을 포함한 Field로 계산).`));
    }
    if (a.tolerance) card.append(this.toleranceBlock(a, a.tolerance));
    if (a.loss_budget) card.append(this.channelBudget(a, a.loss_budget));
    card.append(el('div', { class: 'muted' }, '공유 광학은 반사면·Lens를 배열 방향으로 넓혀 모든 채널이 같이 쓰는 경우, 채널별 광학은 가운데 채널 광학을 pitch마다 복제(소자 배열)하는 경우입니다. '
      + 'η는 Scalar Overlap(잘림 포함)이며 편광·코팅은 계산하지 않습니다. 위치 오차 Monte Carlo는 근접 Lens 배열에만 있습니다.'));
    return card;
  }

  /** P8: position-error Monte Carlo of a close-lens array: statistics, the largest error terms and a channel map. */
  private toleranceBlock(a: ArrayReview, t: ArrayTolerance) {
    const box = el('div', { 'data-array-tolerance': t.status });
    if (t.status !== 'Computed') {
      box.append(el('div', { class: 'muted' }, `위치 오차 Monte Carlo 계산하지 않음: ${t.reason ?? ''}`));
      return box;
    }
    const w = t.worst_channel_loss_db;
    box.append(el('div', { class: 'subhead' }, `배열 위치 오차 Monte Carlo (${t.trials}회, 고정 Seed)`),
      el('div', { 'data-tolerance-summary': '' }, `공칭 손실 ${fmt(t.nominal_loss_db, 3)} dB → 최악 채널 손실 p50 ${fmt(w.p50, 2)} · p90 ${fmt(w.p90, 2)} · p99 ${fmt(w.p99, 2)} dB, `
        + `전체 채널 p90 ${fmt(t.all_channels_loss_db.p90, 2)} dB. 추가 손실 p90: 최악 채널 ${fmt(t.extra_loss_db.worst_p90, 2)} dB, 전체 ${fmt(t.extra_loss_db.all_p90, 2)} dB. `
        + `최악 채널 추가 손실 ≤ 0.5 dB 수율 ${fmt(100 * t.yield_worst_extra['0.5_db'], 1)} %, ≤ 1 dB ${fmt(100 * t.yield_worst_extra['1_db'], 1)} %.`));
    const label: Record<string, string> = { source_channel_um: 'Source 채널 위치', lens_channel_um: 'Lens 배열 채널 위치', target_channel_um: 'Target 채널 위치',
      array_shift_um: 'Source 배열 횡이동', array_axial_um: 'Source 배열 축방향', array_rotation_mrad: 'Source 배열 회전' };
    const head = el('tr', {}, ...['오차(혼자일 때)', 'σ', '근거', '최악 채널 추가 손실 p90 [dB]', '전체 채널 p90 [dB]'].map((h) => el('th', {}, h)));
    const rows = t.contributions.map((c) => el('tr', { 'data-tolerance-term': c.error }, el('td', {}, label[c.error] ?? c.error),
      el('td', {}, `${fmt(c.sigma, 2)} ${c.error.endsWith('mrad') ? 'mrad' : 'µm'}`),
      el('td', { class: 'muted', title: t.provenance[c.error]?.source ?? '' }, t.provenance[c.error]?.kind === 'assumed' ? '가정' : t.provenance[c.error]?.kind ?? ''),
      el('td', {}, fmt(c.worst_p90_extra_db, 3)), el('td', {}, fmt(c.all_p90_extra_db, 3))));
    box.append(el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)));
    // channel map: p90 loss per channel, rows × columns (row 1 at the top)
    const cols = a.columns ?? t.channels;
    const nrows = Math.max(1, Math.round(t.channels / cols));
    const values = t.per_channel.map((c) => c.p90_db);
    const lo = Math.min(...values), hi = Math.max(...values);
    const map = el('table', { class: 'channel-map', 'data-channel-map': `${nrows}x${cols}` });
    for (let i = 0; i < nrows; i++) {
      const tr = el('tr', {});
      for (let j = 0; j < cols; j++) {
        const c = t.per_channel[i * cols + j];
        const x = hi > lo ? (c.p90_db - lo) / (hi - lo) : 0;
        tr.append(el('td', { 'data-channel': String(c.channel), title: `채널 ${c.channel}: 평균 ${fmt(c.mean_db, 3)} dB, p90 ${fmt(c.p90_db, 3)} dB`,
          style: `background: rgba(220, 120, 40, ${(0.08 + 0.6 * x).toFixed(3)})` }, fmt(c.p90_db, 2)));
      }
      map.append(tr);
    }
    box.append(el('div', { class: 'subhead' }, `채널 지도 — 채널별 손실 p90 [dB] (${fmt(lo, 2)}~${fmt(hi, 2)})`), map,
      el('div', { class: 'muted' }, t.meaning));
    return box;
  }

  /** P10: sampled-field / grating Ports and their Gaussian equivalents. */
  private portFieldCard(info: Record<string, PortFieldInfo>) {
    const rows = Object.entries(info).map(([name, f]) => el('tr', { 'data-port-field': name },
      el('td', {}, name === 'source' ? 'Source' : 'Target'), el('td', {}, f.kind === 'grating' ? 'Grating Coupler' : 'Sampled Field'),
      el('td', {}, `${fmt(100 * f.content, 2)} % (${fmt(f.content_db, 3)} dB)`),
      el('td', {}, `${fmt(f.mfd_um[0], 2)} × ${fmt(f.mfd_um[1], 2)}`),
      el('td', {}, f.kind === 'grating' ? `방출 ${fmt(f.emission_angle_deg ?? null, 2)}°, 격자 시작은 빔 중심 ${fmt(f.grating_start_before_centre_um ?? null, 1)} µm 앞`
        : `중심 이동 ${f.offset_um.map((v) => fmt(v, 2)).join(', ')} µm, 기울기 ${f.tilt_mrad.map((v) => fmt(v, 2)).join(', ')} mrad (${f.samples.join('×')} 샘플)`)));
    return el('section', { class: 'card', 'data-card': 'port-fields' }, el('h3', {}, 'Port Field·Grating (P10)'),
      el('table', { class: 'grid-table' }, el('thead', {}, el('tr', {}, ...['Port', '종류', 'Gaussian 성분', '등가 MFD t × s [µm]', '등가 Port'].map((h) => el('th', {}, h)))),
        el('tbody', {}, ...rows)),
      el('div', { class: 'muted' }, '입력한 Field를 가장 잘 겹치는 Gaussian으로 바꿔 설계합니다(위치·방향·MFD·곡률). Gaussian이 아닌 성분은 손실 분해의 "Field 성분" 항목으로 Total에 들어가며, 그 성분이 광학계를 지나며 하는 일은 따라가지 않습니다.'));
  }

  /** P9: loss breakdown and Total Coupling of the selected candidate. */
  private lossCard(c: Candidate, b: LossBudget) {
    const card = el('section', { class: 'card', 'data-card': 'losses' }, el('h3', {}, `손실 분해·Total Coupling — ${c.id}`));
    if (b.status !== 'Computed') {
      card.append(el('div', { class: 'muted' }, `계산하지 않음: ${b.reason ?? ''}`));
      return card;
    }
    const label: Record<string, string> = { mode: 'Mode Overlap', port_facets: 'Port 끝면 Fresnel', fresnel_lens: 'Lens 면 Fresnel',
      fresnel_block: '기판·Glass 면 Fresnel', fresnel_relay: '매질 경계 Fresnel', fresnel_ambient: '매질 경계 Fresnel', fresnel_other: '기타 경계 Fresnel',
      mirrors: '반사면', absorption: '흡수', field_content: 'Field 성분(P10)', port_internal: 'Port 내부(Edge coupler·Taper, 입력값)' };
    const total = b.total_db!;
    const rows = b.items!.map((it) => el('tr', { 'data-loss-item': it.item }, el('td', {}, label[it.item] ?? it.item),
      el('td', {}, it.count == null ? '' : String(it.count)), el('td', {}, fmt(it.db, 3)), el('td', { class: 'muted' }, it.detail)));
    rows.push(el('tr', { class: 'sum', 'data-loss-item': 'total' }, el('td', {}, el('b', {}, 'Total (편광 평균)')), el('td', {}, ''),
      el('td', {}, el('b', {}, fmt(total.average, 3))),
      el('td', { class: 'muted' }, `E ∥ Source Sagittal ${fmt(total.s_axis, 3)} dB · E ∥ Tangential ${fmt(total.t_axis, 3)} dB · PDL ${fmt(b.pdl_db ?? null, 3)} dB`)));
    card.append(el('table', { class: 'grid-table' }, el('thead', {}, el('tr', {}, ...['항목', '면 수', '손실 [dB]', '근거'].map((h) => el('th', {}, h)))),
      el('tbody', {}, ...rows)));
    const kept = b.polarization_kept;
    if (kept && Math.min(kept.s_axis, kept.t_axis) < 0.999) {
      card.append(el('div', { class: 'warn' }, `편광 회전: Target 축에 남는 전력 ${fmt(100 * kept.s_axis, 2)} % (Sagittal 입력), ${fmt(100 * kept.t_axis, 2)} % (Tangential 입력). 평면 밖 반사면 경로가 편광을 돌립니다.`));
    }
    const ifs = b.interfaces ?? [];
    card.append(el('details', {}, el('summary', {}, `면별 투과 (${ifs.length})`), el('table', { class: 'grid-table' },
      el('thead', {}, el('tr', {}, ...['종류', '입사각 [°]', 'T_s', 'T_p', '근거'].map((h) => el('th', {}, h)))),
      el('tbody', {}, ...ifs.map((f) => el('tr', {}, el('td', {}, f.kind === 'mirror' ? '반사' : f.kind === 'absorption' ? '흡수' : f.class === 'port_facet' ? 'Port 끝면' : '굴절'),
        el('td', {}, fmt(f.incidence_deg ?? null, 2)), el('td', {}, fmt(f.T_s, 5)), el('td', {}, fmt(f.T_p, 5)), el('td', { class: 'muted' }, f.detail)))))));
    card.append(el('div', { class: 'muted' }, '후보 순위는 Mode η 기준입니다. Total은 주광선 위 평면파 Fresnel·반사율·흡수를 곱한 값이며 다중 반사·코팅 분산·산란은 넣지 않았습니다. 코팅·반사면 재료는 제약 입력에서 바꿉니다.'));
    return card;
  }

  /** P9: per-channel dB budget of the recommended array candidate. */
  private channelBudget(a: ArrayReview, b: ChannelBudget) {
    const box = el('div', { 'data-array-budget': b.status });
    if (b.status !== 'Computed' || !b.channels?.length) {
      box.append(el('div', { class: 'muted' }, `채널별 dB Budget 계산하지 않음: ${b.reason ?? ''}`));
      return box;
    }
    const cols = a.columns ?? b.channels.length;
    const nrows = Math.max(1, Math.round(b.channels.length / cols));
    const map = el('table', { class: 'channel-map', 'data-budget-map': `${nrows}x${cols}` });
    for (let i = 0; i < nrows; i++) {
      map.append(el('tr', {}, ...b.channels.slice(i * cols, (i + 1) * cols).map((c) => el('td', { 'data-channel': String(c.channel),
        title: `채널 ${c.channel}: Mode ${fmt(c.mode_db, 3)} dB${c.position_p90_db != null ? ` · 위치 오차 포함 p90 ${fmt(c.position_p90_db, 3)} dB` : ''} + 고정 ${fmt(c.fixed_db, 3)} dB` },
        fmt(c.total_db, 2)))));
    }
    box.append(el('div', { class: 'subhead' }, `채널별 dB Budget — 최악 ${fmt(b.worst_total_db ?? null, 2)} dB (고정 손실 ${fmt(b.fixed_db ?? null, 3)} dB 포함)`), map,
      el('div', { class: 'muted' }, b.meaning ?? ''));
    return box;
  }

  private familyCard(rows: NonNullable<Result['families']>) {
    const head = el('tr', {}, ...['Family', '상태', '후보', '최고 η', '반사면 정렬 최악 [dB]', 'Lens 1 dB 편심 [µm]', 'Passive 1 dB 수율', 'Active 90 % [dB]', '소자', '선택'].map((h) => el('th', {}, h)));
    const body = rows.map((r) => el('tr', { class: r.selected ? 'selected' : '', 'data-family-row': r.key, 'data-selected': String(r.selected) },
      el('td', {}, r.label), el('td', { title: r.reason ?? '' }, r.status), el('td', {}, String(r.count)),
      el('td', {}, fmt(r.best_eta, 4)), el('td', {}, fmt(r.best_reflector_pose_db, 2)), el('td', {}, fmt(r.lens_decenter_1db_um, 2)),
      el('td', {}, r.passive_yield_1db != null ? `${fmt(100 * r.passive_yield_1db, 1)} %` : '—'), el('td', {}, fmt(r.active_p90_db ?? null, 2)),
      el('td', {}, String(r.elements)), el('td', {}, r.selected ? `선택 · ${r.why ?? ''}` : '')));
    return el('section', { class: 'card', 'data-card': 'families' }, el('h3', {}, 'Family 비교'),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...body)),
      el('div', { class: 'muted' }, '선택 규칙: 최종 η(보정 곡면 비근축 → 비근축 → 근축 순으로 있는 값)가 가장 높은 Family. 다만 최고 η와 0.01 이내면 소자가 적은 Family를 고릅니다. '
        + '정렬 최악은 반사면 하나를 ±5 µm·±1 mrad 움직였을 때의 손실이고, Lens 1 dB 편심은 다른 소자를 다시 맞추지 않을 때 Lens 편심 허용치입니다. '
        + '정렬 공차는 선택 규칙에 넣지 않았으니 표에서 함께 보세요.'));
  }

  /** P4 Lens Family candidates (accepted ones are also in the main table). */
  private lensReview(review: LensReview) {
    const selected = this.store.selectedCandidate;
    const head = el('tr', {}, ...['#', '채택', '비근축 η', '수렴', 'Lens f / Ø [µm]', '광경로 [mm]', '입사각 [°]', '제약'].map((h) => el('th', {}, h)));
    const rows = review.candidates.map((c) => {
      const lenses = c.scene.lenses ?? [];
      const ok = !!c.accepted;
      const row = el('tr', { class: c.id === selected?.id ? 'selected' : '', 'data-lens-candidate': c.id, title: c.id },
        el('td', {}, String(c.rank)),
        el('td', { 'data-lens-accepted': String(ok) }, ok ? 'Computed' : '미채택'),
        el('td', { class: ok ? 'good' : 'warn', 'data-lens-eta': String(c.metrics.nonparaxial_overlap ?? '') }, fmt(c.metrics.nonparaxial_overlap ?? null, 4)),
        el('td', {}, c.review_status === 'Computed' ? '예' : c.review_status === 'Unconverged' ? '미수렴' : c.review_status ?? '—'),
        el('td', {}, lenses.map((l) => `${l.id} ${fmt(l.focal_length_um, 0)} / ${fmt(2 * l.clear_radius_um, 0)}`).join(' · ')),
        el('td', {}, fmt(c.metrics.total_path_mm, 3)),
        el('td', {}, c.metrics.incidence_deg.map((v) => fmt(v, 1)).join(' / ')),
        el('td', { class: c.lens_constraint ? 'warn' : '' }, c.lens_constraint ? reasonLabel(c.lens_constraint) : '통과'));
      row.addEventListener('click', () => this.store.set({ selected: c.id }));
      return row;
    });
    const reasons = review.fail_reasons ?? [];
    const count = review.candidates.filter((c) => c.accepted).length;
    const limit = review.accept_rule?.min_nonparaxial_overlap ?? 0.95;
    return el('section', { class: 'card', 'data-card': 'lens-review' },
      el('div', { class: 'card-head' }, el('h3', {}, `Lens Family 후보 (${review.candidates.length})`),
        el('span', { class: `status ${count ? 'Computed' : 'Review'}` }, count ? `Computed ${count}개` : '채택 없음')),
      ...(review.candidates.length ? [el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows))] : []),
      ...(reasons.length && !review.candidates.length ? [el('div', { class: 'issue' }, reasons.map((r) => reasonLabel(r)).join(' / '))] : []),
      el('div', { class: 'muted' }, `Port 바로 앞에 두 면 비구면 Micro-lens(발산각 0.39 rad 이하 Fused silica, 넘으면 Silicon; 평평한 쪽이 Port)를 두어 출사 발산각을 θ' ${fmt(review.candidates[0]?.theta_out_rad ?? null, 3)} rad로 줄인 뒤`
        + ', 등가 Port 사이에서 두 반사면 Relay를 근축으로 설계했습니다. '
        + 'Lens는 Aplanatic(평행 출사 + Abbe 사인 조건)으로 맞추고, Lens·반사면 전체를 비근축 η로만 판정하며 반사면은 3·4차 Sag로 보정합니다. '
        + `채택 기준: 비근축 검산 수렴, η ≥ ${limit}, Lens 몸체가 Keep-out·Envelope 안, 다른 구간 Beam(1e-6 꼬리)과 반사면이 Lens 몸체를 지나지 않음. `
        + '근축 Guard 대신 비근축 검산으로 채택하는 Family입니다. 행을 누르면 3D/2D에 Lens와 Beam이 그려집니다. Lens 공차·코팅은 아직 계산하지 않았습니다.'));
  }

  private lensDetail(c: Candidate) {
    const lenses = c.scene.lenses ?? [];
    const checks = c.lens_checks ?? [];
    const head = el('tr', {}, ...['Lens', '재료 · n', 'f [µm]', '중심 두께 [µm]', 'Clear Ø [µm]', 'Port→Lens [µm]', '출사 방향 잔차 [mrad]', '사인 조건 오차 [nm]', '통과 sin', '무코팅 투과'].map((h) => el('th', {}, h)));
    const rows = lenses.map((l, i) => {
      const k = checks[i];
      return el('tr', { 'data-lens-material': l.material ?? '' }, el('td', {}, `${l.id} (${l.side === 'source' ? 'Source' : l.side === 'target' ? 'Target' : 'Cylindrical, 한 축'})`),
        el('td', { title: l.material_source ?? '' }, `${l.material ?? '—'} · ${fmt(l.relative_index, 4)}`), el('td', {}, fmt(l.focal_length_um, 1)),
        el('td', {}, fmt(l.thickness_um, 1)), el('td', {}, fmt(2 * l.clear_radius_um, 0)), el('td', {}, fmt(l.port_distance_um, 2)),
        el('td', {}, k ? fmt(k.max_direction_rad * 1e3, 3) : '—'),
        el('td', {}, k ? fmt(k.max_sine_condition_error_m * 1e9, 1) : '—'), el('td', {}, k?.passes_to_sine != null ? fmt(k.passes_to_sine, 3) : '—'),
        el('td', { class: (l.uncoated_transmission ?? 1) < 0.9 ? 'warn' : '' }, l.uncoated_transmission != null ? fmt(l.uncoated_transmission, 3) : '—'));
    });
    const mirrors = c.scene.mirrors.map((m) => el('tr', {}, el('td', {}, m.id), el('td', { class: 'mono' }, m.vertex_mm.map((v) => fmt(v, 4)).join(', ')),
      el('td', {}, m.radius_of_curvature_ts_mm.map((r) => (r === null ? '∞' : fmt(r, 3))).join(' / ')), el('td', {}, fmt(m.incidence_deg, 2))));
    const history = (c.fit_history ?? []).map((h) => `${h.step} ${fmt(h.eta, 4)}`).join(' → ');
    const pose = c.lens_pose;
    const poseTable = pose ? el('table', { class: 'grid-table', 'data-lens-pose': '' },
      el('thead', {}, el('tr', {}, ...['Lens', `편심 ±${pose.steps.decenter_um} µm [dB]`, `축 방향 ±${pose.steps.axial_um} µm [dB]`, `기울기 ±${pose.steps.tilt_mrad} mrad [dB]`,
        '1 dB 편심 [µm]', '1 dB 축 방향 [µm]', '1 dB 기울기 [mrad]'].map((h) => el('th', {}, h)))),
      el('tbody', {}, ...pose.lenses.map((l) => el('tr', {}, el('td', {}, l.id), el('td', { class: l.decenter_loss_db > 1 ? 'warn' : '' }, fmt(l.decenter_loss_db, 2)),
        el('td', {}, fmt(l.axial_loss_db, 3)), el('td', {}, fmt(l.tilt_loss_db, 3)), el('td', { 'data-decenter-1db': String(l.decenter_1db_um ?? '') }, fmt(l.decenter_1db_um, 2)),
        el('td', {}, fmt(l.axial_1db_um, 2)), el('td', {}, fmt(l.tilt_1db_mrad, 1)))))) : null;
    return el('section', { class: 'card', 'data-detail': c.id, 'data-lens-detail': '' }, el('h3', {}, `${c.id} 상세 (Lens Family${c.accepted ? '' : ' · 미채택'})`),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
      el('table', { class: 'grid-table' }, el('thead', {}, el('tr', {}, ...['반사면', 'Vertex [mm]', 'R t / s [mm]', '입사각 [°]'].map((h) => el('th', {}, h)))), el('tbody', {}, ...mirrors)),
      el('div', { class: 'muted' }, `비근축 η ${fmt(c.metrics.nonparaxial_overlap ?? null, 4)} (${c.review_status}) · 격자 변화 ${(c.nonparaxial_check?.grid_change ?? 0).toExponential(1)} · `
        + `Aperture 밖 Power ${(c.nonparaxial_check?.clipped_power_fraction ?? 0).toExponential(1)} · 등가 Port 사이 근축 η ${fmt(c.metrics.normalized_mode_overlap, 4)}`),
      el('div', { class: 'muted' }, `맞춤 과정: ${history}`),
      ...(c.close_lens ? [this.closeLens(c)] : []),
      ...(poseTable ? [poseTable, el('div', { class: 'muted' }, `비근축 정렬 연구(격자 ${pose!.grid}², 한 번에 하나씩, 다른 소자는 다시 맞추지 않음): `
        + `반사면 하나를 ±5 µm·±1 mrad 움직일 때 최악 ${fmt(pose!.reflectors_worst_loss_db, 2)} dB. 1 dB 허용치는 계산한 손실로 2차 추정 후 한 번 더 계산해 보정한 값입니다.`)] : []),
      el('div', { class: 'muted' }, '방향 잔차와 사인 조건 오차는 Port 1/e² 각의 1.5배(통과 sin 이내)까지 자오면 광선으로 확인한 값입니다. '
        + 'Clear 구경은 출사 방향 오차 1 mrad 이내인 광선까지이고, 그 밖의 Power는 비근축 검산에서 잘린 Power로 셉니다. '
        + '무코팅 투과는 두 면 수직 입사 Fresnel 값이며 η에는 넣지 않습니다(Silicon은 AR 코팅 전제). Lens 계수와 반사면 보정 계수는 결과 JSON(lens_review)에 있습니다.'));
  }

  private freeform(c: Candidate) {
    const f = c.freeform!;
    const names = (t: { u_power: number; v_power: number }) => `u${sup(t.u_power)}v${sup(t.v_power)}`;
    const rows = (f.reflectors ?? []).map((r) => el('tr', {},
      el('td', {}, r.id),
      el('td', {}, r.correction_size ? `${fmt(r.correction_size.footprint.pv_um, 3)} / ${fmt(r.correction_size.footprint.rms_um, 3)}` : '—'),
      el('td', {}, r.correction_size ? fmt(r.correction_size.footprint.max_slope_mrad, 2) : '—'),
      el('td', {}, fmt(r.max_sag_change_um, 1)),
      el('td', { class: 'mono' }, r.terms.filter((t) => t.coefficient_si !== 0)
        .map((t) => `${names(t)} ${t.coefficient_si.toExponential(3)}`).join(' · '))));
    return el('div', { 'data-freeform': f.status },
      el('div', { class: 'muted' }, `보정 곡면(P4): 비근축 η ${fmt(c.metrics.nonparaxial_overlap ?? null, 4)} → ${fmt(f.normalized_mode_overlap ?? null, 4)}`
        + (f.status !== 'Computed' ? ` (${f.status})` : '') + (f.constraint ? ` · 제약 위반: ${reasonLabel(f.constraint)}` : '')
        + ' · h = ½(κ₁u² + κ₂v²) + Σ c·uᵐvⁿ (u = t축, v = s축, SI 단위)'),
      el('table', { class: 'grid-table' }, el('thead', {}, el('tr', {}, ...['반사면', 'Footprint 안 보정 PV / RMS [µm]', '최대 기울기 변화 [mrad]', 'Aperture 모서리 Sag [µm]', '3·4차 계수'].map((h) => el('th', {}, h)))),
        el('tbody', {}, ...rows)),
      ...(f.pose ? [el('div', { class: 'muted', 'data-freeform-pose': '' },
        `비근축 정렬 민감도(반사면 하나씩 ±5 µm·두 주축 ±1 mrad, 최악 손실): 이차곡면 ${fmt(f.pose.quadric_worst_loss_db, 2)} dB · 보정 곡면 ${fmt(f.pose.corrected_worst_loss_db, 2)} dB. `
        + 'Footprint 값은 1/e² 발자국 타원 안, 가장자리 값은 처방 Aperture(4w) 모서리까지입니다. 빛이 거의 없는 가장자리 Sag는 Aperture를 줄이면 작아집니다.')] : []));
  }

  private table(candidates: Candidate[]) {
    const selected = this.store.selectedCandidate;
    const head = el('tr', {}, ...['#', '종류', '역할', '광경로 [mm]', 'η', '비근축 η', '보정 곡면 η', 'Total [dB]', '3w·|κ|', '정렬 민감도 [dB]', '최소 R [mm]'].map((h) => el('th', { title: TITLES[h] ?? '' }, h)));
    const rows = candidates.map((c) => {
      const kmax = c.metrics.max_abs_curvature_per_m;
      const outside = c.substrate_check?.status === 'Fail';
      const row = el('tr', { class: `${c.id === selected?.id ? 'selected' : ''}${outside ? ' outside' : ''}`, 'data-candidate': c.id,
        title: outside ? `${c.id} · Substrate 밖: ${c.substrate_check!.problems.join(' · ')}` : c.id },
        el('td', {}, outside ? `${c.rank} ⚠` : String(c.rank)),
        el('td', {}, el('span', { class: `family ${c.family}` }, familyLabel(c.family))),
        el('td', {}, c.role_labels.join(' · ')),
        el('td', {}, fmt(c.metrics.total_path_mm, 3)), el('td', {}, fmt(c.metrics.normalized_mode_overlap, 4)),
        el('td', { 'data-nonparaxial': String(c.metrics.nonparaxial_overlap ?? ''),
          class: (c.metrics.nonparaxial_overlap ?? 1) < 0.95 ? 'warn' : '',
          title: c.nonparaxial_check?.status === 'Outside domain' ? '광선 검산 범위 밖(Waist 근처 곡면 반사면): 근축 η 사용' : '' },
          c.nonparaxial_check?.status === 'Outside domain' ? '범위 밖' : fmt(c.metrics.nonparaxial_overlap ?? null, 4)),
        el('td', { 'data-corrected': String(c.metrics.corrected_nonparaxial_overlap ?? ''),
          class: c.freeform?.constraint ? 'warn' : 'good', title: c.freeform?.constraint ?? '' },
          c.freeform?.status === 'Computed' ? fmt(c.metrics.corrected_nonparaxial_overlap ?? null, 4) + (c.freeform.constraint ? ' ⚠' : '')
            : c.freeform?.status ? `${fmt(c.metrics.corrected_nonparaxial_overlap ?? null, 4)} (${c.freeform.status === 'Unconverged' ? '미수렴' : c.freeform.status})` : '—'),
        el('td', { 'data-total-db': String(c.metrics.total_coupling_db ?? ''), title: 'P9 Total Coupling 손실(편광 평균): Mode η × Fresnel·반사면·Port 끝면·흡수' },
          fmt(c.metrics.total_coupling_db ?? null, 2)),
        el('td', {}, fmt(c.metrics.max_3w_footprint_curvature, 3)),
        el('td', {}, fmt(c.metrics.worst_pose_mismatch_db, 2)),
        el('td', {}, kmax ? fmt(1000 / kmax, 2) : '∞'));
      row.addEventListener('click', () => this.store.set({ selected: c.id }));
      return row;
    });
    const near = candidates.some((c) => c.family === 'near_match');
    return el('section', { class: 'card' }, el('h3', {}, `후보 비교 (${candidates.length})`),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
      el('div', { class: 'muted' }, near
        ? 'Near-match는 Frozen Guard 안에서 Overlap을 최대로 한 배치입니다(η < 1). '
        : 'Exact는 두 축 모두 q가 정확히 맞는 배치입니다(η = 1). ',
        'η는 Scalar Paraxial Normalized Mode Overlap이며 Total Coupling이 아닙니다. 비근축 η는 같은 처방을 근축 근사 없이(각스펙트럼 + 실제 곡면 광선) 계산한 값으로, 경사 반사면의 Coma 같은 고차 수차를 포함합니다. 정렬 민감도는 반사면 하나씩 ±5 µm·±1 mrad 오차를 줬을 때의 최악 Gaussian 손실이고, 3w·|κ| 한계는 0.15입니다.'));
  }

  private detail(c: Candidate) {
    const glass = c.scene.mirrors.some((m) => m.tir_possible !== undefined);
    const tensor = c.model === 'qtensor';
    const head = el('tr', {}, ...['반사면', 'Vertex [mm]', tensor ? 'R 주곡률 1 / 2 [mm]' : 'R t / s [mm]', '입사각 [°]', tensor ? 'Aperture 반폭 1 / 2 [mm]' : 'Aperture 반폭 t / s [mm]', tensor ? 'Footprint w 1 / 2 [µm]' : 'Footprint w t / s [µm]', ...(glass ? ['반사 방식'] : [])].map((h) => el('th', {}, h)));
    const rows = c.scene.mirrors.map((m) => el('tr', {},
      el('td', {}, m.id), el('td', { class: 'mono' }, m.vertex_mm.map((v) => fmt(v, 4)).join(', ')),
      el('td', {}, m.radius_of_curvature_ts_mm.map((r) => (r === null ? '∞' : fmt(r, 3))).join(' / ')),
      el('td', {}, fmt(m.incidence_deg, 2)), el('td', {}, m.half_aperture_ts_mm.map((a) => fmt(a, 4)).join(' / ')),
      el('td', {}, m.beam_footprint_radius_ts_um.map((w) => fmt(w, 2)).join(' / ')),
      ...(glass ? [el('td', { 'data-tir': String(m.tir_possible) }, m.tir_possible ? 'TIR 가능(뒤가 외부 매질일 때)' : '반사 Coating 필요')] : [])));
    const chips = el('div', { class: 'chips' }, ...Object.entries(c.status).map(([key, value]) =>
      el('span', { class: `chip st-${value}` }, `${STATUS_LABEL[key] ?? key}: ${value}`)));
    return el('section', { class: 'card', 'data-detail': c.id }, el('h3', {}, `${c.id} 상세`),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)), chips,
      ...(c.nonparaxial_check?.status ? [el('div', { class: 'muted', 'data-nonparaxial-detail': c.nonparaxial_check.status },
        c.nonparaxial_check.status === 'Uncomputed' ? '비근축 검산: 계산 안 됨'
          : c.nonparaxial_check.status === 'Outside domain'
            ? `비근축 검산 범위 밖: 곡면 반사면이 Waist에서 ${fmt(c.nonparaxial_check.rayleigh_distance ?? null, 1)} z_R(< 10) 거리라 광선(Debye) 검산은 크게 낮게 나옵니다. `
              + `근축 η ${fmt(c.metrics.normalized_mode_overlap, 4)}를 쓰고 곡면 보정은 하지 않습니다(P12).`
          : (c.nonparaxial_check.method ?? '').startsWith('physical optics')
            ? `Physical Optics 검산 η ${fmt(c.nonparaxial_check.normalized_mode_overlap ?? null, 4)} (근축 η ${fmt(c.metrics.normalized_mode_overlap, 4)}) · `
              + `격자 ${c.nonparaxial_check.grid ?? '—'}² · 격자 변화 ${(c.nonparaxial_check.grid_change ?? 0).toExponential(1)} · `
              + `반사면이 Waist 가까이 있어(광선 검산 범위 밖) 실제 곡면 위 Port Mode를 Kirchhoff 적분으로 Target 면까지 보냈습니다. 편광·Fresnel 계수 제외`
          : `비근축 Scalar 검산 η ${fmt(c.nonparaxial_check.normalized_mode_overlap ?? null, 4)} (근축 η ${fmt(c.metrics.normalized_mode_overlap, 4)}) · `
            + `격자 변화 ${(c.nonparaxial_check.grid_change ?? 0).toExponential(1)} · Aperture 밖 Power ${(c.nonparaxial_check.clipped_power_fraction ?? 0).toExponential(1)} · `
            + '각스펙트럼 + 실제 곡면 광선, 모서리 회절·편광·Fresnel 계수 제외'
            + (c.nonparaxial_check.debye_domain ? ` · ⚠ 반사면이 ${c.nonparaxial_check.debye_domain.near_waist} Waist에서 `
              + `${fmt(c.nonparaxial_check.debye_domain.rayleigh_distance, 1)} z_R: 광선 검산 범위 밖이라 보통 낮게 나옵니다(Lens Family는 P4 규칙 유지, P12)` : ''))] : []),
      ...(c.freeform?.reflectors ? [this.freeform(c)] : []),
      ...(tensor && c.ray_transfer_check ? [el('div', { class: 'muted', 'data-model': 'qtensor' },
        `q-tensor 모델(평면 밖 경로): 반사면 곡률 축은 각 반사면의 주곡률 방향입니다(3D에서 확인). Ray-transfer 검산 상대차 `
        + `${c.ray_transfer_check.q_tensor_relative_difference.toExponential(1)}, Symplectic 오차 ${c.ray_transfer_check.symplectic_error.toExponential(1)}`)] : []),
      el('div', { class: 'muted' }, `총 광경로 ${fmt(c.metrics.total_path_mm, 4)} mm${c.metrics.ambient_path_mm ? ` (외부 ${fmt(c.metrics.ambient_path_mm, 4)} mm 포함)` : ''} · 최대 투영 Beam 반경 ${fmt(c.metrics.max_projected_beam_radius_um, 2)} µm · Mode mismatch ${fmt(c.metrics.mode_mismatch_db, 4)} dB`));
  }

  private fabricationCard(f: FabricationReview) {
    const side = (x: FabricationSide, key: string) => {
      if (x.eta == null) return el('td', { class: 'warn', title: x.reason ?? '' }, `— ${reasonLabel(x.reason ?? '') || x.reason || ''}`);
      const go = el('button', { class: 'small', 'data-select-candidate': x.candidate_id ?? '' }, '보기') as HTMLButtonElement;
      go.addEventListener('click', () => this.store.set({ selected: x.candidate_id ?? null }));
      return el('td', { class: x.status === 'Computed' ? '' : 'warn', 'data-fab-side': key },
        `η ${fmt(x.eta, 4)} · Ø ${fmt(x.diameter_um ?? null, 0)} µm · ${x.form ?? ''} ↔ ${x.partner ?? ''} `, go);
    };
    const head = el('tr', {}, ...['제조 방식', '분류', '재료', 'Source 쪽 Lens', 'Target 쪽 Lens'].map((h) => el('th', {}, h)));
    const rows = f.comparison.map((r) => el('tr', { 'data-fab-row': r.profile }, el('td', {}, r.label), el('td', {}, r.category),
      el('td', {}, r.material), side(r.source, 'source'), side(r.target, 'target')));
    const limits = f.profiles.map((p) => el('tr', {}, el('td', {}, p.label), el('td', {}, p.forms.join(', ')),
      el('td', {}, `${p.material} (${p.material_provenance === 'literature' ? '문헌' : '가정'})`),
      el('td', {}, Object.entries(p.limits).map(([k, v]) => `${k} ${v.value} (${v.provenance === 'literature' ? '문헌' : '가정'})`).join('; ')),
      el('td', { class: 'muted' }, p.notes)));
    return el('section', { class: 'card', 'data-card': 'fabrication' }, el('h3', {}, '제조 방식 비교 (P7b)'),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
      el('div', { class: 'muted' }, '각 방식을 한쪽 Lens에 썼을 때 가장 좋은 근접장 η(상대 Lens는 다른 방식도 허용)입니다. — 는 그 방식으로 만들 수 없는 이유입니다.'),
      el('details', {}, el('summary', {}, '제조 방식 프로파일·출처'),
        el('table', { class: 'grid-table' }, el('thead', {}, el('tr', {}, ...['방식', 'Lens 형태', '재료', '제약', '비고'].map((h) => el('th', {}, h)))),
          el('tbody', {}, ...limits))));
  }

  /** P13: design progress (stage, work items, elapsed and expected time) with a cancel button. */
  private progress() {
    const job = this.store.state.job;
    const card = el('section', { class: 'card busy', 'data-card': 'progress' });
    if (!job) { card.append('계산 시작 중…'); return card; }
    const expected = expectedDuration(this.store.state.doc.title);
    const frac = job.stages ? Math.min(1, (job.stage_index - 1 + (job.total ? job.done / job.total : 0)) / job.stages) : 0;
    const bar = el('div', { class: 'progress-bar' }, el('div', { class: 'progress-fill', style: `width:${(100 * frac).toFixed(1)}%` }));
    const cancel = el('button', { class: 'small danger', 'data-action': 'cancel-design' }, '취소');
    cancel.addEventListener('click', () => { cancel.setAttribute('disabled', ''); cancel.textContent = '취소 중…'; void api.designCancel(job.job); });
    card.append(el('div', { class: 'card-head' }, el('strong', {}, `계산 중 · ${job.stage_index}/${job.stages || 8} ${job.stage}`), cancel), bar,
      el('div', { class: 'muted', 'data-progress': '' }, `경과 ${fmt(job.elapsed_seconds, 1)} s${job.total ? ` · 이 단계 ${job.done}/${job.total}` : ''}`
        + (expected ? ` · 같은 입력의 지난 실행 ${fmt(expected, 0)} s` : '')));
    return card;
  }

  /** P12: lens shape tolerances of the selected close-lens pair, from the near-field check on perturbed shapes. */
  private shapeCard(c: Candidate) {
    const ls = c.lens_shape!;
    const card = el('section', { class: 'card', 'data-card': 'lens-shape' }, el('h3', {}, `Lens 형상 공차 — ${c.id} (P12)`));
    if (ls.status !== 'Computed') {
      card.append(el('div', { class: 'muted' }, `계산 안 됨: ${ls.reason ?? ls.status}`));
      return card;
    }
    const lensKo = { source: 'Source 쪽 Lens', target: 'Target 쪽 Lens' };
    const head = el('tr', {}, ...['Lens', '면', '항목', '가정 공차 ±', '공차 끝 손실 [dB] (− / +)', '±1 dB 허용치'].map((h) => el('th', {}, h)));
    const rows = ls.terms!.map((t) => el('tr', { 'data-shape-term': `${t.lens}.${t.term}`, class: t === ls.dominant || (ls.dominant && t.term === ls.dominant.term && t.lens === ls.dominant.lens && t.surface === ls.dominant.surface) ? 'warn' : '' },
      el('td', {}, lensKo[t.lens]), el('td', {}, t.surface ?? '—'), el('td', {}, t.term_ko),
      el('td', {}, `${fmt(t.tolerance, 3)} ${t.unit}`),
      el('td', {}, `${fmt(t.loss_db_at_tolerance, 4)} (${t.loss_db_minus_plus.map((v) => fmt(v, 4)).join(' / ')})`),
      el('td', { title: t.one_db_check_db != null ? `그 값에서 Field 검산 손실 ${fmt(t.one_db_check_db, 3)} dB` : '' },
        t.one_db_tolerance == null ? (t.one_db_beyond_limit ? '> 50 × 가정 공차' : '—')
          : t.one_db_limit === 'geometry' ? `≥ ${fmt(t.one_db_tolerance, 3)} ${t.unit} (그 이상은 Lens 형상이 깨짐, 손실 ${fmt(t.one_db_check_db, 2)} dB)`
            : t.one_db_converged === false ? `≥ ${fmt(t.one_db_tolerance, 3)} ${t.unit} (손실 ${fmt(t.one_db_check_db, 2)} dB까지 확인)`
              : `${fmt(t.one_db_tolerance, 3)} ${t.unit}`)));
    const mc = ls.monte_carlo!;
    const d = ls.dominant!;
    card.append(el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
      el('div', { 'data-shape-mc': '' }, `모든 항목 동시(Monte Carlo ${mc.samples}회, ± 균일): 손실 중앙값 ${fmt(mc.median_db, 3)} dB · p90 ${fmt(mc.p90_db, 3)} dB · `
        + `p99 ${fmt(mc.p99_db, 3)} dB · 최대 ${fmt(mc.max_db, 3)} dB · 1 dB 이내 ${fmt(100 * mc.yield_1db, 1)} % · 0.5 dB 이내 ${fmt(100 * mc.yield_0p5db, 1)} %`),
      el('div', {}, `가장 민감한 항목: ${lensKo[d.lens]} ${d.surface ?? ''} ${d.term_ko} (공차 끝에서 ${fmt(d.loss_db_at_tolerance, 3)} dB). `
        + `기준 η ${fmt(ls.nominal_eta ?? null, 4)}(같은 표본화)에 대한 손실입니다.`),
      el('div', { class: 'muted' }, `공차 출처: 형상 오차 PV는 Glass molding 문헌 값(Gao 2025, 0.22–0.38 µm)을 모든 방식에 적용, 나머지는 가정입니다. `
        + '왼쪽 "Lens 형상 공차"에서 바꿉니다. 각 공차는 근접장 Field 검산을 다시 돌려 구했고, ±1 dB 허용치는 그 검산에서 1 ± 0.05 dB가 되는 값입니다. '
        + `빠진 것: Lens 위치 오차(배열 Monte Carlo, P8), 비회전 형상 오차(비점·Coma), 거칠기, 재료 굴절률 오차.`));
    return card;
  }

  private closeLens(c: Candidate) {
    const info = c.close_lens!;
    const wc = c.wave_check;
    const form: Record<string, string> = { singlet: '독립 Lens(양면 비구면)', singlet2: '독립 Lens(양면 비구면)', singlet1: '독립 Lens(한 면, 판 위)',
      surface: '기판 면에 형성한 Lens', bonded: 'Port 끝면 접합 Lens', grin: 'GRIN Fiber Lens', none: 'Lens 없음' };
    const head = el('tr', {}, ...['위치', '형태', '지름 [µm]', '초점거리 [µm]', '재료', 'Port–Lens [µm]'].map((h) => el('th', {}, h)));
    const rows = (['source', 'target'] as const).map((side) => {
      const d = info[side];
      return el('tr', { 'data-close-lens': side }, el('td', {}, side === 'source' ? 'Source 쪽' : 'Target 쪽'),
        el('td', {}, (form[d.form] ?? d.form) + (d.profile_label ? ` · ${d.profile_label}` : '')),
        el('td', {}, d.form === 'none' ? '—' : fmt(2 * d.clear_radius_um, 1)), el('td', {}, d.form === 'none' ? '—' : fmt(d.focal_length_um, 1)),
        el('td', {}, d.material ? `${d.material}${d.material_index ? ` (n ${fmt(d.material_index, 4)})` : ''}` : '기판 재료'),
        el('td', {}, fmt(d.port_distance_um ?? null, 1)));
    });
    const margins = info.substrate_margins_um;
    return el('div', { 'data-close-lens-detail': c.id },
      el('div', { class: 'subhead' }, '근접 Lens (P7a)'),
      el('table', { class: 'grid-table' }, el('thead', {}, head), el('tbody', {}, ...rows)),
      el('div', { class: 'muted', 'data-wave-check': wc?.status ?? '' },
        `근접장 검산(Radial 각스펙트럼 + 면 Slab 광선) η ${fmt(wc?.normalized_mode_overlap ?? null, 4)} (${wc?.status ?? '—'}) · `
        + `수렴 변화 ${(wc?.convergence_change ?? 0).toExponential(1)} (기준 ${wc?.convergence_limit ?? '—'}) · Aperture 밖 Power ${(wc?.clipped_power_fraction ?? 0).toExponential(1)} · 근축 η ${fmt(c.metrics.normalized_mode_overlap, 4)}`),
      ...(margins ? [el('div', { class: 'muted' }, '기판 여유: ' + Object.entries(margins).map(([k, v]) =>
        `${({ above_um: '상면까지', below_um: '하면까지', cavity_um: 'Cavity' } as Record<string, string>)[k] ?? k} ${fmt(v, 1)} µm`).join(' · '))] : []));
  }

  private rejections(counts: Record<string, number>, total?: number, elapsed?: number) {
    const sum = total ?? Object.values(counts).reduce((a, b) => a + b, 0);
    const rows = Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([key, n]) => el('tr', {},
      el('td', {}, key === 'ok' ? 'Exact 해, 모든 Guard·제약 통과' : reasonLabel(key.split(': ').slice(1).join(': ')) || key),
      el('td', {}, String(n)), el('td', {}, `${fmt((100 * n) / sum, 1)}%`)));
    return el('details', { class: 'card', 'data-rejections': '' },
      el('summary', {}, `탐색 결과 분포 (${sum}개 배치${elapsed !== undefined ? ` · ${fmt(elapsed, 1)} s` : ''})`),
      el('table', { class: 'grid-table' }, el('thead', {}, el('tr', {}, el('th', {}, '판정'), el('th', {}, '개수'), el('th', {}, '비율'))), el('tbody', {}, ...rows)),
      el('div', { class: 'muted' }, '두 반사면 배치는 a(Source→M1)와 c(M2→Target) 두 길이로 정해집니다. 아래 "탐색 지도"에서 위치별 판정을 볼 수 있습니다.'));
  }

  private limits(result: Result) {
    return el('details', { class: 'card' }, el('summary', {}, '계산하지 않은 항목과 모델 한계'),
      el('ul', {}, ...(result.uncomputed ?? []).map((u) => el('li', {}, `Uncomputed · ${u}`)),
        ...(result.limitations ?? []).map((l) => el('li', {}, l))));
  }
}

function sup(n: number) {
  return '⁰¹²³⁴'[n] ?? String(n);
}

/** P13: cards hidden in the basic mode. */
function advanced<T extends HTMLElement>(node: T): T {
  node.setAttribute('data-advanced', '');
  return node;
}
