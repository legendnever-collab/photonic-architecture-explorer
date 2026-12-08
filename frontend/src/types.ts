// Mirrors docs/DESIGN_DOCUMENT.md. Lengths in mm, beam radii in µm.

export type Vec3 = [number, number, number];
export type Provenance = 'measured' | 'supplied' | 'independently_validated' | 'simulated' | 'assumed' | 'synthetic';

export interface Evidence { provenance: Provenance; source: string }

export interface PortSpec {
  label: string;
  preset: string | null;
  position_mm: Vec3;
  direction: Vec3;
  sagittal_axis: Vec3;
  mfd_um: [number, number];
  wavefront_curvature_per_m: [number, number];
  evidence: { placement?: Evidence; mode?: Evidence; phase?: Evidence };
  medium?: Medium;
  attach?: PortAttach | null;   // P13: placed on a face of the Substrate or a body (resolved in the browser)
}

/** P13: a Port fixed to a face. Offsets along the face axes (u, v) from the face centre, standoff along the outward
 * normal. `direction` 'out' = along the outward normal, 'in' = into the face. */
export interface PortAttach { body: string; face: Face; u_mm: number; v_mm: number; standoff_um: number; direction: 'out' | 'in' }
export type Face = '+x' | '-x' | '+y' | '-y' | '+z' | '-z';

/** P13: package body (axis-aligned box, or cylinder along X/Y/Z with size = [diameter, diameter, length]). */
export interface Body {
  id: string; label: string; kind: 'box' | 'cylinder'; center_mm: Vec3; size_mm: Vec3; axis?: 'x' | 'y' | 'z';
  material?: string | null; role?: 'keepout' | 'reference'; hidden?: boolean; locked?: boolean; color?: string;
}

export type Medium = 'ambient' | 'block' | 'lens';

/** One glass block bounded by a planar top surface (and an optional parallel bottom). */
export interface MediumBlock {
  label?: string;
  index: number;
  surface_point_mm: Vec3;
  surface_normal: Vec3;   // points out of the block, into the ambient medium
  thickness_mm?: number | null;
  index_source?: Evidence;
  size_mm?: [number, number] | null;   // P13: lateral size of the top face (block_axes), centred on surface_point_mm
  material?: string | null;            // P13: library or user material id
}

export type PortName = 'source' | 'target';

export interface BoxMm { label?: string; min: Vec3; max: Vec3 }

export type BodyKind = 'auto' | 'halfspace' | 'fiber' | 'box' | 'none';
export interface PortBodySpec { kind?: BodyKind; diameter_um?: number | null; width_um?: number | null; height_um?: number | null; length_mm?: number | null }

export interface Constraints {
  port_body_halfspace?: boolean;
  port_bodies?: { source?: PortBodySpec; target?: PortBodySpec };
  envelope_mm?: BoxMm | null;
  keepouts_mm?: BoxMm[];
  clearance_um?: number;
  max_incidence_deg?: number;
  min_radius_of_curvature_mm?: number | null;
  source?: string;
  substrate?: SubstrateSpec | null;
}

/** P7a substrate: lens bodies stay inside the slab (top height along the normal, thickness) and the optional cavity. */
export interface SubstrateSpec { normal?: Vec3; top_mm: number; thickness_mm: number; cavity_mm?: BoxMm | null }

/** P7a close-lens limits. */
export interface LensDesignSpec { max_diameter_um?: number | null; max_thickness_um?: number | null; aperture_margin?: number;
  fill?: number; forms?: ('singlet' | 'surface' | 'bonded' | 'grin' | 'none')[]; fabrication?: 'all' | string[];
  material_index?: number | null; material_label?: string; material_source?: string; material?: string | null;
  shape_tolerances?: Partial<Record<ShapeToleranceKey, number>> }
export type ShapeToleranceKey = 'radius_pct' | 'conic' | 'vertex_um' | 'form_pv_um' | 'shrinkage_pct' | 'samples';
/** P12: lens shape tolerances of the selected close-lens pair (field check on perturbed shapes). */
export interface LensShapeTerm { term: string; term_ko: string; lens: 'source' | 'target'; surface: string | null; unit: string;
  tolerance: number; loss_db_at_tolerance: number; loss_db_minus_plus: [number, number]; one_db_tolerance: number | null;
  one_db_beyond_limit: boolean; one_db_check_db: number | null;
  one_db_converged?: boolean; one_db_limit?: 'geometry' | null }
export interface LensShape { status: string; reason?: string; nominal_eta?: number; terms?: LensShapeTerm[]; dominant?: LensShapeTerm;
  tolerances?: Record<string, { value: number; provenance: string; source: string }>;
  monte_carlo?: { samples: number; failed: number; median_db: number; p90_db: number; p99_db: number; max_db: number; yield_1db: number; yield_0p5db: number };
  method?: string; omits?: string }

/** P7b manufacturing-profile comparison. */
export interface FabricationSide { status: string; eta: number | null; form?: string; diameter_um?: number; partner?: string;
  candidate_id?: string; reason?: string | null }
export interface FabricationRow { profile: string; label: string; category: string; material: string; forms: string[];
  source: FabricationSide; target: FabricationSide }
export interface FabricationLimit { value: number; provenance: string; source: string }
export interface FabricationProfile { key: string; label: string; category: string; forms: string[]; material: string;
  material_source?: string; material_provenance: string; limits: Record<string, FabricationLimit>; notes: string }
export interface FabricationReview { profiles: FabricationProfile[]; comparison: FabricationRow[] }

export interface DesignDocument {
  schema: 'pae.design/1';
  title: string;
  scenario?: string | null;
  description?: string;
  wavelength_nm: number;
  ambient_index: number;
  ports: Record<PortName, PortSpec>;
  constraints?: Constraints;
  medium_block?: MediumBlock | null;
  families?: { lens_two_reflector?: 'auto' | 'compare' | 'off'; rank?: 'mode' | 'total' };
  tolerances?: Partial<Record<ToleranceKey, number>>;
  array?: ArraySpec | null;
  lens_design?: LensDesignSpec | null;
  losses?: LossOptions | null;
  bodies?: Body[];               // P13
}

/** P9: loss budget options (coatings, mirror, Port facets, absorption). */
export interface LossOptions {
  lens_coating?: 'uncoated' | 'ar'; block_coating?: 'uncoated' | 'ar';
  mirror?: 'gold' | 'silver' | 'aluminum' | 'ideal' | 'tir'; ar_reflectance?: number;
  port_facets?: 'fibre' | 'none' | { source?: number | null; target?: number | null };
  absorption_db_per_mm?: Partial<Record<'lens' | 'block' | 'ambient' | 'relay', number>>;
  port_internal?: Partial<Record<'source' | 'target', PortInternalLoss>>;   // P12: Edge coupler / taper (entered)
}
export interface PortInternalLoss { db?: number; db_s?: number; db_t?: number; label?: string; source?: string }
export interface LossItem { item: string; db: number; count: number | null; detail: string }
export interface LossBudget {
  status: string; reason?: string; eta_mode?: number; items?: LossItem[];
  interfaces?: { kind: string; class: string; n1?: number; n2?: number; incidence_deg?: number; T_s: number; T_p: number; T_mean: number; detail: string }[];
  transmission?: { s_axis: number; t_axis: number; average: number };
  total_coupling?: { s_axis: number; t_axis: number; average: number };
  total_db?: { s_axis: number; t_axis: number; average: number };
  pdl_db?: number | null; polarization_kept?: { s_axis: number; t_axis: number };
  options?: Record<string, unknown>; meaning?: string;
}
export interface ChannelBudget {
  status: string; reason?: string; candidate_id?: string; fixed_db?: number; fixed_items?: LossItem[]; worst_total_db?: number | null;
  channels?: { channel: number; mode_db: number | null; position_p90_db: number | null; fixed_db: number; total_db: number | null }[]; meaning?: string;
}

/** P6a multi-channel array (centre channel = the designed candidate). */
export interface WaveCheck { status: string; normalized_mode_overlap?: number; convergence_change?: number; convergence_limit?: number;
  clipped_power_fraction?: number; folded_power_fraction?: number; samples?: number; method?: string; omits?: string }
export interface CloseLensSide { form: 'singlet' | 'singlet1' | 'singlet2' | 'surface' | 'bonded' | 'grin' | 'none'; clear_radius_um: number;
  focal_length_um: number; profile?: string | null; profile_label?: string | null;
  material?: string | null; material_index?: number | null; port_distance_um?: number; thickness_um?: number; rim_sag_um?: number }
export interface CloseLensInfo { forms: string[]; labels: string[]; source: CloseLensSide; target: CloseLensSide;
  substrate_margins_um?: Record<string, number> | null }

export type PositionErrorKey = 'source_channel_um' | 'lens_channel_um' | 'target_channel_um' | 'array_shift_um' | 'array_axial_um'
  | 'array_rotation_mrad';
export interface ArraySpec { channels: number; pitch_um: number; target_pitch_um?: number | null; source_axis?: Vec3; target_axis?: Vec3;
  rows?: number; row_pitch_um?: number | null; target_row_pitch_um?: number | null; row_axis?: Vec3; target_row_axis?: Vec3;
  position_errors?: Partial<Record<PositionErrorKey | 'trials', number>> }

export interface ArrayChannel { channel: number; row?: number; column?: number; row_offset_um?: number; target_channel: number; offset_um: number; eta: number; clipped: number; eta_total: number;
  loss_db: number; eta_matched: number; landing_um?: number; chief_angle_mrad?: number }
export interface ArrayCandidateRow { candidate_id: string; family?: string; status: string; reason?: string; centre_eta?: number;
  shared_worst_eta?: number; shared_matched_worst_eta?: number; magnification?: number | null; max_chief_angle_mrad?: number | null;
  channel_order?: string; per_channel_eta?: number | null; widest_element_um?: number; better?: string; score?: number }
export interface ArrayTolerance {
  status: string; reason?: string; trials: number; seed: number; channels: number; sigma: Record<PositionErrorKey, number>;
  provenance: Record<string, { kind: string; source: string }>; nominal_loss_db: number;
  worst_channel_loss_db: { p50: number; p90: number; p99: number }; all_channels_loss_db: { p50: number; p90: number };
  extra_loss_db: { worst_p90: number; all_p90: number }; yield_worst_extra: { '0.5_db': number; '1_db': number };
  per_channel: { channel: number; mean_db: number; p90_db: number }[];
  contributions: { error: PositionErrorKey; sigma: number; worst_p90_extra_db: number; all_p90_extra_db: number }[]; meaning: string;
}
export interface ArrayReview {
  status: string; reason?: string; channels: number; pitch_um: number; target_pitch_um?: number; centre_eta?: number;
  columns?: number; rows?: number; row_pitch_um?: number | null; kind?: string; crosstalk_bound_db?: number | null;
  tolerance?: ArrayTolerance | null;
  loss_budget?: ChannelBudget | null;
  candidate_id?: string; recommended_candidate_id?: string; selected_candidate_id?: string | null; score?: number; better?: string;
  candidates?: ArrayCandidateRow[]; meaning?: string;
  shared?: { channels: ArrayChannel[]; worst_eta: number; best_eta: number; uniformity_db: number; widened_by_um: number;
    crosstalk: { from: number; to: number; coupling: number; db: number | null }[]; magnification: number | null;
    implied_target_pitch_um: number | null; image_inverted: boolean; channel_order: string; worst_eta_matched: number;
    max_chief_angle_mrad: number | null };
  per_channel?: { valid: boolean; reason?: string; pitch_um: number; widest_element_um: number; fits: boolean; eta?: number;
    clip_loss_db?: number; spill_to_neighbour?: number; spill_db?: number | null };
}

export interface WhatIfRow {
  parameter: string; label: string; original_mm: number; found_mm: number | null; candidates: number; family: string | null;
  status: 'Found' | 'Not found' | 'Time limit' | 'Skipped'; tried_mm: { value_mm: number; result: string }[];
}
export interface WhatIfResult {
  status: string; document_sha256: string; issues?: { path: string; message: string }[];
  whatif: { grid: number; rows: WhatIfRow[]; elapsed_seconds: number; meaning: string } | null;
}

export type ToleranceKey = 'mirror_translation_um' | 'mirror_rotation_mrad' | 'lens_translation_um' | 'lens_axial_um'
  | 'lens_rotation_mrad' | 'bond_translation_um' | 'bond_rotation_mrad';
export interface AlignmentStats { median_db: number; p90_db: number; p99_db: number; yield_1db: number; yield_0p5db: number }
export interface AlignmentOption extends AlignmentStats {
  body: string; kind: string; dofs: 'translation' | 'rotation'; max_travel: number[]; travel_unit: string; practical: boolean;
}
export interface AlignmentStudy {
  status?: string; reason?: string; model: string; samples: number; distribution: string;
  tolerances: Record<ToleranceKey, number>; passive: AlignmentStats; active: AlignmentOption[];
  best_compensator: AlignmentOption | null; active_range: { translation_um: number; rotation_mrad: number };
  single: { body: string; dof: string; tolerance: number; unit: string; loss_db: number }[];
}

export interface FamilyRow {
  key: string; label: string; elements: number; status: string; count: number; reason: string | null;
  best_eta: number | null; best_reflector_pose_db: number | null; lens_decenter_1db_um: number | null;
  selected: boolean; why: string | null; mode?: string; rank_by?: 'mode' | 'total'; passive_yield_1db?: number | null; active_p90_db?: number | null;
}
export interface LensPose {
  grid: number; reflectors_worst_loss_db: number; steps: { decenter_um: number; axial_um: number; tilt_mrad: number };
  lenses: { id: string; decenter_loss_db: number; axial_loss_db: number; tilt_loss_db: number;
    decenter_1db_um: number | null; axial_1db_um: number | null; tilt_1db_mrad: number | null }[];
}

export interface Preset {
  id: string;
  label: string;
  process: string;
  material: string;
  wavelength_nm: number;
  mfd_lateral_um: number;
  mfd_vertical_um: number;
  mode_provenance: Provenance;
  source: string;
  url: string | null;
  axis_note: string;
  phase_note: string;
}

export interface ScenarioEntry {
  id: string;
  title: string;
  file: string | null;
  decision: string;
  expect: { status: string; reason_contains?: string; target?: { status: string; phase: string } };
}

export interface ModeAxis {
  axis: 't' | 's';
  radius_um: number;
  waist_radius_um: number;
  waist_distance_mm: number;
  rayleigh_range_mm: number;
  divergence_rad: number;
  curvature_per_m: number;
}

export interface PortScene {
  name: PortName;
  position_mm: Vec3;
  direction: Vec3;
  sagittal_axis: Vec3;
  t_axis: Vec3;
  mode: ModeAxis[];
  divergence_guard: { status: 'Pass' | 'Fail'; max_divergence_rad: number; limit_rad: number; min_waist_mfd_um: number };
}

export interface MirrorScene {
  id: string;
  vertex_mm: Vec3;
  normal: Vec3;
  t_axis: Vec3;
  s_axis: Vec3;
  curvature_ts_per_m: [number, number];
  radius_of_curvature_ts_mm: [number | null, number | null];
  half_aperture_ts_mm: [number, number];
  incidence_deg: number;
  beam_footprint_radius_ts_um: [number, number];
  surface_grid_mm: Vec3[][];
  surface_grid_corrected_mm?: Vec3[][];  // P4: quadric + coma-correcting sag terms
  max_sag_change_um?: number;
  tir_possible?: boolean;
}

export interface Segment { start_mm: Vec3; end_mm: Vec3; length_mm: number; direction: Vec3; t_axis: Vec3; s_axis: Vec3; medium?: Medium }
/** General astigmatic beams (q-tensor): true 1/e² semi-axes; angle of the major axis from the segment t axis. */
export interface BeamEllipse { major_um: number; minor_um: number; angle_rad: number }
export interface BeamSample { segment: number; distance_mm: number; point_mm: Vec3; radius_t_um: number; radius_s_um: number; medium?: Medium; ellipse?: BeamEllipse; curvature_ts_per_m?: [number, number] }

/** P4 Lens Family: a rotationally symmetric two-asphere micro-lens (outline polylines in mm). */
export interface LensScene {
  id: string; side: PortName | 'middle'; flat_vertex_mm: Vec3; curved_vertex_mm: Vec3; axis: Vec3; focal_length_um: number;
  thickness_um: number; clear_radius_um: number; port_distance_um?: number; relative_index: number; outline_mm: Vec3[][];
  kind?: 'cylindrical'; profile_axis?: Vec3; half_length_um?: number;
  material?: string; material_source?: string; uncoated_transmission?: number | null;
}
export interface LensCheck {
  max_direction_rad: number; max_sine_condition_error_m: number; rays_alive: boolean; checked_to_angle_rad: number;
  fitted_to_angle_rad: number; clear_radius_m: number; passes_to_sine?: number;
}

export interface CandidateScene {
  lenses?: LensScene[];
  mirrors: MirrorScene[];
  path: { points_mm: Vec3[]; segments: Segment[]; total_length_mm: number; surface_point_mm?: Vec3 };
  beam: { definition: string; samples: BeamSample[]; model?: 'qtensor' };
}

export interface Candidate {
  id: string;
  rank: number;
  role: string | null;
  roles: string[];
  role_labels: string[];
  family: 'exact' | 'near_match' | 'lens_two_reflector' | 'direct_free' | 'direct_lens_pair' | 'direct_anamorphic' | 'single_reflector'
    | 'lens_single_reflector' | 'three_reflector' | 'lens_three_reflector' | 'close_lens';
  close_lens?: CloseLensInfo;
  wave_check?: WaveCheck;
  mode_trace?: import('./modeview').ModeTrace;   // P12
  lens_shape?: LensShape;                         // P12
  substrate_check?: { status: 'Pass' | 'Fail'; problems: string[]; size_mm: [number, number]; note?: string };   // P13
  review?: boolean;          // P4 Lens Family candidate not accepted (shown in the Lens card only)
  accepted?: boolean;        // P4 Lens Family candidate accepted as Computed (non-paraxial η, constraints)
  review_status?: string;
  theta_out_rad?: number;
  lens_checks?: LensCheck[];
  lens_constraint?: string | null;
  lens_pose?: LensPose | null;
  alignment?: AlignmentStudy | null;
  fit_history?: { step: string; eta: number }[];
  model?: 'separable' | 'qtensor';
  freeform?: {
    status: string; normalized_mode_overlap?: number; grid_change?: number; constraint?: string | null; reason?: string;
    reflectors?: { id: string; max_sag_change_um: number; terms: { u_power: number; v_power: number; coefficient_si: number }[];
      correction_size?: Record<'footprint' | 'aperture', { pv_um: number; rms_um: number; max_slope_mrad: number }> }[];
    pose?: { quadric_worst_loss_db: number | null; corrected_worst_loss_db: number | null; cases: string };
    surface?: string; meaning?: string;
  } | null;
  nonparaxial_check?: { status: string; normalized_mode_overlap?: number; grid_change?: number; clipped_power_fraction?: number; method?: string; omits?: string;
    rayleigh_distance?: number; near_waist?: string; reason?: string; grid?: number; ray_check?: { status: string; rayleigh_distance?: number };
    debye_domain?: { rayleigh_distance: number; near_waist: string; note: string } } | null;
  ray_transfer_check?: { q_tensor_relative_difference: number; symplectic_error: number; method: string } | null;
  parameters_mm: { a?: number; b?: number; c?: number };
  metrics: {
    max_abs_curvature_per_m: number | null;
    worst_pose_mismatch_db: number | null;
    total_path_mm: number;
    ambient_path_mm?: number;
    normalized_mode_overlap: number | null;
    nonparaxial_overlap?: number | null;
    corrected_nonparaxial_overlap?: number | null;
    total_coupling?: number | null;
    total_coupling_db?: number | null;
    mode_mismatch_db: number | null;
    max_projected_beam_radius_um: number;
    max_3w_footprint_curvature: number;
    footprint_curvature_limit: number;
    incidence_deg: number[];
    radius_of_curvature_ts_mm: [number | null, number | null][];
  };
  status: Record<string, string>;
  scene: CandidateScene;
  loss_budget?: LossBudget | null;
}

export interface Issue { path: string; message: string }

export interface Guidance { kind: string; phase?: string; port?: string; level?: 'info' | 'warning'; message: string; values?: Record<string, unknown> }

export interface StudyCase {
  a_mm: number; c_mm: number; total_path_mm: number; max_3w_footprint_curvature: number; max_divergence_rad: number;
  incidence_deg: number[]; paraxial_overlap: number; nonparaxial_overlap: number; nonparaxial_status: string; clipped_power_fraction: number;
}
export interface NonparaxialStudy { status: string; cases: StudyCase[]; meaning?: string; message?: string; reason?: string }

export interface SearchMap {
  a_mm: number[];
  c_mm: number[];
  cells: { status: string; reason: string; slope: number | null; path_m: number | null }[];
  near_match: { a_mm: number; c_mm: number; eta: number }[];
  slope_limit: number;
}

export interface Crossing {
  side: 'source' | 'target';
  surface_point_mm: Vec3;
  ambient_length_mm: number;
  incidence_deg: number;
  refraction_deg: number;
  q_scale_ts: [number, number];
  fresnel_transmission_uncoated: { s: number; p: number; mean: number };
  meaning: string;
}

export interface Result {
  schema: 'pae.result/1';
  status: 'Computed' | 'Fail' | 'Uncomputed' | 'Invalid' | 'Preview';
  reason?: string | null;
  issues?: Issue[];
  document_sha256: string | null;
  engine_input_sha256?: string;
  selected_candidate_id?: string | null;
  ports: { frame_id: string; ports: PortScene[] } | null;
  candidates: Candidate[];
  family?: 'exact' | 'near_match' | null;
  relay_medium?: Medium;
  crossing?: Crossing | null;
  guidance?: Guidance[];
  nonparaxial_study?: NonparaxialStudy | null;
  families?: FamilyRow[];
  array?: ArrayReview | null;
  fabrication?: FabricationReview | null;
  port_fields?: Record<string, PortFieldInfo> | null;
  lens_review?: { status: string; candidates: Candidate[]; fail_reasons?: string[]; meaning?: string;
    accept_rule?: { min_nonparaxial_overlap: number } } | null;
  search?: {
    status?: string; reason?: string; grid_points?: number; exact_feasible?: number; near_match_feasible?: number;
    screening_counts?: Record<string, number>; elapsed_seconds?: number; policy?: string; map?: SearchMap | null;
    closest_exact?: { a_m: number; c_m: number; max_footprint_slope: number; limit: number } | null;
  };
  limitations?: string[];
  uncomputed?: string[];
}

/** P10: a sampled-field or grating Port reduced to its best-overlap Gaussian. */
export interface PortFieldInfo {
  kind: 'field' | 'grating'; content: number; content_db: number; mfd_um: number[]; wavefront_curvature_per_m: number[];
  offset_um: number[]; tilt_mrad: number[]; tilt_applied_mrad: number; samples: number[]; position_mm: number[]; direction: number[];
  emission_angle_deg?: number; grating_start_before_centre_um?: number;
}

/** P13: design job progress (/api/design/start, /api/design/status). */
export interface JobStatus { job: string; state: 'running' | 'done' | 'cancelled' | 'error'; stage: string; stage_index: number;
  stages: number; done: number; total: number; elapsed_seconds: number; result?: Result | null; error?: string | null }

/** P13: edit tool response (/api/evaluate). */
export interface EvaluateBody { body: string; kind: string; translation_axes?: Vec3[]; rotation_axes?: Vec3[];
  translation_um: Vec3; rotation_mrad: [number, number] }
export interface Evaluation { status: string; reason?: string | null; model?: string; bodies?: EvaluateBody[];
  chief_loss_db?: number | null; linear_loss_db?: number; chief_error?: { offset_um: number[]; tilt_mrad: number[] } | null;
  ray_check?: { status: string; nominal_eta?: number; moved_eta?: number; loss_db?: number; reason?: string; rayleigh_distance?: number };
  field_check?: { nominal_eta: number; moved_eta: number | null; loss_db: number | null };
  compensation?: { body: string; translation_um: Vec3; rotation_mrad: [number, number]; chief_loss_db: number | null; linear_loss_db: number; note: string } }
