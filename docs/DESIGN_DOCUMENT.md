# Design Document `pae.design/1` 와 Result `pae.result/1`

Workspace, API, 시나리오 Fixture가 주고받는 단일 입력 기록이다. 엔지니어링 단위를 쓰고, Port의 모든 값에 출처를 붙인다.
변환기(`design_document.to_engine_input`)는 기본값이나 정규화 없이 기존 [External Port Contract](EXTERNAL_PORT_CONTRACT.md)(M3A-1)로 바꾼다.

## 입력

```json
{
  "schema": "pae.design/1",
  "title": "S2b · SMF-28 → IOX (Brusberg 2012), 1550 nm",
  "scenario": "S2b-1550",
  "description": "자유 서술",
  "wavelength_nm": 1550.0,
  "ambient_index": 1.0,
  "ports": {
    "source": {
      "label": "Corning SMF-28 Ultra · 1550 nm",
      "preset": "smf28-ultra-1550",
      "position_mm": [0, 0, 0],
      "direction": [1.0, 0.0, 0.0],
      "sagittal_axis": [0.0, 1.0, 0.0],
      "mfd_um": [10.4, 10.4],
      "wavefront_curvature_per_m": [0.0, 0.0],
      "evidence": {
        "placement": {"provenance": "synthetic", "source": "Synthetic scenario placement"},
        "mode": {"provenance": "measured", "source": "Corning PI1424 · Optical Specifications, p. 1"},
        "phase": {"provenance": "assumed", "source": "Flat phase at the external reference plane"}
      }
    },
    "target": { "...": "같은 형식" }
  }
}
```

| 필드 | 단위·규칙 |
|---|---|
| `position_mm` | 외부 기준면 원점, mm, World 좌표(오른손 XYZ) |
| `direction` | 단위 벡터(오차 1e-10). Source는 출사 방향, Target은 **도착하는 빛의 진행 방향**. 자동 정규화하지 않는다 |
| `sagittal_axis` | 단위 벡터, `direction`에 수직. t축은 s × d |
| `mfd_um` | [t, s] 1/e² Intensity 지름, µm |
| `wavefront_curvature_per_m` | [t, s] 1/R, m⁻¹. Flat은 0 |
| `evidence.*.provenance` | `measured`, `supplied`, `independently_validated`, `simulated`, `assumed`, `synthetic` |

### 제약 `constraints` (선택)

```json
"constraints": {
  "port_body_halfspace": true,
  "envelope_mm": {"min": [-0.5, -1, -2], "max": [3.5, 1, 3]},
  "keepouts_mm": [{"label": "connector", "min": [0.6, -0.2, 0.3], "max": [1.2, 0.2, 0.7]}],
  "clearance_um": 10,
  "max_incidence_deg": 70,
  "min_radius_of_curvature_mm": null
}
```

| 필드 | 의미 |
|---|---|
| `port_body_halfspace` | 기본 `true`. `false`면 모든 Port 몸체를 끈다(`port_bodies`보다 우선) |
| `port_bodies` | P4c. Port별 몸체 `{"source": {...}, "target": {...}}`. 아래 표 참고. 생략하면 `auto` |
| `envelope_mm` | 반사면 Patch 전체와 주광선이 이 World AABB 안에 있어야 한다 |
| `keepouts_mm` | 반사면 Patch가 `clearance_um`보다 가까이 가면 안 되고, 주광선이 지나가면 안 되는 AABB 목록 |
| `max_incidence_deg` | 0 초과 70 이하. Frozen Guard(70°)를 더 좁힐 수만 있다 |
| `min_radius_of_curvature_mm` | 곡면 축의 \|R\| 하한(제작성). `null`이면 제한 없음 |

**Port 몸체 `port_bodies`(P4c)**: 반사면 Patch, Lens 외곽, 다른 구간의 Beam(가장자리 여유 포함)이 몸체 안에 들어가면 후보에서 뺀다.
Port 자신의 첫·마지막 구간은 여유 0으로 본다.

| `kind` | 몸체 | 추가 항목 |
|---|---|---|
| `auto` (기본) | SMF·Fiber Preset → `fiber`, 그 외(Chip·Laser·도파로) → `halfspace` | — |
| `fiber` | Port 끝면에서 뒤쪽(Source는 −방향, Target은 진행 방향)으로 뻗는 원통 | `diameter_um`(기본 125, Ferrule은 1250), `length_mm`(기본 무한) |
| `box` | 끝면 뒤 직육면체, 단면 중심 = Port | `width_um`(sagittal), `height_um`(tangential), 기본 2000; `length_mm` |
| `halfspace` | 끝면 뒤 반공간 전체(P4b까지의 규칙) | — |
| `none` | 몸체 없음 | — |

```json
"constraints": {"port_bodies": {"source": {"kind": "fiber", "diameter_um": 125}, "target": {"kind": "box", "width_um": 500, "height_um": 300}}}
```

Envelope·Keep-out은 엔진 입력의 `package`(available_volume, keepout_bodies, required_clearance_m)로도 전달되어
기존 Adapter가 후보마다 독립적으로 다시 검사한다.

### Glass 매질 `medium_block` (선택, P3)

```json
"medium_block": {
  "label": "Fused silica", "index": 1.444,
  "surface_point_mm": [0, 0, 0], "surface_normal": [0, 0, 1], "thickness_mm": 2.0,
  "index_source": {"provenance": "measured", "source": "Malitson 1965, 1550 nm"}
},
"ports": {"source": {"...": "...", "medium": "ambient"}, "target": {"...": "...", "medium": "block"}}
```

| 필드 | 의미 |
|---|---|
| `index` | Glass 굴절률. `ambient_index`보다 커야 한다 |
| `surface_point_mm`, `surface_normal` | 평면 상면 위의 한 점과 단위 법선(Glass 밖, 외부 매질 쪽을 향함) |
| `thickness_mm` | 상면과 평행한 하면까지 두께. `null`이면 하면 없음 |
| `index_source` | 굴절률의 출처(provenance, source). 없으면 문서 공통 가정으로 기록 |
| `ports.*.medium` | `ambient` 또는 `block`. Port 위치가 선언한 쪽에 있어야 하며, 상면 위에 정확히 놓인 Port만 어느 쪽이든 선언할 수 있다. Block이 없으면 `ambient`만 허용 |

`to_engine_problem`은 외부 Port를 상면에서 굴절시킨 **등가 Port**(상면 바로 안쪽, 굴절된 방향, Coddington q 배율)로 바꾸고,
엔진은 Glass 굴절률을 균질 매질로 하여 변경 없이 Relay를 푼다. 등가 Port의 출처 문자열에는 원래 출처와 변환 내용이 함께 남는다.
반사면은 한쪽 Port라도 Glass 안이면 Glass 안(상면 아래, 하면 위)에만, 두 Port가 모두 외부면 Glass 밖에만 둔다.

### Family 스위치 `families` (선택, P4)

```json
"families": {"lens_two_reflector": "auto"}
```

| 값 | 의미 |
|---|---|
| `auto`(기본) | Lens 없는 두 반사면이 발산각 Guard로 실패할 때 Micro-lens Family를 계산. P4c: 두 반사면이 다른 이유(곡률 Guard 등)로 실패하거나 Near-match(최종 η < 0.95)뿐이어도 계산한다(발산각 > 0.02 rad인 Port에 Lens, `lens_review.trigger = "curvature"`) |
| `compare` | 두 반사면이 성공해도 Lens Family를 함께 계산(발산각 > 0.02 rad인 모든 Port에 Lens). 수십 초 걸림 |
| `off` | Lens Family를 계산하지 않음 |

`"rank"`(P11): `mode`(기본, Mode η로 Family 선택) 또는 `total`(손실 예산의 Total Coupling으로 선택, Fresnel·반사면·끝면·흡수 포함).
`families[].rank_by`에 쓴 기준이 남는다. 예: `"families": {"rank": "total"}`.

반사면 0·1·3개 Family(P4c)는 스위치 없이 자동이다. 직결·반사면 1개는 기하가 맞으면(두 축이 한 직선 위 / 두 축이 Port 앞에서 만남) 항상 계산하고,
반사면 3개는 더 단순한 구조에서 채택(η ≥ 0.95) 후보가 없을 때만 계산한다.

### 정렬 공차 `tolerances` (선택, P4b)

± 공차(가정값). 비우면 기본값: `mirror_translation_um` 5, `mirror_rotation_mrad` 1, `lens_translation_um` 1, `lens_axial_um` 1,
`lens_rotation_mrad` 1, `bond_translation_um` 0.2, `bond_rotation_mrad` 0.05. 각 값은 0 이상 1000 이하.

`evidence`의 항목이 없으면 `assumed`(사용자 입력)로 기록한다. 검증 오류는 첫 오류에서 멈추지 않고 전부 `{path, message}`로 돌려준다.

## 배치 What-if `POST /api/whatif` (P4b, Glass 문제만)

Design Document를 받아 `pae.whatif/1`을 돌려준다. `whatif.rows[]`는 항목(`block_thickness`, `target_depth`, `source_depth`,
`source_height`, `target_height`)별로 현재 값, 시도한 값과 결과, 후보가 처음 나온 값(`found_mm`), 후보 수와 Family를 담는다.
한 번에 하나만 바꾸고 32 × 32 격자로 탐색하며, 충분 조건이지 최소값의 증명은 아니다. Glass가 없으면 `whatif`는 null이다.

## 다채널 배열 `array` (P6a 1D, P8 행 × 열)

| 항목 | 내용 |
|---|---|
| `channels` | 열 수. 행 × 열 = 2~64 채널 |
| `pitch_um` | Source 열 간격 [µm], 5~5000 |
| `target_pitch_um` | Target 열 간격(생략하면 `pitch_um`) |
| `source_axis`, `target_axis` | 열 방향 3D 벡터(생략하면 Source Sagittal 축, Target은 Source와 같은 방향) |
| `rows` | P8. 행 수(기본 1) |
| `row_pitch_um`, `target_row_pitch_um` | P8. 행 간격(생략하면 열 간격, Target은 Source와 같음) |
| `row_axis`, `target_row_axis` | P8. 행 방향(생략하면 진행 방향 × 열 방향) |
| `position_errors` | P8. 근접 Lens 배열 Monte Carlo의 σ: `source_channel_um`(0.3), `lens_channel_um`(0.1), `target_channel_um`(0.05), `array_shift_um`(0.5), `array_axial_um`(1.0), `array_rotation_mrad`(0.2), `trials`(2000). 기본값은 G.652 코어 동심도 외에는 가정 |

```json
"array": {"channels": 8, "pitch_um": 127.0, "rows": 6, "row_pitch_um": 127.0}
```

Fiber Port(자동 몸체가 Fiber 원통)에 `array`가 있으면 Port 몸체는 FAU 블록 상자다: 채널 범위 + 위아래 1.0 mm, 옆 0.5 mm(가정).

결과 `array`: `status`, `recommended_candidate_id`, `score`(추천 후보의 최악 채널 η), `better`(`shared` / `shared_matched` / `per_channel`),
`candidates[]`(후보별 가운데 η, 공유 최악 η, 결상 위치 최악 η, 결상 배율, 주광선 최대 각, 채널 순서, 채널별 η, 소자 최대 폭),
`shared.channels[]`(채널별 위치, Target 채널, η, 잘림, 결상 위치, 주광선 각, 결상 위치 η), `shared.crosstalk[]`, `per_channel`(소자 폭, 자른 η, 잘림 손실, 이웃으로 새는 빛).
배열 문서에서는 두 반사면 탐색이 `telecentric_s`(또는 `telecentric_t`) 역할의 후보를 더 낸다. 행이 2 이상이면 `telecentric_both`(두 축 중 큰 값 최소)도 낸다.
P8 결과에 `rows`, `columns`, `row_pitch_um`, 채널별 `row`·`column`·`row_offset_um`·`landing_row_um`이 붙는다.
근접 Lens 배열 결과는 `crosstalk_bound_db`(이웃 Lens로 들어가는 빛 상한)와 `tolerance`(Monte Carlo: `worst_channel_loss_db` p50·p90·p99,
`all_channels_loss_db`, `extra_loss_db`, `yield_worst_extra`, `per_channel[]` 평균·p90, `contributions[]` 오차별 단독 기여, `sigma`, `provenance`)를 준다.

## Sampled Field·Grating Port (P10, 선택)

Port에 `field` 또는 `grating` 중 하나를 주면 엔진이 최적 Overlap Gaussian으로 바꿔(위치·방향·MFD·곡률을 덮어씀) 설계하고, Gaussian 성분을 손실에 넣는다.

| 항목 | 내용 |
|---|---|
| `field.re`, `field.im` | 같은 크기 2D 수 배열(행 = Sagittal, 열 = Tangential, Port 위치가 격자 중심), 8×8 ~ 512×512 |
| `field.step_t_um`, `field.step_s_um` | 샘플 간격 [µm] |
| `grating.period_um`, `n_eff`, `order` | 격자 주기, 유효 굴절률, 차수(기본 −1). 방출각 n sin θ = n_eff + mλ/Λ |
| `grating.decay_length_um`, `length_um` | 근접장 진폭 감쇠 길이 L_d, 격자 길이 |
| `grating.mfd_across_um` | 폭 방향 Mode MFD |
| `grating.surface_normal`, `waveguide_direction` | Chip 면에서 나가는 법선, 도파로 진행 방향. `position_mm`은 격자 위 빔 중심 |

결과의 `port_fields.<port>`: `content`(Gaussian 성분), `content_db`, `mfd_um`, `wavefront_curvature_per_m`, `offset_um`, `tilt_mrad`, Grating은 `emission_angle_deg`,
`emission_direction`, `grating_start_before_centre_um`. 손실 분해에 `field_content` 항목. 근접 Lens는 두 Port 축이 한 점에서 만나면 그곳에 평면 Fold 반사면을 둔다(P10).

## 손실 `losses` (P9, 선택)

| 항목 | 내용 |
|---|---|
| `lens_coating`, `block_coating` | `uncoated`(기본, Fresnel) 또는 `ar` |
| `ar_reflectance` | AR 잔류 반사율(비율, 기본 0.0025, 가정), 0~0.2 |
| `mirror` | `gold`(기본), `silver`, `aluminum`, `ideal`, `tir`. 기판 안 반사면이 임계각을 넘으면 금속 대신 TIR |
| `port_facets` | `fibre`(기본: Fiber Port 끝면 n 1.4677), `none`, 또는 `{"source": n, "target": n}` |
| `absorption_db_per_mm` | `{"lens"|"block"|"ambient"|"relay": dB/mm}`(기본 없음 = 0) |

결과: 후보마다 `loss_budget`(`items[]` 항목별 dB, `interfaces[]` 면별 T_s·T_p, `transmission`, `total_coupling`·`total_db`의 `s_axis`·`t_axis`·`average`,
`pdl_db`, `polarization_kept`), `metrics.total_coupling(_db)`. 배열은 `array.loss_budget`(채널별 `mode_db`, `position_p90_db`, `fixed_db`, `total_db`).

## 근접 Lens `lens_design`와 기판 `constraints.substrate` (P7a)

두 Port가 한 축 위에 있고(측면 ≤ 1 µm, 각도 ≤ 1 mrad) 다음 중 하나가 있으면 근접 Lens Family(`close_lens`)를 계산한다:
축 위의 Glass 면(`medium_block`, 면은 축에 수직), `array`, `lens_design`, `constraints.substrate`.

| `lens_design` 항목 | 내용 |
|---|---|
| `max_diameter_um` | Lens 최대 지름 [µm], 5~5000. `array`가 있으면 `fill × pitch`와 작은 쪽 |
| `max_thickness_um` | 최대 두께 [µm], 기본 1000 |
| `aperture_margin` | 유효 반경 = 여유 × 2.63 w, 1.0~2.0, 기본 1.15(지름 상한에 걸리면 1.0까지 줄임) |
| `fill` | 배열에서 Lens 지름 / pitch, 0.5~1.0, 기본 0.9 |
| `forms` | `singlet`(독립 Lens), `surface`(기판 면 Lens), `bonded`(끝면 접합 Lens), `grin`(GRIN Fiber Lens, Fiber Port만), `none`(P11: Lens 없는 Port. `bonded`와 함께 주면 반대쪽 한 Lens가 결상) 중 시도할 것. 기본 앞의 셋 |
| `material_index` | P11. Lens 재료 굴절률(1 초과 4.5 이하). 있으면 기본 재료 선택 대신 사용. `material_label`·`material_source`(문자열)로 이름·출처 |
| `fabrication` | P7b. `"all"` 또는 `glass_mla`, `polymer_3d`, `polymer_nil`, `fiber_grin`, `silicon`, `glass_molding`, `glass_injection` 목록. 있으면 방식마다 재료·형태·제약으로 설계해 비교한다(2~3분, 작업자 프로세스 수에 따라) |

| `constraints.substrate` 항목 | 내용 |
|---|---|
| `normal` | 기판 두께 방향 단위 벡터, 기본 [0, 0, 1] |
| `top_mm`, `thickness_mm` | 상면 높이(법선 방향), 두께(0 초과 20 이하) |
| `cavity_mm` | 선택. `{min, max}` 상자. 있으면 Lens 몸체가 이 안에 있어야 한다 |

```json
"array": {"channels": 8, "pitch_um": 127.0},
"lens_design": {"forms": ["singlet", "surface"]},
"constraints": {"substrate": {"normal": [0, 0, 1], "top_mm": 0.5, "thickness_mm": 1.0}}
```

결과 후보(`family = "close_lens"`): `close_lens`(양쪽 형태·지름·초점거리·재료·면 처방·기판 여유), `wave_check`(Field 검산 η, 수렴 변화·기준, 잘림·접힘 전력),
`array_check`(채널 수, pitch, 가장 넓은 Lens, 최악 채널 η, 이웃으로 새는 빛 상한). `array` 결과는 `kind = "close_lens"`이고 채널별 광학만 있다(`shared = null`).
`extra_families[].physics`에 pitch가 정한 최대 평행광과 Port 간 거리 비교가 있다.
`fabrication`을 주면 결과에 `fabrication.profiles`(방식별 형태·재료·제약·출처, 각 값의 `provenance`)와 `fabrication.comparison`(방식마다 Source·Target 쪽
최고 η·지름·형태·짝 방식·후보 id, 또는 `reason`)이 붙는다.

## 설계 산출물 `POST /api/export` (P5)

요청: `{"document": <pae.design/1>, "result": <pae.result/1>, "candidate_id": "<id>" (선택, 없으면 selected_candidate_id), "kinds": ["figures", "drawing", "report", "model"] (선택)}`.
본문은 16 MB까지 받는다. 응답은 `application/zip`이고 파일 이름은 `<시나리오>_<후보 id>_P5.zip`이다. 후보가 없거나 결과가 맞지 않으면 422.
ZIP 구성은 [USER_GUIDE](USER_GUIDE.md#설계-산출물-내보내기-p5)에 있다. 같은 입력·날짜면 바이트까지 같은 ZIP이 나온다(파일 시각 고정).
시나리오 전체를 한 번에 만들려면 `python scripts/build_scenarios.py --outputs <폴더>`를 쓴다(`index.html`, `gallery.json` 포함).

## 결과 `pae.result/1`

| 필드 | 내용 |
|---|---|
| `status` | `Computed`, `Fail`, `Uncomputed`, `Invalid`(입력 오류), `Preview` |
| `document_sha256` | 입력 문서의 정규화 JSON SHA-256 |
| `ports.ports[]` | 기준면, t/s 축, 축별 Mode(반경, Waist, Rayleigh range, 발산각), 발산각 Guard와 통과에 필요한 최소 Waist MFD |
| `family` | 선택된 Family의 후보 종류: `exact`(두 축 q 일치, η = 1), `near_match`(Guard 안 Overlap 최대, η < 1), `lens_two_reflector`(Micro-lens + 두 반사면), P4c: `direct_free`(소자 없음), `direct_lens_pair`(직결 Lens 2개), `single_reflector`, `lens_single_reflector`, `three_reflector`, `lens_three_reflector` |
| `families[]` | 계산한 Family별 상태, 후보 수, 최고 최종 η, 반사면 정렬 최악 손실, Lens 1 dB 편심 허용치, 소자 수, `selected`와 이유. 규칙: 최고 η, 단 0.01 이내면 소자가 적은 Family |
| `lens_review` | Lens Family의 모든 후보(미채택 포함), 실행한 θ', 실패 사유(주된 거절 사유 포함), 채택 규칙, `trigger`(P4c 곡률 구제일 때 `curvature`) |
| `extra_families[]` | P4c. 반사면 0·1·3개 Family의 상태, 사유, 후보 수, 최고 η, 소자 수. 채택 후보는 `candidates[]`에 들어가고 `families[]`에서 함께 비교된다 |
| `guidance[]` 중 `kind = "topology"` | P4c. 결과가 약할 때(Fail 또는 최고 η < 0.95) 시도한 구조마다 결과 한 줄(Near-match η 또는 주된 실패 사유) |
| `candidates[].alignment` | 동시 오차 연구: Passive(중앙값·90 %·99 % 손실 dB, 1 dB·0.5 dB 이내 비율), Active 보정 후보(소자, 위치/기울기, 같은 통계, 최대 보정량, 범위 안 여부), 단일 오차 손실, 사용한 공차 |
| `candidates[].lens_pose` | Lens 후보: Lens별 ±1 µm 편심·축 방향, ±1 mrad 기울기 손실 [dB], 1 dB 허용치, 반사면 ±5 µm·±1 mrad 최악 손실(비근축, 65²) |
| `candidates[].scene.lenses[]` | Lens 외곽선, 재료·출처, f, 두께, Clear 반경, Port 거리, 무코팅 투과 |
| `candidates[]` | `id`, `rank`, `roles`·`role_labels`(최단 광경로, Guard 여유, 작은 Beam, 완만한 곡률, 정렬 공차, 최대 Overlap, Pareto 대안), `family`, `parameters_mm`(a, b, c), `metrics`(광경로, η, 3w·\|κ\|, 최대 \|κ\|, 정렬 민감도 dB, 입사각, 곡률반경), `status`(엔진 판정), `scene` |
| `guidance[]` | `kind`, `phase`, `message`, `values`: 발산각 초과 시 필요한 굴절률, Guard 밖 Exact 해까지의 거리, 제약으로 제외된 배치 수, 비동일평면 등 |
| `search.map` | 탐색한 (a, c) 격자(64 × 64)의 판정과 3w·\|κ\|, Near-match 가능 배치 |
| `constraints` | 적용된 제약(SI 단위) |
| `candidates[].scene` | 반사면(Vertex, Normal, 축, 곡률, Aperture, Beam Footprint, 13×13 표면 Grid), 경로 점, 구간별 Beam 반경 샘플. Glass를 통과하면 외부 구간이 경로 앞(Source 쪽) 또는 뒤(Target 쪽)에 붙고, 구간·샘플마다 `medium`이 있다 |
| `search` | 정책 `P3-CONTINUOUS-2`(P2-CONTINUOUS-1 + Glass 영역·Beam 여유·자세 여유), 격자 수, Exact/Near-match 가능 배치 수, 판정별 개수, 가장 가까운 Exact 해, 계산 시간 |
| `candidates[].model` | `separable`(동일평면, 기존 엔진 Adapter 검산) 또는 `qtensor`(비동일평면·축 회전, Ray-transfer 검산) |
| `candidates[].ray_transfer_check` | q-tensor 후보: 실제 곡면 광선의 4×4 행렬로 재현한 Q의 상대차, Symplectic 오차 |
| `candidates[].nonparaxial_check`, `metrics.nonparaxial_overlap` | 비근축 Scalar 검산: η, 격자 수렴(129²→257² 변화), Aperture 밖 Power 비율, 방법과 제외 항목 |
| `candidates[].roles`의 `best_nonparaxial` | 후보 중 비근축 η가 가장 높은 후보(탐색 단계에서 최대 400개 배치를 65² 격자로 순위화) |
| `candidates[].freeform`, `metrics.corrected_nonparaxial_overlap` | P4 Coma 보정 곡면: 상태(Computed/Unconverged/Invalid), 보정 후 비근축 η, 격자 변화, 공간 제약 위반(`constraint`), 반사면별 3·4차 계수(`u_power`, `v_power`, `coefficient_si`, u = t축, v = s축)와 최대 Sag 변화, 최적화 이력 |
| `candidates[].scene.mirrors[].surface_grid_corrected_mm` | 보정 곡면 13×13 격자(3D·2D 도면은 이 곡면을 그림) |
| `nonparaxial_study` | Port 발산각이 Guard를 넘을 때만: Guard를 끈 근축 Exact 설계의 비근축 η(후보 아님) |
| `candidates[].scene.beam.samples[].ellipse` | q-tensor 후보: 1/e² 강도 타원의 장·단반경과 구간 t축 기준 장축 각도 |
| `relay_medium` | `ambient` 또는 `block`(Relay를 푼 매질) |
| `crossing` | 외부 Port가 있을 때: 통과 쪽(`source`/`target`), 상면 통과점, 외부 구간 길이, 입사·굴절각, Coddington q 배율 t/s, 무코팅 평면파 Fresnel 투과(참고값, η에 포함 안 함) |
| `candidates[].metrics.ambient_path_mm` | 총 광경로 중 외부 매질 구간 |
| `candidates[].scene.mirrors[].tir_possible` | Glass 안 반사면에서 뒤쪽이 외부 매질이라면 TIR이 가능한 입사각인지. 아니면 반사 Coating이 필요 |
| `uncomputed` | 계산하지 않은 항목(Total Coupling, Vector 검증, 조립 공차, Package, 특허성) |
| `engine_report` | 엔진 원본 결과(재현·감사용) |

길이는 mm, Beam 반경은 µm다. η는 Scalar Paraxial Normalized Mode Overlap이며 Total Coupling이 아니다.
