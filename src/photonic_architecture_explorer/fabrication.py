"""P7b: manufacturing profiles for close lenses (public-literature or explicitly assumed values only).

Each profile says which lens forms a process can make, from which material, and the geometric limits the designed
lens must meet. Every value carries its provenance: `literature` (a public source is named) or `assumed` (a class
value chosen here because no public number was found; the report shows it as an assumption). Company process data is
never used (public repository).

Forms (closelens.py):
  singlet2  free-standing lens, both faces aspheric (P4 aplanatic fit)
  singlet1  free-standing plano-convex lens, flat face towards the Port, one aspheric face (a lens on a plate)
  surface   one convex surface on a substrate face (cavity wall, side face); a different lens material sits on the face
            as a thin layer (planar interface at the face)
  bonded    lens body bonded to the Port facet, one convex surface
  grin      graded-index fibre segment spliced to a fibre Port (parabolic index, flat end)
"""

import math

from .gaussian import DomainError
from .materials import silica_index, silicon_index

SOURCES = {
    'iof_mla': 'Fraunhofer IOF, "Microlens arrays" (lithography/reflow mastering, UV moulding or RIE transfer to glass, '
               'fused silica or silicon): sag up to 100 µm, lens diameter 5–3000 µm, lens gap 1 µm',
    'holoor_mla': 'Holo/Or micro lens array data sheet (2023): fused-silica MLA sag up to 15 µm',
    'focuslight_mla': 'Focuslight 18-00987/18-00988 data sheets: fused-silica MLA, 250 µm pitch, ROC 0.29–0.35 mm, '
                      'centre thickness 0.9 mm',
    'gissibl2017': 'T. Gissibl et al., Opt. Mater. Express 7, 2293 (2017): IP-S Cauchy A 1.4915, B 4.8486e-3 µm², '
                   'C 1.3694e-4 µm⁴ (fitted 450–850 nm; extrapolated to the design wavelength)',
    'dietrich2018': 'P.-I. Dietrich et al., Nat. Photonics 12, 241 (2018): two-photon printed free-form lenses and '
                    'mirrors on chip and fibre facets',
    'iof_uv': 'Fraunhofer IOF, "Replication of micro-optical structures using UV molding" and Micromachines 5, 325 '
              '(2014): polymer index 1.45–1.65, thin polymer layer on glass or silicon',
    'iec_mmf': 'IEC 60793-2-10 graded-index multimode fibre classes: A1a 50/125 µm NA 0.20, A1b 62.5/125 µm NA 0.275',
    'li1980': 'H. H. Li, J. Phys. Chem. Ref. Data 9, 561 (1980): silicon index, 1.2–14 µm',
    'malitson1965': 'I. H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965): fused silica Sellmeier',
    'pgm_patent': 'US 6,624,948 (precision glass microlens arrays): diameters a few µm to a few mm, f/0.8 to infinity',
    'gao2025': 'L. Gao et al., Opt. Precision Eng. 33, 75 (2025): precision-glass-moulded aspherical MLA for fibre '
               'collimation, form error PV 0.22–0.38 µm',
    'mader2021': 'M. Mader et al., Science 372, 182 (2021): injection moulding of a silica nanocomposite sintered to '
                 'transparent fused silica',
}


def ip_s_index(wavelength_m):
    um = wavelength_m * 1e6
    return 1.4915 + 4.8486e-3 / um ** 2 + 1.3694e-4 / um ** 4


def _limit(value, provenance, source):
    return {'value': value, 'provenance': provenance, 'source': SOURCES.get(source, source)}


PROFILES = {
    'glass_mla': {
        'label': '웨이퍼 레벨 유리 MLA', 'label_en': 'Wafer-level glass MLA (fused silica, RIE)',
        'material': ('Fused silica', silica_index, 'literature', 'malitson1965'),
        'forms': ('surface', 'singlet1'),
        'limits': {'max_sag_um': _limit(100.0, 'literature', 'iof_mla'),
                   'min_diameter_um': _limit(5.0, 'literature', 'iof_mla'),
                   'max_diameter_um': _limit(3000.0, 'literature', 'iof_mla')},
        'notes': 'Vendor MLAs in fused silica often state sag ≤ 15 µm (Holo/Or); 250 µm-pitch fibre MLAs exist (Focuslight).',
    },
    'polymer_3d': {
        'label': '폴리머 3D 프린트(2광자)', 'label_en': 'Two-photon printed polymer (IP-S class)',
        'material': ('IP-S (2PP resist)', ip_s_index, 'literature', 'gissibl2017'),
        'forms': ('bonded', 'singlet2'),
        'limits': {'max_thickness_um': _limit(500.0, 'assumed', 'dietrich2018'),
                   'min_diameter_um': _limit(5.0, 'assumed', 'dietrich2018')},
        'notes': 'Free-form two-sided surfaces and facet-attached lenses are shown in the literature; the 500 µm body '
                 'length is an assumed print-height class value.',
    },
    'polymer_nil': {
        'label': '폴리머 NIL·UV 복제', 'label_en': 'UV-replicated polymer on glass (NIL)',
        'material': ('UV-curing hybrid polymer', lambda wl: 1.52, 'assumed', 'iof_uv'),
        'forms': ('surface', 'singlet1'),
        'limits': {'max_sag_um': _limit(100.0, 'literature', 'iof_mla'),
                   'min_diameter_um': _limit(5.0, 'literature', 'iof_mla'),
                   'max_diameter_um': _limit(3000.0, 'literature', 'iof_mla')},
        'notes': 'Index 1.52 is an assumed value inside the published 1.45–1.65 range.',
    },
    'fiber_grin': {
        'label': 'Fiber 끝 GRIN Lens', 'label_en': 'Graded-index fibre lens spliced to the fibre',
        'material': ('GRIN multimode fibre (A1b 62.5/125, NA 0.275)', None, 'literature', 'iec_mmf'),
        'forms': ('grin',),
        'grin': {'core_radius_um': 31.25, 'na': 0.275},
        'limits': {'max_thickness_um': _limit(2000.0, 'assumed', 'iec_mmf')},
        'ports': 'fiber',
        'notes': 'Fibre Ports only. Clear radius = core radius; body = the 125 µm fibre.',
    },
    'silicon': {
        'label': 'Si Lens', 'label_en': 'Etched silicon microlens',
        'material': ('Silicon', silicon_index, 'literature', 'li1980'),
        'forms': ('singlet1',),
        'limits': {'max_sag_um': _limit(100.0, 'literature', 'iof_mla'),
                   'min_wavelength_um': _limit(1.2, 'literature', 'li1980')},
        'notes': 'Uncoated two-face transmission ≈ 0.48 (Fresnel, P9 adds AR coatings).',
    },
    'glass_molding': {
        'label': 'Glass molding(정밀 유리 성형)', 'label_en': 'Precision glass moulding (low-Tg glass)',
        'material': ('Low-Tg moulding glass (n 1.55, assumed)', lambda wl: 1.55, 'assumed', 'pgm_patent'),
        'forms': ('singlet2',),
        'limits': {'min_diameter_um': _limit(100.0, 'assumed', 'pgm_patent'),
                   'max_thickness_um': _limit(3000.0, 'assumed', 'pgm_patent')},
        'notes': 'Moulded aspheres reach PV 0.22–0.38 µm form error (Gao 2025). The 100 µm minimum diameter is an '
                 'assumed mould-making class value.',
    },
    'glass_injection': {
        'label': 'Glass injection molding', 'label_en': 'Injection-moulded fused silica (sintered nanocomposite)',
        'material': ('Fused silica (sintered)', silica_index, 'literature', 'mader2021'),
        'forms': ('singlet2', 'surface'),
        'limits': {'min_diameter_um': _limit(50.0, 'assumed', 'mader2021'),
                   'max_thickness_um': _limit(3000.0, 'assumed', 'mader2021')},
        'notes': 'Index of fused silica after sintering (Mader 2021). Sintering shrinks the part isotropically; the '
                 'mould is scaled to compensate (form accuracy not modelled). Minimum diameter assumed.',
    },
}

CATEGORY = {'glass_mla': '유리 MLA', 'polymer_3d': '폴리머(3D 프린트·NIL)', 'polymer_nil': '폴리머(3D 프린트·NIL)',
            'fiber_grin': 'Fiber 끝 Lens·GRIN', 'silicon': 'Si Lens', 'glass_molding': 'Glass molding',
            'glass_injection': 'Glass injection molding'}


def material(key, wavelength):
    """Lens material of a profile: {'label', 'index', 'source', 'provenance', 'uncoated_normal_transmission_two_faces'}."""
    p = PROFILES[key]
    label, fn, provenance, source = p['material']
    if key == 'fiber_grin':
        n_clad = silica_index(wavelength)
        n0 = math.sqrt(n_clad ** 2 + p['grin']['na'] ** 2)
        index = n0
    else:
        index = fn(wavelength)
    if 'min_wavelength_um' in p['limits'] and wavelength * 1e6 < p['limits']['min_wavelength_um']['value']:
        raise DomainError(f"{p['label']}: absorbing below {p['limits']['min_wavelength_um']['value']} µm")
    r = ((index - 1) / (index + 1)) ** 2
    return {'key': key, 'label': label, 'index': index, 'source': SOURCES.get(source, source), 'provenance': provenance,
            'uncoated_normal_transmission_two_faces': (1 - r) ** 2, 'profile': key}


def grin_parameters(wavelength):
    """Centre index n0, gradient g (n(r) = n0·√(1 − (g r)²)), core radius a and cladding index of the GRIN profile."""
    p = PROFILES['fiber_grin']['grin']
    n_clad = silica_index(wavelength)
    na, a = p['na'], p['core_radius_um'] * 1e-6
    n0 = math.sqrt(n_clad ** 2 + na ** 2)
    g = na / (n0 * a)          # n(a) = n_clad  ⇔  n0²(1 − g²a²) = n_clad²
    return {'n0': n0, 'g': g, 'core_radius': a, 'n_clad': n_clad}


def check_geometry(key, side):
    """Profile limits against a designed side (SideDesign). Returns a reason or None."""
    limits = PROFILES[key]['limits']
    diameter = 2 * side.radius * 1e6
    sag = abs(side.notes.get('max_sag_um', 0.0))
    body = side.notes.get('body_length_um', side.notes.get('thickness_um', 0.0)) or 0.0
    if 'min_diameter_um' in limits and diameter < limits['min_diameter_um']['value']:
        return f"lens Ø {diameter:.0f} µm < {limits['min_diameter_um']['value']:.0f} µm ({limits['min_diameter_um']['provenance']})"
    if 'max_diameter_um' in limits and diameter > limits['max_diameter_um']['value']:
        return f"lens Ø {diameter:.0f} µm > {limits['max_diameter_um']['value']:.0f} µm"
    if 'max_sag_um' in limits and sag > limits['max_sag_um']['value']:
        return f"sag {sag:.0f} µm > {limits['max_sag_um']['value']:.0f} µm ({limits['max_sag_um']['provenance']})"
    if 'max_thickness_um' in limits and body > limits['max_thickness_um']['value']:
        return f"lens body {body:.0f} µm > {limits['max_thickness_um']['value']:.0f} µm ({limits['max_thickness_um']['provenance']})"
    return None


def table():
    """Profiles for the report and the API (limits with provenance and sources)."""
    return [{'key': k, 'label': p['label'], 'label_en': p['label_en'], 'category': CATEGORY[k], 'forms': list(p['forms']),
             'material': p['material'][0], 'material_source': SOURCES.get(p['material'][3]),
             'material_provenance': p['material'][2], 'limits': p['limits'], 'notes': p.get('notes', ''),
             'ports': p.get('ports', 'any')} for k, p in PROFILES.items()]
