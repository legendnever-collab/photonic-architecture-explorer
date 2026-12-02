"""P5: the design-output bundle for one candidate (ZIP): patent figures, dimensioned drawing, report, 3-D models."""

from __future__ import annotations

import csv
import datetime
import io
import json
import re
import zipfile

from . import assembly, drawing, figures, meshes, report, step

KINDS = ('figures', 'drawing', 'report', 'model')


def _stem(document, candidate):
    base = document.get('scenario') or document.get('title') or 'design'
    return re.sub(r'[^A-Za-z0-9._-]+', '_', f'{base}_{candidate["id"]}').strip('_')[:80]


def parts_csv(asm):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(drawing.HEAD)
    writer.writerows(drawing.parts_rows(asm))
    return '﻿' + out.getvalue()  # BOM so that Excel opens the Hangul correctly


def files(document, result, candidate_id=None, kinds=KINDS, version='', date=None):
    """{path: bytes or str} of the bundle."""
    date = date or datetime.date.today().isoformat()
    asm = assembly.build(document, result, candidate_id)
    stem = _stem(document, asm.candidate)
    out = {}
    figs, described = figures.figure_set(asm)
    sheet = drawing.sheet(asm, version, date)
    if 'figures' in kinds:
        for name, svg in figs:
            out[f'figures/{name}'] = svg
        out['figures/description.md'] = described
    if 'drawing' in kinds:
        out['drawing/dimensions.svg'] = sheet
        out['drawing/parts.csv'] = parts_csv(asm)
    if 'report' in kinds:
        out['report.html'] = report.build(asm, result, figs, sheet, version, date)
    if 'model' in kinds:
        out['model/assembly.gltf'] = meshes.gltf(asm)
        solids = meshes.part_meshes(asm)
        for numeral, name, kind, v, f in solids:
            out[f'model/stl/{re.sub(r"[^A-Za-z0-9._-]+", "_", name)}.stl'] = meshes.stl(name, v, f)
        out['model/assembly.step'] = step.build([(name, v, f) for _, name, _, v, f in solids], stem, f'{date}T00:00:00')
    out['design.pae-design.json'] = json.dumps(document, ensure_ascii=False, indent=2)
    clash = assembly.interferences(asm)
    index = [f'# {asm.title}', '', f'후보 `{asm.candidate["id"]}` ({asm.family}) · Photonic Architecture Explorer {version} · {date}', '',
             '| 파일 | 내용 |', '|---|---|',
             '| figures/FIG*.svg | 특허 도면(흑백 선화, 부호) |', '| figures/description.md | 도면의 간단한 설명, 부호의 설명(국문·영문) |',
             '| drawing/dimensions.svg | 치수 도면(정면도·평면도·부품표·주기) |', '| drawing/parts.csv | 부품표 |',
             '| report.html | 후보 보고서(브라우저에서 열고 PDF로 인쇄) |',
             '| model/assembly.gltf | 3D 모델(glTF 2.0, m 단위, 주광선 포함) |', '| model/stl/*.stl | 부품별 STL(mm 단위) |',
             '| model/assembly.step | 전체 부품 Faceted STEP(AP214, mm 단위, 곡면은 삼각형 면) |',
             '| design.pae-design.json | 입력 문서(재현용) |', '']
    if clash:
        index += ['반사면 Patch 교차: ' + ', '.join(f'{a}–{b} ({"절단 가능" if k == "trim" else "빛 닿는 영역 침범"})' for a, b, k in clash), '']
    index += ['형상은 개념 설계(Conceptual Geometry)이며 제작 도면이 아니다. η는 Scalar Mode Overlap이다. 특허성·FTO는 판단하지 않는다.', '']
    out['README.md'] = '\n'.join(index)
    return stem, out


def bundle(document, result, candidate_id=None, kinds=KINDS, version='', date=None):
    """(file name, ZIP bytes)."""
    stem, content = files(document, result, candidate_id, kinds, version, date)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for path, data in sorted(content.items()):
            info = zipfile.ZipInfo(f'{stem}/{path}', date_time=(2026, 1, 1, 0, 0, 0))  # reproducible archive
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data.encode('utf-8') if isinstance(data, str) else data)
    return f'{stem}_P5.zip', buf.getvalue()
