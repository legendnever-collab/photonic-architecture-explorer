# Roadmap

2026-11-24 사용자 승인 계획. 원본 계획 문서: [재설계 개발 계획](https://claude.ai/artifact/6C7546ZCMJQvjxzFqgdWRb).
P7 이후(2026-11-30 사용자 답변 반영): [남은 개발 정리와 최종 개발 계획](https://claude.ai/artifact/EW8sewDYyLedRAbKsccwtN), 최종 v1.0.0 2027-02-19.
각 Phase는 Gate(시나리오 통과 기준)를 만족해야 다음으로 넘어간다. 순서는 Phase가 끝날 때마다 다시 정한다.

| Phase | 상태 | 핵심 산출물 | Gate |
|---|---|---|---|
| P0 정리와 기반 | **완료** (PR #61) | 연구물 보관, 핵심 문서 통합, Design Document `pae.design/1`, JSON API(`pae-app`), 시나리오 Fixture S1~S6 | 기존 물리 테스트 통과, S1을 API로 재현, 모든 시나리오가 기록된 현재 상태를 재현 |
| P1 3D/2D 시각 Workspace | **완료** (PR #62, P0와 함께 병합) | 3D Viewer(Port·Mode·반사면 Sag·Beam 튜브·Envelope), Gizmo↔표 동기화, XY/XZ/YZ/Fold 도면과 치수, Preset, 후보 오버레이, SVG/JSON Export, Windows ZIP(Chrome/Edge) | S1 전 과정을 새 화면에서 완료. S2a·S2b는 입력·Preview·실패 원인 표시까지. 도면 좌표가 엔진 값과 1 nm 이내 일치. 기존 Workspace와 R5~R9·R20 의존 자료 보관 |
| P2 후보 생성 v2 | **완료** (PR #63) | 제약 기반 연속 탐색(Envelope·Keep-out·입사각·최소 곡률반경), Pareto 순위, 실행 가능한 Fail 안내 | S2a·S2b(공기 중 Edge 배치)에서 서로 다른 절충의 후보 3개 이상. S3는 수치 안내. 기본 Design 5초 이내 |
| P3 물리 Domain 확장 | **완료** (PR #64, v0.3.0) | 균질 매질·평면 굴절 계면(Glass 상면, Glass 내부 반사면, 매립 WG 깊이), 3D q-tensor(비동일평면·축 회전), 비근축 Scalar 검산(모든 후보 + Guard 밖 연구) | Gate **통과**: S2a·S2b Glass 배치와 Edge 비교, S4 후보 생성(Ray-transfer 검산), S3 비근축 검산. 결과: 국소 이차곡면 반사면은 같은 방향으로 꺾는 배치에서 Coma가 커서 근축 η = 1이어도 비근축 η가 0.3~0.6까지 떨어짐([VALIDATION](VALIDATION.md)) |
| P4 Architecture Family | **완료** (PR #65, #66) | ① Coma 보정 곡면(3·4차 Sag) ② Micro-lens + 두 반사면(단일·양쪽 Lens, Aplanatic 두 면 비구면, Silica/Silicon) ③ Lens 정렬 연구 ④ Family 비교·자동 선택 | Gate **통과**(수용 기준: S5 통과, 같은 입력에서 Family별 최선 후보 비교표). S5 Silicon + Silica Lens 비근축 η 0.987~0.988 Computed. S3 0.986~0.998. S1·S4 보정 곡면 0.9999~1.000·0.994~0.999. `families.lens_two_reflector = compare`로 S1·S2a에서 두 Family 비교표, 선택 규칙(η, 0.01 이내면 소자 수). 미착수로 넘김: Cylindrical Lens(S5가 회전대칭 Lens로 통과), Glass 안 Lens(S2b-1550-glass 얕은 IOX는 Fail 유지) |
| P4b 넘긴 항목 | **완료** (PR #67, v0.4.0) | ① 동시 오차·Active alignment(주광선 Jacobian + 정확한 Gaussian Overlap, Monte Carlo) ② Glass 배치 What-if(`/api/whatif`) ③ Cylindrical Lens는 하지 않음(Port 앞 Lens 편심 허용치가 Lens 형태와 무관하게 ≈ 0.48 w₀라 이득 없음) | S1·S3·S5 Passive 1 dB 이내 6~17 % → 반사면 하나 Active로 0.01~0.44 dB. 비근축과 15 % 이내. S2b-1550-glass는 매립 깊이 0.3 mm 필요 |
| P4c 구조 확장 | **완료** (PR #68, v0.5.0) | ① 유한 Port 몸체(SMF = Ø125 µm Fiber 원통, Chip = 직육면체·반공간, 화면 입력) ② 반사면 0개(자유 전파·직결 Lens 쌍), 1개(+Lens), 3개(가운데 평면, +Lens) Family ③ 두 반사면이 곡률 Guard에서 막히면 Port Lens로 구제 ④ 시도한 구조별 실패 사유 안내 | T1 직결 2 mm → Lens 쌍 η 1.000, T2 20 µm → 자유 전파 0.963, T5 U자 → Lens + 두 반사면 1.000, T6(Lens·두 반사면 끔) → Lens + 반사면 3개 0.998, T3·T4(1 mm, 몸체 충돌)는 구조별 사유 표시 |
| P4d 구조 보강 | **완료** (PR #71) | ① 타원 Mode 직결: 회전 대칭 Lens 쌍 + Cylindrical Lens 2개(한 축 망원경), 원통면 광선 추적 ② Lens 부피 전체를 Port 몸체와 비교(외곽선만 보던 결함 수정) ③ 한쪽 Lens Lens Family(옵션, 측정 후 자동 실행 안 함) | T7(타원 Laser → SSC 직결 3 mm) 0.85 → 0.992. T3·T4는 한쪽 Lens로도 해 없음(정확 Power 없음). 한 평면에 있지 않은 반사면 3개는 대상 배치가 없어 보류 |
| P5 특허·설계 산출물 | **완료** (PR #70, v0.6.0) | ① 특허 도면 FIG. 1~4(흑백 선화, 부호, 부호의 설명·도면 설명 국문/영문) ② 치수 도면(구간 3D 길이, Port 간 거리, 입사각, 부품표, 주기, 표제란) ③ 후보 보고서(HTML → PDF 인쇄) ④ glTF·STL(닫힌 부품 메시) ⑤ 화면 "설계 산출물" ZIP, `/api/export` ⑥ 반사면 Patch 교차 판정(반사면 3개 탐색에 반영) | 18개 시나리오 중 후보가 있는 17개 모두 산출물 생성 (`build_scenarios.py --outputs`). STEP은 요청 시 |
| P6a 다채널 배열 | **완료** (PR #72) | ① `array`(채널 수, pitch, Target pitch, 배열 축) ② 공유 광학: 배열 방향으로 넓힌 반사면·Lens를 채널마다 비근축 추적, 결상 배율·채널 순서·주광선 각(텔레센트릭)·인접 Crosstalk ③ 채널별 광학: 가운데 광학 복제, 소자를 pitch로 잘라 손실 계산 ④ 두 반사면 탐색에 텔레센트릭 목적 추가 ⑤ 후보 전체를 배열로 평가해 최악 채널 η 기준 추천 ⑥ 화면 입력·배열 카드·보고서 | S6(4채널 250 µm): 채널별 광학 0.979. S6-127(8채널 127 µm): 0.44(소자가 pitch보다 넓음). 공유 두 반사면(S1)은 M ≈ −1 결상이지만 주광선 각이 커서 쓸 수 없음 |
| P7a 근접 Lens·1T 기판 | **완료** (PR #73) | ① 근접장 검산(회전 대칭 QDHT 각스펙트럼 + 면 Slab 광선, 원형 Mode) ② 근접 Lens Family: 독립 Lens·기판 면 Lens·끝면 접합 Lens, 지름 = 0.9 × pitch 이하, Aperture 여유 × 1.15(최소 1.0) ③ 축 위 Glass 면·매질을 포함한 근축 설계와 Field 검산으로 Power·위치 다듬기 ④ `lens_design`, `constraints.substrate`(1T 두께·Cavity) ⑤ pitch 한계 진단 ⑥ 직결 Lens 쌍도 Field 검산으로 채택 | S7-A(127 µm, Case A) ≥ 0.90, S7-B(Case B) ≥ 0.90, S7-A50은 물리 한계 수치로 Fail |
| P7b Lens 형태·제조 방식 | **완료** (PR #74), v0.8.0 | ① 제조 프로파일 7종(사용자 6분류: 유리 MLA, 폴리머 3D 프린트·NIL, Fiber 끝 GRIN, Si, Glass molding, Glass injection molding), 재료·형태·제약마다 공개 문헌 출처 또는 가정 표시 ② GRIN Fiber Lens(분할 단계 Field 검산) ③ 기판 면에 다른 굴절률 층으로 만든 Lens(입사·출사 면) ④ 한쪽 면 Lens(판 위 평면-볼록) ⑤ 방식별 설계 또는 불가 사유 비교표(화면·보고서) | Gate **통과**: S7-A·S7-B에서 7종 모두 Source·Target 쪽 설계 η 또는 수치 사유. 타원 Mode Field 검산·Case B 반사면 결합은 P10으로 넘김 |
| P8 2D 배열 | **완료** (PR #75) | ① `array.rows`·`row_pitch_um`(행 × 열, 최대 64채널, 1×48·2×24·6×8) ② 공유 광학 2D 확장(두 축으로 넓힘·자름, 2D 결상 위치, 두 축 텔레센트릭 목적) ③ 근접 Lens 배열: 작은 pitch로 지름 제한, 이웃 Lens로 들어가는 빛(Target 쪽은 Source Lens 테두리 회절 포함 Field) ④ 배열 위치 오차 Monte Carlo(채널·Lens·Target 위치, 배열 횡·축·회전, 오차별 기여) ⑤ FAU 몸체(Fiber 배열 Port는 V-groove 블록 상자) ⑥ 채널 지도(화면·보고서) | Gate **통과**: S8-A(6×8·127 µm Case A) 최악 채널 η 0.9975, 최악 채널 손실 p90 0.77 dB, Crosstalk 상한 −69 dB. 타원 Mode Field 검산·Case B 반사면 결합은 P10으로 |
| P9 손실·Total Coupling | **완료** (PR #77), v0.9.0(P8~P10 포함) | ① 후보마다 주광선을 따라 면별 평면파 Fresnel(무코팅·AR 잔류 반사율), 반사면(금·은·알루미늄 복소 굴절률 공개 문헌, TIR, 이상 반사), Fiber Port 끝면, 매질 흡수(dB/mm 입력) ② 3D 편광 광선 추적(Chipman P 행렬)으로 입력 편광별 Total Coupling, PDL, Target 축에 남는 편광 ③ 손실 분해표(화면·보고서), 후보 표 Total 열 ④ 배열 채널별 dB Budget(채널 η·위치 오차 p90 + 고정 손실) | Gate **통과**: 손실 분해표(전 시나리오), 공개 문헌 비교 1건(금 반사율 Johnson & Christy 대 Olmon 2012: 1310 nm 0.75 %, 1550 nm 0.6 % 차이·원인 기록) |
| P10 Field Import·Grating | **완료** (PR #78), v0.9.0 | ① Sampled Field Port(2D 복소 배열 → 최적 Overlap Gaussian: MFD·곡률·중심·기울기, Gaussian 성분을 손실에) ② Grating Coupler Port(격자 방정식 방출각, 균일 격자 지수 감쇠 근접장, Target은 상반성으로 도착 방향) ③ 타원 Mode 근접장 검산(주축별 분리 계산) ④ 근접 Lens에 평면 Fold 반사면(두 축이 만나는 곳, 펼친 축으로 설계·검산, 반사면 크기·Lens 간섭) ⑤ S10-B(Case B Fold + Grating), S10-F(Sampled Field SSC) | Gate **통과**: 해석해 대비 Gaussian 복원 성분 차이 < 1e-6, 균일 격자 80.10 % 대 해석 0.80098(차이 1.3e-4), 타원 검산 대 ABCD ≤ 1e-3. Grating 예제 S10-B η 0.9999·Total 1.79 dB |
| P11 검증·마무리 | **완료** (PR #79, 12/3), **v1.0.0**(일정 앞당김) | ① 공개 문헌 비교 2건(3D 프린트 Lens: L1 Xu 2023 FaML 쌍, L2 Dietrich 2018 SMF 끝면 Lens) ② Lens 없는 Port + 결상 접합 Lens, Lens 재료 굴절률 지정, Family 순위 Total Coupling 선택 ③ 한 면 Lens Conic 부호 수정 ④ Faceted STEP(AP214) ⑤ 독립 계산 단계 프로세스 병렬(결과 동일) ⑥ v1.0 문서(범위·한계·기능 지도) | 비교 차이·원인 기록: L1 예측 0.42 대 실측 1.44 dB(Edge coupler 전이 ≈ 1.0 dB, 저자 분해), L2 0.31 대 0.6 dB(형상·정렬). 계산 시간(CI 4 vCPU): 일반 28개 중 24개 1분 이내(초과 T6 94·L1 85·S7-A50 79·T7 75 s), 제조 비교 S7-A 132 s·S7-B 142 s([VALIDATION](VALIDATION.md)). Gate **통과**: 전체 CI 통과 |
| P12 성능·검증 보강 | **완료** (PR #82, 12/7), **v1.1.0** | ① 계산 시간: Lens 설계 작업·반사면 3개 탐색 행·Near-match 시도를 Pool 작업으로(결과 동일) ② 광선 검산 유효범위 시험(곡면 반사면이 Waist에서 10 z_R 안이면 범위 밖) ③ 반사면 하나 Physical Optics(Kirchhoff) ④ 반사면 문헌 비교 2건(L3·L4, Dietrich 2018 TIR 반사면) ⑤ Mode Profile 변화 창(소자별 직전·직후 Mode, w(z), 도착 Beam 대 Target, 분해, 한국어 설명) ⑥ Port 내부 손실(Edge coupler, 입력값) ⑦ 근접 Lens 형상 공차(Field 검산, ±1 dB 허용치, Monte Carlo) | L3 예측 0.36 대 실측 0.6 dB, L4 0.49 대 1.1 dB. 맹점 표(a = z_R 광선 0.009 대 PO 0.996), PO 해석해 비교 1 % 이내. 형상 공차: ±1 dB 허용치 재검산 1 ± 0.06 dB, 낮은 NA에서 근축과 손실 곡률 비 0.89([VALIDATION](VALIDATION.md)) |
| P13 조작성·사용 편의 | **완료** (PR #84), **v1.2.0** | ① 기본 편집 틀(되돌리기·자동 저장·한국어 오류 안내·단위 입력·Snap) ② 물체·재질(크기 있는 Substrate, PIC·FAU·Fiber·Lid 물체, 장면 목록, 재질 라이브러리·내 재질, Substrate 범위 검사) ③ Port 배치(물체 면에 붙이기, 회전, 각도·기준점 입력, 배열 표시, 2D 끌기) ④ 즉시 피드백(Beam 원뿔, 배치 점검, 진행·취소, 측정, 치수, 보기·단면) ⑤ 결과 편집(요소 이동 평가, 한 요소 보정, 후보 비교) ⑥ 화면(단계 표시줄, 기본·고급, 안내, 템플릿, 단축키) | U1-Package, `test_p13_usability`, Browser U1 블록([VALIDATION](VALIDATION.md)) |

## 시나리오 현재 상태 (P4 Gate, 2026-11-25 측정)

| ID | 내용 | 현재(근축 η / 비근축 η → 보정 곡면 η) | 다음 목표 |
|---|---|---|---|
| S1 | SMF → SMF, 90° Fold | Exact 3개, η 1 / 0.32~0.58 → **0.9999~1.000** | — |
| S2a-1310 | SMF-28 → LDW(Sun 2021, 11 × 18 µm) | Near-match 3개, η 0.985~0.995 / 0.91~0.96 → 0.985~0.995 | — |
| S2a-1550 | SMF-28 → LDW(Desmet 2021, 12.8 × 12.1 µm) | Exact 4개(4.68~7.40 mm), η 1 / 0.993~0.999 → 0.999~1.000, 정렬 민감도 3.6~4.3 dB | — |
| S2b-1550 | SMF-28 → IOX(Brusberg 2012, 18.8 × 12.0 µm) | Near-match 3개, η 0.981~0.990 / 0.958~0.986 → 0.980~0.990 | — |
| S2a-1310-glass | 수직 SMF → Fused silica 1.1 mm → 매립 LDW 0.5 mm | Near-match 1개, η 0.983 / 0.916 → 0.956 | — |
| S2a-1550-glass | 수직 SMF → Fused silica 2.0 mm → 매립 LDW 0.5 mm | Exact 4개(3.53~4.60 mm), η 1 / 0.89~0.95 → 0.97~0.98, 정렬 민감도 6.8~8.9 dB | — |
| S2b-1550-glass | 수직 SMF → D 263 1.1 mm → 얕은 IOX 0.02 mm | Fail: 마지막 반사면이 도파로 86 µm 안에 있어야 해 입사각 70° 초과. Lens도 못 풂(Fiber–상면 0.1 mm). What-if: 매립 깊이 0.3 mm면 후보, 두께 3.3 mm·Fiber 높이 1.6 mm까지는 안 됨 | 실제 매립 깊이 확인 |
| S2b-1550-glass-deep | 같은 IOX를 0.3 mm 매립(가정), 2.0 mm | Exact 3개(3.31~3.90 mm), η 1 / 0.79~0.85 → 0.94~0.95 | — |
| S3 | SiPh SSC 3 µm → SMF | Computed: Lens + 두 반사면, 비근축 η 0.986~0.998, Lens 1 dB 편심 0.7 µm | Lens 제작 공차·Active alignment 모델 |
| S4 | PIC Edge → 측면으로 비켜 선 수직 Fiber | q-tensor Near-match 4개, η 0.995~0.9996 / 0.47~0.54 → **0.995~0.999** | — |
| S4-glass | 수직 SMF → Glass → 옆으로 1 mm 비켜 선 매립 LDW(평면 밖) | q-tensor Exact 4개, η 1 / 0.91~0.94 → 0.985~0.991 | — |
| S5 | Laser 1.5 × 3.5 µm → SSC 3 µm | Computed: Silicon Lens + 두 반사면 + Silica Lens, 비근축 η 0.987~0.988, L1 1 dB 편심 0.38 µm | AR 코팅(Silicon 무코팅 투과 0.48), Active alignment 모델 |
| S6 | Channel 배열 → FAU | S6(250 µm) 채널별 광학 0.979, S6-127(127 µm) 0.44 | P8(2D 배열) |
| S7-A | Case A: FAU 1×8·127 µm → 1T 기판 옆면 Lens → 유리 1.0 mm → SSC 3 µm | 근접 Lens 직결 Field η 0.9975(기판 옆면 Lens Ø 104 µm + SSC 앞 독립 Lens Ø 78 µm), 8채널 동일. 제조 방식 7종 비교: 최고 0.998(NIL 면 Lens + Si 한쪽 면 Lens), 5종 설계·2종 수치 사유 | P8(2D 배열) |
| S7-A50 | Case A, 50 µm pitch | Fail: Ø ≤ 45 µm Lens의 평행광 유지 0.35 mm < Port 간 0.85 mm(환산) | P8(SSC 확대·끝면 Lens 비교) |
| S7-B | Case B: 기판 Glass WG → Cavity 벽 Lens → SSC 3 µm | 근접 Lens 직결 0.998(Cavity 벽 Lens Ø 75 µm + 독립 Lens Ø 46 µm), Cavity 안. 제조 방식 7종 비교 최고 0.9996 | P8(반사면 결합) |
| L1-FaML | 문헌: SMF-28 → 인쇄 Lens 쌍(n 1.53) → SiP 2.5 µm (Xu 2023) | 근접 Lens 쌍 η 0.994, Total 0.42 dB 대 실측 1.44 dB | — |
| L2-Facet | 문헌: InP Laser 3.0 µm → SMF 끝면 인쇄 Lens(n 1.52) (Dietrich 2018) | Laser 쪽 Lens 없음 + 결상 접합 Lens η 0.972, Total 0.31 dB 대 실측 0.6 dB | — |

비근축 η는 같은 처방(국소 이차곡면)을 근축 근사 없이 계산한 값이다([PHYSICS](PHYSICS.md)). S2 계열은 모두 Port 뒤 공간 제약(기본)을 적용한 값이다. Glass 배치의 두께·깊이·수평 거리는 가정 값이며, 두께에 따른 변화는 [VALIDATION](VALIDATION.md)에 있다. 제약을 끄면 되접힌 배치에서 Exact 해가 더 나온다.
