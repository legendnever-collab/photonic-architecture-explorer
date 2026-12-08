# Validation

무엇을 어떤 독립 Reference로 검증했고, 어디까지가 근거인지 정리한다. 세부 기록은 [history/](history/)에 있다.

## 실행

```bash
python -m pip install -e '.[test]'
PYTHONPATH=src python scripts/validate.py          # 물리 Benchmark + 전체 단위 테스트 + SHA 매니페스트
PYTHONPATH=src python -m unittest discover -s tests
python scripts/build_scenarios.py                  # 시나리오 Fixture 재생성과 기대 상태 확인
```

## 검증된 물리 커널

| 커널 | 독립 Reference | 기준 | 기록 |
|---|---|---|---|
| 자유공간 Gaussian(q 전파) | 닫힌 형식 w(z)/R(z), 샘플링 Fresnel 전파 | Field overlap 1e-11, Power 1e-12 | [M1](history/VALIDATION.md) |
| 평면·곡면 반사, q 변환 | 정확한 이차곡면 Ray/Normal 반사, 위상 Mask + Fresnel | Principal power 2e-5 m⁻¹, Profile overlap 1e-10 | [M1](history/VALIDATION.md) |
| Mode Overlap | 해석 사례, 2개 Grid의 복소장 적분 | 1e-12 | [M1](history/VALIDATION.md) |
| 유한 Fan·곡률·배치 진단 | Newton 표면 교차 | 문서 기준 | [M2](history/M2_RESULTS.md) |
| External Adapter(M3A-1) | 계약 테스트 | 거절·미계산 분류 | [M3-A](history/M3A_ADAPTER.md) |
| 두 반사면 Exact-q 설계 | 기존 Adapter로 재평가 | 후보마다 독립 재검사 | [M5-A](history/M5A_AUTONOMOUS_DESIGN.md) |

## P0에서 추가한 검사

| 대상 | 검사 |
|---|---|
| Design Document | 모든 오류를 경로와 함께 보고, 자동 정규화 없음, SI 변환과 출처 보존 |
| Scene | 경로 점 = 엔진 Vertex(1 pm), Beam 반경 = 엔진 평면값(1e-9 µm), 반사면 Footprint 일치, 표면 Grid가 이차곡면 위에 있음 |
| 시나리오 | S1~S6의 현재 상태와 사유를 고정. Fixture가 생성 스크립트와 같은지 확인 |
| API | 엔드포인트, Round trip, 경로 Traversal 거절 |

## P1에서 추가한 검사

| 대상 | 검사 |
|---|---|
| Workspace(브라우저) | `scripts/check_app.py`: 3D 렌더, S1 Design, 2D 도면의 반사면·Port 좌표와 Fold 반사면 거리 = 엔진 Scene(1 nm), 입력 변경 시 결과 무효화, S2b·S3 실패 사유와 다음 단계, 입력 JSON Export 왕복, WebGL 없는 환경의 2D 동작 |
| Frontend 빌드 | CI가 `npm ci && npm run build` 결과와 커밋된 `web/`가 같은지 확인 |
| Windows 패키지 | 파일 SHA 매니페스트, 오염된 환경 변수 무시, `.cmd` 실행, HTTP로 모든 시나리오 결과가 Checkout 엔진과 동일, Edge·Chrome 브라우저 검사 |

## P2에서 추가한 검사

| 대상 | 검사 |
|---|---|
| 닫힌 형식 q 계산 | 무작위 40 사례에서 축별 q 전파·반사와 1D Overlap을 엔진 `Gaussian`·`mode_overlap`과 비교(q 상대오차 1e-11, log η 1e-10) |
| 후보 채택 | 모든 후보를 기존 Adapter로 재평가. Geometry·Model Domain Pass, 3w·\|κ\| ≤ 0.15, Exact는 η = 1(1e-9), Near-match는 0.95 < η < 1 |
| 제약 | Port 반공간, 최소 곡률반경, Envelope(반사면 Patch AABB), Keep-out(주광선 교차)과 엔진 Package 검사 Fail 없음 |
| 재현성·시간 | 같은 입력에서 같은 후보, 시나리오당 15 s 예산(실측 0.2~1.1 s) |
| 화면 | 탐색 지도의 후보 위치 = 결과 a, c(1 nm), Keep-out 추가 후 후보 주광선이 박스를 지나지 않음, Near-match 표시와 안내 |

## P3(1단계, Glass 매질)에서 추가한 검사

| 대상 | 검사 |
|---|---|
| 평면 계면 | Coddington q 배율 vs 정확한 Snell Ray Trace(0/10/25/40°, 대칭 Pencil), 수직 입사 Field 연속, Source·Target 통과의 정·역방향 일관성(q → −q*), 축 기울어짐·TIR 거절, Fresnel 투과 범위 |
| 등가 Port | 상면 위 Port(간격 0)는 MFD 그대로, 곡률 1/n배. 외부 문서는 기존 변환과 완전히 같음 |
| Glass 영역 | 반사면 Patch가 상면 아래·하면 위에 있음(Patch 13×13 Grid 전 점). 외부 Relay일 때 Glass 침범 거절 |
| 장면 | Source 쪽 통과: 첫 구간이 외부, 첫 샘플 반경 = Fiber Waist, 외부 경로 0.1 mm. Target 쪽 통과(역방향 S2a-1550-glass): 마지막 샘플 반경 = Fiber Waist(상대 1e-6) |
| 탐색 여유 | 모든 후보에서 ±5 µm·±1 mrad 자세 검사가 계산됨(입사각 ≤ 69°, 가림 여유). Adapter 재평가에서 가림 거절 없음 |
| 화면 | Glass 카드, 2D 상면 선(Z = 0)과 반사면이 상면 아래, Fold 상면 표시 = 외부 구간 길이(1 nm), 3D Slab, Glass 끄기, 얕은 IOX 안내 |

### Edge(공기) 배치와 Glass 내부 배치 비교

Glass 배치: 수직 SMF-28을 상면 0.1 mm 위에 두고, 도파로는 2 mm 옆, 표의 깊이에 +X 방향으로 매립(모두 가정 값).
굴절률은 Fused silica Malitson(1310 nm 1.4468, 1550 nm 1.4440), D 263 T eco 1.511(Cauchy 외삽 가정, ±0.01).

| 시나리오 | 배치 | 결과 | η | 광경로 [mm] | 입사각 M1/M2 [°] | 정렬 민감도 [dB] |
|---|---|---|---|---|---|---|
| S2a-1310 | 공기 Edge | Near-match 3 | 0.989~0.995 | 4.93~6.26 | 17~27 (같음) | 5.5~6.0 |
| S2a-1310-glass | Glass 1.1 mm, 깊이 0.5 | Near-match 1 | 0.983 | 6.68 | 39.8 / 5.2 | 15.4 |
| S2a-1550 | 공기 Edge | Exact 3 | 1 | 4.68~7.40 | 13~31 (같음) | 3.6~4.3 |
| S2a-1550-glass | Glass 2.0 mm, 깊이 0.5 | Exact 3 | 1 | 3.53~4.60 | 12~24 / 57~69 | 6.8~8.9 |
| S2b-1550 | 공기 Edge | Near-match 3 | 0.981~0.990 | 4.73~6.58 | 16~30 (같음) | 3.7~4.5 |
| S2b-1550-glass | D 263 1.1 mm, 깊이 0.02 | Fail(반사면이 상면을 넘음) | — | — | — | — |
| S2b-1550-glass-deep | 2.0 mm, 깊이 0.3(가정) | Exact 3 | 1 | 3.31~3.90 | 15~24 / 60~69 | 7.9~9.5 |

두께·깊이 탐색(같은 배치, 2 mm 옆): 1.1 mm Glass에서는 S2a-1550과 IOX(깊이 0.1~0.8 mm) 모두 후보가 없고,
2.0 mm에서는 LDW 깊이 0.5 mm, IOX 깊이 0.3 mm 이상에서 Exact가 나온다(IOX 0.2 mm는 Near-match η 0.966). 수평 거리 4 mm는
2.0 mm에서도 후보가 없다. 관찰: Glass 안의 1/n 발산 감소가 Guard 여유로 바로 이어지지 않았다. 수직 입력을 90° 꺾으려면
M2 입사각이 55~69°로 커지고, 두께 안에 두 반사면을 넣으려면 경로가 짧아 곡률이 커진다. 그 결과 정렬 민감도는
공기 Edge 배치의 약 2배다. M2는 입사각이 임계각(약 43.8°)보다 커서 뒤가 공기라면 TIR이 가능하고, M1은 반사 Coating이 필요하다.

## P3(2단계, q-tensor)에서 추가한 검사

| 대상 | 검사 |
|---|---|
| 대수 | 분리형 Gaussian Overlap(Offset·기울기 포함)이 엔진 `mode_overlap`과 일치(1e-10). 회전된 비점수차 Beam의 Overlap을 2D 직접 적분과 비교(1e-8). 폭 맞춤 해 4개가 요구 폭을 재현(1e-9) |
| 동일평면 환원 | S2a-1550의 여러 (a, c)에서 Tensor 해의 곡률·3w·\|κ\|가 기존 Branch와 일치. 180° 돌린 Target 축(축 회전 경로)도 같은 해 |
| 비동일평면 | S4 정확한 해가 Target Mode로 닫힘(η = 1). 실제 곡면 광선의 Ray-transfer 행렬이 같은 Q를 재현(상대 1e-6), Symplectic(1e-6). 문제 전체를 임의 회전해도 해가 같음 |
| 설계 | S4 후보 3개 이상, 모두 Ray 검산 통과, 정렬 공차 계산, 장면 경로가 두 Port에서 닫히고 Beam 타원 표시 |
| 화면 | S4 2×2 도면 좌표가 장면과 1 nm 이내, Beam 타원, q-tensor 안내 |

## P3(3단계, 비근축 검산)에서 추가한 검사

| 대상 | 검사 |
|---|---|
| 자유공간 | 평면 반사면 두 개에서 광선 방식 = 각스펙트럼 직접 적분(Waist 20·5·2 µm). 발산각이 작으면 근축 결과(1 − η < 1e-5)로 수렴, 발산각이 커질수록 단조 감소 |
| 수차 | 같은 반사면 두 개의 Z형 배치는 비근축 η > 0.999, 같은 방향으로 꺾는 S1은 근축 η = 1이지만 비근축 η < 0.7 |
| 통합 | 모든 후보가 수렴(격자 변화 < 1e-4), "비근축 Overlap 최대" 역할은 최고값 후보에. q-tensor·Glass 후보도 재계산과 일치 |
| Guard 밖 | S3은 후보 없이 연구 결과(근축 Exact 설계 3개)만 표시 |

### 근축 η와 비근축 η

| 시나리오 | 근축 η | 비근축 η | 비고 |
|---|---|---|---|
| S1 | 1 | 0.32~0.58 | 두 반사면이 같은 방향(22.5° + 22.5°)으로 꺾어 Coma가 더해짐 |
| S2a-1310 | 0.985~0.995 | 0.91~0.96 | |
| S2a-1550 | 1 | 0.993~0.999 | 입사각 13~31°, 근축 결과가 맞음 |
| S2b-1550 | 0.981~0.990 | 0.958~0.986 | |
| S2a-1310-glass | 0.983 | 0.916 | 상면 통과는 근축 |
| S2a-1550-glass | 1 | 0.89~0.95 | M2 입사각 57~69° |
| S2b-1550-glass-deep | 1 | 0.79~0.85 | |
| S4 | 0.995~0.9996 | 0.47~0.54 | 평면 밖 90° 전환 |
| S4-glass | 1 | 0.91~0.94 | |
| S3(Guard 밖 연구) | 1 | ≤ 0.12 | 후보 아님, 3w·\|κ\| 0.44~0.58 |

관찰: 3w·|κ| ≤ 0.15 Guard 안이어도 국소 이차곡면 반사면은 경사 입사 Coma 때문에 근축 η를 크게 밑돌 수 있다. 두 반사면이
반대 방향으로 꺾고 수차가 상쇄되는 배치에서만 근축 결과가 유지된다. 따라서 근축 η = 1은 "이 처방이 좋다"는 근거가 아니며,
비근축 η를 함께 봐야 한다. Coma를 없애는 고차 곡면 처방을 P4 1순위로 올렸다.

## P4(1단계, Coma 보정 곡면)에서 추가한 검사

| 대상 | 검사 |
|---|---|
| 곡면 추적 | 계수 0이면 이차곡면 추적과 동일(광경로 1e-15). 주광선은 보정 전후 동일. 보정 전후 근축 Ray-transfer 행렬 동일(상대 1e-6) |
| 보정 | 보고 η = 계수로 다시 계산한 정확한 검산 값(1e-12), 단계마다 정확한 η가 단조 증가, 엔진 기록에서 재현 |
| Gate | S1·S4 모든 후보의 보정 곡면 비근축 η ≥ 0.95, 제약 위반 없음, η ≤ 1 + 1e-4, 보정 곡면 격자 13×13 |
| 제약 | 보정 곡면이 Envelope을 넘으면 위반으로 표시 |
| 공차 | 보정 곡면의 비근축 자세 손실(±5 µm XYZ, 두 주축 ±1 mrad)이 근축 Pointing 공차와 일치(S2a-1550, 0.1 dB 이내) |
| 화면 | S1 보정 곡면 η 열(≥ 0.95), 계수 표, 안내 |

### 이차곡면과 보정 곡면의 비근축 η

| 시나리오 | 이차곡면 | 보정 곡면 | 최대 Sag 변화 [µm] | 비고 |
|---|---|---|---|---|
| S1 | 0.32~0.58 | **0.9999~1.000** | 14~38 | P4 Gate 통과 |
| S2a-1310 | 0.91~0.96 | 0.985~0.995 | 3~10 | Near-match |
| S2a-1550 | 0.993~0.999 | 0.999~1.000 | 1~3 | |
| S2b-1550 | 0.958~0.986 | 0.980~0.990 | 1~4 | Near-match |
| S2a-1310-glass | 0.916 | 0.958 | 33~60 | 미수렴(격자 변화 > 1e-4) |
| S2a-1550-glass | 0.89~0.95 | 0.972~0.983 | 51~126 | 미수렴, 정확한 Overlap 직접 최대화 |
| S2b-1550-glass-deep | 0.79~0.85 | 0.941~0.952 | 62~129 | 미수렴 |
| S4 | 0.47~0.54 | **0.994~0.999** | 18~104 | P4 Gate 통과 |
| S4-glass | 0.91~0.94 | 0.987~0.992 | 36~65 | 1개는 보정 곡면이 Glass 하면을 넘음 |

보정량의 실제 크기: 위 "최대 Sag 변화"는 처방 Aperture(4w) 모서리까지의 값이다. 빛이 있는 1/e² 발자국 안에서는 보정 Sag가
PV 0.01~0.9 µm, 기울기 변화 0.1~10 mrad로 작다(S1 0.22 µm·1.4 mrad, S4 0.3~0.9 µm, Glass 0.1~0.3 µm·3~10 mrad).
보정 곡면의 비근축 정렬 손실은 근축 Pointing 공차와 거의 같다(예: S1 5.69 dB vs 5.67 dB). 즉 보정 후에는 정렬 민감도가 이차곡면보다
나빠지지 않고, 근축 공차 수치를 그대로 쓸 수 있다.

관찰: 공기 중 배치는 3·4차 Sag로 Coma가 거의 완전히 보정된다. Glass 안의 가파른 입사(M2 50~69°)에서는 방향 대응의 비선형이
커서 보정량이 크고(50~130 µm) 수렴 판정이 1e-4를 넘는다(η 불확도 약 1e-3). 계산 시간은 공기 중 2~8 s, Glass 배치 10~20 s다.

## P4(2·3단계, Lens Family)에서 추가한 검사

| 대상 | 검사 |
|---|---|
| Aplanatic Lens | S3 SSC(θ 0.278 rad), θ' 0.005: 출사 방향 잔차 < 2e-4 rad, 사인 조건 오차 < 50 nm(1/e² 각의 1.5배까지), EFL 유지(1e-9 m), 맞춘 범위에서 높이 대응 단조 |
| 재료 | Silica 1.44680(1310 nm), Silicon 3.5005(1310 nm)·3.4764(1550 nm), 1.2 µm 미만 Silicon은 DomainError. S3 → Silica, S5 Source → Silicon |
| 고NA Lens | S5 Laser(0.556 rad) Silicon Lens: Port 각을 0.556/0.5560로 바꿔도 출사 방향 잔차 < 2e-4 rad, 1.2θ 이상 통과. θ ≈ 1.4 rad Port는 DomainError |
| 가장자리 미분 | 모두 살아 있으면 np.gradient와 같음(1e-12), 죽은 광선의 자리표시 값(1e9)이 미분에 섞이지 않음 |
| 가림 | 자기 구간은 건너뛰고, 다른 구간 Beam 표본이 Lens 몸체를 지나면 위반 |
| Scene | Port → Lens → Relay 경로 연속(1e-12 mm), 총 길이 = 구간 합, Beam 표본 거리 단조, Lens 외곽선 4개 |
| API | S3·S5 결과 Computed(Family `lens_two_reflector`), 채택 = 수렴 ∧ η ≥ 0.95 ∧ Lens 제약 통과와 정확히 일치, S5 Lens 재료 Silicon/Silica, 경로 연속(1e-12 mm) |
| 화면 | S3 후보 표(채택 수와 일치), Lens 카드, 상세, 2D Lens 외곽선과 Fold 화면 Lens 구간. S5 재료 열, Fold 화면 Lens 구간 2개 |

| 시나리오 | Lens(f / Clear Ø) | 보정 전 η(Aplanatic Lens + 이차곡면) | 보정 후 비근축 η | 비고 |
|---|---|---|---|---|
| S3 | Silica 300 / 402 µm, Port에서 196 µm | 0.85~0.94 | **0.986~0.998** | 3개 모두 수렴, Lens 제약 통과. 약 20 s |
| S5 | Source Silicon 100 / 149 µm, Target Silica 200 / 267 µm(θ' 0.0075) | 0.95~0.99 | **0.987~0.988** | 2개 채택, 1개 미수렴. 잘린 Power 0.5 %. 약 35 s |

과정의 기록: 단일 비구면 등광로 Collimator만 쓰면 0.71(재조정 후 0.87, 미수렴)이었다. 두 면 Aplanatic Lens로 사인 조건까지 맞추고
θ'를 0.01에서 0.005로 줄이자 0.98~0.997이 되었다. 비근축 검산의 접힘 판정은 잘린(Aperture 밖) 광선과 맞닿은 격자의 차분을 접힘으로 세지 않도록 고쳤다.
Lens 정렬 연구와 Family 비교(4단계):

| 시나리오 | 선택 Family | Lens 1 dB 편심 [µm] | Lens ±1 µm 편심 손실 [dB] | 반사면 ±5 µm·±1 mrad 최악 [dB] |
|---|---|---|---|---|
| S3 (auto) | Lens + 두 반사면 | L1 0.69~0.71 | 1.96~2.05 | 4.4~8.3 |
| S5 (auto) | Lens + 두 반사면 | L1 0.38, L2 0.73~0.75 | L1 7.3, L2 1.9~2.0 | 1.6~2.8 |
| S1 (compare) | 두 반사면(η 1.000 vs 0.9998, 소자 2 < 4) | Lens Family 2.19 | — | 두 반사면 5.67 / Lens Family 0.70 |
| S2a-1550 (compare) | 두 반사면(η 0.9999 vs 0.9999) | Lens Family 2.38 | — | 두 반사면 3.58 / Lens Family 0.31 |

검사: S3 편심 손실이 Gaussian 각도 불일치 해석값과 15 % 이내, 1 dB 허용치도 15 % 이내, 기울기 손실 < 0.05 dB. `off`면 S3 Fail·Lens 미계산,
`compare`면 S1에서 두 Family 모두 Computed, 선택 1개, 후보 순위 연속. 선택 규칙(0.01 초과 우세 → 그 Family, 이내 → 소자 적은 쪽) 단위 검사.

S5는 Silicon Lens와 넓혀 가는 광선 부채꼴 맞춤, 가장자리 한쪽 차분 Jacobian으로 0.987~0.988(수렴)이 되었다. 같은 수정 후 P3·P4 표의 값은
S2a-1310-glass 0.958 → 0.956, S4 0.994~0.999 → 0.995~0.999, S4-glass 0.987~0.992 → 0.985~0.991로 바뀌었고 나머지는 같다.

## P4c(구조 확장)에서 추가한 검사

`tests/test_p4c_topologies.py`, 시나리오 T1~T6, `scripts/check_app.py`(T1·T2·T6).

| 대상 | 검사 |
|---|---|
| Port 몸체 | Fiber 원통 안·옆·앞 판정, 반공간 판정, auto 규칙(S1 → fiber, S3 → halfspace), `port_bodies` 검증 오류 경로, T3 배치에서 반공간이면 Fail·원통이면 Computed |
| 직결 Overlap | 같은 Waist 자유 전파 η = 1/(1 + (D/2z_R)²)(1e-9), 축이 바뀐 타원 Mode Overlap = 두 1-D Overlap의 곱 |
| 직결 Lens 쌍 | T1(2 mm) Family `direct_lens_pair`, 비근축 η ≥ 0.95, Lens 2개·반사면 0개, 경로 연속(1e-12 mm), JSON 직렬화 |
| 반사면 1개 | 축 교점 a = c = 2 mm, SMF 단독은 3w·\|κ\| Guard Fail, Lens + 반사면 1개는 Computed ∧ η ≥ 0.95, 같은 η에서 소자가 적은 두 반사면 선택 |
| 반사면 3개 | 동일평면 판정(어긋난 축 → 없음), T6 Family `lens_three_reflector`, 반사면 3개·가운데 곡률 0, 비근축 η ≥ 0.95 |
| 곡률 구제 | T5 Family `lens_two_reflector`, `trigger = curvature`, 비근축 η ≥ 0.95 |
| 안내 | T3에서 4개 구조 모두 비교, `topology` 안내에 "Port 몸체" 사유, 주된 거절 사유가 일반 문구보다 먼저 매칭 |
| 화면 | Port 몸체 입력, T1 Lens 쌍(선택 행, Lens 상세, Lens 외곽 ≥ 2·반사면 0), T2 자유 전파 선택, T6 반사면 3개 도면·Family 표 |

| 시나리오 | 배치 | 선택 Family | 최종 η(비근축) | 계산 시간 |
|---|---|---|---|---|
| T1 | SMF → SMF 직결 2 mm | 직결 Lens 쌍 | 1.000 | ≈ 10 s |
| T2 | SMF → SMF 직결 20 µm | 직결(소자 없음) | 0.963 | ≈ 6 s |
| T3 | Target 1 mm 위, −Z로 들어옴 | 두 반사면 Near-match | 0.214 | ≈ 40 s(4개 구조 사유 표시) |
| T4 | Target이 Source 뒤 1 mm | 두 반사면 Near-match | 0.064 | ≈ 50 s |
| T5 | U자(1 mm 위, −X) | Lens + 두 반사면(곡률 구제) | 1.000 | ≈ 40 s |
| T6 | T5 + Lens·두 반사면 끔 | Lens + 반사면 3개 | 0.986 (P5에서 Patch 교차 경로 제외, 이전 0.998) | ≈ 2분 (P5 이후) |
| S4 | 기존 | Exact(Fiber 몸체로 처음 통과) | — | — |

나머지 S1~S5 결과와 기대값은 바뀌지 않았다(`build_scenarios.py` 전체 OK).

## P6a(다채널 배열)에서 추가한 검사

`tests/test_p6a_array.py`, 시나리오 S6·S6-127(배열 점수 기대값 포함), `scripts/check_app.py`(S6).

| 대상 | 검사 |
|---|---|
| 문서 | `array` 키·채널 수·pitch·축 검증 오류 경로 |
| 배치 | 채널 위치가 가운데 대칭, Target pitch 반영 |
| afocal | 4f(b = 2f)에서 C = 0, b = f에서 C = 1/f |
| 넓힘·자르기 | 반사면 배열 방향 반폭에 span 더함, pitch로 자를 때 배열 방향만 줄어듦 |
| S1 배열 | 텔레센트릭 역할 후보 생성, 정확해 결상 배율 < −0.9(뒤집힘), 결과 JSON에 내부 모델(`_system`) 없음 |
| S6 | 채널별 광학이 더 좋음, 점수 ≥ 0.95, 처방 소자 폭 > pitch인데 자른 η ≥ 0.95 |
| S6-127 | 점수 < 0.95 |
| 평행 이동 아님 | Target pitch가 다르면 채널별 광학은 성립하지 않음 |
| 보고서·배열 없음 | 보고서에 배열 절, 배열이 없으면 `array = null`이고 텔레센트릭 역할 없음 |
| 화면 | S6 배열 카드, 추천 행, 채널 4행 |

## P4d(구조 보강)에서 추가한 검사

`tests/test_p4d_structures.py`, 시나리오 T7, `scripts/check_app.py`(T7).

| 대상 | 검사 |
|---|---|
| 원통면 추적 | profile 축 광선만 꺾임(출사각 = −h/f, 상대 1e-3), 다른 축은 0(1e-12), 직사각형 구경(반폭·반길이 경계 안/밖) |
| Cylindrical 행렬 | profile 축 Power −(n−1)c, 다른 축은 유리 두께 t/n 이동, ABCD q 변환 |
| 타원 직결 | T7 Family `direct_anamorphic`, 비근축 η ≥ 0.95, Lens 순서 L1·C1·C2·L2, 반폭/|f| ≤ 0.2, 회전 대칭 Lens 쌍은 η < 0.95, 경로 연속(1e-9 mm), Lens 검산 목록 4개 |
| 산출물 | Cylindrical 부호 32·34, 이름 "Cylindrical", 모든 부품 메시 양의 부피 |
| Lens 몸체 | T3에서 θ' 0.005 Source Lens가 Target Fiber와 겹침 → 검출, θ' 0.02는 통과. 부피 점이 축 근처까지 채워짐 |
| 한쪽 Lens 옵션 | `sides=['source']` 강제 실행 |
| 화면 | T7 선택 행, Lens 상세 4행, Lens 외곽 4개 이상 |

| 시나리오 | 배치 | 선택 Family | 최종 η(비근축) |
|---|---|---|---|
| T7 | 타원 Laser(1.5 × 3.5 µm) → SSC 3 µm, 직결 3 mm | Lens 쌍 + Cylindrical 2개 | 0.992 (회전 대칭 Lens 쌍 0.85) |
| T7 변형 | 같은 Port, 2 mm | (채택 없음) | 0.944 |
| T3·T4 | P4c와 같음 | Near-match | 한쪽 Lens도 해 없음 |

## P7a(근접 Lens·1T 기판)에서 추가한 검사

`tests/test_p7_close_lens.py`, 시나리오 S7-A·S7-A50·S7-B, `scripts/check_app.py`(S7-A).

| 대상 | 검사 | 결과 |
|---|---|---|
| 자유 전파 | QDHT 전력 보존, Gaussian 해석해와 Overlap(50·200 µm) | 전력 1 ± 1e-8, η > 1 − 2e-4(차이는 근축 Gaussian과 정확 각스펙트럼의 차이) |
| 평면 계면 | 유리(n 1.4468) 안 q = n·q(수직 입사) | η > 1 − 1e-4 |
| 단일 원뿔면 | SMF·유리 WG Mode를 κ = −(n₁/n₂)² 면으로 평행광(공기→유리, 유리→공기) | η 0.993~0.996, 수렴 변화 ≤ 7e-4 |
| 광선 검산과 일치 | SMF Aplanatic Lens 쌍 2 mm(T1 배치, Lens 6 z_R, 두 Waist 겹침) | 광선 1.0000, Field 0.99998(차 < 5e-4) |
| 광선 검산의 맹점 | Lens 쌍 2 mm, Waist 2.5 µm(두 평행광 Waist가 z_R보다 멀리 떨어짐) | 광선 1.000, 근축 0.670, Field 0.6745(CI 0.6744). 테두리 접힘 전력은 10차 Aplanatic 맞춤(least_squares)이 플랫폼마다 조금 다른 테두리 모양에 닿아 9e-6(로컬)~3e-3(CI, Invalid)로 달라져 검사는 η·수렴만 본다. 처음 쓴 SSC 쌍 1 mm는 첫 Lens 테두리 회절 무늬가 둘째 Lens Slab 광선 사상을 흔들어 접힘 한계(1e-3) 경계에서 0.86~0.91·Invalid로 흔들려 바꿨다 |
| 근접 영역 | SMF Lens 2 z_R | 광선 1.000, Field 0.980 |
| 역방향 | 같은 Lens를 반대 방향으로(평행광 → SSC) | 0.99921 대 0.99914 |
| SSC 단일 원뿔면 | 끝면 접합 Lens, SSC 3 µm | 0.72 → P11 Conic 부호 수정 후 0.99 |
| 기판·Cavity | 상면·하면·Cavity 밖 판정, 문서 검증(`lens_design`, `constraints.substrate`) | 경로·메시지 |
| 화면 | S7-A Family 선택, 양쪽 Lens 행, Field 검산 Computed, 배열 카드 | — |

| 시나리오 | 배치(가정) | 결과 |
|---|---|---|
| S7-A | SMF FAU 1×8·127 µm → 0.2 mm 공기 → 기판 옆면 Lens → 유리 1.0 mm → 0.15 mm → SSC 3 µm, 기판 1.0 mm | Computed, 근접 Lens 직결. 기판 옆면 Lens Ø 104 µm + 독립 Lens Ø 78 µm, Field η 0.9975(수렴 변화 6e-5), 배열 점수 0.9975, 약 60 s |
| S7-A50 | 같은 Case A, 50 µm pitch(16채널), FAU 간격 0.06 mm, SSC 간격 0.1 mm | Fail. 최고 Field η 0.10. Ø ≤ 45 µm Lens의 평행광 유지 거리 0.35 mm < Port 간 0.85 mm(환산). 유리 0.3 mm로 줄이면 0.59 |
| S7-B | 유리 안 WG(8 µm, 가정) → 벽 앞 0.15 mm에서 끝남 → Cavity 벽 Lens → 0.4 mm → SSC 3 µm, Cavity 깊이 0.9 mm | Computed, 근접 Lens 직결 2개. Cavity 벽 Lens Ø 75 µm + 독립 Lens Ø 46 µm, Field η 0.998(수렴 변화 3e-5), Cavity·기판 안, 약 50 s |

**Field 검산 수렴 기준**: 샘플 2배·창 1.25배에서 η 변화 ≤ 3e-3. 단일 Lens 예제는 1e-6 수준, 두 Lens 예제는 SSC 쪽 Lens 테두리 근처에서 1e-3 수준까지 움직였다.
광선 검산의 1e-4보다 넓은 기준이므로, η가 채택 기준(0.95)이나 Gate(0.90)에서 3e-3 안이면 결과를 경계로 본다.

## P13(조작성·사용 편의)에서 추가한 검사

`tests/test_p13_usability.py`, 시나리오 U1-Package, `scripts/check_app.py`(U1 블록).

| 검사 | 결과 | 기준 |
|---|---|---|
| 재질 기준값 | Fused silica 1.444024 @1550 nm, N-BK7 nd 1.5168, BOROFLOAT 33 nd 1.4714(SCHOTT 1.47140), Si 1.550 µm 3.4764, IP-Dip Cauchy 식 그대로 | 표의 허용차 |
| 외삽 표시 | IP-Dip @1550, BOROFLOAT 33 @1310은 외삽, Fused silica @1310은 아님 | 정확히 |
| 브라우저 = 서버 재질 모델 | U1에서 N-BK7 선택 시 화면 굴절률 = `materials.index_at` | 10⁻⁶ |
| 물체 문서 검사 | 겹친 id, 모르는 종류, 축 없는 원기둥을 경로와 함께 거절 | 정확히 |
| Port를 담은 물체 | U1의 FAU block은 Keep-out에서 빠지고 Lid만 들어감 | 정확히 |
| 크기 있는 Substrate | U1 선택 후보 Pass. 가로를 2.2 mm로 줄이면 일부 후보 Fail, Fail은 목록 뒤, 선택은 통과 후보 | 정확히 |
| U1 = S2a-1550-glass | FAU block·Lid·크기를 넣어도 Family exact, 후보 4개(같은 개수) | Fixture |
| 진행·취소 | 단계 8개가 순서대로, 취소한 Job은 다음 단계에서 `Cancelled`. 서버 Job: start → status → 결과 | 정확히 |
| 요소 이동 평가 | 이동 0 → 0 dB(10⁻¹²). S1 M1 X 2 µm: 정확 추적 손실과 선형 모델 5 % 이내. M2 보정 후 손실 < 이동 손실의 1 %. 모르는 요소 → Invalid, 설계 안 한 문서 → Uncomputed | 표 |
| 근접 Lens 축 이동 | L2 접합 Lens 1 µm: 0보다 크고 형상 공차의 몸체 길이 항목과 같은 크기 | 표 |
| 브라우저(U1) | FAU 아래 면에 붙은 Source(z 0.1 mm), 물체를 0.9 mm로 옮기면 Source z 0.15 mm, 되돌리기로 복귀, 장면 목록·물체 카드·2D 물체, 재질 되돌리기, 진행 카드, Substrate Pass, 요소 이동 평가, 후보 비교(2D 주황 선), 기본 모드에서 고급 카드 숨김, Page error 없음 | 모두 통과 |

## P12(반사면 검산 범위·Physical Optics·Mode Profile)에서 추가한 검사

`tests/test_p12_validation.py`, 시나리오 L3-Mirror·L4-VCSEL, `scripts/check_app.py`(Mode Profile 카드·크게 보기 창).

**광선 검산의 맹점(발견).** SMF 10 µm, 1550 nm, 공기, 45° Fold 반사면 하나. 반사면은 두 Waist를 정확히 잇는 근축 곡률(근축 η 1.0)이고,
Source·Target Waist에서 같은 거리 a에 있다. 엔진 광선 검산(`nonparaxial.check`)과 독립 Physical Optics(실제 곡면 위 Port Mode → Kirchhoff 적분 →
Target Mode Overlap)를 비교했다.

| a/z_R | 0.25 | 0.5 | 1 | 2 | 3 | 5 | 10 |
|---|---|---|---|---|---|---|---|
| 광선 검산 | 0.933 | 0.687 | **0.009** | 0.668 | 0.855 | 0.934 | 0.958 |
| Physical Optics | 0.999 | 0.998 | 0.996 | 0.994 | 0.993 | 0.990 | 0.979 |

평면 반사면에서는 두 값이 같다(0.946/0.946, 0.856/0.856). 곡면이 Waist 가까이 있으면 점광원 파면(곡률 1/a)과 Gaussian 파면(a/(a² + z_R²))이 달라
광선 검산이 크게 낮게 나온다. a/z_R 10에서도 0.02 낮다(원거리 근사 오차). PO가 a가 커질수록 내려가는 것은 근축 곡률 이차곡면의 실제 Coma다.
→ 곡면 반사면이 Waist에서 10 z_R 안이면 광선 검산을 `Outside domain`으로 막는다. Lens는 넣지 않는다(P7a: 광선 설계 Lens는 2 z_R에서도 광선 1.000 대 Field 0.980).

**Physical Optics 참조값.**

| 검사 | 결과 | 기준 |
|---|---|---|
| 평면 반사면, 같은 Waist 두 개를 2a 떨어뜨림(해석해 1/(1 + (a/z_R)²)) | a/z_R 0.5: 0.7958 대 0.8000, 1: 0.4957 대 0.5000 | 1 % 이내 |
| 근축 곡면 반사면 a = z_R | 0.996(광선 검산 0.009) | > 0.99 |
| 격자 수렴(n → 1.5n) | L3 5e-15, L4 2e-12 | ≤ 1e-3 |

**영향을 받은 기존 시나리오.** 선택 후보는 바뀌지 않았고 값만 바뀌었다. 32개 시나리오 상태·Family 기대값 불일치 0건.

| 시나리오 | 후보 | P11까지 (광선 η → 보정 곡면 η, Total) | P12 |
|---|---|---|---|
| S2b-1550-glass-deep | 3개 모두(Waist에서 4.7~5.3 z_R) | 0.79~0.85 → 0.94~0.95, Total 0.67~0.72 dB | 범위 밖, 근축 η 1.0, Total 0.46 dB |
| S4-glass | 선택 후보(7.9 z_R) | 0.927 → 0.991, Total 0.455 dB | 범위 밖, 근축 η 1.0, Total 0.418 dB. 나머지 3개는 범위 안(값 동일) |
| T3 | Near-match(8.6 z_R) | 0.214 → 0.238, Total 6.74 dB | 범위 밖, 근축 η 0.225, Total 6.97 dB |
| T4 | Near-match(2.1 z_R) | 0.064 → 0.059, Total 12.82 dB | 범위 밖, 근축 η 0.061, Total 12.65 dB |
| S1·S2a-1310·S2a-1550·S2b-1550·S2a-1310-glass·S2a-1550-glass·S4 | 상위 4개 | — | 모두 범위 안, 값 동일(main과 후보별 비교) |
| S3·T5·T6(Lens Family) | Lens 후보 | — | 값·채택 동일(P4 규칙 유지). S3은 Lens 없는 Target 쪽 반사면이 2.7~6.1 z_R이라 `debye_domain` 경고 표시 |

두 반사면 후보에는 Physical Optics가 없다(반사면 사이 표본 수가 mm 크기에서 너무 많다). 그래서 이 후보들의 Mode η는 근축 값이며 낙관적일 수 있다.
Family·후보 순위에서 근축 η(범위 밖)와 검산 η(범위 안)가 섞이므로 범위 밖 후보는 화면에 "범위 밖"으로 표시한다.

**문헌 비교(반사면, Gate).** Dietrich et al., Nat. Photon. 12, 241 (2018)(L2와 같은 논문, 3D 프린트 TIR Freeform 반사면, IP-Dip n 1.52, 1550 nm). 반사면 위치·높이는
문헌에 없어 가정했다. Family는 `families.rank = "total"`.

| 항목 | L3: SMF → SMF 90° | L4: VCSEL → SMF |
|---|---|---|
| 구성(가정 포함) | SMF(10 µm) 끝면 → 인쇄 블록 안 30 µm → TIR 반사면 → 30 µm, 블록 윗면 → 공기 2 µm → SMF(10 µm) | VCSEL(7.5 µm, 공기) → 2 µm → 블록 윗면 → 20 µm → TIR 반사면 → 35 µm → 블록 안 SMF(10 µm) 끝면 |
| 반사면 | 한 개(근축 곡률), Waist에서 0.39 z_R → 광선 검산 범위 밖 | 한 개, 0.45 z_R → 범위 밖 |
| 근축 η / Physical Optics η | 0.9998 / **0.9985**(Mode 0.007 dB) | 0.9367 / **0.9336**(Mode 0.298 dB) |
| Mode 손실 원인(분해) | 크기·곡률 모두 일치 | 크기 η 0.985(도착 MFD 8.84 µm 대 10.0 µm), 곡률 η 0.951: 반사면 하나로는 크기·곡률을 함께 맞출 수 없다 |
| 블록 면 Fresnel | 0.189 dB | 0.189 dB |
| Port 끝면 | 0.160 dB(SMF 끝면 ↔ 블록·공기) | 0.001 dB |
| 반사면 | TIR 0 dB | TIR 0 dB |
| **예측 합계** | **0.36 dB** | **0.49 dB** |
| **실측** | **0.6 dB**(η 87 %) | **1.1 dB**(η 78 %, 적분구 기준) |
| 차이 | 0.24 dB | 0.61 dB |
| 원인 | 인쇄 형상 오차·표면 거칠기·정렬(모델 밖). L2(같은 저자 Lens)의 차이 0.29 dB와 비슷 | 위 항목 + VCSEL Mode의 비 Gaussian 성분과 편광 상태(모델 밖), 가정한 간격 |

P12 이전 검산이었다면 L3 반사면의 광선 η는 0.813(곡면 보정 후 0.819)으로, 예측(0.9 dB 수준)이 실측 0.6 dB보다 나빴다. 근축은 0.9998이다.

**Port 내부 손실(Edge coupler, 입력값).** L2에 Source 내부 손실 s 0.5 dB·t 1.5 dB를 넣으면 축별 Total이 정확히 0.5·1.5 dB 늘고 PDL이 1.0 dB 는다(10⁻⁹).
입력 오류(db와 db_s 동시, 한 축만, 음수, 알 수 없는 Port)는 문서 검사에서 막힌다. L1에 저자 분해의 Edge coupler 전이 ≈ 1.0 dB를 넣으면 예측은 1.42 dB(실측 1.44 dB)지만,
같은 논문의 분해값을 넣은 것이라 독립 검증이 아니다. 그래서 L1 시나리오에는 넣지 않았다.

**Lens 형상 공차(Field 검산).**

| 검사 | 결과 | 기준 |
|---|---|---|
| 형상 오차 정의 | 테두리 r = R에서 Sag 변화 = e | 10⁻¹² m |
| 등방 수축 정의 | z′(r) = f·z(r/f), R′ = f·R | 10⁻¹² m |
| ±1 dB 허용치 | 그 값에서 Field 검산을 다시 돌린 최악 손실(L2, 수렴한 항목 전부) | 1 ± 0.06 dB |
| 근축과 일치(낮은 NA) | S8-A SMF 쪽 기판 면 Lens 곡률 ±5·10 %: 손실 곡률 Field 15.5 대 근축 17.5 dB/단위² | 비 1 ± 0.2 |
| 높은 NA(참고) | L2(맨 Laser 3 µm): 근축은 높은 NA에서 맞지 않고, 기준 설계가 Field 검산으로 다듬어져 근축 최적점이 다르다 | 비교 안 함 |
| 형상이 깨지는 경우 | S8-A 둘째 Lens 2면 Conic +0.31 이상에서 두 면이 겹침 → 1 dB 대신 "≥ 0.291(형상 한계)" | 표시 |

기본 공차(곡률 ±1 %, Conic ±0.05, r⁴ 형상 PV ±0.3 µm, 두께 ±1 µm, Monte Carlo 100회)에서의 결과:

| 시나리오 | Lens | 가장 민감한 항목(공차 끝 손실) | Monte Carlo p90 / p99 [dB] | 좁은 ±1 dB 허용치 |
|---|---|---|---|---|
| L2-Facet | 끝면 접합 Lens 하나 | 접합 Lens 몸체 길이 ±1 µm (0.059 dB) | 0.034 / 0.043 | 몸체 길이 ±5.3 µm, Conic ±1.1 |
| L1-FaML | 접합 Lens 둘 | 칩 쪽 Lens 몸체 길이 (0.057 dB) | 0.081 / 0.158 | 칩 쪽 몸체 길이 ±4.5 µm, Conic ±0.38 |
| S7-B | 기판 면 Lens + 판 위 한 면 Lens | 한 면 Lens r⁴ 형상 (0.027 dB) | 0.034 / 0.051 | 형상 PV ±3.2 µm, 곡률 ±11 % |
| S8-A | 기판 면 Lens + 양면 비구면 Lens | 양면 Lens 2면 곡률 (0.021 dB) | 0.048 / 0.087 | 2면 곡률 ±7.4 %, Conic ≥ 0.29(형상 한계) |
| S10-F | 기판 면 Lens + 양면 비구면 Lens | 양면 Lens 2면 곡률 (0.006 dB) | 0.011 / 0.019 | 2면 곡률 ±14 % |
| S10-B | 양면 비구면 Lens 둘(Fold) | Target Lens 2면 형상 (0.002 dB) | 0.004 / 0.008 | 곡률 ±28 % |

모든 예제에서 가정 공차의 형상 오차만으로는 1 dB 이내 비율이 100 %다. 3D 프린트 접합 Lens(L1·L2)는 몸체 길이(작동거리) ±5 µm 정도가 1 dB 한계라 가장 민감하다.
형상 공차 계산 시간(선택 후보 하나, 2 vCPU): L2 0.3 s, L1 2.7 s, S8-A 9.0 s, S7-A 8.2 s.

**Mode Profile.** 반사면을 지나도 Beam 반경이 그대로인지(직전 = 직후, 10⁻⁶ µm), 축별 분해의 곱이 엔진 근축 η와 같은지(L3·L4 차 < 10⁻³; Target이
블록 안이면 블록 굴절률의 k), 최종 η가 검산값과 같은지 본다. 반사면 하나 Family의 반사면 뒤 Beam은 정방향으로 다시 그렸다(P11까지는 Target Mode 역전파).

## P11(공개 문헌 비교·STEP)에서 추가한 검사

`tests/test_p11_validation.py`, 시나리오 L1-FaML·L2-Facet, `scripts/check_app.py`(L2 입력·Lens 없는 Port 표시).

**문헌 비교(Gate).** 두 문헌 모두 3D 프린트(Two-photon lithography) Lens로 Edge 결합한 실측이다. 문헌 값(MFD, Resist 굴절률, 무코팅)을 그대로
넣고, 문헌에 없는 간격만 가정했다. 비교는 Total Coupling 손실(dB)이며 Family는 `families.rank = "total"`로 골랐다.

| 항목 | L1: Xu et al. 2023 (FaML 쌍) | L2: Dietrich et al. 2018 (SMF 끝면 Lens) |
|---|---|---|
| 구성 | SMF-28(10.4 µm) → 인쇄 Lens 2개 → SiP Edge coupler(2.5 µm), 1550 nm | InP Laser(3.0 µm, AR, 1590 nm) → SMF 끝면 인쇄 Lens → SMF(10 µm) |
| 재료 | VanCore A n 1.53, 무코팅 | IP-Dip n 1.52, 무코팅 |
| 가정 | Fiber–칩 끝면 간격 0.6 mm(문헌에 없음) | Laser–Fiber 끝면 0.06 mm(문헌에 없음), 1550 nm에서 계산(MFD가 1550 nm 값) |
| 엔진 설계 | Fiber 쪽 접합 Lens Ø 108 µm·몸체 275 µm, 칩 쪽 Ø 32 µm·몸체 36 µm(Apex 간격 289 µm; 문헌 Spot 위치로 본 간격 ≈ 430 µm) | Laser 쪽 Lens 없음, Fiber 쪽 결상 접합 Lens Ø 35 µm·몸체 45 µm(작동거리 15 µm) |
| 근접장 η | 0.994(Mode 0.025 dB) | 0.972(Mode 0.121 dB) |
| Fresnel(Lens) | 0.390 dB(두 면 n 1.53 ↔ 공기) — 문헌 추정 ≈ 0.4 dB | 0.189 dB(n 1.52 ↔ 공기) — 문헌의 이론 한계 0.2 dB |
| Port 끝면 | 0.006 dB(1.4677 ↔ 1.53, 1.53 ↔ 1.444) | 0.001 dB(1.52 ↔ 1.4677) |
| **예측 합계** | **0.42 dB** | **0.31 dB** |
| **실측** | **1.44 dB**(TE, 4개 Loopback 평균, 칩 내부 손실 보정) | **0.6 dB**(η 88 %) |
| 차이 | 1.02 dB | 0.29 dB |
| 원인 | 저자 분해: Fresnel ≈ 0.4 dB + **Edge coupler 전이·Mode 불일치 ≈ 1.0 dB**(분리 안 됨). 엔진은 SiP Mode를 끝면의 이상 Gaussian으로 두므로 전이 손실이 없다. 엔진 예측(0.42)은 저자의 Fresnel 추정과 맞고, 남는 1.0 dB는 모델 밖 항목이다 | 저자 이론 한계 0.2 dB(Fresnel만, 이상 Lens 형상)와 실측 0.6 dB 사이 0.4 dB는 인쇄 형상 오차·정렬·Laser Mode의 비 Gaussian 성분으로 본다. 엔진은 한 면 Lens의 잔여 수차 0.12 dB를 더 계산해 0.31 dB |

정리: 모델 안 항목(Mode·Fresnel·끝면)은 두 문헌 모두 저자 분해와 0.01~0.1 dB 안에서 맞는다. 엔진은 실측보다 낙관적이며 차이는
모델 밖 항목(Edge coupler 내부, 제작 형상 오차, 정렬)이다. 설계 결과를 실측 예측으로 쓸 때는 이 항목을 따로 더해야 한다.

| 대상 | 검사 | 결과 |
|---|---|---|
| 한 면 Conic(수정) | 점 → 평면파 Conic κ = −(n₂/n₁)², SSC 2.5 µm(Lens 안 NA 0.26), 반경 28 µm | Field η 0.97(이전 κ = −(n₁/n₂)²: 0.46) |
| 접합 Lens 유효 반경 | 타원면 위치의 Beam으로 R = 여유 × 2.63 w(z(R)), 면 끝을 넘으면 거절 | 해의 잔차 1e-10 m |
| 결상 접합 Lens | 근축 t·φ 해(Brentq) + Oval Fit + 근접장 다듬기 | 근접장 η ≥ 0.95, 몸체 < Port 간격 |
| Lens 없는 Port | L2에서 Source `none` + Target `bonded` 선택 | 화면 표시 "Lens 없음" |
| 재료 지정 | `material_index` 1.53이 Lens 재료·Port 결합 매질로 쓰임 | 정확히 일치 |
| Family 순위 | `rank = total`: L1에서 Silicon Lens 쌍(Mode η 0.998, Total 0.419)이 아니라 인쇄 Lens 쌍(Total 0.908) 선택 | `families[].rank_by = "total"` |
| Faceted STEP | AP214 FACETED_BREP, 부품마다 CLOSED_SHELL, 모든 모서리가 반대 방향으로 한 번씩, 부피 = Mesh 부피 | 1e-6(상대). OpenCascade(cadquery-ocp 8.0.1, 외부 검사, 저장소 의존성 아님)에서 T1·S1을 읽어 Solid 4개, `BRepCheck` 유효, 부피 일치(1e-9 mm³) |

**계산 시간(P11).** `python scripts/build_scenarios.py`가 시나리오별 시간을 출력한다. 아래는 이 개발 환경(2 vCPU 컨테이너, `PAE_WORKERS=2`)의
측정값이다. 병렬 실행 결과는 직렬과 같다(후보·Guard 연구·Family 표의 SHA-256 비교: S1, S3, S4, S7-A, S8-A, T6, T7, L1).

| 구분 | 시나리오(초) |
|---|---|
| ≤ 30 s | S1 12.7, S2a-1310 2.7, S2a-1550 3.0, S2b-1550 2.3, S2a-1310-glass 18.1, S2a-1550-glass 25.1, S2b-1550-glass 18.5, S2b-1550-glass-deep 22.4, S4 7.5, S4-glass 17.1, T1 16.7, T2 4.2, L2 3.8 |
| 30~60 s | S3 36.6(직렬 72), S5 38.6, T3 36.8, T4 48.8, T5 33.2, S6 31.3, S6-127 30.2, L1 51.2(직렬 84), S10-B 51.8, S10-F 34.7, S8-A 44.5, S8-A2 37.6 |
| 목표(1분) 초과 | T6 104.7(Lens + 반사면 3개), T7 63.9(타원 직결), S7-A50 72.4 |
| 제조 방식 비교(목표 2분) | S7-A 176.9(직렬 310), S7-B 129.7 |

2 vCPU에서는 일반 시나리오 28개 중 25개가 1분 안에 끝났고, 제조 방식 비교 2개는 2분을 넘었다. 작업 단위 시간을 재서 계산한 추정으로는
4코어(작업자 3)에서 S7-A가 약 2분, 8코어(작업자 7)에서 약 1.9분이다. 가장 긴 단일 작업(한 방식·한쪽의 Lens 형태 설계, 약 57 s)이 하한을 정한다.
이 하한을 낮추려면 Lens 형태 설계를 폭·형태 단위로 더 나눠야 한다(v1.0 이후 과제).

**P11에서 고친 것(Conic).** P7a부터 접합·기판 면 Lens의 Conic 부호가 반대였다(κ = −(n₁/n₂)²). 낮은 NA(SMF·LDW)에서는 Field η 차이가
작아 시나리오 상태는 바뀌지 않았지만, SSC·Laser 크기 Port에 붙인 접합 Lens는 구면수차로 0.8 안팎에 머물렀다. 수정 후 L1의 Lens 쌍
Field η는 0.82 → 0.994다. 기준(η ≥ 0.95)과 Guard는 그대로다. 전체 시나리오 재생성에서 기대값 불일치는 0건이었다.

## P10(Field·Grating)에서 추가한 검사

`tests/test_p10_fields.py`, 시나리오 S10-B·S10-F, `scripts/check_app.py`(S10-B Port Field 카드·Field 성분 항목).

| 대상 | 검사 | 결과 |
|---|---|---|
| Gaussian 복원(Gate) | 타원·곡률·중심 이동·기울기가 있는 Sampled Gaussian → 변수 복원, 성분 1 | 성분 차이 < 1e-6, w 1e-5, 곡률 1e-4(상대) |
| 균일 격자(Gate) | 지수 근접장의 Gaussian 성분 대 1D 해석 최적 0.80098 | 0.80111(차이 1.3e-4), 각도 0·10° |
| 격자 방정식 | sin θ = n_eff − λ/Λ, 방출 안 되는 차수 거절 | 1e-12 |
| Grating Target | 도착 방향 = −방출, Sagittal = 법선 × 도파로, |E|² 중심 L_d/2 | 1e-12, 0.05 µm |
| Sampled Port 이동 | 중심 0.5 µm·기울기 5 mrad → Port 위치·방향 | 1e-9 mm, 1e-6 |
| 타원 근접장(Gate) | 자유 공간·약한 면에서 주축별 검산 대 ABCD Overlap | ≤ 1e-3 |
| Fold 배치 | 펼친 길이 = l₁ + l₂, 45°, World 사상, 꼬인 축 거절 | 1e-15 m |

| 시나리오 | 배치(합성) | 결과 |
|---|---|---|
| S10-B | 유리 WG 끝면(8 µm, Cavity 벽) → 0.4 mm 앞 금 Fold 반사면(입사 50°) → 0.45 mm 위 PIC Grating(Λ 0.4895 µm, n_eff 2.85, L_d 7.6 µm, 방출 10.0°) | 독립 Lens 2개(Ø 97·98 µm, 반사면 양쪽), η 0.9999, Grating 성분 80.11 %, Total 1.79 dB(무코팅 Lens 0.59, 금 0.09, WG 끝면 0.15, 성분 0.96), PDL 0.08 dB |
| S10-F | S7-A(한 채널)의 SSC를 48×48 sech 프로파일 Sampled Field로 | 성분 99.37 %, 타원 근접장 검산, Total 0.79 dB |

## P9(손실·Total Coupling)에서 추가한 검사

`tests/test_p9_losses.py`, 모든 Computed 시나리오(선택 후보 손실 분해 Computed, Total = η × T), `scripts/check_app.py`(S7-A 손실 카드·채널별 Budget).

| 대상 | 검사 | 결과 |
|---|---|---|
| Fresnel | R + T = 1(s·p, 4쌍 × 4각), 수직 입사 ((n₁−n₂)/(n₁+n₂))², Si 30.86 % | 1e-12 |
| Brewster·TIR | Brewster에서 R_p = 0, 임계각 넘으면 R_s = R_p = 1 | 1e-12 |
| 금속 | 수직 입사 R = ((n−1)²+k²)/((n+1)²+k²), 45°에서 R_s > R_p, 표 범위 밖 거절 | 1e-13 |
| 이상 반사 P 행렬 | 완전 도체 법칙 E_r = −E + 2(E·N)N(임의 방향 5회) | 1e-12 |
| 평면 밖 Periscope | 이상 반사 두 번: 전력 보존, 출력 E ⟂ 진행 방향 | 1e-12 |
| Budget | 유리판 수직 두 면 (1−R)², AR 0.5 % → 0.995², 금 45° 두 번 PDL = 10 log((R_s/R_p)²) | 1e-12 |
| 문서 | `losses` 항목·값 범위 | 경로 |

**공개 문헌 비교(Gate)**: 금 반사면 반사율. 엔진이 쓰는 Johnson & Christy(1972) n, k와 독립 측정인 Olmon et al.(Phys. Rev. B 86, 235147, 2012, 증착 금)를 수직 입사로 비교:

| 파장 | J&C n + ik → R | Olmon(증착) n + ik → R | 차이 |
|---|---|---|---|
| 1310 nm | 0.392 + 8.875i → 0.9806 | 0.243 + 8.935i → 0.9881 | 0.75 %p(반사면당 0.033 dB) |
| 1550 nm | 0.524 + 10.742i → 0.9823 | 0.323 + 10.62i → 0.9888 | 0.65 %p(0.029 dB) |

원인: 막 제작(J&C 1972 증착막의 근적외 n이 더 큼). 엔진 값은 보수적(손실을 더 크게)이다.

| 시나리오 | Total(편광 평균) | 분해 |
|---|---|---|
| S1(SMF → SMF, 금 반사면 2) | 0.49 dB | Fiber 끝면 0.318 + 금 0.171 |
| S3(Lens 두 반사면) | 0.65 dB | Mode 0.029, 끝면 0.159, Lens 면 0.295, 금 0.171 |
| S5(Si Lens 포함) | 3.74 dB(PDL 0.15) | Lens 면 3.50(무코팅 Si) |
| T7(Si Lens + Cylindrical) | 9.95 dB → AR 0.12 dB | Lens 면 8개 |
| S8-A(근접 Lens 6×8) | 0.76 dB → AR 0.21 dB | 끝면 0.159, Lens 면 0.442, 기판 면 0.147; 채널별 Budget 최악 = 위치 오차 p90 + 0.75 dB |
| S4-glass(평면 밖, 기판 안) | 0.46 dB | 금 + TIR 0.114. 편광이 돌아 Target 축에 59 %만 남음 |

## P8(2D 배열)에서 추가한 검사

`tests/test_p8_array2d.py`, 시나리오 S8-A·S8-A2, `tests/test_p6a_array.py`(1D 결과 불변).

| 대상 | 검사 | 결과 |
|---|---|---|
| 배열 기하 | 2×3 행·열 중심, 행 축 = 진행 × 열, Target pitch 따로 | 1e-15 m |
| 문서 | 행 × 열 ≤ 64, `position_errors` 범위 | 경로·메시지 |
| Offset·tilt Overlap | 닫힌 식 대 수치 적분(곡률·크기 다른 q 3쌍), 정렬 시 P7a `overlap_axes` | 1e-9, 1e-12 |
| 무게중심 추적 | 4f Relay: 점 e → −e(기울기 0), 첫 Lens 편심 δ → 위치 δ·기울기 −δ/f | 1e-15 m |
| 원판 적분 | 덮는 비율 × 2πr 적분 = 원판 넓이(축 위·밖) | 1e-4 |
| Gaussian 원판 전력 | 1D Bessel 적분 대 2D 직접 적분 | 0.5 % |
| Field 원판 전력 | 소자 없을 때 Field = Gaussian w(z) 꼬리 | 2 % |
| Crosstalk 수렴 | S8-A Target 쪽: 샘플 2배·창 1.3배 | 1.29e-7 → 1.13e-7·1.28e-7(−69 dB ± 0.6) |
| FAU 몸체 | 6×8·127 µm SMF 배열 상자 크기, 배열 없으면 Fiber 원통 | — |
| 텔레센트릭 | 행 ≥ 2면 `telecentric_both` 역할 | — |

| 시나리오 | 배치(가정) | 결과 |
|---|---|---|
| S8-A | S7-A Case A에 FAU 6행 × 8열·127 µm(행은 기판 두께 방향, 0.635 mm 범위) | 근접 Lens 직결 η 0.9975(48채널 동일), Lens Ø 104 µm, 이웃 Lens 상한 −69 dB. Monte Carlo 2000회: 최악 채널 손실 p50 0.47 · p90 0.77 · p99 1.18 dB, 전체 채널 p90 0.40 dB. 기여 큰 순: Lens 배열 채널 위치 0.1 µm, Source 배열 횡이동 0.5 µm, Source 채널 0.3 µm |
| S8-A2 | 같은 Case A, 2행 × 24열·250 µm | η 0.9974, Lens Ø 97 µm, −80 dB. 최악 채널 손실 p90 1.18 dB(배열 폭 5.75 mm라 회전 0.2 mrad가 모서리에서 0.58 µm) |

P6a 시나리오는 Target(SMF 배열)이 FAU 블록이 되어 후보 집합이 바뀌었다: S6 0.9787 → 0.9794, S6-127 0.442 → 0.453(Target을 Fiber 원통으로 두면 이전 값 0.4416).

**Gate(P8)**: 6×8·127 µm Case A에서 최악 채널 η 0.9975, p90 손실 0.77 dB, Crosstalk 상한 −69 dB ≤ −30 dB → 통과.

## P7b(제조 방식)에서 추가한 검사

`tests/test_p7b_fabrication.py`, 시나리오 S7-A·S7-B(`lens_design.fabrication = "all"`), `scripts/check_app.py`(S7-A 제조 방식 카드 7행).

| 대상 | 검사 | 결과 |
|---|---|---|
| 프로파일 | 모든 제약에 `literature`/`assumed`와 출처, 6분류 모두 있음 | — |
| 재료 | IP-S 1310 nm(Cauchy 외삽), Si, Fused silica, GRIN NA 정의·클래딩 경계 | 1.494, 3.50, 1.4468, 1e-9 |
| GRIN | 1/4 pitch 길이·평행광 반경 = 해석해, Field 검산 대 ABCD | η > 0.9999 |
| 층 Lens | 입사 면(공기 → 1.52 → 유리), 출사 면(유리 → 1.52 → 공기) | η > 0.99 |
| 한쪽 면 Lens | SSC 3 µm: 유리는 면이 꺾여 실패, Si는 성공 | Si η > 0.98 |
| 제약 | Glass molding Ø ≥ 100 µm, GRIN은 Fiber Port만 | 사유 문자열 |

| 제조 방식 | S7-A Source 쪽(FAU) | S7-A Target 쪽(SSC) | S7-B Source 쪽(유리 안 WG) | S7-B Target 쪽(SSC) |
|---|---|---|---|---|
| 유리 MLA | 0.997 | 불가: 면 Lens 반경 109.7 µm > 57.1 µm | 0.9997(Ø 75 µm) | 불가: 면 Lens 테두리 밖 원뿔, 한쪽 면 가장자리 −75 µm |
| 폴리머 3D 프린트 | 0.953 | 0.937 | 불가: 유리(n 1.447) 안이라 굴절률 차 없음 | 0.9986(Ø 47 µm) |
| 폴리머 NIL | 0.998 | 불가(면 Lens 반경) | 0.9996(Ø 74 µm) | 불가: 한쪽 면 가장자리 −30 µm |
| Fiber 끝 GRIN | 불가: 1/4 pitch 263 µm > 공간 195 µm | 불가: Fiber Port만 | 불가: Fiber Port만 | 불가: Fiber Port만 |
| Si Lens | 0.973 | 0.998 | 불가: Lens 끝 273 µm > 공간 145 µm | 0.9997(Ø 91 µm) |
| Glass molding | 불가: Lens가 공간 밖으로 | 불가: Ø 91 µm < 100 µm(가정) | 불가: Lens 끝 305 µm > 공간 145 µm | 불가: Ø 72 µm < 100 µm(가정) |
| Glass injection molding | 0.998 | 0.997 | 0.9997(Ø 75 µm) | 0.9972(Ø 62 µm) |

η는 그 방식을 한쪽에 쓰고 다른 쪽은 가장 좋은 짝과 맞춘 근접장 η다. 최고 조합은 S7-A 0.998(NIL 면 Lens + Si 한쪽 면), S7-B 0.9996.
Gate(방식마다 설계 또는 수치 사유)는 두 시나리오 모두 통과한다.

## P5(특허·설계 산출물)에서 추가한 검사

`tests/test_p5_outputs.py`, `scripts/check_app.py`(T1 산출물 내려받기·보고서 열기), `scripts/build_scenarios.py --outputs`(CI 산출물 `results/p5-outputs`).

| 대상 | 검사 |
|---|---|
| 형상 모델 | 부호 배정(S1: 10·12·20·22·40·42·50), 시점 기준축 직교(1e-12), 직결 Lens 쌍은 렌즈 30·32만, Chip 직육면체 폭 = Sagittal·높이 = Tangential |
| 특허 도면 | FIG. 1~4 순서, 흑백(#000·#fff)만 사용, FIG. 1에 모든 부호, 부호의 설명 표, 국문 조사(도 1은·도 2는), 영문 설명 |
| 치수 도면 | 모든 광로 구간에 3D 실제 길이 치수, 부품표 행·R_t/R_s, S1 Patch 교차 주기 |
| Patch 교차 | S1 40–42 "절단 가능"(빛 닿는 영역 밖), 합성 배치에서 중심을 지나는 교차는 "침범", 가장자리끼리 교차는 허용 |
| 3D 모델 | 모든 부품 메시가 닫힘(모든 변이 반대 방향으로 정확히 한 번씩)·양의 부피, Lens 부피가 원뿔과 원기둥 사이, STL 크기 84 + 50·면 수, glTF Accessor·BufferView 길이 일치, 주광선 좌표 m 단위 |
| ZIP | 필수 파일, STL 수, 같은 입력이면 바이트까지 같음, 다른 후보 선택·종류 선택, 후보 없음 → 예외, `/api/export` 응답 형식과 422 |
| 화면 | "설계 산출물" 버튼 → ZIP 내려받기, 필수 파일, 보고서의 SVG 5개 |
| Gate | 18개 시나리오 중 후보가 있는 17개 모두 산출물 생성(S2b-1550-glass는 Fail이라 없음). 선택 후보의 Patch 교차는 S1 40–42(절단 가능)뿐 |

**P5에서 고친 것(비근축 수렴)**: 비근축 검산은 격자를 257² → 513²로 늘려 변화가 1e-4 이하면 수렴으로 본다. 소자 5개(Lens 2 + 반사면 3) 경로는 513²에서 변화가 1.0~1.2 × 10⁻⁴로 한계에 걸려, SciPy 버전(1.17 / 1.18)에 따라 수렴 판정이 갈렸다(T6). 이제 아직 수렴하지 않으면 1025²로 한 번 더 늘린다. 1025²에서 변화는 2~3 × 10⁻⁵였다. 수렴 기준(1e-4)과 채택 규칙(η ≥ 0.95)은 그대로다.

**P5에서 고친 것**: 반사면 3개 탐색이 반사면 Patch가 빛 닿는 영역 안에서 서로 교차하는 경로를 받아들이고 있었다(T6 42–44). 이제 이런 경로는 거절한다
(`three.patches_cross_lit`). T6은 다른 경로를 고르고 비근축 η는 0.998 → 0.986이다. 두 반사면 이하 구조의 선택 후보에서는 침범 교차가 없었다.

## 근거의 한계

- 후보 생성은 Scalar Paraxial Gaussian(동일평면은 분리형, 비동일평면은 2×2 q-tensor) 범위다. Glass는 평면 면과 균질 굴절률로 모델링한다.
- Guard(발산각 0.1 rad, 3w·|κ| 0.15, 입사각 70°, Aperture tail 10⁻⁶)는 Screening 규칙이며 오차의 엄밀한 상한이 아니다.
- 비근축·근접장 검산은 Scalar다. Aperture 모서리 회절, Vector 근접장은 포함하지 않는다. Fresnel·반사·편광은 손실 예산(P9)에서 주광선 기준으로 계산한다.
- 공개 문헌 비교(L1·L2)에서 엔진은 실측보다 0.3~1.0 dB 낙관적이었다. 차이는 Edge coupler 내부 전이, 제작 형상 오차, 정렬처럼 모델 밖 항목이다.
- 형상 출력(SVG·glTF·STL·STEP)은 개념 설계다. 광학면 제작에는 보고서·결과 JSON의 면 식을 쓴다. 특허성·FTO는 판단하지 않는다.
