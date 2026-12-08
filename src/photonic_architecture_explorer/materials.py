"""Lens materials: public-literature dispersion formulas (no proprietary data)."""

import math

from .gaussian import DomainError


def silica_index(wavelength_m):
    """Fused silica, I. H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965), three-term Sellmeier, 20 °C, 0.21–3.71 µm."""
    um = wavelength_m * 1e6
    if not 0.21 <= um <= 3.71:
        raise DomainError(f'fused silica formula valid 0.21–3.71 µm, got {um:.3f} µm')
    l2 = um * um
    return math.sqrt(1 + 0.6961663 * l2 / (l2 - 0.0684043 ** 2) + 0.4079426 * l2 / (l2 - 0.1162414 ** 2)
                     + 0.8974794 * l2 / (l2 - 9.896161 ** 2))


def silicon_index(wavelength_m):
    """Crystalline silicon at 293 K, H. H. Li, J. Phys. Chem. Ref. Data 9, 561 (1980), 1.2–14 µm
    (n² = ε + A/λ² + B λ₁²/(λ² − λ₁²), ε 11.6858, A 0.939816 µm², B 0.00810461, λ₁ 1.1071 µm)."""
    um = wavelength_m * 1e6
    if not 1.2 <= um <= 14.0:
        raise DomainError(f'silicon is absorbing or outside the formula below 1.2 µm (got {um:.3f} µm)')
    l2 = um * um
    return math.sqrt(11.6858 + 0.939816 / l2 + 0.00810461 * 1.1071 ** 2 / (l2 - 1.1071 ** 2))


MATERIALS = {
    'fused_silica': {'label': 'Fused silica', 'index': silica_index,
                     'source': 'I. H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965)'},
    'silicon': {'label': 'Silicon', 'index': silicon_index,
                'source': 'H. H. Li, J. Phys. Chem. Ref. Data 9, 561 (1980), 293 K'},
}


def lens_material(key, wavelength_m):
    material = MATERIALS[key]
    n = material['index'](wavelength_m)
    reflectance = ((n - 1) / (n + 1)) ** 2
    return {'key': key, 'label': material['label'], 'index': n, 'source': material['source'],
            'provenance': 'public_literature', 'uncoated_normal_transmission_two_faces': (1 - reflectance) ** 2}


# ---------------------------------------------------------------------------------------------------------------
# P13: material library for Substrate, bodies and lenses (public literature or public data sheets only).
# Each entry: a dispersion model with coefficients (λ in µm), the range the coefficients were measured or fitted in,
# and the source. Outside the range the value is extrapolated and flagged. The browser evaluates the same models from
# `catalog()` (one source of truth); user materials stay in the browser and are never written here.

def _borofloat_cauchy():
    """Two-term Cauchy n = A + B/λ² least-squares fit to the SCHOTT BOROFLOAT 33 table (435.8–656.3 nm)."""
    table = [(0.4358, 1.48015), (0.4799, 1.47676), (0.5461, 1.47311), (0.5893, 1.47133), (0.6438, 1.46953),
             (0.6563, 1.46916)]
    xs = [1 / (l * l) for l, _ in table]
    ys = [n for _, n in table]
    m = len(xs)
    sx, sy = sum(xs), sum(ys)
    sxx, sxy = sum(x * x for x in xs), sum(x * y for x, y in zip(xs, ys))
    b = (m * sxy - sx * sy) / (m * sxx - sx * sx)
    a = (sy - b * sx) / m
    return [a, b]


LIBRARY = [
    {'id': 'air', 'label': '공기', 'category': 'gas', 'model': 'constant', 'coefficients': [1.0], 'range_um': [0.2, 20.0],
     'source': '근사값 1.000 (실제 약 1.0003)'},
    {'id': 'fused_silica', 'label': 'Fused silica', 'category': 'glass', 'model': 'sellmeier',
     'coefficients': [0.6961663, 0.0684043 ** 2, 0.4079426, 0.1162414 ** 2, 0.8974794, 9.896161 ** 2],
     'range_um': [0.21, 3.71], 'source': 'I. H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965)'},
    {'id': 'n_bk7', 'label': 'N-BK7', 'category': 'glass', 'model': 'sellmeier',
     'coefficients': [1.03961212, 0.00600069867, 0.231792344, 0.0200179144, 1.01046945, 103.560653],
     'range_um': [0.3, 2.5], 'source': 'SCHOTT optical glass data sheet N-BK7 (Sellmeier B1–3, C1–3)'},
    {'id': 'borofloat33', 'label': 'BOROFLOAT 33', 'category': 'glass', 'model': 'cauchy',
     'coefficients': _borofloat_cauchy(), 'range_um': [0.4358, 0.6563],
     'source': 'SCHOTT BOROFLOAT 33 technical details (n at 435.8–656.3 nm, reference values); two-term Cauchy fit'},
    {'id': 'silicon', 'label': 'Silicon (결정)', 'category': 'semiconductor', 'model': 'li_silicon',
     'coefficients': [11.6858, 0.939816, 0.00810461, 1.1071], 'range_um': [1.2, 14.0],
     'source': 'H. H. Li, J. Phys. Chem. Ref. Data 9, 561 (1980), 293 K'},
    {'id': 'ip_dip', 'label': 'IP-Dip (3D 프린트)', 'category': 'polymer', 'model': 'cauchy',
     'coefficients': [1.5273, 6.5456e-3, 2.5345e-4], 'range_um': [0.45, 0.85],
     'source': 'T. Gissibl et al., Opt. Mater. Express 7, 2293 (2017), UV-cured'},
    {'id': 'ip_s', 'label': 'IP-S (3D 프린트)', 'category': 'polymer', 'model': 'cauchy',
     'coefficients': [1.4915, 4.8486e-3, 1.3694e-4], 'range_um': [0.45, 0.85],
     'source': 'T. Gissibl et al., Opt. Mater. Express 7, 2293 (2017), UV-cured'},
    {'id': 'ip_l', 'label': 'IP-L (3D 프린트)', 'category': 'polymer', 'model': 'cauchy',
     'coefficients': [1.5003, 3.6771e-3, 3.5288e-4], 'range_um': [0.45, 0.85],
     'source': 'T. Gissibl et al., Opt. Mater. Express 7, 2293 (2017), UV-cured'},
    {'id': 'ormocomp', 'label': 'OrmoComp', 'category': 'polymer', 'model': 'cauchy',
     'coefficients': [1.5049, 5.5461e-3, -3.3369e-5], 'range_um': [0.45, 0.85],
     'source': 'T. Gissibl et al., Opt. Mater. Express 7, 2293 (2017), UV-cured'},
]
_BY_ID = {m['id']: m for m in LIBRARY}


def _evaluate(material, um):
    model, c = material['model'], material['coefficients']
    l2 = um * um
    if model == 'constant':
        return c[0]
    if model == 'cauchy':
        return sum(a / um ** (2 * i) for i, a in enumerate(c))
    if model == 'sellmeier':
        return math.sqrt(1 + sum(c[2 * i] * l2 / (l2 - c[2 * i + 1]) for i in range(len(c) // 2)))
    if model == 'li_silicon':
        eps, a, b, l1 = c
        return math.sqrt(eps + a / l2 + b * l1 ** 2 / (l2 - l1 ** 2))
    raise ValueError(f'unknown dispersion model {model}')


def index_at(material_id, wavelength_nm):
    """(n, extrapolated) of a library material at a vacuum wavelength."""
    material = _BY_ID.get(material_id)
    if material is None:
        raise KeyError(f'unknown material {material_id}')
    um = wavelength_nm * 1e-3
    lo, hi = material['range_um']
    return _evaluate(material, um), not lo <= um <= hi


def catalog():
    return [{k: v for k, v in m.items()} for m in LIBRARY]
