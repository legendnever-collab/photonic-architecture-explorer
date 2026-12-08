"""Regenerate the User Decision Benchmark fixtures (scenarios/*.json and index.json).

Placements are synthetic and labelled so; Mode widths come from the public Mode Library
presets. Run after changing presets or scenario definitions, then run the tests, which
check every expectation recorded in the index.
"""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from photonic_architecture_explorer.api import design  # noqa: E402
from photonic_architecture_explorer.design_document import SCHEMA  # noqa: E402
from photonic_architecture_explorer.presets import port_from_preset  # noqa: E402
from photonic_architecture_explorer import fields  # noqa: E402

OUT = ROOT / 'src/photonic_architecture_explorer/scenarios'
X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]
PLACEMENT = 'Synthetic scenario placement (not a package drawing)'


def doc(scenario, title, wavelength, source, target, description):
    return {'schema': SCHEMA, 'title': title, 'scenario': scenario, 'description': description,
            'wavelength_nm': wavelength, 'ambient_index': 1.0,
            'ports': {'source': source, 'target': target}}


def silica_index(wavelength_um):
    """Malitson (1965) three-term Sellmeier fit for fused silica, 20 °C."""
    b, c = (0.6961663, 0.4079426, 0.8974794), (0.0684043, 0.1162414, 9.896161)
    l2 = wavelength_um ** 2
    return round((1 + sum(bi * l2 / (l2 - ci * ci) for bi, ci in zip(b, c))) ** 0.5, 4)


GLASS = {
    'silica-1310': ('Fused silica', silica_index(1.31), 'measured',
                    'I. H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965), Sellmeier fit evaluated at 1310 nm'),
    'silica-1550': ('Fused silica', silica_index(1.55), 'measured',
                    'I. H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965), Sellmeier fit evaluated at 1550 nm'),
    'd263-1550': ('D 263 T eco (IOX host, assumed index)', 1.511, 'assumed',
                  'Two-term Cauchy extrapolation of SCHOTT D 263 T eco data-sheet nC = 1.5204, nF = 1.5300 '
                  'to 1550 nm; uncertainty about ±0.01; ion-exchange index change ignored'),
}


def glass_doc(scenario, title, wavelength, glass, thickness, source_preset, target_preset, depth, description,
              lateral=2.0, gap=0.1, lateral_y=0):
    """Vertical fiber above a glass top surface (z = 0, normal +Z) feeding a buried guide that runs +X."""
    label, index, provenance, citation = GLASS[glass]
    target = port(target_preset, [lateral, lateral_y, -depth], X)
    target['medium'] = 'block'
    return {**doc(scenario, title, wavelength, port(source_preset, [0, 0, gap], [0.0, 0.0, -1.0]), target, description),
            'medium_block': {'label': label, 'index': index, 'surface_point_mm': [0.0, 0.0, 0.0],
                             'surface_normal': [0.0, 0.0, 1.0], 'thickness_mm': thickness,
                             'index_source': {'provenance': provenance, 'source': citation}}}


def package_doc(scenario, title):
    """P13: S2a-1550-glass built with the usability tools: a fused-silica Substrate of finite size (material library),
    an FAU block holding the fiber (Source attached to its bottom face) and a lid as a keep-out."""
    from photonic_architecture_explorer.materials import index_at
    base = glass_doc(scenario, title, 1550.0, 'silica-1550', 2.0, 'smf28-ultra-1550', 'desmet-fldw-1550', 0.5,
                     'Synthetic package around S2a-1550-glass: fused-silica Substrate 4 × 3 × 2 mm (centre x = 1 mm), FAU '
                     'block 1.0 × 2.0 × 1.5 mm holding the SMF 0.1 mm above the Substrate, lid 1 × 1 × 0.4 mm above the '
                     'guide end (all assumed).')
    n, _ = index_at('fused_silica', 1550.0)
    base['medium_block'].update({'material': 'fused_silica', 'index': round(n, 6), 'surface_point_mm': [1.0, 0.0, 0.0],
                                 'size_mm': [4.0, 3.0], 'label': 'Fused silica',
                                 'index_source': {'provenance': 'measured', 'source': 'Fused silica: I. H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965)'}})
    base['bodies'] = [
        {'id': 'fau-1', 'label': 'FAU block', 'kind': 'box', 'center_mm': [0.0, 0.0, 0.85], 'size_mm': [1.0, 2.0, 1.5],
         'material': 'fused_silica', 'role': 'keepout'},
        {'id': 'lid-1', 'label': 'Lid', 'kind': 'box', 'center_mm': [2.0, 0.0, 0.6], 'size_mm': [1.0, 1.0, 0.4],
         'material': 'n_bk7', 'role': 'keepout'},
    ]
    base['ports']['source']['attach'] = {'body': 'fau-1', 'face': '-z', 'u_mm': 0.0, 'v_mm': 0.0, 'standoff_um': 0.0,
                                         'direction': 'out'}
    return base


def port(preset, position, direction, sagittal=Y, label=None):
    item = port_from_preset(preset, position_mm=position, direction=direction, sagittal_axis=sagittal,
                            t_is='vertical', placement_source=PLACEMENT)
    if label:
        item['label'] = label
    return item


def synthetic_port(label, mfd, position, direction, sagittal=Y, note=''):
    return {'label': label, 'preset': None, 'position_mm': position, 'direction': direction,
            'sagittal_axis': sagittal, 'mfd_um': mfd, 'wavefront_curvature_per_m': [0.0, 0.0],
            'evidence': {'placement': {'provenance': 'synthetic', 'source': PLACEMENT},
                         'mode': {'provenance': 'synthetic', 'source': note},
                         'phase': {'provenance': 'synthetic', 'source': 'Flat phase, synthetic assumption'}}}


def substrate_glass(point, normal, thickness):
    label, index, provenance, citation = GLASS['silica-1310']
    return {'label': label, 'index': index, 'surface_point_mm': point, 'surface_normal': normal,
            'thickness_mm': thickness, 'index_source': {'provenance': provenance, 'source': citation}}


def case_a(scenario, title, pitch, channels, gap, glass, target_gap, description, fabrication=None, rows=1,
           row_pitch=None):
    """P7a Case A: an SMF FAU faces the side face of a 1.0 mm glass substrate; a PIC SSC sits behind the glass."""
    d = doc(scenario, title, 1310.0, port('smf28-ultra-1310', [0, 0, 0], X),
            port('synthetic-siph-ssc-3um', [gap + glass + target_gap, 0, 0], X), description)
    d['medium_block'] = substrate_glass([gap, 0.0, 0.0], [-1.0, 0.0, 0.0], glass)
    d['array'] = {'channels': channels, 'pitch_um': pitch}
    if rows > 1:
        d['array'].update({'rows': rows, 'row_pitch_um': row_pitch or pitch})
    d['constraints'] = {'substrate': {'normal': Z, 'top_mm': 0.5, 'thickness_mm': 1.0}}
    if fabrication:
        d['lens_design'] = {'fabrication': fabrication}
    return d


def case_b(scenario, title, depth=0.15, gap=0.4, fabrication='all'):
    """P7a Case B: a guide inside the glass ends `depth` before a cavity wall; the PIC SSC sits in the cavity."""
    source = synthetic_port('Glass WG in the substrate (Synthetic, 8 µm)', [8.0, 8.0], [-depth, 0, 0], X,
                            note='Synthetic circular guide mode in fused silica (LDW/IOX class size, not a device)')
    source['medium'] = 'block'
    d = doc(scenario, title, 1310.0, source, port('synthetic-siph-ssc-3um', [gap, 0, 0], X),
            f'Guide 0.3 mm below the 1.0 mm substrate top, ending {depth} mm before the cavity wall; SSC {gap} mm '
            'from the wall inside a 0.9 mm deep cavity (floor 0.1 mm). All placements assumed.')
    d['medium_block'] = substrate_glass([0.0, 0.0, 0.0], [1.0, 0.0, 0.0], None)
    d['constraints'] = {'substrate': {'normal': Z, 'top_mm': 0.3, 'thickness_mm': 1.0,
                                      'cavity_mm': {'min': [0.0, -0.5, -0.6], 'max': [gap + 0.001, 0.5, 0.3]}}}
    if fabrication:
        d['lens_design'] = {'fabrication': fabrication}
    return d


def with_resolved(document):
    """Fill editor placeholders for field / grating Ports (the engine refits them on every run). Only values that do
    not depend on the optimizer are stored exactly (grating direction and axes); the MFD is rounded to 0.1 µm and the
    curvature set to 0 — the fitted curvature is ~1e-3 /m (R ~ km) and differs across platforms."""
    resolved, _ = fields.resolve(document)
    for name, p in document['ports'].items():
        if p.get('field') or p.get('grating'):
            r = resolved['ports'][name]
            p['mfd_um'] = [round(v, 1) + 0.0 for v in r['mfd_um']]
            p['wavefront_curvature_per_m'] = [0.0, 0.0]
            if p.get('grating'):
                p['direction'] = [round(v, 9) + 0.0 for v in r['direction']]
                p['sagittal_axis'] = [round(v, 9) + 0.0 for v in r['sagittal_axis']]
    return document


def case_b_grating(scenario, title, mirror_x=0.4, height=0.45):
    """P10 Case B with a fold: glass-guide facet on the cavity wall → lens(es) → plane fold mirror (gold, in the
    cavity air) → PIC grating coupler above. The guide mode is given at its facet in air (the facet Fresnel loss is
    counted with the guide index)."""
    import math
    source = synthetic_port('Glass WG facet on the cavity wall (Synthetic, 8 µm)', [8.0, 8.0], [0.0, 0, 0], X,
                            note='Synthetic circular guide mode in fused silica (LDW/IOX class size, not a device)')
    grating = {'period_um': 0.4895, 'n_eff': 2.85, 'decay_length_um': 7.6, 'length_um': 60.0, 'mfd_across_um': 10.4,
               'surface_normal': [0.0, 0.0, -1.0], 'waveguide_direction': [-1.0, 0.0, 0.0], 'order': -1,
               'source': 'Synthetic uniform grating (SOI-class n_eff, assumed); exponential near field'}
    theta = fields.grating_angle(grating['period_um'] * 1e-6, grating['n_eff'], 1.31e-6, 1.0)
    centre = [round(mirror_x + height * math.tan(theta), 6), 0.0, height]   # the grating's guide runs toward −X
    target = synthetic_port('PIC grating coupler (Synthetic)', [10.0, 10.0], centre, Z, note='grating field fit')
    target['grating'] = grating
    d = doc(scenario, title, 1310.0, source, target,
            f'Glass guide facet on the cavity wall; a plane fold mirror {mirror_x} mm into the cavity sends the beam up '
            f'to a grating coupler on the PIC {height} mm above (emission {math.degrees(theta):.1f}° from the normal). '
            'All placements and the grating are synthetic.')
    d['constraints'] = {'substrate': {'normal': Z, 'top_mm': 0.3, 'thickness_mm': 1.0,
                                      'cavity_mm': {'min': [0.0, -0.5, -0.6], 'max': [0.8, 0.5, 0.3]}}}
    d['losses'] = {'mirror': 'gold', 'port_facets': {'source': 1.4468}}
    return with_resolved(d)


def case_a_field(scenario, title, gap=0.2, glass=1.0, target_gap=0.15):
    """P10 Case A with the SSC given as a sampled field (synthetic sech² intensity profile, 48 × 48)."""
    import numpy as np
    d = doc(scenario, title, 1310.0, port('smf28-ultra-1310', [0, 0, 0], X),
            port('synthetic-siph-ssc-3um', [gap + glass + target_gap, 0, 0], X),
            'S7-A geometry (one channel) with the SSC mode given as a sampled field instead of a Gaussian.')
    d['medium_block'] = substrate_glass([gap, 0.0, 0.0], [-1.0, 0.0, 0.0], glass)
    d['constraints'] = {'substrate': {'normal': Z, 'top_mm': 0.5, 'thickness_mm': 1.0}}
    step = 0.16
    u = (np.arange(48) - 23.5) * step
    a_t, a_s = 1.35, 1.25   # µm: sech(x/a) ~ a slab-guide-like profile with exponential tails (synthetic)
    field = np.outer(1 / np.cosh(u / a_s), 1 / np.cosh(u / a_t))
    d['ports']['target']['field'] = {'re': [[round(float(v), 6) for v in row] for row in field], 'step_t_um': step,
                                     'step_s_um': step, 'source': 'Synthetic sech profile (not a device mode)'}
    return with_resolved(d)


def literature_faml(scenario, title, spacing=0.6):
    """P11 literature case 1: Xu et al., Light: Advanced Manufacturing 4, 3 (2023), 3D-printed facet-attached
    microlenses (FaML) between a single-mode fibre array and edge-coupled SiP waveguides at 1550 nm: SiP mode 2.5 µm
    MFD, lens resist VanCoreA n = 1.53, uncoated, beams expanded to ~25 µm; measured 1.44 dB per interface (Fresnel
    ≈ 0.4 dB, edge-coupler transition and mode mismatch ≈ 1.0 dB by the authors). The facet spacing is not given (0.6 mm
    assumed); the measured beam spots lie 150 µm and 280 µm from the two lens apexes (an apex gap of about 0.43 mm if
    both spots are one plane), which is compared with the designed lens bodies in VALIDATION."""
    source = port('smf28-ultra-1550', [0, 0, 0], X)
    target = synthetic_port('SiP edge coupler (Xu 2023: 2.5 µm MFD)', [2.5, 2.5], [spacing, 0, 0], X,
                            note='Xu et al. 2023: 2.5 µm MFD at the facet (one value, taken as circular)')
    d = doc(scenario, title, 1550.0, source, target,
            f'Two printed lenses (n 1.53, uncoated) on the fibre and SiP facets, {spacing} mm apart (assumed).')
    d['lens_design'] = {'forms': ['bonded'], 'material_index': 1.53, 'material_label': 'VanCoreA (Xu 2023)',
                        'material_source': 'Xu et al., Light Adv. Manuf. 2023: n = 1.53 at 1550 nm'}
    d['losses'] = {'lens_coating': 'uncoated', 'port_facets': {'source': 1.4677, 'target': 1.444}}
    d['families'] = {'rank': 'total'}   # rank on Total Coupling: the measured value includes the Fresnel losses
    return d


def literature_facet(scenario, title, spacing=0.06):
    """P11 literature case 2: Dietrich et al., Nature Photonics 12, 241 (2018), lens printed on the SMF facet only,
    InP DFB laser (1590 nm; MFD 3.0 µm simulated at 1550 nm, tapered, AR-coated) → SMF (10 µm MFD), IP-Dip n = 1.52:
    measured 0.6 dB (η 88 %), theoretical limit 0.2 dB (Fresnel at the lens–air facet). Modelled at 1550 nm, where
    the MFDs are given. Working distance not given (assumed here)."""
    source = synthetic_port('InP laser, tapered + AR (Dietrich 2018: 3.0 µm MFD)', [3.0, 3.0], [0, 0, 0], X,
                            note='Dietrich et al. 2018: MFD 3.0 µm (one value, taken as circular), AR-coated facet')
    target = synthetic_port('SMF (Dietrich 2018: 10 µm MFD)', [10.0, 10.0], [spacing, 0, 0], X,
                            note='Dietrich et al. 2018: SMF MFD 10 µm')
    d = doc(scenario, title, 1550.0, source, target,
            f'One printed lens (n 1.52, uncoated) on the SMF facet, laser {spacing} mm away (assumed working distance).')
    d['lens_design'] = {'forms': ['none', 'bonded'], 'material_index': 1.52, 'material_label': 'IP-Dip (Dietrich 2018)',
                        'material_source': 'Dietrich et al., Nat. Photon. 2018: n = 1.52'}
    d['losses'] = {'lens_coating': 'uncoated', 'port_facets': {'target': 1.4677}}
    d['families'] = {'rank': 'total'}
    return d


def literature_mirror_fibre(scenario, title):
    """P12 literature case 3: Dietrich et al., Nat. Photon. 12, 241 (2018), free-form TIR mirror printed on an SMF
    facet, SMF → SMF 90° bend at 1550 nm, IP-Dip n = 1.52: measured 0.6 dB (η 87 %). Assumed geometry (not given):
    fibre axis 30 µm below the polymer top, mirror 30 µm from the fibre facet, second fibre 2 µm above the top."""
    src = synthetic_port('SMF with printed mirror (Dietrich 2018: 10 µm MFD)', [10.0, 10.0], [0, 0, -0.03], X,
                         note='Dietrich et al. 2018: SMF MFD 10 µm; fibre facet bonded to the printed polymer')
    src['medium'] = 'block'
    tgt = synthetic_port('SMF (Dietrich 2018: 10 µm MFD)', [10.0, 10.0], [0.03, 0, 0.002], [0.0, 0.0, 1.0], sagittal=Y,
                         note='Dietrich et al. 2018: SMF MFD 10 µm, 2 µm air gap (assumed)')
    d = doc(scenario, title, 1550.0, src, tgt, 'One printed TIR mirror on the first fibre facet, 90° to the second fibre (geometry assumed).')
    d['medium_block'] = {'label': 'IP-Dip (Dietrich 2018)', 'index': 1.52, 'surface_point_mm': [0, 0, 0],
                         'surface_normal': [0, 0, 1], 'thickness_mm': 0.2,
                         'index_source': {'provenance': 'measured', 'source': 'Dietrich et al., Nat. Photon. 2018: n = 1.52'}}
    d['losses'] = {'mirror': 'tir', 'block_coating': 'uncoated', 'port_facets': {'source': 1.4677, 'target': 1.4677}}
    d['families'] = {'rank': 'total'}
    return d


def literature_mirror_vcsel(scenario, title):
    """P12 literature case 4: Dietrich et al. 2018, free-form TIR mirror on an SMF facet above a VCSEL (7.5 µm MFD,
    1550 nm): measured 1.1 dB (η 78 %). Assumed geometry: VCSEL 2 µm below the polymer, fibre axis 20 µm into the
    polymer, mirror 35 µm from the fibre facet."""
    src = synthetic_port('VCSEL (Dietrich 2018: 7.5 µm MFD)', [7.5, 7.5], [0, 0, -0.002], [0.0, 0.0, 1.0], sagittal=Y,
                         note='Dietrich et al. 2018: VCSEL MFD 7.5 µm (taken as a Gaussian)')
    tgt = synthetic_port('SMF with printed mirror (Dietrich 2018: 10 µm MFD)', [10.0, 10.0], [0.035, 0, 0.02], X,
                         note='Dietrich et al. 2018: SMF MFD 10 µm; fibre facet bonded to the printed polymer')
    tgt['medium'] = 'block'
    d = doc(scenario, title, 1550.0, src, tgt, 'One printed TIR mirror on the fibre facet above the VCSEL (geometry assumed).')
    d['medium_block'] = {'label': 'IP-Dip (Dietrich 2018)', 'index': 1.52, 'surface_point_mm': [0, 0, 0],
                         'surface_normal': [0, 0, -1], 'thickness_mm': 0.2,
                         'index_source': {'provenance': 'measured', 'source': 'Dietrich et al., Nat. Photon. 2018: n = 1.52'}}
    d['losses'] = {'mirror': 'tir', 'block_coating': 'uncoated', 'port_facets': {'target': 1.4677}}
    d['families'] = {'rank': 'total'}
    return d


SCENARIOS = [
    ('S1', 'S1 · SMF → SMF, 공기 중 90° Fold', 'S1.json', 'Tool sanity check against a known exact-q relay',
     doc('S1', 'S1 · SMF-28 → SMF-28, 90° Fold', 1310.0,
         port('smf28-ultra-1310', [0, 0, 0], X), port('smf28-ultra-1310', [2.0, 0, 2.0], Z),
         'Source travels +X, Target arrives travelling +Z; both SMF-28 Ultra 1310 nm.'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'exact', 'target': {'status': 'Computed', 'phase': 'P0'}}),
    ('S2a-1310', 'S2a · SMF → LDW Glass WG (1310 nm)', 'S2a-1310.json',
     'Mode size and ellipticity conversion into a laser-written glass guide',
     doc('S2a-1310', 'S2a · SMF-28 → LDW (Sun 2021), 1310 nm', 1310.0,
         port('smf28-ultra-1310', [0, 0, 0], X), port('sun-fldw-55mw-1310', [3.0, 0, 1.0], X),
         'Edge coupling in air: fiber at the origin, glass facet 3 mm ahead and 1 mm higher.'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'near_match', 'reason_contains': 'Near-match', 'target': {'status': 'Computed', 'family': 'exact', 'phase': 'P3'}}),
    ('S2a-1550', 'S2a · SMF → LDW Glass WG (1550 nm)', 'S2a-1550.json',
     'Mode size and ellipticity conversion into a laser-written glass guide',
     doc('S2a-1550', 'S2a · SMF-28 → LDW (Desmet 2021), 1550 nm', 1550.0,
         port('smf28-ultra-1550', [0, 0, 0], X), port('desmet-fldw-1550', [3.0, 0, 1.0], X),
         'Edge coupling in air: fiber at the origin, glass facet 3 mm ahead and 1 mm higher.'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'exact', 'target': {'status': 'Computed', 'phase': 'P2'}}),
    ('S2b-1550', 'S2b · SMF → IOX Glass WG (1550 nm)', 'S2b-1550.json',
     'Asymmetric elliptical mode conversion into an ion-exchanged glass guide',
     doc('S2b-1550', 'S2b · SMF-28 → IOX (Brusberg 2012), 1550 nm', 1550.0,
         port('smf28-ultra-1550', [0, 0, 0], X), port('brusberg-iox-1550', [3.0, 0, 1.0], X),
         'Edge coupling in air: fiber at the origin, glass facet 3 mm ahead and 1 mm higher.'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'near_match', 'reason_contains': 'Near-match', 'target': {'status': 'Computed', 'family': 'exact', 'phase': 'P3'}}),
    ('S2a-1310-glass', 'S2a · 수직 SMF → Glass 상면 → 매립 LDW (1310 nm, 1.1 mm)', 'S2a-1310-glass.json',
     'Same Mode pair as S2a-1310, but the relay runs inside the glass block',
     glass_doc('S2a-1310-glass', 'S2a · vertical SMF-28 → fused-silica top → buried LDW (Sun 2021), 1310 nm', 1310.0,
               'silica-1310', 1.1, 'smf28-ultra-1310', 'sun-fldw-55mw-1310', 0.5,
               'Fiber 0.1 mm above a 1.1 mm fused-silica block; guide 0.5 mm deep, 2 mm to the side (all assumed).'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'near_match', 'reason_contains': 'Near-match',
      'target': {'status': 'Computed', 'phase': 'P3'}}),
    ('S2a-1550-glass', 'S2a · 수직 SMF → Glass 상면 → 매립 LDW (1550 nm, 2.0 mm)', 'S2a-1550-glass.json',
     'Same Mode pair as S2a-1550, relay inside a thicker glass block',
     glass_doc('S2a-1550-glass', 'S2a · vertical SMF-28 → fused-silica top → buried LDW (Desmet 2021), 1550 nm', 1550.0,
               'silica-1550', 2.0, 'smf28-ultra-1550', 'desmet-fldw-1550', 0.5,
               'Fiber 0.1 mm above a 2.0 mm fused-silica block; guide 0.5 mm deep, 2 mm to the side (all assumed). '
               'With 1.1 mm the family has no candidate.'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'exact', 'target': {'status': 'Computed', 'phase': 'P3'}}),
    ('S2b-1550-glass', 'S2b · 수직 SMF → Glass 상면 → 얕은 IOX (1550 nm)', 'S2b-1550-glass.json',
     'Can a shallow ion-exchanged guide be fed from above with two in-glass reflectors?',
     glass_doc('S2b-1550-glass', 'S2b · vertical SMF-28 → D 263 top → shallow IOX (Brusberg 2012), 1550 nm', 1550.0,
               'd263-1550', 1.1, 'smf28-ultra-1550', 'brusberg-iox-1550', 0.02,
               'Guide 20 µm below the surface (class value, assumed). The reflector on the guide axis would '
               'have to sit inside 20 µm of glass.'),
     {'status': 'Fail', 'reason_contains': 'No valid two-reflector', 'target': {'status': 'Computed', 'phase': 'P4'}}),
    ('S2b-1550-glass-deep', 'S2b · 수직 SMF → Glass 상면 → 깊게 매립한 IOX 가정 (0.3 mm, 2.0 mm)', 'S2b-1550-glass-deep.json',
     'What burial depth and glass thickness would let the in-glass two-reflector family reach an IOX guide?',
     glass_doc('S2b-1550-glass-deep', 'S2b · vertical SMF-28 → D 263-index glass top → IOX buried 0.3 mm (hypothetical)', 1550.0,
               'd263-1550', 2.0, 'smf28-ultra-1550', 'brusberg-iox-1550', 0.3,
               'Hypothetical 0.3 mm burial in 2.0 mm of glass with the D 263 index, to show what the family needs; '
               'neither value is a process or product claim. With 1.1 mm the family has no candidate at any depth tried.'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'exact', 'target': {'status': 'Computed', 'phase': 'P3'}}),
    ('S3', 'S3 · SiPh SSC → SMF', 'S3.json', 'Which structure can relay a 3 µm SSC mode (needs P3/P4)',
     doc('S3', 'S3 · SiPh SSC class (3 µm) → SMF-28, 1310 nm', 1310.0,
         port('synthetic-siph-ssc-3um', [0, 0, 0], X), port('smf28-ultra-1310', [3.0, 0, 1.0], X),
         'SSC-class synthetic mode in air; expected to exceed the paraxial divergence guard.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'lens_two_reflector', 'reason_contains': 'divergence',
      'target': {'status': 'Computed', 'phase': 'P4'}}),
    ('S4', 'S4 · PIC Edge → 수직 Fiber (평면 밖 전환)', 'S4.json', 'Out-of-plane turn (needs 3D q-tensor, P3)',
     doc('S4', 'S4 · PIC edge (+X) → vertical fiber (+Z) offset in Y', 1310.0,
         synthetic_port('PIC edge, SMF-matched mode (Synthetic)', [9.2, 9.2], [0, 0, 0], X,
                        note='Synthetic SMF-sized edge mode to isolate the geometric limitation'),
         port('smf28-ultra-1310', [2.0, 1.0, 1.5], Z, sagittal=Y),
         'The fiber is offset sideways, so no single fold plane contains both Ports.'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'exact', 'reason_contains': 'exact',
      'target': {'status': 'Computed', 'phase': 'P3'}}),
    ('S4-glass', 'S4 · 수직 SMF → Glass 상면 → 옆으로 비켜 선 매립 LDW (평면 밖, 1550 nm)', 'S4-glass.json',
     'Out-of-plane turn inside glass: q-tensor relay after the surface crossing',
     glass_doc('S4-glass', 'S4 · vertical SMF-28 → fused-silica top → buried LDW offset 1 mm sideways, 1550 nm', 1550.0,
               'silica-1550', 2.0, 'smf28-ultra-1550', 'desmet-fldw-1550', 0.5,
               'Same as S2a-1550-glass but the guide is 1 mm to the side (Y), so the fiber and guide axes are skew '
               '(placement assumed).', lateral_y=1.0),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'exact', 'target': {'status': 'Computed', 'phase': 'P3'}}),
    ('S5', 'S5 · Laser → PIC SSC', 'S5.json', 'Elliptical laser mode conversion (needs P4)',
     doc('S5', 'S5 · DFB laser class (1.5 × 3.5 µm) → SSC class (3 µm), 1310 nm', 1310.0,
         synthetic_port('DFB laser class (Synthetic)', [1.5, 3.5], [0, 0, 0], X,
                        note='Representative laser-class elliptical mode; not a specific device'),
         port('synthetic-siph-ssc-3um', [1.0, 0, 0.5], X),
         'Both modes are far outside the paraxial divergence guard.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'lens_two_reflector', 'reason_contains': 'divergence',
      'target': {'status': 'Computed', 'phase': 'P4'}}),
    # P4c topology fixtures: layouts the two-reflector frame alone could not represent (synthetic placements)
    ('T1', 'T1 · SMF → SMF 일직선 2 mm', 'T1.json', 'Collinear Ports: no reflector, a micro-lens pair (P4c)',
     doc('T1', 'T1 · SMF-28 → SMF-28, collinear 2 mm', 1310.0,
         port('smf28-ultra-1310', [0, 0, 0], X), port('smf28-ultra-1310', [2.0, 0, 0], X),
         'Target 2 mm ahead on the Source axis, both travelling +X.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'direct_lens_pair', 'target': {'status': 'Computed', 'phase': 'P4c'}}),
    ('T2', 'T2 · SMF → SMF 맞대기 20 µm', 'T2.json', 'Butt coupling: free space only (P4c)',
     doc('T2', 'T2 · SMF-28 → SMF-28, 20 µm gap', 1310.0,
         port('smf28-ultra-1310', [0, 0, 0], X), port('smf28-ultra-1310', [0.02, 0, 0], X),
         'Two fibre ends facing across a 20 µm gap.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'direct_free', 'target': {'status': 'Computed', 'phase': 'P4c'}}),
    ('T3', 'T3 · SMF → 위에서 아래로 내려오는 SMF', 'T3.json', 'Fibre bodies instead of half-spaces (P4c)',
     doc('T3', 'T3 · SMF-28 → SMF-28 arriving downwards', 1310.0,
         port('smf28-ultra-1310', [0, 0, 0], X), port('smf28-ultra-1310', [1.0, 0, 1.0], [0.0, 0.0, -1.0]),
         'Target 1 mm above, light arriving travelling −Z: the old half-space behind it covered the Source axis.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'near_match', 'target': {'status': 'Computed', 'phase': 'P4c'}}),
    ('T4', 'T4 · SMF → Source 뒤쪽 SMF', 'T4.json', 'Target behind the Source plane (P4c)',
     doc('T4', 'T4 · SMF-28 → SMF-28 behind the Source plane', 1310.0,
         port('smf28-ultra-1310', [0, 0, 0], X), port('smf28-ultra-1310', [-1.0, 0, 1.0], Z),
         'Target 1 mm behind the Source plane, travelling +Z.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'near_match', 'target': {'status': 'Computed', 'phase': 'P4c'}}),
    ('T5', 'T5 · SMF → 되돌아오는 SMF(U자, 1 mm 위)', 'T5.json', 'U-turn: Lens + two reflectors (P4c curvature rescue)',
     doc('T5', 'T5 · SMF-28 → SMF-28, U-turn 1 mm above', 1310.0,
         port('smf28-ultra-1310', [0, 0, 0], X), port('smf28-ultra-1310', [0.0, 0, 1.0], [-1.0, 0.0, 0.0]),
         'Target 1 mm above the Source, travelling back (−X): two refocusing reflectors alone exceed 3w·|κ|.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'lens_two_reflector', 'target': {'status': 'Computed', 'phase': 'P4c'}}),
    ('T6', 'T6 · T5 + Lens·두 반사면 끔 → 반사면 3개', 'T6.json', 'U-turn without the Lens two-reflector Family: Lens + three reflectors (P4c)',
     {**doc('T6', 'T6 · SMF-28 → SMF-28, U-turn, three reflectors', 1310.0,
            port('smf28-ultra-1310', [0, 0, 0], X), port('smf28-ultra-1310', [0.0, 0, 1.0], [-1.0, 0.0, 0.0]),
            'T5 with families.lens_two_reflector = off: the search falls back to three reflectors (flat middle fold).'),
      'families': {'lens_two_reflector': 'off'}},
     {'status': 'Computed', 'min_candidates': 1, 'family': 'lens_three_reflector', 'target': {'status': 'Computed', 'phase': 'P4c'}}),
    ('T7', 'T7 · 타원 Laser → SSC 일직선 3 mm', 'T7.json', 'Collinear elliptical → round: lens pair + cylindrical telescope (P4d)',
     doc('T7', 'T7 · DFB laser class (1.5 × 3.5 µm) → SSC class (3 µm), collinear 3 mm', 1310.0,
         synthetic_port('DFB laser class (Synthetic)', [1.5, 3.5], [0, 0, 0], X,
                        note='Representative laser-class elliptical mode; not a specific device'),
         port('synthetic-siph-ssc-3um', [3.0, 0, 0], X),
         'Rotational lenses keep the 2.3:1 aspect ratio (direct pair ≈ 0.85); a cylindrical telescope fixes one axis.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'direct_anamorphic', 'target': {'status': 'Computed', 'phase': 'P4d'}}),
    # P6a array fixtures: the S3 relay (SSC chip → SMF) replicated as a channel array (synthetic pitches)
    ('S6', 'S6 · 4채널 SSC 배열 → FAU, 250 µm', 'S6.json', 'Channel array, 250 µm pitch: shared vs per-channel optics (P6a)',
     {**doc('S6', 'S6 · 4-channel SSC array → SMF FAU, 250 µm pitch, 1310 nm', 1310.0,
            port('synthetic-siph-ssc-3um', [0, 0, 0], X), port('smf28-ultra-1310', [3.0, 0, 1.0], X),
            'S3 relay as the centre channel; channels along the Source sagittal axis (Y) at 250 µm on both sides.'),
      'array': {'channels': 4, 'pitch_um': 250.0}},
     {'status': 'Computed', 'min_candidates': 1, 'family': 'lens_two_reflector', 'array_min_score': 0.95,
      'target': {'status': 'Computed', 'phase': 'P6a'}}),
    ('S6-127', 'S6-127 · 8채널 SSC 배열 → FAU, 127 µm', 'S6-127.json', 'Channel array at the standard 127 µm FAU pitch (P6a limit)',
     {**doc('S6-127', 'S6-127 · 8-channel SSC array → SMF FAU, 127 µm pitch, 1310 nm', 1310.0,
            port('synthetic-siph-ssc-3um', [0, 0, 0], X), port('smf28-ultra-1310', [3.0, 0, 1.0], X),
            'Same relay at 127 µm: the micro-lenses and reflectors are wider than the pitch.'),
      'array': {'channels': 8, 'pitch_um': 127.0}},
     {'status': 'Computed', 'min_candidates': 1, 'family': 'lens_two_reflector', 'array_max_score': 0.95,
      'target': {'status': 'Computed', 'phase': 'P6a'}}),
    # P7a close-lens fixtures: a 1T glass substrate (synthetic geometry; fused-silica index from Malitson 1965)
    ('S7-A', 'S7-A · Case A: FAU 1×8·127 µm → 1T 기판 옆면 Lens → 유리 1.0 mm → SSC 3 µm', 'S7-A.json',
     'Close lenses at the FAU pitch: a lens array on the substrate side face and a lens in front of the PIC SSC (P7a)',
     case_a('S7-A', 'S7-A · Case A: SMF FAU 1×8 at 127 µm → lens on the 1T substrate side face → 1.0 mm glass → SSC 3 µm',
            pitch=127.0, channels=8, gap=0.2, glass=1.0, target_gap=0.15,
            description='FAU 0.2 mm in front of the substrate side face (spacer); 1.0 mm of fused silica to the cavity '
                        'wall; PIC SSC 0.15 mm behind it. Substrate 1.0 mm thick, Port axis at mid-height. '
                        'P7b: all seven manufacturing profiles compared.', fabrication='all'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens', 'array_min_score': 0.9,
      'fabrication_profiles': 7, 'fabrication_min_computed': 4, 'target': {'status': 'Computed', 'phase': 'P7b'}}),
    ('S7-A50', 'S7-A50 · Case A, FAU 50 µm pitch (물리 한계 확인)', 'S7-A50.json',
     'The same Case A at a 50 µm pitch: is a lens array still possible through 1.0 mm of glass?',
     case_a('S7-A50', 'S7-A50 · Case A at a 50 µm FAU pitch: SMF → lens → 1.0 mm glass → SSC 3 µm',
            pitch=50.0, channels=16, gap=0.06, glass=1.0, target_gap=0.1,
            description='Lens diameter ≤ 45 µm: the widest collimated beam diffracts within ~0.35 mm (reduced).'),
     {'status': 'Fail', 'reason_contains': 'pitch limit', 'target': {'status': 'Fail', 'phase': 'P7a'}}),
    ('S7-B', 'S7-B · Case B: 기판 Glass WG → Cavity 벽 Lens → SSC 3 µm (Cavity 안)', 'S7-B.json',
     'In-substrate optics: a guide in the glass couples to a PIC SSC across a cavity, all powered optics inside the cavity (P7a)',
     case_b('S7-B', 'S7-B · Case B: glass WG (8 µm, synthetic) → lens on the cavity wall → SSC 3 µm inside the cavity'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens', 'fabrication_profiles': 7,
      'fabrication_min_computed': 4, 'target': {'status': 'Computed', 'phase': 'P7b'}}),
    # P11: public-literature comparisons with 3D-printed lenses
    ('L1-FaML', 'L1 · 문헌 비교: 3D 프린트 FaML, SMF → SiP Edge Coupler (Xu 2023)', 'L1-FaML.json',
     'Literature case 1: printed lens pair, measured 1.44 dB per interface (P11)',
     literature_faml('L1-FaML', 'L1 · Literature: 3D-printed FaML pair, SMF → SiP edge coupler (Xu et al. 2023)'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens', 'target': {'status': 'Computed', 'phase': 'P11'}}),
    ('L2-Facet', 'L2 · 문헌 비교: SMF 끝면 3D 프린트 Lens, Laser → SMF (Dietrich 2018)', 'L2-Facet.json',
     'Literature case 2: one printed lens on the fibre, measured 0.6 dB (P11)',
     literature_facet('L2-Facet', 'L2 · Literature: printed lens on the SMF facet, InP laser → SMF (Dietrich et al. 2018)'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens', 'target': {'status': 'Computed', 'phase': 'P11'}}),
    # P12: reflector literature comparisons (printed TIR mirrors near the fibre waist: physical-optics check)
    ('L3-Mirror', 'L3 · 문헌 비교: SMF 끝면 인쇄 TIR 반사면, SMF → SMF 90° (Dietrich 2018)', 'L3-Mirror.json',
     'Literature case 3: one printed mirror, measured 0.6 dB (P12)',
     literature_mirror_fibre('L3-Mirror', 'L3 · Literature: printed TIR mirror, SMF → SMF 90° (Dietrich et al. 2018)'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'single_reflector', 'target': {'status': 'Computed', 'phase': 'P12'}}),
    ('L4-VCSEL', 'L4 · 문헌 비교: SMF 끝면 인쇄 TIR 반사면, VCSEL → SMF (Dietrich 2018)', 'L4-VCSEL.json',
     'Literature case 4: one printed mirror above a VCSEL, measured 1.1 dB (P12)',
     literature_mirror_vcsel('L4-VCSEL', 'L4 · Literature: printed TIR mirror, VCSEL → SMF (Dietrich et al. 2018)'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'single_reflector', 'target': {'status': 'Computed', 'phase': 'P12'}}),
    # P13: a package built with the usability tools (finite Substrate, bodies, a Port attached to a face)
    ('U1-Package', 'U1 · 조작 예제: Substrate 4×3 mm + FAU block + Lid (S2a-1550 구성)', 'U1-Package.json',
     'S2a-1550-glass with a finite Substrate, an FAU block holding the fiber and a lid keep-out (P13)',
     package_doc('U1-Package', 'U1 · Package example: finite Substrate, FAU block, lid (S2a-1550-glass geometry)'),
     {'status': 'Computed', 'min_candidates': 3, 'family': 'exact', 'target': {'status': 'Computed', 'phase': 'P13'}}),
    # P10: a grating-coupler Target behind a fold mirror (Case B) and a sampled-field Target (Case A)
    ('S10-B', 'S10-B · Case B Fold: 유리 WG → Cavity Lens → 반사면 → PIC Grating', 'S10-B.json',
     'Grating coupler Port and a plane fold mirror in the close-lens family (P10)',
     case_b_grating('S10-B', 'S10-B · Case B fold: glass guide → cavity lens → fold mirror → PIC grating coupler'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens',
      'target': {'status': 'Computed', 'phase': 'P10'}}),
    ('S10-F', 'S10-F · Case A: SMF → 1T 기판 → Sampled Field SSC', 'S10-F.json',
     'Sampled-field Target Port reduced to its best Gaussian (P10)',
     case_a_field('S10-F', 'S10-F · Case A: SMF → 1T glass → SSC given as a sampled field'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens', 'target': {'status': 'Computed', 'phase': 'P10'}}),
    # P8 2D arrays: the same Case A with a multi-row FAU (48 channels as 6 × 8 and 2 × 24)
    ('S8-A', 'S8-A · Case A 2D: FAU 6×8·127 µm → 1T 기판 옆면 Lens Array → 유리 1.0 mm → SSC 3 µm', 'S8-A.json',
     'A 48-channel FAU in 6 rows × 8 columns at 127 µm: worst channel, position-error Monte Carlo and crosstalk (P8)',
     case_a('S8-A', 'S8-A · Case A 2D: SMF FAU 6×8 at 127 µm → lens array on the 1T side face → 1.0 mm glass → SSC 3 µm',
            pitch=127.0, channels=8, rows=6, gap=0.2, glass=1.0, target_gap=0.15,
            description='Same Case A geometry as S7-A with six FAU rows stacked along the substrate thickness '
                        '(rows span 0.635 mm inside the 1.0 mm substrate). PIC SSC array assumed at the same 2D pitch.'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens', 'array_min_score': 0.9,
      'array_channels': 48, 'max_crosstalk_db': -30.0, 'target': {'status': 'Computed', 'phase': 'P8'}}),
    ('S8-A2', 'S8-A2 · Case A 2D: FAU 2×24·250 µm', 'S8-A2.json',
     'The same 48 channels as 2 rows × 24 columns at 250 µm (P8)',
     case_a('S8-A2', 'S8-A2 · Case A 2D: SMF FAU 2×24 at 250 µm → lens array on the 1T side face → 1.0 mm glass → SSC 3 µm',
            pitch=250.0, channels=24, rows=2, gap=0.2, glass=1.0, target_gap=0.15,
            description='Two FAU rows at 250 µm; wider pitch, so larger lenses are allowed (assumed geometry).'),
     {'status': 'Computed', 'min_candidates': 1, 'family': 'close_lens', 'array_min_score': 0.9,
      'array_channels': 48, 'max_crosstalk_db': -30.0, 'target': {'status': 'Computed', 'phase': 'P8'}}),
]

UNSUPPORTED = []


def write_outputs(root, sid, title, document, result, gallery):
    """P5 Gate: the design-output files of the selected candidate, unpacked under root/sid."""
    from photonic_architecture_explorer.app import VERSION
    from photonic_architecture_explorer.outputs import assembly, export
    if not result['candidates']:
        gallery.append({'id': sid, 'title': title, 'status': result['status'], 'files': []})
        return
    _, files = export.files(document, result, version=VERSION, date='2026-01-01')  # fixed date: reproducible files
    folder = root / sid
    for path, data in files.items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode('utf-8') if isinstance(data, str) else data)
    asm = assembly.build(document, result)
    gallery.append({'id': sid, 'title': title, 'status': result['status'], 'family': asm.family,
                    'candidate': asm.candidate['id'], 'files': sorted(files),
                    'interferences': [list(x) for x in assembly.interferences(asm)]})


def write_gallery(root, gallery):
    import html
    rows = []
    for g in gallery:
        if not g['files']:
            rows.append(f"<tr><td>{g['id']}</td><td>{html.escape(g['title'])}</td><td>{g['status']}</td><td colspan=3>후보 없음</td></tr>")
            continue
        clash = ', '.join(f'{a}–{b} ({k})' for a, b, k in g['interferences']) or '—'
        rows.append(f"<tr><td>{g['id']}</td><td>{html.escape(g['title'])}</td><td>{g['status']} · {g['family']}</td>"
                    f"<td><a href='{g['id']}/figures/FIG1_perspective.svg'><img src='{g['id']}/figures/FIG1_perspective.svg' width=260></a></td>"
                    f"<td><a href='{g['id']}/drawing/dimensions.svg'>치수 도면</a><br><a href='{g['id']}/report.html'>보고서</a><br>"
                    f"<a href='{g['id']}/model/assembly.gltf'>glTF</a></td><td>{clash}</td></tr>")
    (root / 'index.html').write_text(
        "<!DOCTYPE html><meta charset='utf-8'><title>P5 Gate — 시나리오별 설계 산출물</title>"
        "<style>body{font-family:'Arial Narrow',Arial,'Malgun Gothic';background:#fff}table{border-collapse:collapse}"
        "td,th{border:1px solid #888;padding:4px;vertical-align:top}</style><h1>P5 Gate — 시나리오별 설계 산출물</h1>"
        "<table><tr><th>ID</th><th>시나리오</th><th>결과</th><th>FIG. 1</th><th>파일</th><th>반사면 Patch 교차</th></tr>"
        + ''.join(rows) + '</table>', encoding='utf-8')
    (root / 'gallery.json').write_text(json.dumps(gallery, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description='Regenerate the scenario fixtures (and optionally the P5 design outputs)')
    parser.add_argument('--outputs', type=Path, help='write every scenario\'s design outputs (P5 Gate) here')
    parser.add_argument('--only', nargs='*', help='run only these scenario ids (the index is still written in full)')
    args = parser.parse_args(argv)
    import time
    from photonic_architecture_explorer import parallel
    parallel.enable()
    OUT.mkdir(parents=True, exist_ok=True)
    index, gallery = [], []
    for sid, title, filename, decision, document, expect in SCENARIOS:
        index.append({'id': sid, 'title': title, 'file': filename, 'decision': decision, 'expect': expect})
        if args.only and sid not in args.only:
            continue
        (OUT / filename).write_text(json.dumps(document, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        started = time.perf_counter()
        result = design(document)
        elapsed = time.perf_counter() - started
        observed = {'status': result['status'], 'candidates': len(result['candidates']),
                    'reason': result.get('reason'), 'family': result.get('family')}
        ok = observed['status'] == expect['status'] and (
            observed['candidates'] >= expect.get('min_candidates', 0)) and (
            expect.get('reason_contains', '') in (observed['reason'] or '')) and (
            expect.get('family') in (None, observed['family'])) and (
            'array_min_score' not in expect or ((result.get('array') or {}).get('score') or 0) >= expect['array_min_score']) and (
            'array_max_score' not in expect or ((result.get('array') or {}).get('score') or 0) < expect['array_max_score'])
        array_note = f' array={result["array"].get("score", 0):.4f}' if result.get('array') else ''
        print(f'{sid:9s} {observed["status"]:9s} {observed["family"] or "-":10s} candidates={observed["candidates"]}{array_note} '
              f'{elapsed:6.1f}s {"OK" if ok else "MISMATCH"}  {observed["reason"]}', flush=True)
        if args.outputs:
            write_outputs(args.outputs, sid, title, document, result, gallery)
    index += UNSUPPORTED
    (OUT / 'index.json').write_text(json.dumps({'schema': 'pae.scenarios/1', 'scenarios': index},
                                               indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    if args.outputs:
        write_gallery(args.outputs, gallery)
        print(f'P5 outputs: {args.outputs / "index.html"}')


if __name__ == '__main__':
    main()
