# Decision Log

새 항목을 위에 추가한다. 항목당 10줄 이내: 새로 가능해진 설계 판단, 주요 기술 선택, 남은 한계.
2026-11-24 이전의 Milestone 기록(M1~M7-R28)은 [history/](history/)에 있다.

## 2026-12-09 · P13 조작성·사용 편의 (`phase/p13-usability`)

- **가능해진 판단**: Substrate 재질·크기와 PIC·FAU·Lid 같은 물체를 놓고, Port를 물체 면에 붙이거나 3D·2D에서 끌어 배치한 뒤, 막힘·겹침을 설계 전에 확인한다. 결과의 반사면·Lens를 옮겨 손실을 다시 보고, 한 요소로 보정하고, 두 후보를 겹쳐 비교한다.
- **기술 선택**: 문서는 그대로 자기완결(붙임 Port도 위치·방향을 문서에 씀). 물체는 축 정렬 상자·원기둥이고 Keep-out으로만 계산에 들어감(Port를 담은 물체는 제외). Substrate 크기는 설계 후 검사(밖이면 표시·순위 뒤·같은 Family 재선택).
  재질은 공개 분산식 라이브러리를 서버가 주고 브라우저가 같은 식으로 계산, 사용자 재질은 브라우저에만. 설계는 Job(진행·취소는 단계·Pool 작업 경계에서), 결과 편집은 P4b 정렬 모델 재사용(정확 추적 + 선형 + 광선 검산).
- **편의**: 되돌리기·자동 저장·최근 파일·템플릿, 단위 입력, 한국어 오류 안내와 칸 이동, Snap, 단계 표시줄, 기본·고급 모드, 안내, 단축키.
- **한계**: 여러 매질을 지나는 광학(물체 경계 굴절)은 없음(Substrate 한 장). 물체 회전 없음, 원기둥은 외접 상자. Substrate 옆면 검사는 주광선·면 기준(Beam 폭 제외). 결과 편집의 중심 광선 손실은 초점 변화 제외.
- **v1.2.0 Release 보강**: 진행 조회 응답 하나가 끊기면 결과를 잃던 문제 — 끝난 Job은 최근 8개까지 서버에 남기고, 브라우저는 조회 실패를 8번까지 재시도. Job 오류는 서버 콘솔에 Traceback. Browser check는 오류·시간 초과 때 앱 상태를 기록.

## 2026-12-06 · P12 성능·반사면 검증·Mode Profile (`phase/p12-performance-validation`)

- **가능해진 판단**: Mode가 소자를 만날 때마다 크기·파면이 어떻게 바뀌고, Target 직전 도착 Beam과 Target Mode가 크기·곡률 중 무엇으로 어긋나는지 한 창(카드·크게 보기·보고서)에서 한국어로 본다.
  3D 프린트 TIR 반사면 문헌(Dietrich 2018) L3 SMF→SMF 0.36 대 실측 0.6 dB, L4 VCSEL→SMF 0.49 대 1.1 dB.
- **발견·수정**: 근축 곡률 반사면이 Waist에서 몇 z_R 안이면 광선(Debye) 검산이 크게 낮다(a = z_R: 0.009 대 Physical Optics 0.996). 곡면 반사면이 10 z_R 안이면 `Outside domain`, 근축 η 사용·곡면 보정 안 함.
  Lens는 제외(광선 설계·P7a Field 비교로 오차 작음), Lens Family는 P4 채택 규칙 유지 + 경고. 반사면 하나는 독립 Scalar Kirchhoff(Physical Optics)로 η. 영향: S2b-1550-glass-deep·S4-glass·T3·T4 값(선택 후보 동일).
- **기술 선택**: 반사면 하나 Family의 반사면 뒤 Beam을 정방향으로 그림(이전: Target Mode 역전파). 분해의 k는 도착 매질 기준. 계산 시간: Lens 설계 작업·반사면 3개 탐색 행·Near-match 시도 묶음을 Pool 작업으로(해시로 결과 동일 확인).
- **Edge coupler·Lens 공차**: Port 내부 손실은 계산하지 않고 입력값(`losses.port_internal`, 출처 포함)으로 Total·PDL에. 근접 Lens 선택 후보는 곡률·Conic·r⁴ 형상(PV 0.3 µm, Gao 2025)·두께·수축을 바꿔 Field 검산을 다시 돌려
  항목별 ±1 dB 허용치(Bracket Secant, 형상이 깨지면 그 한계 표시)와 Monte Carlo(100회). 예제의 가장 민감한 항목은 3D 프린트 접합 Lens의 몸체 길이(±4.5~5.3 µm에서 1 dB).
- **한계**: 두 반사면 이상 범위 밖 후보는 근축 η라 낙관적일 수 있음(Physical Optics 없음). 문헌 비교는 반사면 위치·높이 가정. 반사면·P4 Lens의 형상 공차, 비회전 형상 오차, 거칠기·VCSEL 비 Gaussian 성분은 모델 밖.

## 2026-12-02 · P11 검증·마무리 (`phase/p11-validation`)

- **가능해진 판단**: 3D 프린트 Lens 문헌 2건(L1 Xu 2023 FaML 쌍 1.44 dB, L2 Dietrich 2018 SMF 끝면 Lens 0.6 dB)과 엔진 예측(0.42·0.31 dB)을 항목별로 비교한다.
  모델 안 항목(Mode·Fresnel·끝면)은 저자 분해와 맞고, 차이(1.0·0.3 dB)는 Edge coupler 전이·인쇄 형상·정렬 같은 모델 밖 항목이다. 부품 전체를 Faceted STEP으로 CAD에 넣는다.
- **기술 선택**: Lens 없는 Port(`none`) + 반대쪽 결상 접합 Lens(근축 t·φ 정확해 → Cartesian Oval Fit → 근접장 다듬기), `lens_design.material_index`,
  `families.rank = total`(Total Coupling으로 Family 선택, 기본은 이전과 같은 Mode η). STEP은 OpenCascade 없이 FACETED_BREP(AP214) 직접 작성(사용자 선택 A).
- **수정**: 한 면 Lens Conic 부호(P7a~P10은 κ = −(n₁/n₂)², 맞는 값 −(n₂/n₁)²). SSC급 NA에서 접합 Lens η 0.72 → 0.99. 시나리오 상태 불일치 0건.
- **계산 시간**: 독립 단계(Lens 형태·Pair Field 검산, Lens 계통 Fit, 후보 검산·보정, Guard 연구, Aplanatic 시작점)를 Spawn 프로세스 Pool로(순서·결과 동일, 해시 비교). 작업당 수십 ms인 Near-match 시도는 CI에서 전달 비용이 더 커(S2b-1550 3.5 → 14 s) 직렬로 두고, 시간 예산이 있는 What-if도 직렬.
  서버·런처·Fixture 빌더만 켬(`PAE_WORKERS`, 기본 코어 − 1, 최대 8). 라이브러리 호출은 직렬.
- **한계**: 문헌 비교는 Lens 간격·작동거리를 가정. 엔진은 실측보다 낙관적이며 Edge coupler 내부·형상 오차는 Uncomputed. STEP 곡면은 삼각형 면.

## 2026-12-02 · P10 Field Import·Grating (`phase/p10-field-grating`)

- **가능해진 판단**: Mode Solver 등에서 뽑은 Sampled Field나 Grating Coupler(주기·n_eff·감쇠 길이)를 Port로 넣어 설계·손실을 본다. 근접 Lens가 평면 Fold 반사면을 끼고(Case B → 위쪽 PIC Grating),
  타원 Mode도 근접장으로 검산한다.
- **기술 선택**: Field는 최적 Overlap Gaussian으로 바꿔 기존 엔진에 넣고 Gaussian 성분만 손실로 곱함(고차 성분의 전파는 안 따라감). 타원 검산은 주축별 원형 계산의 곱(분리 가능 계에서 정확).
  Fold는 반사면에서 축을 펼쳐 같은 동축 설계·검산을 쓰고 World 좌표만 거울 변환.
- **결과**: S10-B η 0.9999, Grating 성분 80.11 %(0.96 dB), Total 1.79 dB(무코팅 Lens 0.59, 금 Fold 0.09, WG 끝면 0.15). S10-F Sampled sech SSC 성분 99.4 %, Total 0.79 dB.
- **한계**: 반사면 Family는 Fold·Field Port와 함께 쓰면 Ambient 경로만(기판 안 Grating 경로 없음). 회전된 타원 Field는 t·s 축에 맞춘 Gaussian으로만 맞춤. 타원 검산은 수차의 축 사이 교차 항 없음.

## 2026-12-02 · P9 손실·Total Coupling (`phase/p9-losses`)

- **가능해진 판단**: 후보마다 Mode η 외에 Fresnel(무코팅·AR), 반사면 재료(금·은·알루미늄·TIR), Fiber 끝면, 흡수를 곱한 Total Coupling과 편광별 값·PDL·편광 회전을 본다.
  배열은 채널별 dB Budget(채널 η 또는 위치 오차 p90 + 고정 손실)을 본다.
- **기술 선택**: 주광선 위 평면파 계수(빔 각도 분포 무시), 3D 편광 광선 추적(Chipman P 행렬, 반사는 복소 진폭)으로 평면 밖 꺾임의 편광 섞임까지. 금속 n, k는
  Johnson & Christy(Au·Ag), Rakić(Al) 공개 표(CC0). AR 잔류 반사율 0.25 %와 흡수 0은 가정·입력. 순위는 Mode η 그대로(Total은 별도 열).
- **결과**: 무코팅 Si Lens는 면당 30.9 % 반사라 S5 3.7 dB, T7(Si Cylindrical 포함 8면) 9.95 dB → AR이면 0.12 dB. S8-A 0.76 dB(AR 0.21 dB). S4-glass는 평면 밖 경로가 편광을 돌려 Target 축에 59 %만 남음.
- **한계**: 다중 반사(Etalon), 코팅 분산·각도 의존, 산란, 빔 각도 분포에 따른 Fresnel 변화는 없음. 배열 고정 손실은 가운데 채널 주광선 값. SSC 등 비 Fiber Port 끝면은 굴절률을 넣어야 계산.

## 2026-12-01 · P8 2D 배열 (`phase/p8-2d-array`)

- **가능해진 판단**: FAU를 행 × 열(최대 64, 예: 48 = 1×48·2×24·6×8)로 넣으면 근접 Lens 배열의 최악 채널 η, 위치 오차 Monte Carlo(최악 채널 손실 p50·p90·p99,
  오차별 기여, 채널 지도), 이웃 Lens로 들어가는 빛 상한을 준다. 공유 광학(P6a)도 두 축으로 넓혀 채널마다 비근축 추적하고, 2D 배열이면 두 축 텔레센트릭 Relay를 찾는다.
- **기술 선택**: Monte Carlo는 근축 무게중심 추적(편심 소자는 자기 축 기준으로 굴절)과 offset·tilt Gaussian Overlap 닫힌 식, 공칭 근접장 η에 비율로 곱함(2000회 0.1 s).
  Crosstalk의 Target 쪽은 근접장 Field를 이웃 Lens 면까지 넓은 창으로 옮겨 이웃 원판 위 전력을 적분(Source Lens 잘림 회절 포함, 격자 2배에서 15 % 변화).
- **결과**: S8-A(6×8·127 µm) η 0.9975, 최악 채널 손실 p90 0.77 dB, −69 dB. S8-A2(2×24·250 µm) p90 1.18 dB: 넓은 배열은 배열 회전 0.2 mrad(가정)가 모서리 채널에서 0.58 µm가 된다.
- **한계**: 위치 오차 σ는 G.652 코어 동심도 외에는 가정. 반사면 Family 배열은 위치 오차 Monte Carlo 없음. FAU 블록 여유(1.0·0.5 mm)는 가정. 타원 Mode Field 검산·Case B 반사면 결합은 P10으로.

## 2026-12-01 · P7b Lens 형태·제조 방식 (`phase/p7b-fabrication`)

- **가능해진 판단**: `lens_design.fabrication`을 켜면 같은 배치를 제조 방식 7종(사용자 6분류, 폴리머는 2PP 3D 프린트와 NIL로 나눔)의 재료·형태·제약으로 각각 설계하고,
  방식마다 Source·Target 쪽 최고 근접장 η 또는 만들 수 없는 수치 사유를 표로 준다. 제약 값마다 공개 문헌 출처, 근거가 없는 값은 "가정"으로 표시.
- **새 형태**: GRIN Fiber Lens(IEC A1b, 축 방향 2 µm 분할 단계 Field 검산), 기판 면 위의 다른 굴절률 층 Lens(입사·출사 면), 판 위 한쪽 면 Lens(Si·유리 MLA).
- **발견**: SSC 3 µm 발산에서 저굴절률 한쪽 면·단일 면 Lens는 가장자리 두께가 음이 되거나 Ø 상한을 넘는다. Si(n 3.5) 한쪽 면 Lens는 0.998. GRIN 1/4 pitch 263 µm는 S7-A 공기 간격 195 µm보다 길다.
- **결과**: S7-A 최고 0.998(NIL 면 Lens + Si), S7-B 0.9996. 5종은 설계, 2종은 수치 사유: GRIN(1/4 pitch 263 µm > 공간 195 µm, SSC·WG는 Fiber 아님), Glass molding(Ø ≥ 100 µm 가정 > SSC 쪽 Ø 72~91 µm, 두꺼운 Lens가 공간 밖).
- **한계**: 프로파일 값은 공개 문헌·가정이며 공정 공차·형상 오차는 손실에 넣지 않았다. 타원 Mode Field 검산, Case B 반사면 결합은 P8로 넘김. 비교는 시나리오당 약 4분.
  Lens 테두리 회절 무늬가 큰 Field(SSC Lens 쌍 1 mm)는 Slab 광선 사상이 접힘 한계 경계에서 흔들려(0.86~0.91·Invalid) P7a 검사 예제를 바꿈. 새 예제도 테두리 접힘 판정이 Aplanatic 맞춤의 플랫폼 차이로 흔들려 η·수렴만 검사. 보강은 P11.

## 2026-12-01 · P7a 근접 Lens·1T 기판 (`phase/p7a-close-lens`)

- **범위**(사용자 승인 11/30, [개발 계획](https://claude.ai/artifact/EW8sewDYyLedRAbKsccwtN)): 기판은 1.1T → thinning 후 약 1.0T. Case A(FAU가 기판 옆면에 붙고 Lens가 그 면 안), Case B(기판 waveguide → Cavity 안 광학계 → PIC).
  FAU pitch 50·127·250 µm(여러 층 가능), SSC 3 µm 기본·7 µm 이상 가능. 제조 방식 6종은 P7b, 2D 배열은 P8, 검증은 공개 문헌.
- **근접장 검산(`wave.py`)**: 기존 비근축 검산은 Port 점에서 나온 광선으로 각스펙트럼을 옮겨, Lens가 Port의 원거리 영역(10 z_R)에 있어야 한다. 근접 Lens는 2~6 z_R이라
  회전 대칭 Field(Order-0 QDHT 각스펙트럼, 비근축 정확)로 바꿨다. 곡면은 얇은 Slab(≲ 30 µm) 안에서만 국소 위상 기울기 광선으로 건넌다. 2D WPM은 급한 고굴절률 면에서 에너지가 1~2 % 늘어 버렸다.
- **발견**: 광선 검산은 Lens 사이 평행광의 회절(두 Waist가 떨어진 경우)을 보지 못한다. SSC Lens 쌍 1 mm에서 광선 0.9998, Field·근축 0.89. 그래서 직결 Lens 쌍(P4c)도 원형 Mode면 Field 검산으로 채택한다(T1 결과 불변).
- **설계**: Lens 형태 3가지(독립 Lens = P4 Aplanatic, 기판 면 Lens = 단일 원뿔면 κ = −(n₁/n₂)², 끝면 접합 Lens). 지름은 0.9 × pitch(또는 입력) 이하, 여유는 고정 × 1.6 대신 × 1.15(최소 1.0) × 2.63 w.
  쌍은 근축 Overlap(매질 포함 ABCD)로 고른 뒤 Field 검산으로 Power·위치를 다듬는다. 채택: Field 수렴(3e-3), η ≥ 0.95, 몸체·기판·Cavity 통과.
- **측정**: S7-A(127 µm, Case A) Field η 0.9975(근축 0.995): 기판 옆면 Lens Ø 104 µm(f 183 µm) + SSC 앞 독립 Lens Ø 78 µm(용융 실리카, SSC에서 45 µm), 8채널 동일, 기판 상·하면 여유 448 µm. S7-B(Case B) Field η 0.998: Cavity 벽 Lens Ø 75 µm + 독립 Lens Ø 46 µm(SSC에서 26 µm), Lens 모두 Cavity 안. S7-A50(50 µm) Fail — Ø ≤ 45 µm면 평행광이 0.35 mm(환산)만 유지되는데 Port 간 0.85 mm.
  단일 원뿔면은 SSC 3 µm급 발산(유리 안 0.19 rad)에서 η 0.72에 그친다(진폭 분포 왜곡) → SSC 쪽은 양면 비구면 독립 Lens가 필요하다.
- **안 한 것**: 타원 Mode의 Field 검산(P7b), 제조 프로파일 6종(P7b), 2D 배열·배열 공차(P8), Fresnel·코팅(P9). Field 검산 수렴 기준은 3e-3으로, 광선 검산(1e-4)보다 넓다.

## 2026-11-30 · 남은 개발 정리와 일정 (사용자 결정)

- 1T = 기판 두께(1.1T, thinning 후 약 1.0T). FAU pitch 50·127·250 µm, 1D와 여러 층(48채널 = 1×48, 2×24, 6×8). SSC 3 µm 기본, 7 µm 이상 가능.
  제조 방식: 유리 MLA, 폴리머(3D 프린트·NIL), Fiber 끝 Lens·GRIN, Si Lens, Glass molding, Glass injection molding. 검증은 공개 문헌.
- 일정: P7a 12/1~12/11, P7b 12/14~12/24(v0.8.0), P8 2D 배열 12/28~1/8, P9 손실 1/11~1/20(v0.9.0), P10 1/21~2/3, P11 2/4~2/19(v1.0.0, 2027-02-19). 1주 지연 시 2/26.

## 2026-11-30 · P6a 다채널 배열 (`phase/p6a-array`)

- **순서**(사용자 승인 "바로 다음 개발"): P4d 다음으로 제안한 P6a. Field Import는 P6b로 나눴다.
- **모델**: 설계한 후보가 가운데 채널이다. 채널은 각 Port의 배열 축(기본 Source Sagittal 축, Target은 같은 방향)으로 pitch만큼 늘어선다.
  모든 후보는 정렬 연구용 광선 모델(System)을 이미 갖고 있어서, 그 소자 목록으로 채널을 계산한다. 새 물리 근사는 없다(같은 비근축 Overlap, 잘림 포함).
  - 공유 광학: 소자를 배열 방향으로 넓혀 모든 채널이 같이 쓴다. 각 채널 주광선이 Target 면에 닿는 위치로 결상 배율·채널 순서를 구한다.
    각 Source 채널은 가장 가까운 Target 채널로 보낸다. 결상 위치에 Target을 둔 경우의 η도 함께 준다.
  - 채널별 광학: 가운데 광학을 채널마다 복제한다. 소자가 pitch보다 넓으면 ±pitch/2로 자른 η와, 이웃으로 새는 빛(상한)을 준다.
    Target 배열이 Source 배열의 평행 이동일 때만 성립한다.
- **텔레센트릭 목적**: 공유 광학에서 바깥 채널이 기울어 나가지 않으려면 relay가 배열 축으로 afocal(C = 0, 4f)이어야 한다.
  배열 문서에서만 두 반사면 탐색에 |C| 최소 후보를 추가한다. 배열이 없으면 결과는 이전과 같다.
- **선택**: 배열 문서는 정확해·Lens 후보 전체(최대 10개)를 배열로 평가하고, 최악 채널 η가 가장 높은 후보를 추천한다(`array.recommended_candidate_id`).
  단일 채널 선택은 바꾸지 않았다. 화면의 "이 후보 보기"로 고른다.
- **측정**:
  - S6(SSC → SMF, 4채널 250 µm): 공유 광학은 Lens를 넓히면 축 밖 광선이 Aspheric 범위를 벗어나 0이었다. 채널별 광학(잘림 포함)은 0.979다.
  - S6-127(8채널 127 µm): 0.44. Lens Ø 0.67 mm가 pitch의 5배다.
  - S1 두 반사면 공유: 결상 M ≈ −1(채널 순서 뒤집힘)이지만 주광선 각이 63 µm에서 40 mrad라 SMF(발산 0.09 rad)에 못 쓴다. 텔레센트릭 4f 해는 탐색 범위(분리 거리의 4배) 밖이었다.
- **안 한 것**: 배열 위치 오차(코어 위치 편차) Monte Carlo, 편광, 채널별 Port 몸체(FAU 홈) 간섭, 3D 화면의 채널 표시.

## 2026-11-30 · P4d 구조 보강 (`phase/p4d-structures`)

- **범위**(사용자 승인): 한쪽 Lens, Cylindrical Lens, 한 평면에 있지 않은 반사면 3개. P5(PR #70)를 먼저 병합하고 그 위에서 진행했다.
- **Cylindrical Lens**: 회전 대칭 Lens는 두 축을 같은 비율로 바꿔 타원 Mode의 종횡비가 남는다(직결 0.85). Lens 쌍 사이 평행광 구간에 Cylindrical Lens 1개를 두는 방식은
  단일 Lens Mode 정합 조건(f > πw₁w₂/λ ≈ 10 mm)을 2 mm 안에서 만족하지 못했다. 그래서 같은 축의 Cylindrical 2개(한 축 망원경)로 했다.
  Lens 쌍 θ'와 망원경 위치·곡률을 함께 최적화하고, 원통면을 실제 원통으로 추적해 같은 비근축 규칙(수렴, η ≥ 0.95)으로 채택한다.
  구면 원통의 수차를 작게 두려고 반폭/|f| ≤ 0.2로 제한했다. 이 제한이 없으면 근축 해가 f 40 µm급의 비현실적 Lens로 갔다.
  T7(3 mm): 0.992. 2 mm에서는 0.944로 채택 기준에 조금 못 미친다.
- **Lens 몸체 검사 결함 수정**: Lens가 다른 Port 몸체와 겹치는지를 외곽선 점으로만 봐서, Fiber가 Lens 옆면을 관통해도 통과했다. 이제 Lens 부피 전체(경계 원기둥·상자 격자)를 검사하고,
  설계 전에 근축 Lens가 다른 몸체 안에 있으면 그 θ'를 건너뛴다.
- **한쪽 Lens(측정 결과)**: T3·T4에서 처음에는 한쪽 Lens 해가 나왔지만 위 결함 때문이었다. 고친 뒤에는 한쪽 Lens도 실제 정확 Power가 없거나(no real exact-q power) Near-match η ≤ 0.76(미수렴)이었다.
  같은 SMF 쌍에서 한쪽만 키우면 다른 쪽 반사면이 강한 곡률로 다시 모아야 하기 때문이다. 실행 시간만 2분 늘어 자동 실행에서는 뺐고, `lens_family(sides=…)` 옵션으로 남겼다.
- **한 평면에 있지 않은 반사면 3개: 보류**. 남은 실패 배치(T3·T4)는 모두 한 평면 위이고, 한계는 곡률·정확 Power다. 비평면 경로가 필요한 배치를 찾지 못했다.
  구현 방법(가운데 평면 반사면에 대한 거울상 Target으로 두 반사면 문제로 바꾸기)은 적어 두었다. 필요한 배치가 생기면 다시 연다.
- **원통면 추적**: `refracting_surface(..., profile, half_length)`. 처짐은 profile 방향 좌표만으로 계산하고, 유효 구경은 직사각형이다. 기존 회전 대칭 면은 그대로다.

## 2026-11-29 · P5 특허·설계 산출물 (`phase/p5-outputs`)

- **순서**(사용자 승인): 특허 도면 → 치수 도면 → 후보 보고서 → glTF/STL. 모두 서버(Python)에서 만든다. 화면과 일괄 생성(`build_scenarios.py --outputs`)이 같은 코드를 쓴다.
- **하나의 형상 모델**(`outputs/assembly.py`): 부품마다 부호, 선(edge)과 면(face)을 갖는다. 같은 모델로 SVG·glTF·STL을 만든다. 부호는 10/12 Source, 20/22 Target, 30·32 렌즈, 40·42·44 반사면, 50 빔, 60 기판.
- **특허 도면 규칙**: 흰 배경, 검은 선, 음영·색 없음, 지시선과 부호, 도면 안 설명 글 없음. 시점은 광로 평면 기준, 세계 +Z가 위(수직 Fiber는 수직으로).
  투명 기판은 외곽선만 그려 안의 부품이 보이게 했다. 반사면 기판 두께와 몸체 길이는 그림용 값이다.
- **보고서는 HTML**(인쇄 → PDF): Windows 오프라인 패키지에 PDF 엔진을 넣지 않기 위해서다. 글꼴은 Arial Narrow·맑은 고딕, 흰 배경, 표 유지(사용자 선호).
- **단위**: glTF는 m(glTF 규약), STL·도면은 mm.
- **발견과 수정**: 그림을 그려 보니 반사면 3개 해(T6)에서 반사면 Patch가 빛 닿는 영역 안에서 교차했다. 반사면 3개 탐색에 교차 거절을 넣었다.
  두 반사면 해(S1)의 교차는 빛 닿는 영역 밖이라 주기로만 알린다. 두 반사면 탐색에는 넣지 않았다. 선택 후보에서 침범 교차가 없었고, 기존 결과를 바꾸지 않기 위해서다.
- **비근축 수렴 판정**: CI(SciPy 1.17)에서 T6이 Near-match로 바뀌었다. 원인은 513² 격자 변화가 수렴 기준 1e-4를 살짝 넘는 경로였다. 아직 수렴하지 않으면 1025²로 한 번 더 늘리도록 했다(기준값은 그대로, 정확도만 올림). 이런 경로에서만 12 s 정도 더 걸린다.
- **안 한 것**: STEP(요청 시), 특허 도면의 숨은선 처리는 그리는 순서(Painter)와 볼록 몸체의 뒷면 제거까지만 했다.

## 2026-11-29 · P4c 종료, v0.5.0 Release (PR #68 병합)

- P4c를 병합하고 v0.5.0 Windows 패키지를 게시했다. Windows CI 제한 시간은 45 → 90분(단위 테스트 ≈ 31분 + 패키지 브라우저 검사 ≈ 40분).
- **다음**: P5 특허·설계 산출물. 순서는 특허 Figure → 치수 도면 → 후보 보고서 → glTF/STL(사용자 승인).

## 2026-11-29 · P4c 구조 확장 (`phase/p4c-topologies`)

- **계기(사용자 질문)**: Port 간격 1 mm 이하, +X → +X 직결, Target이 Source 뒤 등에서 값이 안 나오는 이유. 원인은 두 반사면만 탐색하던 것,
  Port 뒤 반공간 전체를 몸체로 막던 것, 실패 사유가 두 반사면 하나뿐이던 것.
- **Port 몸체**: `constraints.port_bodies`(auto/fiber/box/halfspace/none). auto = SMF Preset은 Ø125 µm Fiber 원통, 그 외는 반공간(이전 방식).
  Lens가 붙은 쪽은 Lens 꼭짓점부터 몸체로 본다(지름 1.1 × Lens). S4는 Fiber 몸체로 Exact가 나온다.
- **Family**: 직결(자유 전파·Lens 쌍), 반사면 1개(+Lens), 반사면 3개(가운데 평면, +Lens)를 더했다. 반사면 3개는 더 단순한 구조가 모두 실패할 때만(20~90 s).
  두 반사면이 곡률 Guard에서 막히거나 Near-match뿐이면 Lens Family를 자동으로 돌린다(같은 비근축 채택 규칙). Frozen Guard는 바꾸지 않았다.
- **안내**: 결과가 약하면(Fail 또는 η < 0.95) 시도한 구조마다 결과·주된 거절 사유를 한 줄로 보인다.
- **한계**: 반사면 3개는 동일평면·가운데 평면 반사면만. 한쪽 Lens만 쓰는 조합, Cylindrical Lens(S5 직결 0.85)는 하지 않았다. T3·T4(1 mm)는 Lens·반사면이 Fiber 몸체와 겹쳐 여전히 Near-match.

## 2026-11-25 · P4b 종료, v0.4.0 Release (PR #67 병합)

- **사용자 결정**: Cylindrical Lens는 하지 않고 병합·Release. 근거: Port 바로 앞 Lens의 1 dB 편심 허용치 ≈ 0.48 × 그 축의 Port Waist로
  Lens 형태와 무관하다(S3 0.7 µm, S5 빠른 축 0.38 µm와 일치). S5는 이미 η 0.988이며 타원 보정은 반사면이 한다.
- **다음**: P5 특허·설계 산출물(순서는 사용자 피드백으로 확정).

## 2026-11-25 · P4b ② Glass 안 Lens 검토 → 배치 What-if (`phase/p4b-deferred`)

- **결론**: S2b-1550-glass는 Lens로 풀리지 않는다. 원인은 마지막 반사면이 얕은 도파로(20 µm) 축 위 86 µm 안에 있어야 하고 그 입사각이 70°를 넘는 것.
  Micro-lens는 Fiber–상면 0.1 mm에 들어갈 수 없고, 상면 곡면 Lens는 발산각 Guard에 먼저 걸린다(실험 후 코드 미반영).
  반사면 Aperture를 상면에서 잘라도(1e-6 꼬리 안) 결과가 같아 정책을 바꾸지 않았다.
- **가능해진 판단**: Glass Fail에서 어떤 가정 배치를 얼마나 바꾸면 되는지. S2b: 매립 깊이 0.3 mm, 두께·Fiber 높이는 무효. `/api/whatif`, 화면 버튼(수십 초, Opt-in).

## 2026-11-25 · P4b ① 동시 오차와 Active alignment (`phase/p4b-deferred`)

- **가능해진 판단**: Passive 조립이 되는지, 어느 소자를 Active 정렬해야 하는지. S1 Passive 90 % 31.7 dB(1 dB 이내 6 %) → M1 위치 Active 0.01 dB.
  S3 Passive 1 dB 이내 13~17 % → Active 0.06~0.08 dB. S5 → M2 기울기 Active 0.36~0.44 dB.
- **모델**: 주광선 Jacobian + 정확한 Gaussian 위치·각도 Overlap(크기·초점 변화 제외). 비근축 계산과 15 % 이내로 확인.
- **가정**: 공차 기본값과 고정 이동, 보정 범위(50 µm, 20 mrad)는 가정값이며 Design Document에서 바꾼다.

## 2026-11-25 · P4 Gate 통과, P4 종료 (PR #66 병합)

- **수용 기준**(재설계 계획): S5 통과, 같은 입력에서 Family별 최선 후보 비교표. 둘 다 충족(S5 Computed 0.987~0.988, `families[]` 비교표).
- **시나리오**: 12개 중 11개 Computed, S2b-1550-glass(얕은 IOX, Glass)만 Fail. 전 시나리오 기대값 일치(`build_scenarios.py`).
- **넘긴 항목**: Cylindrical Lens(S5가 회전대칭 Lens + 토로이드 반사면으로 통과해 필요성 낮음), Glass 안 Lens Family,
  Active alignment·동시 오차 공차. 다음 Phase 순서는 사용자 피드백으로 정한다(P5 특허·설계 산출물 예정).

## 2026-11-25 · P4 4단계: Lens 정렬 연구, Family 비교·자동 선택 (`phase/p4-family-selection`)

- **가능해진 판단**: Lens 후보의 편심·축 방향·기울기 손실과 1 dB 허용치(S3 0.7 µm, S5 L1 0.38 µm), 두 Family의 η·정렬 공차·소자 수 비교.
- **선택 규칙**: 최종 η 최고, 단 0.01 이내면 소자가 적은 Family. 정렬 공차는 규칙에 넣지 않고 표로 보여 준다(판단은 사용자).
- **스위치**: Design Document `families.lens_two_reflector` = auto(기본) / compare / off. compare는 S1·S2a에서 두 반사면을 그대로 선택.
- **관찰**: Lens는 반사면 정렬 민감도를 크게 줄인다(S1 5.67 → 0.70 dB) 대신 Lens 편심 1 dB 허용치 약 2 µm가 생긴다.
- **한계**: 다른 소자를 다시 맞추는 Active alignment, 제작 공차 분포, 동시 오차는 계산하지 않는다.

## 2026-11-25 · P4 3단계: 고NA Lens, 재료, Lens 가림 (`phase/p4-family-selection`)

- **가능해진 판단**: S5(Laser 0.556 rad → SSC)가 Silicon Lens + 두 반사면 + Silica Lens로 Computed(비근축 η 0.987~0.988, 수렴).
- **재료**: Port 발산각 0.39 rad 이하 Fused silica(Malitson), 넘으면 Silicon(Li 1980, λ ≥ 1.2 µm). 무코팅 Fresnel 투과는 정보로만.
- **맞춤**: 광선 부채꼴을 단계적으로 넓히고, 최대 출사 방향 오차로 해를 고름. Clear 구경은 방향 오차 1 mrad 이내 광선까지.
- **검산 수정**: 잘린 광선 옆 Jacobian을 한쪽 차분으로. Hard aperture가 있는 경우 격자 수렴이 정상화(기존 값 변화 ≤ 2e-3).
- **가림**: 다른 구간 Beam과 반사면이 Lens 몸체를 지나면 제약 위반. θ'는 0.005 → 0.0075 → 0.01 순으로, 채택이 나오면 멈춤.
- **한계**: Lens 공차·코팅·분산 미계산. S5 Design 약 35 s.

## 2026-11-24 · P4 2단계 채택 정책: Lens Family를 Computed로 (`phase/p4-coma-correction`)

- **사용자 결정**: Lens Family 후보를 Computed로 올린다. 채택 = 비근축 검산 수렴 ∧ η ≥ 0.95(P4 Gate와 같음) ∧ Lens 몸체가 Keep-out·Envelope 안.
- **범위**: Lens 없는 두 반사면이 발산각 Guard로 실패했을 때만 돈다. 결과 Computed, Family `lens_two_reflector`, 사유 `Lens Family: …`. S3 → Computed(3개).
- **유지**: Frozen Guard(0.1 rad 등)는 그대로다. Lens 뒤 등가 Port가 Guard 안에 있고, Guard 밖인 Lens 구간은 비근축 검산이 판정한다.

## 2026-11-24 · P4 2단계: Lens Family 검토 후보 (`phase/p4-coma-correction`)

- **가능해진 판단**: S3처럼 발산각 Guard를 넘는 Port에서 두 면 비구면 Micro-lens + 두 반사면 배치와 그 비근축 η를 3D/2D로 본다.
  S3 비근축 η 0.984~0.997(3개 모두 수렴). 결과 상태는 Fail 그대로이며 후보는 `lens_review`에만 있다(사용자 결정: 검토 후보로 둠).
- **원리**: Aplanatic 맞춤(평행 출사 + Abbe 사인 조건, EFL·FFD 유지 Bending), 1/e² 각 2.6배까지 맞춰 방향 대응이 접히지 않게 함.
  θ'는 0.005 rad(Lens가 Port에서 Rayleigh 거리 36배). 반사면은 P4 1단계 보정 곡면을 그대로 씀.
- **고친 것**: 비근축 접힘 판정이 잘린 광선 경계의 차분을 접힘으로 세던 문제. 자오면 추적이 Bending을 빠뜨리던 버그.
- **한계**: S5(0.556 rad)는 단일 Lens 한계(0.39 rad) 밖. Lens와 다른 구간 Beam의 가림, Lens 공차·코팅·분산 미계산. S3 Design 시간 약 22 s.

## 2026-11-24 · P4 2단계 착수: Micro-lens 변환기 (연구 중, 화면 미연결)

- **목표**: 발산각 Guard를 넘는 Port(S3 SSC, S5 Laser)를 평볼록 비구면 Micro-lens로 확대해 Guard 안의 등가 Port를 만들고, 기존 두 반사면 탐색으로 Relay를 설계.
- **구현**: 비근축 추적에 회전대칭 비구면 굴절면 추가(평행 평판 측면 이동·근축 행렬·등광로 Collimator 검증). 등가 Port 변환, 렌즈+반사면 전체를 비근축 η로 맞추는 Runner.
- **첫 결과(S3)**: 단일 비구면 등광로 Collimator로 시작하면 전체 비근축 η 0.71, 렌즈 비구면 재조정 후 최고 0.87(미수렴). 한 면만 비구면이면 등광로와 Sine 조건을
  동시에 못 맞춰 각스펙트럼 진폭이 찌그러지는 것이 한계로 보인다. 다음: 두 면 비구면(Aplanatic) 렌즈, 계산 시간 단축(현재 70 s), 그 뒤 화면 연결.
- **정책**: 이 Family의 후보는 비근축 검산으로만 채택하게 되므로, Computed로 셀지는 사용자 결정 사항으로 남긴다.

## 2026-11-24 · P4 1단계: Coma 보정 곡면 (`phase/p4-coma-correction`)

- **가능해진 판단**: 근축 설계를 그대로 두고 반사면에 3·4차 Sag(반사면당 9계수)를 더해 Coma를 없앤 처방과 그 비근축 η를 본다.
  S1 0.32~0.58 → 0.9999~1.000, S4 0.47~0.54 → 0.994~0.999(P4 Gate 통과). Glass 가파른 입사 배치는 0.94~0.99로 오르나 보정량이 크고 수렴 판정이 1e-4를 넘는다.
- **원리**: 선형 위상 모델(2δh·cosθ)로 계수 단계를 제안하고 정확한 재추적으로 채택·보폭 축소, 모델이 빗나가면 정확한 Overlap을 직접 최대화.
  3차 이상 항은 근축 Relay를 바꾸지 않으므로 기존 검산은 유효. 방향 대응이 접히면 Invalid. 보정 곡면은 공간 제약을 다시 검사.
- **정책**: "비근축 Overlap 최대" 역할은 보정 곡면까지 포함한 값으로 정한다. Guard·후보 채택 기준은 바꾸지 않았다.
- **보정 크기·공차**: 1/e² 발자국 안 보정 Sag는 PV 0.01~0.9 µm(모서리 4w에서만 수십 µm), 보정 곡면의 비근축 정렬 손실은 근축 공차와 일치.
- **한계**: 표면 오차와 실제 제작 공정 적합성은 계산하지 않는다. 시간은 Glass 배치에서 최대 약 20 s.

## 2026-11-24 · P3 2·3단계: q-tensor와 비근축 검산 (`phase/p3-glass-media`)

- **q-tensor**: 비동일평면·축 회전 Port는 2×2 복소 q로 푼다. 정확한 해는 2차 모멘트 식의 닫힌 해(최대 4 Branch), Near-match는
  3w·|κ| Guard를 매개변수에 넣은 6변수 최적화. 채택은 실제 곡면 광선의 4×4 Ray-transfer 행렬이 같은 q를 재현할 때(1e-6)만. 동일평면에서는 기존 Branch와 일치.
- **비근축 검산**: 두 Mode의 Scalar 각스펙트럼 + 실제 곡면 광선(Debye 방식). 자유공간 직접 적분과 1e-11 일치, Z형 배치 Coma 상쇄를 재현.
  모든 후보에 비근축 η를 붙이고 "비근축 Overlap 최대" 역할을 추가했다. Guard·채택 기준은 바꾸지 않았다.
- **결과**: 국소 이차곡면 처방은 같은 방향으로 꺾는 배치(S1, S4)에서 Coma가 커서 근축 η = 1이어도 비근축 η 0.3~0.6이다.
  P4 1순위를 Coma 보정 곡면(Conic·Freeform)으로 올린다. S3는 Guard 밖 연구만 표시(최고 비근축 η 0.12), 후보 아님.

## 2026-11-24 · P3 1단계: Glass 매질 (`phase/p3-glass-media`)

- **가능해진 판단**: 수직 SMF → Glass 상면 → Glass 안 두 반사면 → 매립 도파로 배치를 공기 Edge 배치와 같은 화면·지표로 비교한다.
  LDW는 2.0 mm Glass(깊이 0.5 mm)에서 Exact 3개, 1.1 mm에서는 1310 nm Near-match(η 0.983)뿐이다. 깊이 20 µm IOX는 Target 축 위
  반사면이 상면을 넘어 이 Family로는 안 되고(0.3 mm 매립 가정 시 Exact), Glass 배치의 정렬 민감도는 공기 Edge의 약 2배다.
- **원리**: 외부 Port를 상면에서 굴절한 등가 Port(Snell, Coddington q 배율)로 바꾸고, 엔진은 Glass 굴절률의 균질 매질로 변경 없이
  푼다. 반사면은 Glass 안에만 둔다. 외부 구간은 장면 앞·뒤에 붙이고 Fresnel 투과·TIR 가능 여부는 참고로만 표시한다.
- **탐색 정책 `P3-CONTINUOUS-2`**: Beam 가장자리(1e-6 꼬리 반경)가 다른 반사면의 조사 영역을 지나지 않을 것, 주광선 가림은 Patch를
  10 µm + 2 % 키워 검사, 입사각 1° 여유(정렬 검사가 Guard 안에서 돌도록), Near-match 시도 최대 256개. 공기 시나리오 결과는 그대로다.
- **한계**: 평면 상면 하나, 균질 굴절률, 하면은 평행. 반사면 뒤 매질·Coating, AR, 상면 오차, 이온 교환 굴절률 분포는 Uncomputed.

## 2026-11-24 · P2 후보 생성 v2 (`phase/p2-candidate-search`)

- **가능해진 판단**: 최우선 시나리오 S2a·S2b(SMF → LDW/IOX)에서 서로 다른 후보 3개씩을 비교할 수 있다. S2a-1550은 Exact 3개,
  S2a-1310·S2b는 Guard 안 Near-match 3개(η 0.981~0.995)다. "Exact 해가 Guard를 얼마나 넘는지"(3w·|κ| ≥ 0.166, 0.175)도
  수치로 보여서, Glass 내부 배치(P3)가 왜 다음 과제인지 근거가 생겼다.
- **원리**: 두 동일평면 반사면은 a(Source→M1), c(M2→Target) 두 길이만 자유롭다. 고정 8×8 대신 (a, c)를 64×64 로그 격자로
  전부 훑고(닫힌 형식 q 계산, 축별 Exact 가지 4쌍), 목표별 Nelder–Mead로 다듬는다. Exact가 없을 때만 축별 L-BFGS-B로
  Guard 안 Overlap을 최대화한다. 채택은 항상 기존 Adapter(`evaluate_external`)가 결정한다. 계산 시간은 시나리오당 0.2~1.1 s다.
- **순위**: 최단 광경로, Guard 여유, 작은 Beam, 완만한 곡률(최대 |κ|), 정렬 공차(반사면 ±5 µm·±1 mrad 최악 손실), 최대 Overlap.
  같은 후보가 여러 목표에서 최선이면 역할을 합쳐 표시하고, 3개가 안 되면 "Pareto 대안"으로 채운다.
- **제약**: Port 본체 반공간(기본 켬), Package Envelope, Keep-out과 여유, 최대 입사각(≤ 70°), 최소 곡률반경. Envelope·Keep-out은
  엔진 Package 검사에도 전달되어 독립적으로 다시 확인된다. Frozen Guard는 완화하지 않았다.
- **화면**: 제약 입력 카드, 3D·2D의 Envelope·Keep-out 표시, (a, c) 탐색 지도, 후보 종류·역할·정렬 민감도 열, 해석과 다음 단계 안내.
- **한계**: 정렬 민감도는 주광선 Pointing만 반영한다(q 변화 제외). Near-match는 Guard 경계(3w·|κ| = 0.15)에 붙는다.
  `pae-design` CLI는 기존 M5-A 정책을 회귀 기준으로 유지한다.

## 2026-11-24 · P1 3D/2D 시각 Workspace (`phase/p1-visual-workspace`)

- **가능해진 판단**: Port를 표나 3D Gizmo로 배치하면서 Guard를 바로 확인하고, 후보를 3D(반사면 Sag·Beam 튜브)와
  2D(XY·XZ·YZ 정투상, 광로 길이·입사각·곡률반경 치수, Fold 전개 Beam Envelope)에서 비교한다. 실패하면 사유, 임계값,
  다음 Phase와 거절 사유 분포가 보인다(S2b: 91%가 3w·|κ| > 0.15).
- **기술 선택**: TypeScript + Vite + three.js 0.187, 빌드 결과는 패키지 `web/`에 커밋(사용자는 Node 불필요, CI가 재빌드
  결과 일치를 확인). 화면은 엔진 Scene만 그리고, Beam·Mode 반경만 표시 배율을 쓰며 배율을 화면에 적는다.
- **결과 무효화**: 입력이 바뀌면 이전 결과를 도면에서 숨겨 입력과 결과가 섞이지 않게 했다.
- **검사**: `scripts/check_app.py`(Playwright) — 도면 좌표·Fold 거리 = 엔진 값(1 nm), 결과 무효화, 실패 화면, Export, WebGL 없는 환경.
  Windows 패키지는 Edge·Chrome 채널로 같은 검사를 하고, 모든 시나리오 결과가 Checkout 엔진과 같은지 확인한다.
- **정리**: 기존 Workspace·Inspector·HTML 보고서·Near-match 작업·Envelope 화면을 `archive/legacy-workspace/`로 옮겼다.
  엔진 함수(`visible_overlap`, `review_cases`, `review_snapshot`)는 옮겨 두었다. `pae-design`은 JSON만 쓴다.
- **한계**: Package Envelope·Keep-out 입력 화면은 아직 없다(P2 제약 탐색과 함께). 2D 치수는 자동 배치라 겹칠 수 있다.

## 2026-11-24 · P0 정리와 기반 (`phase/p0-foundation`)

- **가능해진 판단**: 시나리오 S1~S6에서 현재 엔진이 어디까지 답하는지 한 번에 확인할 수 있다. S2a·S2b(SMF → LDW/IOX)는
  고정 Exact-q Family(거리 비율 5개)에서 후보가 없다는 것이 수치로 확인됐다. 대표 거절 사유는 실수 Exact-q 해 부재,
  3w·|κ| > 0.15, 입사각 > 70°다. 11개 배치를 훑었을 때 S2a-1310 한 경우만 Guard 경계(0.150)에서 통과했다. → P2 연속 탐색의 근거.
- **Design Document `pae.design/1`**: mm·µm·nm 단위와 Port별 출처(placement/mode/phase)를 가진 단일 입력 기록.
  정규화나 기본값 없이 기존 M3A-1 계약으로 변환하고, 엔진은 변경하지 않았다.
- **Scene**: 화면은 계산하지 않고 엔진 결과(Vertex, 곡률, Aperture, Beam 샘플, 반사면 Grid)만 그린다.
  테스트는 경로 좌표를 1 pm, Beam 반경을 엔진 평면값과 1e-9 µm 이내로 비교한다.
- **API**: 표준 라이브러리 HTTP(`pae-app`, Loopback 전용), `/api/preview`·`/api/design`·`/api/presets`·`/api/scenarios`.
- **Preset**: 공개 Mode Library(M7-R1)의 SMF-28, LDW(Sun·Desmet·Lee), IOX(Brusberg)와 Synthetic SSC.
  Flat Phase와 축 대응(t = vertical)은 가정으로 표시한다.
- **보관**: M4-C, M7-R11~R20 Wave/FDTD 연구물은 `archive/wave-research/`로, Milestone 문서는 `docs/history/`로 옮겼다.
  R5~R9·R12·R20 자료는 기존 Workspace가 쓰므로 P1에서 함께 정리한다.
- **한계**: P0 화면은 임시 API Console이었다(P1에서 교체).
