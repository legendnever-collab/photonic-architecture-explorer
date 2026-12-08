"""Design Document v1 (`pae.design/1`): the single user-facing input record.

The Workspace, the JSON API and the scenario fixtures all exchange this document.
It uses engineering units (mm, µm, nm) and carries provenance for every Port
quantity. `to_engine_input` converts it, without defaults or normalization, into
the existing M3A-1 two-Port contract that the validated engine consumes.

P3 adds an optional `medium_block` (one glass block with a planar surface) and a
per-Port `medium`. `to_engine_problem` turns a Port on the other side of the surface
into an equivalent Port just inside the block (media.py), so the relay is solved in
one homogeneous medium.
"""

import hashlib
import json
import math

from .external import CONVENTION, PROVENANCE

SCHEMA = 'pae.design/1'
PORT_NAMES = ('source', 'target')
EVIDENCE_KEYS = ('placement', 'mode', 'phase')
UNIT_TOLERANCE = 1e-10  # same tolerance as the engine's unit-vector check
DEFAULT_EVIDENCE = {
    'placement': {'provenance': 'assumed', 'source': 'User placement in the Design Document'},
    'mode': {'provenance': 'assumed', 'source': 'User-entered Gaussian MFD'},
    'phase': {'provenance': 'assumed', 'source': 'User-entered wavefront curvature at the external reference plane'},
}


class DocumentError(ValueError):
    """Structural problems; `issues` lists every problem found, not only the first."""

    def __init__(self, issues):
        self.issues = issues
        super().__init__('; '.join(f"{i['path']}: {i['message']}" for i in issues))


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _vector(issues, node, key, size, path, *, unit=False, positive=False):
    value = node.get(key) if isinstance(node, dict) else None
    label = f'{path}.{key}'
    if not isinstance(value, list) or len(value) != size or not all(_finite(v) for v in value):
        issues.append({'path': label, 'message': f'{size}개의 유한한 숫자가 필요합니다'})
        return None
    if positive and min(value) <= 0:
        issues.append({'path': label, 'message': '양수가 필요합니다'})
        return None
    if unit and abs(math.sqrt(sum(v * v for v in value)) - 1) > UNIT_TOLERANCE:
        issues.append({'path': label, 'message': '단위 벡터가 필요합니다(자동 정규화하지 않음)'})
        return None
    return value


def validate_document(document):
    """Return a list of {path, message}; an empty list means structurally valid."""
    issues = []
    if not isinstance(document, dict):
        return [{'path': '$', 'message': 'JSON object가 필요합니다'}]
    if document.get('schema') != SCHEMA:
        issues.append({'path': 'schema', 'message': f'"{SCHEMA}"가 필요합니다'})
    wavelength = document.get('wavelength_nm')
    if not _finite(wavelength) or not 200 <= wavelength <= 20000:
        issues.append({'path': 'wavelength_nm', 'message': '200~20000 nm 범위의 숫자가 필요합니다'})
    index = document.get('ambient_index')
    if not _finite(index) or index <= 0:
        issues.append({'path': 'ambient_index', 'message': '양의 실수가 필요합니다'})
    ports = document.get('ports')
    if not isinstance(ports, dict):
        issues.append({'path': 'ports', 'message': 'source와 target이 필요합니다'})
        return issues
    for name in PORT_NAMES:
        path = f'ports.{name}'
        port = ports.get(name)
        if not isinstance(port, dict):
            issues.append({'path': path, 'message': 'Port object가 필요합니다'})
            continue
        _vector(issues, port, 'position_mm', 3, path)
        direction = _vector(issues, port, 'direction', 3, path, unit=True)
        sagittal = _vector(issues, port, 'sagittal_axis', 3, path, unit=True)
        if direction and sagittal and abs(sum(a * b for a, b in zip(direction, sagittal))) > UNIT_TOLERANCE:
            issues.append({'path': f'{path}.sagittal_axis', 'message': 'direction과 수직이어야 합니다'})
        _vector(issues, port, 'mfd_um', 2, path, positive=True)
        _vector(issues, port, 'wavefront_curvature_per_m', 2, path)
        evidence = port.get('evidence', {})
        if not isinstance(evidence, dict):
            issues.append({'path': f'{path}.evidence', 'message': 'object가 필요합니다'})
            continue
        for key in EVIDENCE_KEYS:
            record = evidence.get(key)
            if record is None:
                continue
            if (not isinstance(record, dict) or record.get('provenance') not in PROVENANCE - {'unprovided'}
                    or not isinstance(record.get('source'), str) or not record['source'].strip()):
                issues.append({'path': f'{path}.evidence.{key}',
                               'message': f'provenance({", ".join(sorted(PROVENANCE - {"unprovided"}))})와 source가 필요합니다'})
    issues += validate_constraints(document.get('constraints'))
    issues += validate_block(document, ports)
    issues += validate_families(document.get('families'))
    issues += validate_tolerances(document.get('tolerances'))
    issues += validate_array(document.get('array'))
    issues += validate_lens_design(document.get('lens_design'))
    issues += validate_losses(document.get('losses'))
    issues += validate_bodies(document.get('bodies'))
    return issues


LOSS_KEYS = {'lens_coating', 'block_coating', 'mirror', 'ar_reflectance', 'port_facets', 'absorption_db_per_mm',
             'port_internal'}
PORT_INTERNAL_KEYS = {'db', 'db_s', 'db_t', 'label', 'source'}


def validate_losses(losses):
    """P9 loss-budget options (all optional)."""
    if losses is None:
        return []
    if not isinstance(losses, dict):
        return [{'path': 'losses', 'message': 'object가 필요합니다'}]
    from .losses import COATINGS, MIRRORS
    issues = []
    unknown = set(losses) - LOSS_KEYS
    if unknown:
        issues.append({'path': 'losses', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    for key in ('lens_coating', 'block_coating'):
        if key in losses and losses[key] not in COATINGS:
            issues.append({'path': f'losses.{key}', 'message': f'{" / ".join(COATINGS)} 중 하나'})
    if 'mirror' in losses and losses['mirror'] not in MIRRORS:
        issues.append({'path': 'losses.mirror', 'message': f'{" / ".join(MIRRORS)} 중 하나'})
    if 'ar_reflectance' in losses and (not _finite(losses['ar_reflectance']) or not 0 <= losses['ar_reflectance'] <= 0.2):
        issues.append({'path': 'losses.ar_reflectance', 'message': '0 이상 0.2 이하(반사율, 비율)'})
    facets = losses.get('port_facets')
    if facets is not None and facets not in ('fibre', 'none'):
        if not isinstance(facets, dict) or set(facets) - {'source', 'target'} or not all(
                v is None or (_finite(v) and 1.0 <= v <= 4.5) for v in facets.values()):
            issues.append({'path': 'losses.port_facets', 'message': "'fibre', 'none' 또는 {source, target: 굴절률 1~4.5}"})
    internal = losses.get('port_internal')   # P12: Edge coupler / taper transition inside a Port (literature, measured)
    if internal is not None:
        if not isinstance(internal, dict) or set(internal) - {'source', 'target'}:
            issues.append({'path': 'losses.port_internal', 'message': '{source, target: {db | db_s·db_t, label, source}}'})
        else:
            for name, rec in internal.items():
                path = f'losses.port_internal.{name}'
                if not isinstance(rec, dict) or set(rec) - PORT_INTERNAL_KEYS:
                    issues.append({'path': path, 'message': f'{", ".join(sorted(PORT_INTERNAL_KEYS))} 중 항목의 object'})
                    continue
                values = [k for k in ('db', 'db_s', 'db_t') if k in rec]
                if not values or ('db' in rec and len(values) > 1) or (('db_s' in rec) != ('db_t' in rec) and 'db' not in rec):
                    issues.append({'path': path, 'message': 'db 하나, 또는 db_s와 db_t 둘(편광별)이 필요합니다'})
                for k in values:
                    if not _finite(rec[k]) or not 0 <= rec[k] <= 30:
                        issues.append({'path': f'{path}.{k}', 'message': '0 이상 30 이하(dB)'})
                for k in ('label', 'source'):
                    if k in rec and not isinstance(rec[k], str):
                        issues.append({'path': f'{path}.{k}', 'message': '문자열이 필요합니다'})
    absorption = losses.get('absorption_db_per_mm')
    if absorption is not None:
        if not isinstance(absorption, dict) or set(absorption) - {'lens', 'block', 'ambient', 'relay'} or not all(
                _finite(v) and 0 <= v <= 100 for v in absorption.values()):
            issues.append({'path': 'losses.absorption_db_per_mm', 'message': '{lens, block, ambient, relay: 0~100 dB/mm}'})
    return issues


LENS_DESIGN_KEYS = {'max_diameter_um', 'max_thickness_um', 'aperture_margin', 'fill', 'forms', 'fabrication',
                    'material_index', 'material_label', 'material_source', 'shape_tolerances', 'material'}
SHAPE_TOLERANCE_LIMITS = {'radius_pct': (0, 20), 'conic': (0, 2), 'vertex_um': (0, 50), 'form_pv_um': (0, 10),
                          'shrinkage_pct': (0, 20), 'samples': (10, 2000)}
LENS_FORMS = ('singlet', 'surface', 'bonded', 'grin', 'none')


def validate_lens_design(spec):
    """Optional P7a close-lens limits: largest lens diameter and thickness, aperture margin, pitch fill, forms."""
    if spec is None:
        return []
    if not isinstance(spec, dict):
        return [{'path': 'lens_design', 'message': 'object가 필요합니다'}]
    issues = []
    unknown = set(spec) - LENS_DESIGN_KEYS
    if unknown:
        issues.append({'path': 'lens_design', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    for key, lo, hi in (('max_diameter_um', 5, 5000), ('max_thickness_um', 5, 5000), ('aperture_margin', 1.0, 2.0),
                        ('fill', 0.5, 1.0)):
        value = spec.get(key)
        if value is not None and (not _finite(value) or not lo <= value <= hi):
            issues.append({'path': f'lens_design.{key}', 'message': f'{lo} 이상 {hi} 이하의 수가 필요합니다'})
    if 'material_index' in spec and (not _finite(spec['material_index']) or not 1.0 < spec['material_index'] <= 4.5):
        issues.append({'path': 'lens_design.material_index', 'message': '1 초과 4.5 이하의 굴절률(근접 Lens 기본 재료 대신)'})
    for key in ('material_label', 'material_source'):
        if key in spec and not isinstance(spec[key], str):
            issues.append({'path': f'lens_design.{key}', 'message': '문자열이 필요합니다'})
    fab = spec.get('fabrication')
    if fab is not None:
        from .fabrication import PROFILES
        if not (fab == 'all' or (isinstance(fab, list) and fab and not set(fab) - set(PROFILES))):
            issues.append({'path': 'lens_design.fabrication', 'message': f'"all" 또는 {", ".join(PROFILES)} 목록이 필요합니다'})
    shape = spec.get('shape_tolerances')   # P12: ± lens shape tolerances (lens_shape.DEFAULTS when omitted)
    if shape is not None:
        if not isinstance(shape, dict) or set(shape) - set(SHAPE_TOLERANCE_LIMITS):
            issues.append({'path': 'lens_design.shape_tolerances',
                           'message': f'{", ".join(SHAPE_TOLERANCE_LIMITS)} 중 항목의 object'})
        else:
            for key, value in shape.items():
                lo, hi = SHAPE_TOLERANCE_LIMITS[key]
                if not _finite(value) or not lo <= value <= hi:
                    issues.append({'path': f'lens_design.shape_tolerances.{key}', 'message': f'{lo} 이상 {hi} 이하'})
    forms = spec.get('forms')
    if forms is not None and (not isinstance(forms, list) or not forms or set(forms) - set(LENS_FORMS)):
        issues.append({'path': 'lens_design.forms', 'message': f'{", ".join(LENS_FORMS)} 중 하나 이상의 목록이 필요합니다'})
    return issues


def validate_substrate(substrate):
    """Optional P7a substrate: slab (top height along the normal, thickness) and an optional cavity box."""
    if substrate is None:
        return []
    if not isinstance(substrate, dict):
        return [{'path': 'constraints.substrate', 'message': 'object가 필요합니다'}]
    issues = []
    unknown = set(substrate) - {'normal', 'top_mm', 'thickness_mm', 'cavity_mm'}
    if unknown:
        issues.append({'path': 'constraints.substrate', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    normal = substrate.get('normal', [0.0, 0.0, 1.0])
    if not (isinstance(normal, list) and len(normal) == 3 and all(_finite(v) for v in normal)) or \
            abs(sum(v * v for v in normal) - 1) > 1e-6:
        issues.append({'path': 'constraints.substrate.normal', 'message': '단위 3-벡터가 필요합니다'})
    if not _finite(substrate.get('top_mm')):
        issues.append({'path': 'constraints.substrate.top_mm', 'message': '숫자가 필요합니다 [mm]'})
    thickness = substrate.get('thickness_mm')
    if not _finite(thickness) or not 0 < thickness <= 20:
        issues.append({'path': 'constraints.substrate.thickness_mm', 'message': '0 초과 20 이하의 수가 필요합니다 [mm]'})
    if substrate.get('cavity_mm') is not None:
        _box(issues, substrate['cavity_mm'], 'constraints.substrate.cavity_mm')
    return issues


ARRAY_KEYS = {'channels', 'pitch_um', 'target_pitch_um', 'source_axis', 'target_axis',
              'rows', 'row_pitch_um', 'target_row_pitch_um', 'row_axis', 'target_row_axis', 'position_errors'}
ARRAY_MAX_CHANNELS = 64
POSITION_ERROR_KEYS = ('source_channel_um', 'lens_channel_um', 'target_channel_um', 'array_shift_um',
                       'array_axial_um', 'array_rotation_mrad', 'trials')


def validate_array(array):
    """Optional array (P6a 1D, P8 rows × columns): `channels` columns at `pitch_um` along the column axis (default: the
    Source sagittal axis) and `rows` rows at `row_pitch_um` along the row axis (default: direction × column axis)."""
    if array is None:
        return []
    if not isinstance(array, dict):
        return [{'path': 'array', 'message': 'object가 필요합니다'}]
    issues = []
    unknown = set(array) - ARRAY_KEYS
    if unknown:
        issues.append({'path': 'array', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    n = array.get('channels')
    rows = array.get('rows', 1)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= ARRAY_MAX_CHANNELS:
        issues.append({'path': 'array.channels', 'message': f'1 이상 {ARRAY_MAX_CHANNELS} 이하의 정수가 필요합니다(열 수)'})
    elif not isinstance(rows, int) or isinstance(rows, bool) or rows < 1:
        issues.append({'path': 'array.rows', 'message': '1 이상의 정수가 필요합니다(행 수)'})
    elif not 2 <= n * rows <= ARRAY_MAX_CHANNELS:
        issues.append({'path': 'array.rows' if 'rows' in array else 'array.channels', 'message': f'채널 수(행 × 열)는 2 이상 {ARRAY_MAX_CHANNELS} 이하여야 합니다'})
    for key in ('pitch_um', 'target_pitch_um', 'row_pitch_um', 'target_row_pitch_um'):
        value = array.get(key)
        if key != 'pitch_um' and value is None:
            continue
        if not _finite(value) or not 5 <= value <= 5000:
            issues.append({'path': f'array.{key}', 'message': '5 이상 5000 이하의 수가 필요합니다 [µm]'})
    for key in ('source_axis', 'target_axis', 'row_axis', 'target_row_axis'):
        value = array.get(key)
        if value is None:
            continue
        if not (isinstance(value, list) and len(value) == 3 and all(_finite(v) for v in value)) or \
                sum(v * v for v in value) < 1e-12:
            issues.append({'path': f'array.{key}', 'message': '0이 아닌 3차원 벡터가 필요합니다'})
    errors = array.get('position_errors')
    if errors is not None:
        if not isinstance(errors, dict) or set(errors) - set(POSITION_ERROR_KEYS):
            issues.append({'path': 'array.position_errors', 'message': f'허용 항목: {", ".join(POSITION_ERROR_KEYS)}'})
        else:
            for key, value in errors.items():
                if key == 'trials':
                    if not isinstance(value, int) or isinstance(value, bool) or not 100 <= value <= 20000:
                        issues.append({'path': 'array.position_errors.trials', 'message': '100 이상 20000 이하의 정수가 필요합니다'})
                elif not _finite(value) or not 0 <= value <= 100:
                    issues.append({'path': f'array.position_errors.{key}', 'message': '0 이상 100 이하의 수가 필요합니다(σ)'})
    return issues


def validate_tolerances(tolerances):
    """Optional ± placement tolerances for the P4b alignment study (assumed values, see alignment.TOLERANCE_DEFAULTS)."""
    from .alignment import TOLERANCE_DEFAULTS
    if tolerances is None:
        return []
    if not isinstance(tolerances, dict):
        return [{'path': 'tolerances', 'message': 'object가 필요합니다'}]
    issues = []
    unknown = set(tolerances) - set(TOLERANCE_DEFAULTS)
    if unknown:
        issues.append({'path': 'tolerances', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    for key in set(tolerances) & set(TOLERANCE_DEFAULTS):
        value = tolerances[key]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0 or value > 1000:
            issues.append({'path': f'tolerances.{key}', 'message': '0 이상 1000 이하의 수가 필요합니다'})
    return issues


FAMILY_MODES = {'lens_two_reflector': ('auto', 'compare', 'off'), 'rank': ('mode', 'total')}


def validate_families(families):
    """Optional Family switches. lens_two_reflector: 'auto' (only when the lens-less search fails on the
    divergence guard), 'compare' (also alongside a working lens-less relay) or 'off'. rank (P11): 'mode' ranks the
    Families on the mode η, 'total' on the Total Coupling of the loss budget (Fresnel, mirrors, facets, absorption)."""
    if families is None:
        return []
    if not isinstance(families, dict):
        return [{'path': 'families', 'message': 'object가 필요합니다'}]
    issues = []
    unknown = set(families) - set(FAMILY_MODES)
    if unknown:
        issues.append({'path': 'families', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    for key, modes in FAMILY_MODES.items():
        if families.get(key, modes[0]) not in modes:
            issues.append({'path': f'families.{key}', 'message': f'{" / ".join(modes)} 중 하나가 필요합니다'})
    return issues


def validate_block(document, ports):
    block = document.get('medium_block')
    issues = []
    media = {name: (ports.get(name) or {}).get('medium', 'ambient') for name in PORT_NAMES if isinstance(ports.get(name), dict)}
    for name, medium in media.items():
        if medium not in ('ambient', 'block'):
            issues.append({'path': f'ports.{name}.medium', 'message': '"ambient" 또는 "block"이 필요합니다'})
    if block is None:
        for name, medium in media.items():
            if medium == 'block':
                issues.append({'path': f'ports.{name}.medium', 'message': 'medium_block이 없으면 "ambient"여야 합니다'})
        return issues
    if not isinstance(block, dict):
        return issues + [{'path': 'medium_block', 'message': 'object가 필요합니다'}]
    unknown = set(block) - {'label', 'index', 'surface_point_mm', 'surface_normal', 'thickness_mm', 'index_source',
                            'size_mm', 'material'}
    if unknown:
        issues.append({'path': 'medium_block', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    index, ambient = block.get('index'), document.get('ambient_index')
    if not _finite(index) or not _finite(ambient) or index <= ambient:
        issues.append({'path': 'medium_block.index', 'message': '외부 매질보다 큰 굴절률이 필요합니다'})
    point = _vector(issues, block, 'surface_point_mm', 3, 'medium_block')
    normal = _vector(issues, block, 'surface_normal', 3, 'medium_block', unit=True)
    thickness = block.get('thickness_mm')
    if thickness is not None and (not _finite(thickness) or thickness <= 0):
        issues.append({'path': 'medium_block.thickness_mm', 'message': '양수 또는 null이 필요합니다'})
    size = block.get('size_mm')   # P13: lateral size of the top face, centred on surface_point_mm (block_axes)
    if size is not None and not (isinstance(size, list) and len(size) == 2 and all(_finite(v) and v > 0 for v in size)):
        issues.append({'path': 'medium_block.size_mm', 'message': '양수 2개 [가로, 세로] 또는 null이 필요합니다'})
        size = None
    if block.get('material') is not None and not isinstance(block.get('material'), str):
        issues.append({'path': 'medium_block.material', 'message': '재질 id 문자열이 필요합니다'})
    source = block.get('index_source')
    if source is not None and (not isinstance(source, dict) or source.get('provenance') not in PROVENANCE - {'unprovided'}
                               or not isinstance(source.get('source'), str)):
        issues.append({'path': 'medium_block.index_source', 'message': 'provenance와 source가 필요합니다'})
    if point and normal and not issues:
        for name, medium in media.items():
            position = ports[name].get('position_mm')
            if not (isinstance(position, list) and len(position) == 3 and all(_finite(v) for v in position)):
                continue
            depth = -sum((p - q) * n for p, q, n in zip(position, point, normal))
            on_surface = abs(depth) <= 1e-9  # a Port on the surface may be declared on either side
            inside = depth > 0 and (thickness is None or depth <= thickness + 1e-9)
            if not on_surface and (medium == 'block') != inside:
                issues.append({'path': f'ports.{name}.medium', 'message': 'Port 위치가 선언한 매질 쪽에 있지 않습니다'})
            if size and medium == 'block' and not lateral_inside(block, position, 1e-6):
                issues.append({'path': f'ports.{name}.position_mm', 'message': 'Port가 Substrate 가로·세로 범위 밖에 있습니다'})
    return issues


def block_axes(normal):
    """In-plane axes (u, v) of a block top face: world axes for an axis normal (±Z: X, Y; ±X: Y, Z; ±Y: X, Z),
    else u = normal × Z (or × X) normalised and v = normal × u. Shared with the browser (frontend/src/bodies.ts)."""
    n = _norm3(normal)
    a = [abs(c) for c in n]
    if a[2] > 1 - 1e-12:
        return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
    if a[0] > 1 - 1e-12:
        return (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
    if a[1] > 1 - 1e-12:
        return (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    ref = (0.0, 0.0, 1.0) if a[2] < 0.9 else (1.0, 0.0, 0.0)
    u = _norm3((n[1] * ref[2] - n[2] * ref[1], n[2] * ref[0] - n[0] * ref[2], n[0] * ref[1] - n[1] * ref[0]))
    v = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
    return u, v


def lateral_inside(block, point_mm, margin_mm=0.0):
    """True when a point lies within the lateral size of the block (no size: always)."""
    size = block.get('size_mm')
    if not size:
        return True
    u, v = block_axes(block['surface_normal'])
    d = [p - q for p, q in zip(point_mm, block['surface_point_mm'])]
    return all(abs(sum(a * b for a, b in zip(d, axis))) <= half + margin_mm for axis, half in ((u, size[0] / 2), (v, size[1] / 2)))


PACKAGE_BODY_KEYS = {'id', 'label', 'kind', 'center_mm', 'size_mm', 'axis', 'material', 'role', 'hidden', 'locked', 'color'}
PACKAGE_BODY_KINDS = ('box', 'cylinder')
PACKAGE_BODY_ROLES = ('keepout', 'reference')


def validate_bodies(bodies):
    """P13: package bodies (PIC chip, FAU block, fibre, lid …): axis-aligned boxes or cylinders along X/Y/Z.
    Role 'keepout' bodies become keep-outs for the design (a body holding a Port is that Port's own body and is not
    a keep-out); 'reference' bodies are drawn only."""
    if bodies is None:
        return []
    if not isinstance(bodies, list):
        return [{'path': 'bodies', 'message': '목록이 필요합니다'}]
    issues, ids = [], set()
    for i, body in enumerate(bodies):
        path = f'bodies[{i}]'
        if not isinstance(body, dict):
            issues.append({'path': path, 'message': 'object가 필요합니다'})
            continue
        unknown = set(body) - PACKAGE_BODY_KEYS
        if unknown:
            issues.append({'path': path, 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
        if not isinstance(body.get('id'), str) or not body['id'] or body['id'] in ids:
            issues.append({'path': f'{path}.id', 'message': '겹치지 않는 id 문자열이 필요합니다'})
        else:
            ids.add(body['id'])
        if body.get('kind') not in PACKAGE_BODY_KINDS:
            issues.append({'path': f'{path}.kind', 'message': '"box" 또는 "cylinder"가 필요합니다'})
        if body.get('role', 'keepout') not in PACKAGE_BODY_ROLES:
            issues.append({'path': f'{path}.role', 'message': '"keepout" 또는 "reference"가 필요합니다'})
        _vector(issues, body, 'center_mm', 3, path)
        _vector(issues, body, 'size_mm', 3, path, positive=True)
        if body.get('kind') == 'cylinder' and body.get('axis') not in ('x', 'y', 'z'):
            issues.append({'path': f'{path}.axis', 'message': '원기둥 축 "x", "y", "z" 중 하나가 필요합니다'})
    return issues


def body_box(body):
    """Axis-aligned bounds (mm) of a body: a box as given; a cylinder (size = [diameter, diameter, length] in its
    own axes) by its bounding box."""
    c, size = body['center_mm'], list(body['size_mm'])
    if body['kind'] == 'cylinder':
        d, length = size[0], size[2]
        axis = 'xyz'.index(body['axis'])
        size = [d, d, d]
        size[axis] = length
    return {'min': [c[i] - size[i] / 2 for i in range(3)], 'max': [c[i] + size[i] / 2 for i in range(3)]}


def body_keepouts(document):
    """Keep-out boxes from role 'keepout' bodies; a body that holds a Port (within 1 µm) is left out."""
    out = []
    ports = [p.get('position_mm') for p in (document.get('ports') or {}).values() if isinstance(p, dict)]
    for body in document.get('bodies') or []:
        if body.get('role', 'keepout') != 'keepout':
            continue
        box = body_box(body)
        holds = any(isinstance(p, list) and all(lo - 1e-3 <= x <= hi + 1e-3 for x, lo, hi in zip(p, box['min'], box['max']))
                    for p in ports)
        if not holds:
            out.append({**box, 'label': body.get('label') or body['id']})
    return out


def block_of(document):
    from .media import Block
    b = document.get('medium_block')
    if not b:
        return None
    return Block(b['index'], tuple(v * 1e-3 for v in b['surface_point_mm']), tuple(b['surface_normal']),
                 b['thickness_mm'] * 1e-3 if b.get('thickness_mm') else None, b.get('label') or 'Glass')


def _box(issues, node, path):
    if not isinstance(node, dict):
        issues.append({'path': path, 'message': 'min/max 3-벡터가 필요합니다'})
        return
    lo, hi = node.get('min'), node.get('max')
    if not (isinstance(lo, list) and isinstance(hi, list) and len(lo) == 3 and len(hi) == 3
            and all(_finite(v) for v in lo + hi)):
        issues.append({'path': path, 'message': 'min/max 3-벡터가 필요합니다'})
    elif any(a >= b for a, b in zip(lo, hi)):
        issues.append({'path': path, 'message': '각 축에서 min < max 이어야 합니다'})


def validate_constraints(constraints):
    """Optional user constraints; they may only tighten the frozen guards."""
    if constraints is None:
        return []
    issues = []
    if not isinstance(constraints, dict):
        return [{'path': 'constraints', 'message': 'object가 필요합니다'}]
    unknown = set(constraints) - {'port_body_halfspace', 'envelope_mm', 'keepouts_mm', 'clearance_um',
                                  'max_incidence_deg', 'min_radius_of_curvature_mm', 'source', 'port_bodies',
                                  'substrate'}
    if unknown:
        issues.append({'path': 'constraints', 'message': f'알 수 없는 항목: {", ".join(sorted(unknown))}'})
    if not isinstance(constraints.get('port_body_halfspace', True), bool):
        issues.append({'path': 'constraints.port_body_halfspace', 'message': 'true/false가 필요합니다'})
    if constraints.get('envelope_mm') is not None:
        _box(issues, constraints['envelope_mm'], 'constraints.envelope_mm')
    keepouts = constraints.get('keepouts_mm', [])
    if not isinstance(keepouts, list):
        issues.append({'path': 'constraints.keepouts_mm', 'message': '목록이 필요합니다'})
    else:
        for i, box in enumerate(keepouts):
            _box(issues, box, f'constraints.keepouts_mm[{i}]')
    clearance = constraints.get('clearance_um', 0)
    if not _finite(clearance) or clearance < 0:
        issues.append({'path': 'constraints.clearance_um', 'message': '0 이상의 숫자가 필요합니다'})
    incidence = constraints.get('max_incidence_deg', 70)
    if not _finite(incidence) or not 0 < incidence <= 70:
        issues.append({'path': 'constraints.max_incidence_deg', 'message': '0 초과 70 이하(Frozen Guard)여야 합니다'})
    roc = constraints.get('min_radius_of_curvature_mm')
    if roc is not None and (not _finite(roc) or roc <= 0):
        issues.append({'path': 'constraints.min_radius_of_curvature_mm', 'message': '양수 또는 null이 필요합니다'})
    issues += validate_substrate(constraints.get('substrate'))
    bodies = constraints.get('port_bodies')
    if bodies is not None:
        if not isinstance(bodies, dict) or set(bodies) - {'source', 'target'}:
            issues.append({'path': 'constraints.port_bodies', 'message': 'source/target object가 필요합니다'})
        else:
            for name, body in bodies.items():
                path = f'constraints.port_bodies.{name}'
                if not isinstance(body, dict) or set(body) - set(BODY_KEYS):
                    issues.append({'path': path, 'message': f'허용 항목: {", ".join(BODY_KEYS)}'})
                    continue
                if body.get('kind', 'auto') not in BODY_KINDS:
                    issues.append({'path': f'{path}.kind', 'message': f'{" / ".join(BODY_KINDS)} 중 하나가 필요합니다'})
                for key in ('diameter_um', 'width_um', 'height_um', 'length_mm'):
                    if body.get(key) is not None and (not _finite(body[key]) or body[key] <= 0):
                        issues.append({'path': f'{path}.{key}', 'message': '양수 또는 null이 필요합니다'})
    return issues


BODY_KINDS = ('auto', 'halfspace', 'fiber', 'box', 'none')
BODY_KEYS = ('kind', 'diameter_um', 'width_um', 'height_um', 'length_mm')
FIBER_DIAMETER_UM = 125.0  # bare single-mode fibre cladding (assumed default; a ferrule is 1250 µm)
FAU_MARGIN_UM = (1000.0, 500.0)   # FAU block beyond the outer fibres: (V-groove substrate / lid, side) (assumed)


def fau_body(document, name):
    """P8: a fibre array unit (V-groove block and lid) around all channels of one Port: a box whose cross-section
    covers the channel offsets plus FAU_MARGIN_UM (assumed) along the Port's t and s axes."""
    from .array import grid
    port = document['ports'][name]
    d = _norm3(port['direction'])
    s_axis = _norm3(port['sagittal_axis'])
    t_axis = [s_axis[1] * d[2] - s_axis[2] * d[1], s_axis[2] * d[0] - s_axis[0] * d[2], s_axis[0] * d[1] - s_axis[1] * d[0]]
    g = grid(document['array'], d, s_axis)
    key = 'source' if name == 'source' else 'target'
    ht = max(abs(sum(a * b for a, b in zip(c[key], t_axis))) for c in g['channels']) * 1e6
    hs = max(abs(sum(a * b for a, b in zip(c[key], s_axis))) for c in g['channels']) * 1e6
    return {'kind': 'box', 'fau': True, 'height_um': float(2 * (ht + FAU_MARGIN_UM[0])),
            'width_um': float(2 * (hs + FAU_MARGIN_UM[1]))}


CHIP_SIZE_UM = 2000.0      # 'box' default cross-section when none is given (assumed)


def is_fiber_port(port):
    """Auto rule: fibre presets (SMF) get a fibre cylinder; chips, lasers and glass waveguides a half-space."""
    text = f"{port.get('preset') or ''} {port.get('label') or ''}".lower()
    return text.startswith('smf') or ' smf' in text or 'fiber' in text or 'fibre' in text or 'smf-28' in text


def port_body_spec(document, name):
    """(kind, record) of one Port body after the auto rule and the legacy switch."""
    c = document.get('constraints') or {}
    spec = dict((c.get('port_bodies') or {}).get(name) or {})
    kind = spec.get('kind', 'auto')
    if not c.get('port_body_halfspace', True):
        kind = 'none'  # the master switch turns every body off
    elif kind == 'auto':
        kind = 'fiber' if is_fiber_port(document['ports'][name]) else 'halfspace'
        if kind == 'fiber' and document.get('array'):
            return 'box', {**spec, **fau_body(document, name)}   # P8: an array of fibres sits in a FAU block
    if kind == 'fiber':
        spec.setdefault('diameter_um', FIBER_DIAMETER_UM)
    if kind == 'box':
        spec.setdefault('width_um', CHIP_SIZE_UM)
        spec.setdefault('height_um', CHIP_SIZE_UM)
    return kind, {**spec, 'kind': kind}


def port_bodies(document):
    """P4c PortBody pair (SI) from the document's real Ports (not the in-block equivalents)."""
    from .search import PortBody
    out = []
    for name, sign in (('source', -1.0), ('target', 1.0)):
        kind, spec = port_body_spec(document, name)
        if kind == 'none':
            continue
        port = document['ports'][name]
        d = _norm3(port['direction'])
        s_axis = _norm3(port['sagittal_axis'])
        t_axis = _norm3([s_axis[1] * d[2] - s_axis[2] * d[1], s_axis[2] * d[0] - s_axis[0] * d[2],
                         s_axis[0] * d[1] - s_axis[1] * d[0]])
        out.append(PortBody(name.capitalize(), kind, tuple(v * 1e-3 for v in port['position_mm']),
                            tuple(v * sign for v in d), tuple(t_axis), tuple(s_axis),
                            radius=spec.get('diameter_um', FIBER_DIAMETER_UM) * 0.5e-6,
                            half_t=spec.get('height_um', 0.0) * 0.5e-6, half_s=spec.get('width_um', 0.0) * 0.5e-6,
                            length=spec['length_mm'] * 1e-3 if spec.get('length_mm') else None))
    return tuple(out)


def _norm3(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def search_constraints(document):
    """Design Document constraints (mm/µm) as the generator's SI Constraints."""
    from .search import Constraints
    c = document.get('constraints') or {}
    box = lambda b: (tuple(v * 1e-3 for v in b['min']), tuple(v * 1e-3 for v in b['max']))  # noqa: E731
    keepouts = c.get('keepouts_mm', []) + body_keepouts(document)   # P13: package bodies as keep-outs
    roc = c.get('min_radius_of_curvature_mm')
    return Constraints(port_halfspace=c.get('port_body_halfspace', True), bodies=port_bodies(document),
                       envelope=box(c['envelope_mm']) if c.get('envelope_mm') else None,
                       keepouts=tuple(box(k) for k in keepouts),
                       keepout_labels=tuple(k.get('label', f'keep-out {i + 1}') for i, k in enumerate(keepouts)),
                       clearance=c.get('clearance_um', 0) * 1e-6,
                       max_incidence_deg=c.get('max_incidence_deg', 70),
                       min_radius_of_curvature=roc * 1e-3 if roc else None)


def _package(document):
    """Envelope/keep-outs also go to the engine's own package check, so it re-verifies them independently."""
    c = dict(document.get('constraints') or {})
    c['keepouts_mm'] = c.get('keepouts_mm', []) + body_keepouts(document)
    if not c.get('envelope_mm') and not c.get('keepouts_mm'):
        return None
    ev = {'provenance': 'assumed', 'source': c.get('source') or 'User package constraints in the Design Document'}
    aabb = lambda b: {'type': 'aabb', 'min_m': [v * 1e-3 for v in b['min']], 'max_m': [v * 1e-3 for v in b['max']]}  # noqa: E731
    package = {'frame_id': _record('world', 'frame', ev),
               'keepout_bodies': _record([aabb(k) for k in c.get('keepouts_mm', [])], 'm', ev),
               'required_clearance_m': _record(c.get('clearance_um', 0) * 1e-6, 'm', ev)}
    if c.get('envelope_mm'):
        package['available_volume'] = _record(aabb(c['envelope_mm']), 'm', ev)
    return package


def canonical_json(document):
    return json.dumps(document, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def document_sha256(document):
    return hashlib.sha256(canonical_json(document).encode('utf-8')).hexdigest()


def evidence(port, key):
    record = (port.get('evidence') or {}).get(key)
    return record if record is not None else DEFAULT_EVIDENCE[key]


def _record(value, unit, ev, uncertainty=None, **extra):
    return {'value': value, 'unit': unit, 'provenance': ev['provenance'], 'source': ev['source'],
            'uncertainty': uncertainty, **extra}


def _engine_port(name, port):
    placement, mode, phase = (evidence(port, k) for k in EVIDENCE_KEYS)
    position = [v * 1e-3 for v in port['position_mm']]
    direction = list(port['direction'])
    kind = 'synthetic_gaussian' if mode['provenance'] == 'synthetic' else 'gaussian_assumption'
    return {
        'position_m': _record(position, 'm', placement),
        'propagation_direction': _record(direction, '1', placement),
        'sagittal_axis': _record(list(port['sagittal_axis']), '1', placement),
        'reference_plane': _record({'id': f'{name}-external', 'frame_id': 'world', 'side': 'external',
                                    'origin_m': position, 'normal': direction}, 'plane', placement),
        'polarization': _record({'treatment': 'scalar_ignored'}, '1',
                                {'provenance': 'assumed', 'source': 'Scalar model; polarization not transported'}),
        'mode_evidence': _record({'kind': kind, 'label': port.get('label'), 'preset': port.get('preset')},
                                 'evidence', mode),
        'mfd_ts_m': _record([v * 1e-6 for v in port['mfd_um']], 'm', mode),
        'wavefront_curvature_ts_per_m': _record(list(port['wavefront_curvature_per_m']), 'm^-1', phase),
    }


def _header(document, index, medium_label):
    common = {'provenance': 'assumed', 'source': f'Design Document: {document.get("title") or "untitled"}'}
    index_ev = common if medium_label == 'ambient' else (
        (document['medium_block'].get('index_source') or common))
    return {
        'contract_version': 'M3A-1',
        'coordinate_convention': CONVENTION,
        'description': document.get('description') or document.get('title') or 'Design Document',
        'wavelength_m': _record(document['wavelength_nm'] * 1e-9, 'm', common),
        'ambient_index': _record(index, '1', index_ev, quantity='external_ambient_refractive_index'),
    }


def to_engine_input(document):
    """Convert a valid Design Document into the engine's M3A-1 two-Port contract (ambient medium)."""
    issues = validate_document(document)
    if issues:
        raise DocumentError(issues)
    engine = {**_header(document, document['ambient_index'], 'ambient'),
              **{name: _engine_port(name, document['ports'][name]) for name in PORT_NAMES}}
    package = _package(document)
    if package:
        engine['package'] = package
    return engine


def _effective_port(name, port, crossing, wavelength, index):
    """Engine Port record for an ambient Port replaced by its equivalent just inside the block."""
    from .media import q_to_record
    placement, mode, phase = (evidence(port, k) for k in EVIDENCE_KEYS)
    mfd, curvature = q_to_record(crossing.q_in_block, wavelength, index)
    position = list(crossing.point)
    direction = list(crossing.direction_in_block)
    derived = (f'Equivalent {name} Port inside the block: {port.get("label") or name} carried '
               f'{crossing.ambient_length * 1e3:.4f} mm through the ambient medium and refracted at the block surface '
               f'(q scaling, Coddington); ')
    ev = lambda base: {'provenance': base['provenance'], 'source': derived + base['source']}  # noqa: E731
    kind = 'synthetic_gaussian' if mode['provenance'] == 'synthetic' else 'gaussian_assumption'
    return {
        'position_m': _record(position, 'm', ev(placement)),
        'propagation_direction': _record(direction, '1', ev(placement)),
        'sagittal_axis': _record(list(port['sagittal_axis']), '1', ev(placement)),
        'reference_plane': _record({'id': f'{name}-block-surface', 'frame_id': 'world', 'side': 'external',
                                    'origin_m': position, 'normal': direction}, 'plane', ev(placement)),
        'polarization': _record({'treatment': 'scalar_ignored'}, '1',
                                {'provenance': 'assumed', 'source': 'Scalar model; polarization not transported'}),
        'mode_evidence': _record({'kind': kind, 'label': port.get('label'), 'preset': port.get('preset')}, 'evidence', ev(mode)),
        'mfd_ts_m': _record(mfd, 'm', ev(mode)),
        'wavefront_curvature_ts_per_m': _record(curvature, 'm^-1', ev(phase)),
    }


def to_engine_problem(document):
    """Engine input for the relay medium plus the surface crossing, if any.

    Returns {'engine': M3A-1 document, 'medium': 'ambient'|'block', 'block': Block|None,
             'crossing': media.Crossing|None, 'ambient_engine': ambient-medium document}.
    """
    from .external import adapt_ports
    from .media import cross_source, cross_target
    ambient_engine = to_engine_input(document)
    block = block_of(document)
    media = {name: document['ports'][name].get('medium', 'ambient') for name in PORT_NAMES}
    if block is None or set(media.values()) == {'ambient'}:
        return {'engine': ambient_engine, 'medium': 'ambient', 'block': block, 'crossing': None,
                'ambient_engine': ambient_engine}
    wavelength = document['wavelength_nm'] * 1e-9
    engine = _header(document, block.index, 'block')
    crossing = None
    ambient_ports = adapt_ports(ambient_engine)
    for name in PORT_NAMES:
        port = document['ports'][name]
        if media[name] == 'block':
            engine[name] = _engine_port(name, port)
        else:
            original = getattr(ambient_ports, name)
            crossing = (cross_source if name == 'source' else cross_target)(original, block, document['ambient_index'])
            engine[name] = _effective_port(name, port, crossing, wavelength, block.index)
    package = _package(document)
    if package:
        engine['package'] = package
    return {'engine': engine, 'medium': 'block', 'block': block, 'crossing': crossing, 'ambient_engine': ambient_engine}
