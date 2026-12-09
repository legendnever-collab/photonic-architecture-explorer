# User Guide

## 설치와 실행

| 환경 | 방법 |
|---|---|
| Windows(설치 없음) | [Windows offline package CI](https://github.com/legendnever-collab/photonic-architecture-explorer/actions/workflows/windows-review.yml)의 `windows-offline-package` Artifact를 받아 ZIP을 풀고 `Start-Photonic-Architecture-Explorer.cmd` 실행. 기본 브라우저(Chrome/Edge)로 열림 |
| Python 3.11+ | `python -m pip install -e .` 후 `pae-app --open` → `http://127.0.0.1:8770/` |
| Frontend 개발 | `cd frontend && npm ci && npm run build`(결과는 `src/photonic_architecture_explorer/web/`에 들어가며 커밋한다) |

서버는 127.0.0.1에서만 열리고 외부 통신을 하지 않는다.

## 화면 구성

| 영역 | 내용 |
|---|---|
| 상단 | 시나리오·내 템플릿·최근 연 파일 선택, **Design**(Ctrl+Enter), 열기(Design Document JSON), 템플릿 저장, 내보내기(입력 JSON, 결과 JSON, 도면 SVG, **설계 산출물** ZIP) |
| 도구 줄 (P13) | 되돌리기·다시(Ctrl+Z·Ctrl+Y), 3D 손잡이 이동(W)·회전(E, Port), 이동 Snap(0.1~50 µm), 각 Snap(1·5·15°), 고급 모드(끄면 기본 입력만) |
| 왼쪽 | 단계 표시줄 ①~⑤(누르면 그 단계로 이동, 문제가 있는 단계는 빨강·노랑) → ① 공통·장면 목록·Substrate·물체 → ② Source/Target Port와 배치 도구·배치 점검·측정 → ③ 공간·제작 제약(고급) |
| 가운데 위 | 3D 장면(Z가 위): Port·Mode 타원·Beam 원뿔, Substrate(크기 있으면 그 크기), 물체, 반사면 Sag 형상, 주광선, Beam 튜브. 보기 도구: 화면 맞춤, 위·앞·옆·등각, 선택 확대, 단면(축과 위치) |
| 가운데 아래 | 2D 도면: 주 평면 + Fold(기본), 2×2, Top XY, Front XZ, Side YZ, Fold 전개 Beam Envelope, 탐색 지도. Port와 물체는 도면에서 끌어 옮길 수 있다 |
| 오른쪽 | 설계 중에는 진행 단계·경과 시간·취소. 끝나면 결과 상태와 사유, 후보 표(Substrate 밖 후보는 ⚠), Substrate 범위, 후보 비교, 요소 옮겨 다시 평가, Mode Profile, 손실, 공차, 미계산 항목 |

## 기본 흐름

1. 시나리오나 내 템플릿을 고르거나 열기로 파일을 연다. 처음에는 왼쪽 위 "처음 쓰는 순서" 안내가 보인다(닫으면 다시 안 나옴).
2. **① 물체·재질**: Substrate를 켜고 재질(라이브러리 또는 내 재질), 크기(가로·세로·두께), 위치를 정한다. "+ 물체 추가"로 PIC chip·FAU block·Fiber·Lid 등을 놓는다.
3. **② Port**: Preset을 고르고, 위치를 숫자로 넣거나 3D·2D에서 끈다. "배치 도구"로 물체 면에 붙이거나(물체를 옮기면 함께 이동), 방향을 각도로, 위치를 기준점에서의 거리로 넣는다. "배치 점검"이 막힘·겹침을 바로 알려 준다.
4. **③ 제약**(고급): 공간 Envelope·Keep-out, Lens, 손실, 공차 설정.
5. **④ 설계**: Design(Ctrl+Enter). 진행 단계와 경과 시간이 보이고 "취소"로 멈출 수 있다(다음 계산 단계에서 멈춤).
6. **⑤ 결과**: 후보 표에서 행을 누르면 3D·2D에서 강조된다. "후보 비교"로 다른 후보를 주황색으로 겹쳐 보고, "요소 옮겨 다시 평가"로 반사면·Lens를 옮긴 영향을 본다.
7. 입력을 바꾸면 이전 결과는 "입력이 바뀌었습니다"로 표시되고 도면에서 사라진다. 필요하면 Ctrl+Z로 되돌린다.

## 조작과 편의 기능 (P13)

**입력.** 숫자 칸에는 단위를 붙여 넣을 수 있다("125um", "0.5 mm", "3µm", "1550nm", "2 mrad"). 칸의 단위로 바뀌고, 읽을 수 없으면 원래 값으로 돌아간다. 입력 오류는 칸 이름과 한국어 설명으로 보이고, 누르면 그 칸으로 이동해 강조된다.

**되돌리기·저장.** 문서 변경마다 되돌리기 기록이 남는다(끌기처럼 0.7초 안의 연속 변경은 한 번으로, 최대 100단계). 입력은 브라우저에 자동 저장되고, 다시 열면 "마지막 작업 복구"가 나온다. 연 파일은 "최근 연 파일"에, 템플릿 저장은 "내 템플릿"에 들어간다. 모두 이 브라우저에만 저장되고 어디에도 보내지 않는다.

**선택과 이동.** 장면 목록이나 3D 더블클릭으로 Port·Substrate·물체를 고르면 3D 손잡이가 붙는다. W 이동, E 회전(Port 방향, 각 Snap 적용). 2D 도면에서는 Port·물체를 끌어 옮긴다(이동 Snap 적용). 장면 목록에서 숨기기(●/◌)와 잠그기(🔒, 끌어 옮기지 않음)를 한다.

**Substrate와 물체.** Substrate는 재질·굴절률 근거·상면 중심·법선·가로·세로·두께를 갖는다. 가로·세로를 지정하면 설계 후보가 Substrate 옆면 밖으로 나가는지 검사해 후보 표에 ⚠로 표시하고, 선택 후보가 밖이면 같은 Family 안의 후보로 바꾼다. "근접 Lens 기판 제약도 이 Substrate로"를 켜면 P7a 기판 제약이 같은 값을 쓴다. 물체는 상자 또는 X·Y·Z축 원기둥이고, 역할이 Keep-out이면 반사면·Lens·주광선이 피한다. Port가 들어 있는 물체(예: Fiber를 잡은 FAU block)는 그 Port의 몸체로 보고 Keep-out에서 뺀다. "참고" 물체는 그리기만 한다.

**재질.** 라이브러리: 공기, Fused silica(Malitson 1965), N-BK7(SCHOTT), BOROFLOAT 33(SCHOTT 표, 435.8~656.3 nm), Silicon(Li 1980), IP-Dip·IP-S·IP-L·OrmoComp(Gissibl 2017, 450~850 nm). 파장을 바꾸면 굴절률이 따라 바뀌고, 자료 범위 밖이면 "외삽"으로 표시한다. 측정값·사내 값은 "내 재질로 저장"으로 이 브라우저에만 저장한다.

| 도구 | 하는 일 |
|---|---|
| 물체 면에 붙이기 | Substrate(상면·바닥면·옆면) 또는 물체의 6면 중 하나, 면 중심에서의 두 방향 거리, 면에서 떨어진 거리(µm, 음수면 안쪽), 방향(면 밖으로/안으로). 물체를 옮기거나 크기를 바꾸면 Port가 따라간다 |
| 방향 각도 | 방위각(XY 평면, +X 기준)과 고도각(XY 평면에서 위로). Sagittal 축은 직교를 유지하도록 자동 조정 |
| 기준점에서의 위치 | 원점·다른 Port·Substrate 상면 중심·물체 중심/윗면 중심에서의 거리로 위치를 넣는다 |
| 배치 점검 | Port가 물체 안, Port 빛 방향이 자기 물체 쪽, 물체끼리 겹침, Port 축이 물체에 막힘, Substrate 밖 Port, 발산각 Guard. 그리고 Port 사이 거리·필요한 꺾임 각·Source 축이 Substrate 상면을 지나는 점 |
| Beam 원뿔 | 3D에서 각 Port의 1/e² 발산 원뿔(Guard Fail이면 빨강)과 각 θ |
| 측정 | 두 점(Port, 원점, Substrate 기준점, 물체 중심·윗면, 설계된 반사면·Lens 꼭짓점) 사이 거리·ΔX/ΔY/ΔZ·방향 사이 각. 3D·2D에 측정선 |
| 치수 표시 | 선택한 물체의 X·Y·Z 치수와 중심을 3D에 표시 |
| 단면 | 축(X·Y·Z)과 위치 막대로 그보다 큰 쪽을 잘라 내부를 본다 |
| 다채널 배열 | P6a/P8 배열의 모든 채널을 3D·2D에 점으로 표시 |

**결과 편집.** "요소 옮겨 다시 평가"에서 반사면(세계 X·Y·Z [µm], 면 안 두 축 기울기 [mrad])이나 Lens(옆 1·옆 2·축 [µm])를 옮기고 "다시 평가"를 누른다. 옮긴 요소로 중심 광선을 정확히 다시 추적해 Target에서의 위치·각 어긋남을 Gaussian Overlap 손실로 바꾸고, 같은 이동의 선형 모델 값과 광선 검산 η 변화(초점 변화 포함, 적용 가능할 때)를 함께 보여 준다. "보정"을 고르면 다른 요소 이동은 그대로 두고 그 요소의 위치·기울기(곡률은 유지)를 다시 맞춘 값과 손실을 보여 준다. 근접 Lens 후보는 축 방향 이동만 근접장 Field 검산으로 계산한다. 같은 입력으로 설계한 결과가 서버에 있어야 한다(앱을 다시 시작하면 다시 설계).

| 단축키 | 동작 |
|---|---|
| Ctrl+Z / Ctrl+Y (Ctrl+Shift+Z) | 되돌리기 / 다시 하기 |
| W / E | 3D 손잡이 이동 / 회전(Port) |
| Delete, Ctrl+D | 선택한 물체 삭제, 복제 |
| F, Esc, ? | 화면 맞춤, 선택 해제, 단축키 안내 |
| Ctrl+Enter | Design |

## 후보는 어떻게 만들어지나

두 반사면은 a(Source→M1, Source 축 위)와 c(M2→Target, Target 축 위) 두 길이로 배치가 정해진다. Design은 (a, c)를
64 × 64 로그 격자로 모두 훑고, 각 배치에서 두 축의 q를 정확히 맞추는 곡률(최대 4쌍)을 계산한 뒤 Guard와 제약을 검사한다.

| 종류 | 뜻 |
|---|---|
| Exact | 두 축 q가 정확히 맞는다(η = 1). Guard와 제약을 모두 통과한 배치가 있을 때 |
| Near-match | Exact 해가 Guard 밖에만 있을 때, Guard 안에서 Overlap을 최대로 한 곡률(η < 1). 안내에 Exact 해까지의 거리가 나온다 |

후보는 목표마다 하나씩 고른다: 최단 광경로, Guard 여유, 작은 Beam, 완만한 곡률(제작), 정렬 공차, (Near-match일 때) 최대 Overlap.
같은 후보가 여러 목표에서 최선이면 역할을 합쳐 보여 주고, 서로 다른 후보가 3개가 안 되면 "Pareto 대안"으로 채운다.
모든 후보는 기존 엔진 Adapter가 다시 평가해 통과한 것만 표시한다.

**Glass 매질(P3)**: "Glass Block 사용"을 켜면 평면 상면을 가진 Glass가 생긴다(기본값은 Fused silica, 실제 Glass로 바꿀 것).
Glass 밖의 Port(예: 상면 위 수직 Fiber)는 상면에서 굴절한 등가 Port로 바뀌고, Relay는 Glass 안에서 계산된다.
Glass 안에서는 발산각이 1/n로 줄어든다. 반사면은 Glass 안(상면 아래, 하면 위)에만 둔다. 결과에는 "Glass 상면 통과" 카드
(외부 구간 길이, 굴절각, q 배율, 무코팅 Fresnel 투과 참고값)와, 반사면별 "TIR 가능 / 반사 Coating 필요"가 나온다.
3D에는 반투명 Slab, 2D 정투상에는 빗금 띠(상면 실선, 하면 점선), Fold에는 "Glass 상면" 위치가 표시된다.
도파로가 너무 얕으면 Target 축 위 반사면이 상면을 뚫고 나와 후보가 없다는 안내가 나온다. 매립 깊이나 두께를 바꿔 본다.

**평면 밖 경로(P3)**: 두 Port가 한 평면에 있지 않거나 Target 축이 돌아가 있으면 자동으로 q-tensor 모델로 계산한다.
안내에 "q-tensor"가 표시되고, 후보 상세의 반사면 곡률은 Port 축이 아니라 각 반사면의 **주곡률 방향**(3D에서 확인) 기준이다.
3D·2D의 Beam은 실제 타원(축이 회전)으로 그린다. 후보마다 실제 곡면 광선으로 만든 Ray-transfer 행렬로 따로 검산한 값이 표시된다.

**비근축 η(P3)**: 후보 표의 "비근축 η"는 같은 반사면 처방을 근축 근사 없이(각스펙트럼 + 실제 곡면 광선) 계산한 Overlap이다.
경사 입사 반사면의 Coma 같은 고차 수차가 들어간다. 근축 η가 1이어도 비근축 η가 낮으면(빨간 글씨, 0.95 미만) 실제로는 그만큼
결합되지 않는다는 뜻이다. 두 반사면이 같은 방향으로 꺾는 배치(예: S1)에서 크게 떨어지고, 반대로 꺾는 Z형 배치에서는 거의 그대로다.
"비근축 Overlap 최대" 역할의 후보를 함께 보라. Port 발산각이 Guard를 넘는 경우(S3)는 후보 대신 "Guard 밖 비근축 검산" 표가 나온다.

**보정 곡면 η(P4)**: 후보마다 반사면에 3·4차 Sag(Coma 보정)를 더한 곡면을 자동으로 만들고, 그 비근축 η를 "보정 곡면 η" 열에
초록색으로 표시한다. 근축 설계(꼭짓점·법선·곡률)는 그대로이고, 후보 상세에 반사면별 최대 Sag 변화와 계수가 나온다. 3D·2D 도면은
보정 곡면을 그린다. 계수 표의 "Footprint 안 보정 PV"가 빛이 닿는 영역의 실제 보정량이고, "Aperture 모서리 Sag"는 빛이 거의 없는
4w 모서리까지 외삽한 값이다. 그 아래에 이차곡면과 보정 곡면의 비근축 정렬 민감도가 나온다. "(미수렴)"은 각도 격자를 늘려도 1e-4 이상 바뀐다는 뜻(대략 ±1e-3), ⚠는 보정 곡면이 공간 제약을 넘는다는 뜻이다.
"비근축 Overlap 최대" 역할은 보정 곡면까지 포함해 가장 높은 후보에 붙는다.

**탐색 지도** 탭은 (a, c) 평면에서 배치별 판정을 색으로 보여 준다(초록 = 통과, 주황 = 3w·|κ| 초과, 회색 = 공간 제약 등).
번호 원은 표시된 후보, 파란 점은 Near-match가 가능한 배치다. 칸에 마우스를 올리면 a, c와 사유가 보인다.

**반사면 수가 다른 구조(P4c)**: 두 반사면 외에 다음 구조를 자동으로 계산해 "Family 비교" 표에 함께 보인다.
두 Port가 한 직선 위에서 마주 보면 직결(소자 없음, 또는 양쪽 Lens), 두 축이 Port 앞에서 만나면 반사면 1개(대개 Lens 필요),
U자처럼 되돌아가는 배치는 Lens + 두 반사면 또는 반사면 3개(가운데는 평면)다. 반사면 3개는 더 단순한 구조가 모두 안 될 때만 계산해 1~2분 걸린다.
두 반사면이 곡률 Guard에 막히면 Port 앞 Lens를 붙여 다시 계산한다.

**타원 Mode 직결(P4d)**: 한 Port가 타원 Mode(예: 1.5 × 3.5 µm Laser)이고 두 Port가 한 직선 위에 있으면, 직결 Lens 쌍 사이에 Cylindrical Lens 2개를 넣은 구조도 계산합니다.
Family 비교 표에 "직결 Lens 쌍 + Cylindrical 2개"로 나오고, Lens 상세 표에 C1·C2(한 축만 굴절)가 보입니다. 3 mm 간격 예(T7)에서 0.992, 2 mm에서는 0.944입니다.

**다채널 배열(P6a)**: "공간·제작 제약" 카드의 "배열로 평가"를 켜고 채널 수와 pitch를 넣은 뒤 Design을 누릅니다. 결과에 "다채널 배열" 카드가 나옵니다.
- 후보마다 공유 광학(모든 채널이 같은 반사면·Lens)과 채널별 광학(소자 배열)의 최악 채널 η를 비교하고, 가장 좋은 후보를 추천합니다("이 후보 보기").
- 공유 광학은 결상 배율, 채널 순서(뒤집힘 여부), 주광선 각, 인접 채널 Crosstalk를 보여 줍니다.
- 채널별 광학은 가장 넓은 소자 폭을 pitch와 비교하고, pitch로 잘랐을 때의 손실을 보여 줍니다.
- 예: S6(4채널 250 µm)는 채널별 광학 0.979, S6-127(127 µm)은 0.44입니다. 127 µm FAU에는 지금 구조의 Lens(Ø 0.67 mm)가 너무 큽니다.

**근접 Lens·1T 기판(P7a)**: 두 Port가 한 축 위에 있고 배열 pitch, "Lens 크기 제한", "기판 두께(1T) 안에 Lens" 중 하나를 켜거나 축 위에 Glass 면이 있으면,
Port 끝면 가까이 두는 소형 Lens 구조를 계산합니다. Family 비교 표에 "근접 Lens 직결"로 나오고, 후보 상세에 양쪽 Lens 형태(독립 Lens·기판 면 Lens·끝면 접합 Lens),
지름, 초점거리, Port–Lens 거리, 근접장 검산 η와 기판 여유가 보입니다.
- Lens 지름은 0.9 × pitch(또는 입력한 최대 지름) 이하입니다. 127 µm FAU → 1.0 mm 유리 → SSC 3 µm(S7-A)는 기판 면 Lens + 독립 Lens로 계산됩니다.
- 50 µm pitch(S7-A50)는 실패하며, 사유에 "pitch limit"과 함께 그 pitch의 Lens로 평행광이 유지되는 거리와 Port 사이 거리가 나옵니다.
- 기판 Cavity(Case B, S7-B)를 쓰면 Cavity 상자를 넣습니다. Lens 몸체가 Cavity나 기판 두께 밖으로 나가면 후보에서 빠집니다.
- 근접장 검산은 원형 Mode만 계산합니다(타원 Mode는 P10).

**Field·Grating Port(P10)**: Port에 Mode Solver의 Sampled Field나 Grating Coupler 값을 문서(JSON)로 넣으면 최적 Gaussian으로 바꿔 설계하고,
"Port Field·Grating" 카드에 Gaussian 성분(균일 격자는 약 80 %)과 등가 MFD·방출각이 나옵니다. 근접 Lens는 두 Port 축이 한 점에서 만나면(예: Case B에서 위쪽 PIC Grating)
그 점에 평면 Fold 반사면을 두고 설계합니다. S10-B·S10-F 시나리오를 열어 보세요.

**손실·Total Coupling(P9)**: 제약 입력의 "손실·Total Coupling"에서 Lens 면·기판 면 코팅(무코팅/AR, AR 잔류 반사율), 반사면 재료(금·은·알루미늄·이상·TIR),
Fiber 끝면 포함 여부, Lens 흡수를 고릅니다. 후보 표의 "Total [dB]"는 Mode η에 이 손실을 곱한 값(편광 평균)이고, 후보를 고르면 "손실 분해" 카드에
항목별 dB, 편광별 Total·PDL, 면별 투과가 나옵니다. 평면 밖으로 꺾이는 경로는 편광을 돌리므로 Target 축에 남는 비율도 확인하세요. 순위는 여전히 Mode η 기준입니다.
무코팅 Si Lens는 면당 31 %를 반사하니 AR을 켜고 비교하세요.

**2D 배열(P8)**: 다채널 배열에서 "행 수"를 2 이상으로 하면 FAU가 행 × 열(최대 64채널)이 됩니다. 행은 진행 방향 × 열 방향으로 쌓입니다(Case A에서는 기판 두께 방향).
근접 Lens 배열이면 Lens 지름은 작은 쪽 pitch로 제한되고, 배열 카드에 이웃 Lens로 들어가는 빛 상한(dB), 위치 오차 Monte Carlo(최악 채널 손실 p50·p90·p99, 수율,
오차별 기여 표), 채널 지도(채널별 손실 p90, 진할수록 나쁨)가 나옵니다. 위치 오차 σ는 "배열 위치 오차 σ"를 펼쳐 바꿉니다. 기본값은 가정이므로 실제 공정 값으로 바꾸어 보세요.

**제조 방식 비교(P7b)**: 제약 입력의 "제조 방식 7종 비교"를 켜면 유리 MLA, 폴리머 3D 프린트(2PP), 폴리머 NIL, Fiber 끝 GRIN, Si Lens, Glass molding,
Glass injection molding의 재료·형태·제약으로 각각 설계합니다(수 분 걸림). 결과의 "제조 방식 비교" 카드에 방식마다 Source 쪽·Target 쪽 Lens의 최고 근접장 η와
"보기" 버튼, 또는 만들 수 없는 이유(예: GRIN 1/4 pitch가 공간보다 김, 최소 지름 > pitch × 0.9)가 나옵니다. "제조 방식 프로파일·출처"를 펼치면 제약 값마다 문헌인지 가정인지와 출처가 보입니다.
값은 공개 문헌 기준이며 공정 공차·형상 오차는 손실에 들어 있지 않습니다.

**Port 몸체(P4c)**: "공간·제작 제약" 카드에서 Source·Target 몸체를 고른다. 자동이면 SMF는 Ø125 µm Fiber 원통, Chip·Laser는 끝면 뒤 공간 전체다.
Ferrule이면 Fiber 지름을 1250 µm로, Chip 크기를 알면 직육면체로 바꾼다. 반사면·Lens·Beam이 몸체 안에 들어가는 후보는 빠진다.

**결과가 약할 때**: Fail이거나 최고 η가 0.95보다 낮으면 안내에 "시도한 구조와 결과"가 나온다. 구조마다 Near-match η 또는 주된 실패 사유
(예: Port 몸체와 겹침, 곡률 Guard 초과, 축이 평행)를 보고 Port 간격·방향·몸체 설정을 바꾼다.

## 표시 규칙

| 항목 | 의미 |
|---|---|
| Beam 확대 표시 | Beam·Mode 반경이 mm 단위 Geometry보다 너무 작으면 반경만 ×N으로 키워 그린다. 배율은 화면 왼쪽 아래와 도면 부제에 표시된다. "Beam 실제 크기"로 끌 수 있다 |
| 반사면 | 엔진이 정한 Aperture 안의 이차곡면(Vertex 기준 Sag)을 그대로 그린다 |
| 2D 도면 좌표 | 엔진 값을 그대로 쓰며, 브라우저 검사가 1 nm 이내 일치를 확인한다 |
| ⊙ / ⊗ | 전파 방향이 도면 평면에 수직일 때 앞으로 나오는 방향 / 들어가는 방향 |
| Direction | Source는 빛이 나가는 방향, Target은 **도착하는 빛의 진행 방향** |
| t / s 축 | s = Sagittal 축, t = s × d. 문헌 Preset은 "t = vertical(기판 수직)"을 기본으로 하고 바꿀 수 있다 |

## 결과를 읽는 법

| 표시 | 의미 |
|---|---|
| Computed | 모델 안에서 유효 후보가 있다. 실제 제품 성능 판정은 아니다 |
| Fail | 입력·Geometry·Model Domain에서 막혔다. 사유, 임계값, 다음 단계를 함께 본다. 물리적 불가능의 증명은 아니다 |
| Invalid | 입력 문서 오류. 왼쪽 패널에 항목별 경로가 표시된다 |
| η | Scalar Paraxial Normalized Mode Overlap. Total Coupling이 아니다 |
| 비근축 η | 같은 처방의 비근축 Scalar Overlap(각스펙트럼 + 실제 곡면 광선). 모서리 회절·편광·Fresnel 계수 제외. Total Coupling이 아니다. **범위 밖**: 곡면 반사면이 Waist에서 10 z_R 안이라 광선 검산이 크게 낮게 나오는 경우(P12). 근축 η를 쓰고 곡면 보정은 하지 않는다. 반사면 하나 Family는 이 경우 Physical Optics(Kirchhoff) 값을 낸다 |
| 보정 곡면 η | 3·4차 Sag로 Coma를 보정한 곡면의 비근축 η. 제작 공차·표면 오차는 넣지 않음 |
| 3w·\|κ\| | 반사면 곡률 대비 Beam 크기 Guard(한계 0.15). 한계에 가까울수록 모델 여유가 작다 |
| 정렬 민감도 [dB] | 반사면 하나씩 ±5 µm 이동 또는 ±1 mrad 기울였을 때 Target에서의 최악 Gaussian 손실(주광선 Pointing만 반영). 탐색은 이 검사가 Guard 안에서 돌도록 입사각 1° 여유, 반사면 가림 여유(10 µm + 2 %)를 둔다 |
| Lens + 2 반사면 | 발산각 Guard를 넘는 Port에서 Micro-lens로 Mode를 키운 배치. 근축 Guard 대신 비근축 검산(수렴, η ≥ 0.95)과 Lens 몸체 제약으로 Computed가 된다. 표의 η는 등가 Port 사이 근축 값이므로 비근축 η를 본다. Lens(초록)는 3D/2D에 그려진다. 상세에 재료(Silica/Silicon), 통과 sin, 무코팅 투과, Lens 정렬 연구(±1 µm 편심·축 방향, ±1 mrad 기울기 손실과 1 dB 허용치)가 나온다 |
| 정렬 공차 카드 | 선택한 후보의 동시 오차 결과. Passive는 모든 소자를 공차 안에서 무작위로 놓았을 때, Active는 한 소자를 맞춘 뒤 고정 이동을 더했을 때의 손실 분포. 공차는 왼쪽 "정렬 공차" 입력으로 바꾼다 |
| Glass 배치 What-if | Glass 문제가 Fail일 때 나온다. "What-if 계산"을 누르면 Glass 두께·도파로 매립 깊이·Fiber 높이를 하나씩 바꿔 후보가 처음 나오는 값을 표로 보여 준다(수십 초) |
| Family 비교 | 두 Family 이상을 계산했을 때 나온다. 최고 η가 가장 높은 Family를 고르되 0.01 이내면 소자가 적은 쪽. 정렬 공차는 규칙에 넣지 않으니 표에서 함께 본다. 왼쪽 "공간·제작 제약"의 Lens Family 선택(자동/항상 비교/사용 안 함)으로 바꾼다 |
| 최소 R [mm] | 두 반사면 중 가장 강한 곡률의 곡률반경. 클수록 제작이 쉽다 |
| 통과 최소 MFD | 이 파장·매질에서 발산각 Guard(0.1 rad)를 통과하는 최소 Waist MFD(1310 nm 공기 중 약 8.34 µm) |

**Mode Profile 변화 카드 (P12).** 선택한 후보의 Mode가 광학계를 지나며 어떻게 바뀌는지 한 카드에 모았다. "한 창에서 크게 보기"를 누르면
같은 내용이 화면 전체 창으로 열린다(Esc로 닫기).

| 부분 | 보이는 것 | 읽는 법 |
|---|---|---|
| 위치별 Mode 그림 | Source Port Mode → 반사면·Lens 면·매질 경계 직전/직후 → Target 직전 도착 Beam → Target Port Mode. 세기 분포와 1/e² 타원(빨강), MFD(t × s), 파면(평면·발산·수렴과 곡률 반경) | 반사면·Lens는 크기는 그대로 두고 파면 곡률을 바꾼다. 그림마다 창 크기가 달라 아래 ± 값을 함께 본다 |
| Beam 반경 w(t·s) | 광경로를 따른 t축(실선)·s축(점선) 1/e² 반경, 소자 위치 세로선 | 두 선이 벌어지면 비점수차(타원 Beam)다 |
| Target 직전 비교 | 도착 Beam(점선)과 Target Mode(실선)의 축별 세기 단면을 같은 척도로 | Coupling efficiency를 정하는 두 Mode. 폭이 다르면 크기 불일치, 같아도 파면 곡률이 다르면 손실이 남는다 |
| 분해 표 | 축별 크기 η·곡률 η·축 η, Gaussian 추정 η, 엔진 근축 η, 최종 Mode η(검산 방법), Total dB | 크기·곡률 중 어느 쪽이 손실을 만드는지 본다. 최종 η가 근축보다 낮으면 그 차이는 수차·근접장 효과다 |
| 결과 설명 | 위 내용을 한국어 문장으로 | 보고서(HTML)에도 같은 표와 설명이 들어간다 |

## 근접 Lens·배열·손실·Field (P6a~P11)

| 기능 | 입력(왼쪽 "공간·제작 제약" 등) | 결과 카드 | 읽는 법 |
|---|---|---|---|
| 다채널 배열 (P6a, P8) | 채널 수, pitch, 행 수·행 pitch, Target pitch | 배열, 채널 지도, 채널별 dB Budget | 최악 채널 η로 후보를 추천한다. 근접 Lens 배열은 Lens 지름 ≤ 0.9 × pitch |
| 근접 Lens (P7a) | "Lens 크기 제한", 최대 지름·두께, Aperture 여유, Lens 형태 체크, 기판 두께(1T)·Cavity | 근접 Lens (P7a) | 두 Port가 한 축 위에 있을 때. Field 검산 η ≥ 0.95면 채택. Lens 형태 "Lens 없는 Port"를 켜면 한쪽 Port에만 Lens를 두는 결상 Lens도 본다 |
| 제조 방식 비교 (P7b) | "제조 방식 7종 비교" | 제조 방식 비교 | 방식마다 그 재료·형태·제약으로 만든 최선 η, 또는 만들 수 없는 수치 사유 |
| Lens 재료 지정 (P11) | "Lens 재료 굴절률"(비우면 자동) | 근접 Lens 표의 재료 열 | 문헌·실제 Resist 굴절률로 설계할 때. JSON에서는 `material_label`·`material_source`로 이름·출처도 남긴다 |
| 위치 오차 (P8) | `array.position_errors`(JSON) | 정렬 공차, 채널 지도 | 채널·Lens·Target 위치 오차 Monte Carlo의 p90 손실과 오차별 기여 |
| 손실·Total Coupling (P9) | 손실 설정: Lens·Glass 코팅(무코팅/AR), 반사면 재료, Port 끝면(Fiber 포함/제외, JSON에서는 Port별 굴절률), 흡수 | 손실·Total Coupling (P9), 후보 표 Total 열 | Mode η × Fresnel × 반사 × 끝면 × 흡수 = Total. 편광별 값과 PDL |
| Port 내부 손실 (P12) | "Source/Target Port 내부 손실 [dB]"과 출처(JSON에서는 편광별 `db_s`·`db_t`도) | 손실 분해표의 "Port 내부(입력값)" | Edge coupler·Taper 전이처럼 엔진이 계산하지 않는 손실을 문헌·측정값으로 더한다 |
| Lens 형상 공차 (P12) | "Lens 형상 공차": 곡률 %, Conic, 두께·높이 µm, 형상 오차 PV µm, 등방 수축 % | Lens 형상 공차 카드, 보고서 | 선택한 근접 Lens 후보의 Lens 형상을 바꿔 Field 검산을 다시 돌린 결과. 공차 끝 손실, 항목별 ±1 dB 허용치("≥"는 그 값까지 확인했거나 그 이상에서 Lens 형상이 깨진다는 뜻), 모든 항목 동시 Monte Carlo |
| Family 순위 기준 (P11) | "Family 순위 기준": Mode η / Total Coupling | Family 비교의 선택 이유 | Total Coupling으로 고르면 무코팅 고굴절률 Lens(예: Silicon)처럼 Fresnel 손실이 큰 구조가 뒤로 간다 |
| Sampled Field·Grating (P10) | Design Document JSON의 Port `field`(Sampled 복소 배열 또는 Grating 주기·n_eff·감쇠 길이)를 "열기"로 불러옴 | Port Field·Grating (P10), 손실의 Field 성분 항목 | Field는 최적 Overlap Gaussian으로 설계하고, Gaussian 성분(%)을 손실에 넣는다 |

**문헌 비교 시나리오.** L1-FaML(Xu 2023)·L2-Facet(Dietrich 2018)은 3D 프린트 Lens, L3-Mirror·L4-VCSEL(Dietrich 2018, P12)은 3D 프린트 TIR 반사면 실측과 엔진 예측을 비교하는 예제다. 엔진 예측은 실측보다
0.2~1.0 dB 낮게(좋게) 나온다. 차이는 Edge coupler 내부 전이, 인쇄 형상 오차, 정렬처럼 모델 밖 항목이다([VALIDATION](VALIDATION.md)).
실제 제품 손실을 예측할 때는 이 항목을 따로 더한다.

**계산 시간.** 대부분의 시나리오는 1분 안에 끝난다. 제조 방식 7종 비교와 근접 Lens 배열은 Lens 형태·쌍마다 Field 검산을 하므로 오래 걸린다.
이 계산은 CPU 코어 수만큼 병렬로 돈다(최대 8, 환경 변수 `PAE_WORKERS`로 조정, `1`이면 직렬). 결과는 직렬과 같다.

## 설계 산출물 내보내기 (P5)

Design 후 상단 **설계 산출물**을 누르면 선택한 후보(표에서 고른 행, 없으면 1순위)의 ZIP을 받습니다. 1초 안팎이 걸립니다.

| 파일 | 내용 | 쓰는 곳 |
|---|---|---|
| `figures/FIG1~4.svg` | 특허 도면: 흑백 선화, 부호와 지시선. 도 1 사시도, 도 2 광로 평면 측면도, 도 3 평면도, 도 4 광로를 펼친 Beam 반경 그래프 | 명세서 도면 초안. SVG라 Illustrator·Visio·PowerPoint에서 고칠 수 있음 |
| `figures/description.md` | 도면의 간단한 설명, 부호의 설명(국문·영문) | 명세서 본문 |
| `drawing/dimensions.svg` | 치수 도면: 광로 구간 길이(3D 실제 길이), Port 간 ΔX′·ΔY′, 입사각, 평면도의 Sagittal 크기, 부품표, 주기, 표제란 | 설계 검토, 제작 협의 |
| `drawing/parts.csv` | 부품표(위치, 축·법선, R_t/R_s, f, 크기, 입사각) | Excel |
| `report.html` | 후보 보고서: 요약, 비교한 구조, 후보, 구성, 정렬·공차, 도면, 안내, 가정 | 브라우저에서 열고 PDF로 인쇄 |
| `model/assembly.gltf` | 3D 모델(glTF 2.0, m 단위, 주광선 포함) | 3D Viewer, Blender, 일부 CAD |
| `model/stl/*.stl` | 부품별 닫힌 STL(mm 단위) | CAD 배치 검토, 3D 프린트 Mock-up |
| `model/assembly.step` | 전체 부품 Faceted STEP(AP214, mm, 부품마다 닫힌 Solid, 곡면은 삼각형 면) | SolidWorks·Fusion·FreeCAD·CATIA 배치·간섭·지그 설계. 광학면 제작에는 보고서의 면 식을 쓴다 |
| `design.pae-design.json` | 입력 문서 | 재현 |

- 부호: 10 Source Port, 12 Source 몸체, 20 Target Port, 22 Target 몸체, 30·32 렌즈, 40·42·44 반사면, 50 광 빔, 60 투명 기판.
- 반사면 기판 두께, 광섬유·칩 몸체 길이는 그림용 값입니다. 반사면 곡면은 꼭짓점 2차 근사이고, Freeform·Lens 비구면 Sag는 결과 JSON에 있습니다.
- 반사면 Patch(Beam 반경 × 4)가 서로 교차하면 치수 도면 주기와 보고서에 표시합니다. 교선이 빛 닿는 영역(1/e² 반경 × 2.63) 밖이면 "절단 가능", 안이면 재검토가 필요합니다.
- 형상은 개념 설계입니다. 제작 도면, 특허성·FTO 판단이 아닙니다.

## Port Preset

| ID | 내용 | 출처 |
|---|---|---|
| `smf28-ultra-1310` / `-1550` | SMF-28 Ultra, MFD 9.2 / 10.4 µm | Corning PI1424 |
| `sun-fldw-55mw-1310` | LDW(Fused silica), 11 × 18 µm | Sun 2021 Thesis Fig. 3.5 |
| `desmet-fldw-1550` | LDW(Fused silica), 12.8 × 12.1 µm | Desmet 2021 IEEE Photonics J. |
| `lee-uncracked-y-1550` | LDW(Fused silica), 10.2 × 10.0 µm | Lee 2021 Sci. Rep. |
| `brusberg-iox-1550` | IOX(D263Teco), 18.8 × 12.0 µm | Brusberg 2012 ECTC |
| `synthetic-siph-ssc-3um` | SSC 계열 대표값 3 µm | Synthetic |

문헌 값은 Intensity 기반 폭이다. Phase는 Flat으로 가정하고, 문헌 축을 lateral/vertical로 읽는 대응도 가정으로 표시한다.
숫자를 직접 고치면 Preset 연결이 풀리고 출처가 "가정(User-edited)"으로 바뀐다.
