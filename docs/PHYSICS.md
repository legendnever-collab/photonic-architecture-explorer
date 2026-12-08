# Physics assumptions and validity limits

## Port와 모델

Source/Target는 immutable Port이며 position, propagation direction, sagittal
axis, medium index, wavelength, 두 complex q를 가집니다. Tangential axis는
s × d이며 (t,s,d)는 right-handed입니다. Target direction은 도착하는 빛의
방향입니다. Normalized scalar external fields를 비교하며 actual guided mode,
SSC radiation pattern, device transmission을 구현한 것으로 해석하지 않습니다.
M1-001의 Mode 크기는 수학 검증용 선택값이며 measured/typical SSC 값이 아닙니다.

Global 좌표는 right-handed이고 길이 m, curvature/power m^-1, angle rad입니다.
λ0는 vacuum wavelength, n은 양의 실수 homogeneous ambient index입니다.
q는 ordinary q (reduced q/n이 아님)입니다. 따라서 전파는 q'=q+L이고,
1/q=1/R-i λ0/(π n w²), z_R=π n w0²/λ0입니다.
입출력 medium 또는 wavelength가 다르면 계산을 거절합니다.

시간 convention exp(+iωt), 전파방향 carrier exp(-ikz), k=2πn/λ0를 사용합니다.
Transverse field는 E=N exp[-t²/w_t²-s²/w_s²]
exp[-ik(K_t*t²+K_s*s²)/2]이며 N=sqrt[2/(π w_t w_s)]입니다.
적분 ∫|E|² dt ds=1. Piston/Gouy/global reflection phase는 이 단일 경로의
squared overlap에 영향을 주지 않아 저장하지 않습니다. 간섭계 분석에 사용하면 안 됩니다.

## 반사 Geometry와 Optical Power

d'=d-2(d·n_hat)n_hat. Normal은 incident ambient를 향하며 d·n_hat<0입니다.
θ는 normal에 대한 입사각, c=cosθ=-d·n_hat입니다.
면의 tangential/sagittal principal curvature는 κ_t,κ_s로, concave 양수,
flat 0입니다. Illuminated normal 방향 local sag h=(κ_t*u²+κ_s*v²)/2.
M1은 해당 local quadratic patch를 chief-ray interception에만 사용합니다.

P_t=2κ_t/c, P_s=2κ_s*c, q'_j=q_j/(1-P_j*q_j).
두 principal curvatures가 같아도 oblique incidence에서는 두 optical powers가
다릅니다. M1-001은 κ_t=353.5533906 m^-1, κ_s=707.1067812 m^-1로
P_t=P_s=1000 m^-1를 구성합니다. Principal radii는 각각 2.828427, 1.414214 mm.
이는 spherical mirror가 아닙니다. Spherical vertex-curvature control은 κ=500 m^-1.

한 번의 반사에서 geometrical tangential parity가 뒤집히고 sagittal parity는
유지됩니다. Centered separable Gaussian의 q와 크기는 이 parity에 불변입니다.
두 번 반사 후 transverse frame은 원래 방향으로 돌아옵니다. 이 범위에서
reflection을 complex conjugation이나 음의 전파거리로 처리하지 않습니다.
Skew folds와 arbitrary rolled elliptical fields는 cross-axis q tensor가 필요하여
M1에서 명시적으로 거절합니다. General 3D world rigid transform은 허용합니다.

## 평면 굴절 계면 (P3)

Glass Block은 평면 상면 하나(선택적으로 평행한 하면)를 가진 균질 매질이다. 외부 Port에서 나온 Beam은 상면에서
Snell 법칙으로 방향이 바뀌고, 축별 q는 평면 계면의 Coddington 관계로 바뀐다(물리 길이 q 규약).

- 입사면 안의 축(t): q₂ = q₁ · n₂ cos²θ₂ / (n₁ cos²θ₁)
- 입사면에 수직인 축(s): q₂ = q₁ · n₂ / n₁

수직 입사에서는 두 축 모두 q₂ = (n₂/n₁) q₁이라 반경은 그대로이고 곡률 1/R은 1/n배가 된다(테스트로 확인).
경사 입사는 s축이 입사면에 수직일 때만 받는다(Port 축이 기울어 있으면 거절). Target 쪽 통과는 같은 관계를
역방향으로 적용하며, 정·역방향의 일관성(q → −q*)을 테스트한다. Coddington 배율은 정확한 Snell Ray Trace와
0~40°에서 비교한다.

Relay는 상면 바로 안쪽의 등가 Port에서 Glass 굴절률을 균질 매질로 하여 기존 엔진으로 푼다. 따라서 Glass 안에서는
발산각이 1/n로 줄어 같은 Mode라도 Paraxial Guard 여유가 커진다.

계산하지 않는 것: 상면의 Fresnel 반사 손실(무코팅 평면파 투과율만 참고값으로 표시), AR Coating, 상면 거칠기·기울기
오차, Glass 분산·흡수, 이온 교환에 의한 굴절률 분포. Glass 안 반사면에서 TIR 가능 여부는 반사면 뒤가 외부 매질이라는
가정의 임계각 비교뿐이며, 실제 반사면 구조(Trench, Coating)는 다루지 않는다.

## 일반 비점수차 q-tensor (P3)

두 Port가 한 평면에 있지 않거나 축이 돌아가 있으면 반사마다 입사면이 바뀌어 Beam 축이 회전한다. 이때 Beam은
2×2 복소 대칭 행렬 Q(= q⁻¹)로 나타낸다. 횡단면 기저 A = [t s]에서 E(x) ∝ exp(−i k/2 · xᵀQx), k = 2πn/λ.

- 자유 전파: Q → Q (I + L Q)⁻¹
- 반사면: Q → Q − 2 cosθ · M⁻ᵀ K M⁻¹, M = AᵀE, 기저 A → (I − 2nnᵀ)A. E는 반사면 접평면 기저, K는 곡률 Tensor(오목 양수)

동일평면·축 정렬이면 이 식은 기존 Power (2κ_t/cosθ, 2κ_s cosθ)와 같다(테스트로 확인).

정확한 해: 반사면은 Q의 실수부(곡률)만 바꾸므로, M1 직후 Beam의 폭은 정해져 있고 곡률 R만 고를 수 있다. 강도 2차 모멘트
W는 W(b) = (I + bR)W₀(I + bR) + b²W₀⁻¹/(4k²)로 전파하므로, M2에서 Target이 요구하는 폭 W_req를 만드는 R은
Y² = W₀^½(W_req − b²W₀⁻¹/(4k²))W₀^½의 대칭 제곱근 Y로 닫힌 형태로 구해진다(부호 조합 최대 4개). K1, K2는 각 반사면에서의
Q 변화로 정해진다. 반사면 곡률 축은 Port 축과 다르며 각 반사면의 주곡률 방향이다.

3w·|κ| Guard는 각 반사면 주곡률 방향의 투영 Footprint(1/e² 반폭)로, 발산각은 각도 2차 모멘트의 최대 고유값으로 계산한다.
Near-match는 반사면마다 주축 각도와 두 곡률 좌표(±1 × Guard 한계)를 변수로 Overlap을 최대화한다.

독립 검산: 실제 이차곡면 Patch를 지나는 광선으로 4×4 Ray-transfer 행렬을 중앙 차분(0.1 µm, 1 µrad)으로 만들고,
일반화 ABCD 법칙 Q_out = (C + DQ)(A + BQ)⁻¹이 같은 도착 Q를 주는지(상대 1e-6)와 Symplectic 조건을 본다.
정렬 공차는 반사면 하나씩 XYZ ±5 µm, 두 주축 둘레 ±1 mrad(동일평면 모델은 한 축)로 계산한다.

## 비근축 Scalar 검산 (P3)

근축 q 모델은 Guard 안에서만 믿는다. 같은 처방을 근축 근사 없이 계산해 비교한다.

1. Source Mode를 평면파로 정확히 분해한다(Scalar 각스펙트럼). Gaussian은 A(p) ∝ exp(i pᵀq_s p / 2k)로 해석적이다.
2. 각 평면파 방향을 Source 점에서 나가는 광선으로 보고, 실제 이차곡면 Patch(Aperture로 잘림)를 지나 Target 면까지 추적한다.
   반사면이 두 Waist의 원거리(Rayleigh 거리보다 훨씬 멂)에 있으면 이 대응은 정상위상 근사로 정확하다(Debye 방식).
3. 도착 평면파의 진폭은 Flux 보존 |A|√(k_z / q_z / J), 위상은 −kW, W = 광경로 − d'·x_r(Target 면 위 위치에 따른 기울기 보정).
4. Target Mode의 각스펙트럼과 Parseval로 Overlap을 계산한다. 129² 방향 격자와 257² 격자의 차이가 1e-4 이하이면 수렴으로 본다. 아니면 513², 1025²(P5)까지 늘려 연속한 두 격자의 차이로 판정한다.

포함: 큰 전파각의 정확한 위상, 경사 입사 반사면의 3차 이상 수차(Coma 등), Aperture 밖으로 나간 광선(별도 Power로 표시).
제외: Aperture 모서리 회절, 편광·Vector 효과, Fresnel 반사 계수, 다중 반사, Glass 상면 통과의 비근축 수차(상면 통과는 근축 Coddington).

검증: 평면 반사면 두 개는 자유공간과 같으므로 각스펙트럼 직접 적분과 비교했다(상대 1e-11). 발산각이 작아지면 근축 결과로
수렴한다. 같은 반사면 두 개를 Z형(반대 방향으로 꺾음)으로 두면 Coma가 상쇄되어 비근축 η > 0.999, 같은 방향으로 꺾으면
더해져 0.3~0.6이 된다(Czerny–Turner 배치의 Coma 상쇄 원리와 같은 결과).

해석: 국소 이차곡면(Vertex 기준 2차 Sag)은 경사 입사에서 점→점 결상이 완전하지 않다. 완전한 결상면(두 초점을 잇는
타원면, Off-axis 포물면)과는 3차 Sag 항이 다르고, 그 차이가 Coma로 나타난다. 3w·|κ| Guard는 이 효과를 충분히 막지 못한다.

## Coma 보정 곡면 (P4)

근축 설계가 정한 반사면(꼭짓점, 법선, 곡률 Tensor = 2차 Sag)에 각 반사면 주축 좌표 (u, v)의 3·4차 Sag 항을 더한다.

h(u, v) = ½(κ₁u² + κ₂v²) + Σ c_mn u^m v^n,  m + n = 3, 4 (반사면당 9개 계수)

3차 이상 항은 꼭짓점의 위치·기울기·곡률을 바꾸지 않으므로 근축 Relay(q 대수, 엔진 Adapter, Ray-transfer 검산)는 그대로
유효하다(테스트: 보정 전후 4×4 Ray-transfer 행렬 동일). 계수는 비근축 Overlap을 최대로 하도록 정한다.

1. 방향 Bundle을 한 번 추적해 광선마다 각 반사면의 Hit (u, v)와 국소 입사 cos를 기록한다. Sag 변화 δh는 그 광선의 광경로를
   2δh·cosθ 줄이므로, Overlap의 위상 부분은 계수에 선형이다. 이 모델은 같이 바뀌는 방향 대응(Target 면 위치·진폭)을 넣지 않으므로
   단계 제안에만 쓴다.
2. 선형 위상 모델에서 |Σ a·e^{i(φ₀+Gb)}|²를 해석적 Gradient로 최대화한다(b = 발자국 반경에서의 Sag, 파장 단위).
3. 새 곡면으로 정확히 다시 추적(Newton 교점, 정확한 법선)하고 Overlap이 좋아지지 않으면 보폭을 줄인다. 선형 모델이 계속 빗나가면
   (가파른 입사, Glass 배치) 정확한 Overlap을 성긴 격자(49²)에서 직접 최대화한다.
4. 보고 값은 항상 정확한 재추적의 수렴 검사 결과다. 방향 대응이 접히면(Caustic, 접힌 영역 Power > 1e-4) 결과를 Invalid로 둔다.

보정 곡면은 공간 제약(Port 뒤 공간, Glass 영역, Envelope, Keep-out)을 Patch 41×41 점에서 다시 검사한다.

## 굴절 비구면 (P4)

비근축 추적은 회전대칭 비구면 굴절면도 지난다: z(r) = c r²/(1 + √(1 − (1+κ)c²r²)) + Σ a_i r^(2i). 교점은 꼭짓점 평면 교점에서 시작한
Newton 반복, 굴절은 벡터 Snell 법칙(전반사 광선 제거), 광경로는 매질 굴절률을 곱해 누적한다. 검증: 평행 평판은 입사 방향을 보존하고
측면 이동이 해석식과 일치(1e-12), 렌즈 근축 행렬이 광선 중앙 차분과 일치(1e-5), 등광로(Cartesian oval) Collimator 근사 비구면은
±0.6 rad 광선을 2e-4 rad 이내로 평행하게 만든다. 렌즈는 Port의 원거리(Rayleigh 거리 10배 이상)에 두어 광선 대응 가정을 지킨다.

### Lens Family (P4 2·3단계)

발산각 Guard를 넘는 Port 앞에 두 면 비구면 Micro-lens(평평한 쪽이 Port)를 둔다. 재료는 Port 발산각으로 정한다:
θ ≤ 0.39 rad이면 Fused silica(Malitson 1965), 넘으면 Silicon(Li 1980, 293 K, 1.2 µm 이상에서만). 둘 다 공개 문헌 분산식이다.

1. 근축 설계: 출사 발산각 θ'(0.005 → 0.0075 → 0.01 rad 순으로 시도, 채택 후보가 나오면 멈춤)에서 w' = λ/(πθ'), f = π w₀ w'/λ. Port는 앞 초점(FFD d)에 놓고 중심 두께는 0.5 f.
2. Aplanatic 맞춤: Port 점에서 나간 자오면 광선이 축과 평행하게(등광로) 그리고 높이 h = f sin α(Abbe 사인 조건)로 나오도록
   두 면의 비구면 계수(곡면 쪽 Conic + r⁴…r¹⁰, Port 쪽 r⁴…r¹⁰)와 Bending을 최소제곱으로 맞춘다. Bending은 EFL과 FFD를 유지한다
   (φ₂ = (1 − φ₁d)/f, t = n(1 − d/f)/φ₂). 사인 조건을 지키면 Port의 Gaussian 각스펙트럼이 출사면에서 Gaussian 높이 분포가 된다.
   맞춤 범위는 1/e² 각의 2.6배(sin ≤ 0.85에서 자름)이고, 광선 부채꼴을 θ → 1.6θ → 2.2θ → 2.6θ로 넓히며 차례로 맞춘다.
   여러 Bending 출발점 중에서는 통과 광선의 최대 출사 방향 오차가 가장 작은 해를 고른다(가장자리 광선이 엉뚱한 방향으로
   나가는 해보다 잘리는 해가 낫다). Clear 반경은 출사 방향 오차가 1 mrad 이내인 마지막 광선 높이이고, 그 밖(전반사 근처)은 잘린다.
   Lens는 Port 광선을 적어도 1/e² 각의 1.2배까지 통과시켜야 한다(아니면 Fail).
3. 등가 Port: Lens 직후의 근축 q로 등가 Port를 만들어 기존 두 반사면 탐색으로 Relay를 설계한다.
4. 판정: Lens·반사면(·Lens) 전체를 Port에서 Port까지 비근축 Scalar로 계산하고, 반사면에는 3·4차 Sag 보정을 더한다.
   Port 양 끝이 원거리 조건을 만족하므로 각스펙트럼 + 광선 대응 방법이 유효하다(Lens만 따로 근거리에서 평가하면 유효하지 않다).
5. 공간 검사: Lens 몸체의 Keep-out·Envelope, 다른 구간 Beam(1e-6 꼬리)과 반사면 Patch가 Lens 몸체(외곽선 축 범위 × Clear 반경)를
   지나는지 본다.
6. 한계: 단일 Lens가 받을 수 있는 Port는 sin(1.2 θ) ≤ 0.85(θ ≲ 0.85 rad). Lens 공차, 코팅, 분산, 다중 반사는 계산하지 않는다.
   무코팅 수직 입사 Fresnel 투과(두 면)는 정보로만 낸다(Silicon 약 0.48, Silica 약 0.93; η에는 넣지 않음, AR 코팅 전제).

### Lens 정렬 연구와 Family 선택 (P4 4단계)

Lens 후보마다 비근축 η(65² 격자)로 한 번에 하나씩 움직인 손실을 낸다. Lens는 ±1 µm 편심(두 가로축), ±1 µm 축 방향,
Lens 중앙 기준 ±1 mrad 기울기, 반사면은 ±5 µm XYZ와 ±1 mrad. 다른 소자는 다시 맞추지 않는다. 1 dB 허용치는 손실 ∝ 이동량²로 추정한 뒤
그 이동량에서 한 번 더 계산해 보정한다. 검증: Lens 편심 δ는 평행광을 δ/f만큼 기울이므로 Gaussian 각도 불일치 exp(−(δ/(f θ'))²)와
비교한다(S3 해석 1.93 dB, 계산 2.02 dB). Lens 앞 Port가 초점에 있으므로 Lens 중앙 기준 기울기는 거의 손실이 없다.

Family 선택: 계산한 Family 중 최종 η(보정 곡면 비근축 → 비근축 → 근축 순으로 있는 값)가 가장 높은 것을 고르되, 최고와 0.01 이내면
소자가 적은 Family를 고른다. 정렬 공차는 규칙에 넣지 않고 표에 함께 낸다(Lens는 반사면 정렬 민감도를 줄이지만 Lens 편심 민감도가 생긴다).

### 동시 오차와 Active alignment (P4b)

각 소자(반사면, Lens)는 5자유도(위치 3, 기울기 2)를 가진다. Source Port에서 나간 주광선을 비근축 검산과 같은 정확한 추적기로
따라가 Target 면에서의 위치 d와 방향 u를 얻고, 오차에 대한 Jacobian J를 중앙 차분(0.1 µm, 1 µrad)으로 구한다. Target Mode와
위치·각도만 다른 Gaussian의 Overlap은 정확히 η = exp(2 Re[¼ bᵀM⁻¹b − (ik/2) dᵀQd]), M = −k Im Q, b = ik(Qd + u)이다.
그래서 손실(neper)은 오차의 이차형식 δᵀHδ, H = JᵀGJ가 된다. Beam 크기·초점 변화(오차의 2차)는 넣지 않는다.

- Passive 조립: 모든 자유도를 ± 공차 안 독립 균일 분포로 20 000회 추출(고정 Seed).
- Active alignment: 한 소자의 위치(3) 또는 기울기(2)를 최소제곱 최적값으로 맞추고, 고정 이동(± 0.2 µm, ± 0.05 mrad, 가정)을 더한다.
  모든 소자를 보정 소자로 시도하고, 보정량이 50 µm·20 mrad를 넘으면 범위 밖으로 표시한다. 범위 안에서 90 % 손실이 가장 작은 것을 고른다.
- 공차 기본값(가정, Design Document `tolerances`로 변경): 반사면 ±5 µm·±1 mrad, Lens ±1 µm 편심·축 방향, ±1 mrad 기울기.

검증: S3 Lens 후보에서 무작위 동시 오차 3개의 선형 모델 손실이 65² 비근축 계산과 15 % 이내(1.22 vs 1.26 dB 등),
L1 편심 단독 1.93 dB vs 비근축 2.05 dB. S4 q-tensor 후보에서도 동시 오차 손실이 15 % 이내다.

### 얕은 Glass 도파로와 Lens (P4b)

S2b-1550-glass(수직 SMF가 상면 0.1 mm 위, IOX가 상면 아래 0.02 mm, 수평 2 mm)는 Lens로 풀리지 않는다.

- **마지막 반사면:** 도파로 축 위(깊이 h = 20 µm)에 있어야 한다. 그 위치의 Beam은 Target Mode를 거꾸로 전파한 것과 같다.
  Patch가 Glass 안에 들어가려면 2.63 w(c) ≤ h여야 하므로, 반사면과 도파로 사이 거리 c ≤ z_R·√((h/2.63w_t)² − 1) ≈ 86 µm이다
  (w_t = 6 µm, z_R = 110 µm).
- **입사각:** 그러면 첫 반사면에서 오는 Beam이 거의 수평으로 들어와야 해서, 마지막 반사면의 입사각이 70°를 넘는다.
- **Micro-lens:** Fiber와 상면 사이가 0.1 mm라서, Port에서 Rayleigh 거리 10배(0.55 mm) 이상 떨어져야 하는 조건을 만족할 수 없다.
- **상면 곡면 Lens(실험):** 오목 상면은 발산각 Guard(0.1 rad, R ≈ −0.1 mm에서 도달)에 먼저 걸린다. ±0.3~2 mm 범위에서도
  후보가 나오지 않았다. S2a-1310-glass에서도 η 변화가 0.003 이하라서 코드에 넣지 않았다.

대신 **배치 What-if**(`/api/whatif`, 화면의 "What-if 계산")를 둔다. 가정 배치(Glass 두께, 매립 깊이, Fiber 높이)를 하나씩 키워
같은 탐색(32² 격자)으로 후보가 처음 나오는 값을 찾는다. S2b-1550-glass의 결과는 다음과 같다.

| 바꾼 항목 | 범위 | 결과 |
|---|---|---|
| Glass 두께 | 3.3 mm까지 | 후보 없음 |
| Fiber 높이 | 1.6 mm까지 | 후보 없음 |
| 도파로 매립 깊이 | 0.2 mm | 후보 없음 |
| 도파로 매립 깊이 | 0.3 mm | Near-match 후보 나옴 |

S2b-1550-glass-deep(0.3 mm 가정)과 일치한다.

비근축 검산의 Jacobian(방향 대응의 미분)은 살아 있는 이웃 광선만으로 구한다. 잘린 광선 옆에서는 한쪽 차분을 쓴다. 이전에는 죽은
광선의 자리표시 값이 중앙 차분에 섞여 Hard aperture 가장자리에서 η가 격자에 따라 느리게 수렴했다(S5: 129² 0.9986 → 769² 0.9941).
고친 뒤에는 0.9887 → 0.9884로 수렴한다. 잘림이 없는 기존 시나리오의 값은 거의 같다(차이 ≤ 2e-3).

채택(사용자 결정, 2026-11-24): 비근축 검산이 수렴하고 η ≥ 0.95이며 Lens 몸체가 Keep-out·Envelope 안이면 Computed 후보가 된다.
Lens 없는 두 반사면이 Guard에서 실패했을 때만 돌고, 이 경우 결과는 Computed, Family `lens_two_reflector`, 사유는 `Lens Family:`로 시작한다.
근축 Guard가 아니라 비근축 검산으로 채택하는 유일한 Family다. 모든 Lens 후보(미채택 포함)는 `lens_review`에도 남는다.

## 반사면 수가 다른 구조 (P4c)

두 반사면은 a, c 두 길이로 배치가 정해지는 한 가지 구조다. P4c는 다음 구조를 같은 Guard·제약·비근축 채택 규칙으로 더한다.

| 구조 | 기하 조건 | 설계 | 비고 |
|---|---|---|---|
| 직결 자유 전파 | 두 축이 한 직선(측면 ≤ 1 µm, 각도 ≤ 1 mrad), 마주 봄 | 거리 D 전파 후 일반 비점수차 Overlap η = 4√(det ReA₁ det ReA₂)/\|det(A₁ + Ā₂)\| | 같은 Waist면 η = 1/(1 + (D/2z_R)²). η ≥ 0.05면 표시 |
| 직결 Lens 쌍 | 위와 같음, Port마다 Rayleigh 거리 10배 + 두께 + 20 µm 간격이 들어감 | 양쪽 Aplanatic Lens(θ' 0.005~0.05)로 Collimate, 가운데는 자유 전파 | S1 2 mm η 1.000. 타원 Mode(S5)는 회전 대칭 Lens로 0.85 |
| 반사면 1개 | 두 축이 Port 앞에서 만남 | 실수 Power P = Re(Q_in − Q_req) 대각, κ_t = P_t cosθ/2, κ_s = P_s/(2cosθ) | SMF는 3w·\|κ\| ≈ Port 발산각의 3~4배라 대개 Guard 초과 → Lens + 반사면 1개 |
| 반사면 3개 | 두 Port와 두 축이 한 평면, Sagittal 축이 평면에 수직 | 가운데 M2를 평면 반사면으로 두면 동일평면에서 q가 안 바뀌므로 `power_pairs(a, b₁ + b₂, c)`. a, c 12 × 12 로그 격자 × M2 위치(직각 모서리 2 + 평면 10 × 10) | U자·뒤로 가는 배치. 최단 경로 3개. 더 단순한 구조가 모두 실패할 때만(20~90 s) |

**곡률 구제(P4c)**: 두 반사면이 3w·\|κ\| Guard에서 막히는 것은 반사면 위 Beam이 작은데 강한 곡률로 다시 모아야 하기 때문이다. Port 앞 Lens가 Mode를
키우면(θ' 0.005~0.01) 같은 위치에서 완만한 곡률로 맞출 수 있다. 그래서 두 반사면이 Fail 또는 Near-match뿐이면 Lens Family를 발산각 > 0.02 rad인 Port에
붙여 계산한다. 채택은 P4와 같은 비근축 규칙(수렴 ∧ η ≥ 0.95 ∧ 제약 통과)이다. Frozen Guard는 그대로다.

**Port 몸체(P4c)**: 이전에는 각 Port 끝면 뒤 반공간 전체를 막아서, 예를 들어 Target이 Source 축 위쪽에서 아래로 들어오면 Target 뒤 반공간이
Source 축을 덮어 해가 없었다. 이제 SMF는 Ø125 µm 원통(뒤로 무한), Chip은 반공간 또는 지정한 직육면체다. Lens가 있으면 몸체는 Lens 꼭짓점에서 시작하고
지름은 Lens 외경의 1.1배다. 따라서 Port 간격이 Lens·반사면 Aperture에 비해 좁으면(T3·T4, 1 mm) Lens 구조도 몸체와 겹친다.

**타원 Mode 직결(P4d)**: 회전 대칭 Lens는 두 주축의 크기를 같은 비율로 바꾼다. 종횡비 ρ인 Mode를 둥근 Mode에 맞추면 축마다 √ρ씩 어긋나 η ≈ (2√ρ/(1+ρ))²가 된다(ρ = 2.33: 0.84).
Lens 쌍 사이에 같은 축의 Cylindrical Lens 2개를 두면 그 축(Source t 축)의 크기만 바뀐다(한 축 망원경). 두 Lens의 θ'(연속)와 두 Cylindrical의 위치·곡률을
근축 Overlap 최대화로 함께 정한다. 두꺼운 Lens 행렬(곡면 → 유리 t/n → 평면)을 축마다 적용하고, 반폭/|f| ≤ 0.2로 제한한다. 채택은 원통면을 실제로 추적한 비근축 검산(η ≥ 0.95, 수렴)으로 한다.
Cylindrical 1개만으로는 평행광 구간에서 두 Gaussian을 맞추는 조건 f > πw₁w₂/λ(≈ 10 mm)를 짧은 거리에서 만족할 수 없다.

**다채널 배열(P6a)**: 채널 j는 가운데 채널에서 (j − (N−1)/2)·pitch만큼 떨어진 Port 쌍이다. 공유 광학은 같은 반사면·Lens를 지나므로, 축 밖 채널은 곡면의 다른 곳을 지나
기울기·비점수차를 얻는다. 두 반사면 relay의 배열 축 광선 행렬 [[A, B], [C, D]]에서 결상 배율은 A, 출사 주광선 각은 C·Δ다.
C = −(P₁ + P₂) + b·P₁P₂(P = 반사면 배열 축 Power, b = 반사면 간격)가 0이면 afocal(4f)이라 모든 채널이 평행하게 나간다.
같은 Mode끼리면 A = D = −1, B = C = 0인 4f relay가 정확해 중 하나다. 채널별 광학은 평행 이동이라 η가 가운데와 같다. 다만 소자 폭이 pitch를 넘으면 잘라야 하고,
잘린 빛은 이웃 채널 쪽으로 간다.

**반사면 Patch 교차(P5)**: 반사면 Patch는 Beam 1/e² 반경 × 4로 정한 크기다. 두 Patch가 교차할 때 교선이 빛 닿는 영역(1/e² 반경 × 2.63, 바깥 전력 < 10⁻⁶) 밖이면 교선을 따라 잘라도 결합에 영향이 없으므로 허용하고 산출물 주기에 적는다. 교선이 빛 닿는 영역을 지나면 반사면 3개 탐색에서 거절한다.

선택 규칙은 P4와 같다(최고 최종 η, 0.01 이내면 소자가 적은 쪽). 소자 수: 직결 0·2, 반사면 1개 1 + Lens 수, 두 반사면 2, Lens + 두 반사면 2 + Lens 수, 반사면 3개 3·5.

## 근접 Lens와 근접장 검산 (P7a)

**왜 근접인가.** 배열 Lens는 지름이 pitch보다 작아야 한다(기본 0.9 × pitch). Lens 위 Beam이 w이면 지름은 적어도 2 × 2.63 w(잘림 10⁻⁶)이므로,
127 µm pitch에서 w ≤ 21.7 µm, 50 µm에서 w ≤ 8.6 µm다. Port Mode가 이 크기까지 퍼지는 거리, 곧 Lens를 둘 수 있는 거리는 SMF에서 234 µm(127 µm pitch)·80 µm(50 µm),
SSC 3 µm에서 78 µm·30 µm다(공기, 유리 안이면 n배). 이전 Lens Family는 Lens를 10 z_R 밖(SMF 0.5 mm)에 두고 지름을 × 1.6 여유로 정해 이 영역을 다루지 못했다.

**근접장 검산 `wave.py`.** 회전 대칭 동축 배치만 다룬다.

| 구간 | 모델 | 근거·한계 |
|---|---|---|
| 균질 매질 | Order-0 준이산 Hankel 변환(QDHT) 각스펙트럼, kz = √((k₀n)² − (2πν)²) | 근축 근사 없음, 변환이 직교라 전력 보존(1e-9) |
| 평면 계면(축에 수직) | 장 연속, 매질만 바뀜 | Fresnel 계수 제외 |
| 곡면(짝수 비구면) | 면 처짐 범위의 얇은 Slab(≲ 30 µm)에서 국소 위상 기울기 → 광선 → 정확한 굴절 → 위상 −k₀·OPL, 진폭은 누적 전력 보존 | Slab 안 회절 무시(Fresnel 길이 ≫ Slab), Aperture 밖은 잘림(손실), 가장자리는 1 λ에 걸쳐 완만하게 |

η는 도착한 장과 Target Mode의 Overlap을 **Source가 낸 전력**으로 나눈 값이다(잘림·창 가장자리 흡수 포함). 수렴은 샘플 수 2배와 창 1.25배에서 η 변화 ≤ 3e-3.
샘플 간격은 λ/(12 n_max)와 w/12 중 작은 값이다.

**광선 검산과의 관계.** 광선 검산(P3)은 Port 점에서 나온 각 방향을 광선 하나로 보내므로 (1) Lens가 Port의 원거리 영역(≫ z_R)에 있어야 하고 (2) Lens 사이 평행광의
회절을 보지 못한다. SMF Lens 쌍 2 mm(두 Waist가 겹침)에서는 두 검산이 1e-4 안에서 같다. Waist 2.5 µm Lens 쌍 2 mm는 두 평행광 Waist가 멀리 떨어져 근축 0.670인데
광선 검산은 1.000이다. Field 검산은 0.6745다(SSC 쌍 1 mm처럼 Lens 테두리 회절 무늬가 큰 Field는 Slab 광선 사상이 접힘 한계 경계에서 흔들린다). 그래서 원형 Mode의 직결 Lens 쌍은 P7a부터 Field 검산으로 채택한다.

**Lens 형태**(`closelens.py`). 각 Port에 하나씩 고르고, 쌍은 매질을 포함한 축소 ABCD(평면 계면, 두꺼운 Lens)로 근축 Overlap이 최대가 되게 Power·위치를 다듬은 뒤
Field 검산으로 다시 다듬는다.

| 형태 | 구조 | 설계 |
|---|---|---|
| 독립 Lens | Port 매질 안의 평면-볼록 단일 Lens(양면 비구면) | 앞 초점 거리에 두고 P4 Aplanatic 맞춤. 두께 ≤ 0.5 f(상한 입력) |
| 기판 면 Lens | 가장 가까운 기판 면(옆면·Cavity 벽)에 볼록면 하나 | 면 위치가 Port 거리를 정함. 점 → 평행 원뿔 κ = −(n₂/n₁)²(P11에서 부호 수정), 테두리가 면에 놓이게 꼭짓점을 둠 |
| 끝면 접합 Lens | Port 끝면에 굴절률 정합으로 붙인 Lens 몸체, 볼록면 하나 | 몸체 길이 = n_L·f(축소 초점거리), κ = −(n/n_L)²(P11에서 부호 수정) |

단일 원뿔면은 점 광원을 평행광으로 바꾸지만 Abbe 사인 조건을 만족하지 않는다. P7a~P10은 Conic 부호가 반대여서 SSC 3 µm(유리 안 0.19 rad)에서
0.72에 그쳤고, 이를 사인 조건 탓으로 기록했다. P11에서 부호를 고친 뒤 같은 배치는 0.99다(사인 조건 오차의 영향은 이 NA에서 작다).

**pitch 한계.** 지름 상한 2R에서 평행광 w ≤ R/2.63이고, 이 Beam이 √2 안에서 유지되는 축소 거리는 2πw²/λ다(매질 n에서는 물리 거리 n배).
이 거리가 Port 사이 축소 거리보다 짧으면 실패 사유에 "pitch limit"과 두 값을 적는다(S7-A50: 0.35 mm 대 0.85 mm).

**기판(1T)·Cavity.** `constraints.substrate`의 상면 높이·두께, 선택 Cavity 상자 안에 모든 채널의 Lens 몸체가 있어야 한다. 결과에 상면·하면·Cavity까지 여유를 준다.

## 제조 방식 프로파일 (P7b)

`fabrication.py`의 프로파일은 Lens 형태, 재료 굴절률, 형상 제약(최대 처짐·두께·지름)을 정한다. `lens_design.fabrication`이 `"all"` 또는 목록이면
`closelens.study()`가 프로파일마다 Source·Target 쪽 형태를 만들고, 다른 쪽은 전체에서 가장 좋은 짝과 맞춰 Field 검산 η를 구한다.

| 프로파일 | 분류 | 형태 | 재료(1310 nm) | 제약 | 출처 |
|---|---|---|---|---|---|
| `glass_mla` | 유리 MLA | 기판 면 Lens, 판 위 한쪽 면 | Fused silica 1.4468 | 처짐 ≤ 100 µm, Ø 5~3000 µm | Fraunhofer IOF, Malitson 1965 |
| `polymer_3d` | 폴리머 | 끝면 접합, 양면 비구면 | IP-S 1.494(Cauchy, 외삽) | 두께 ≤ 500 µm, Ø ≥ 5 µm(가정) | Gissibl 2017, Dietrich 2018 |
| `polymer_nil` | 폴리머 | 기판 면(폴리머 층), 판 위 한쪽 면 | 1.52(가정, 문헌 범위 1.45~1.65) | 처짐 ≤ 100 µm, Ø 5~3000 µm | Fraunhofer IOF UV molding |
| `fiber_grin` | Fiber 끝 GRIN | GRIN Fiber(Fiber Port만) | A1b 62.5/125 µm, NA 0.275 | 길이 ≤ 2 mm(가정) | IEC 60793-2-10 |
| `silicon` | Si Lens | 판 위 한쪽 면 | Si 3.50 | 처짐 ≤ 100 µm, λ ≥ 1.2 µm | Li 1980, Fraunhofer IOF |
| `glass_molding` | Glass molding | 양면 비구면 | 1.55(가정) | Ø ≥ 100 µm, 두께 ≤ 3 mm(가정) | US 6,624,948, Gao 2025 |
| `glass_injection` | Glass injection molding | 양면 비구면, 기판 면 | Fused silica(소결) | Ø ≥ 50 µm, 두께 ≤ 3 mm(가정) | Mader 2021 |

**GRIN Fiber.** n(r) = n₀√(1 − (g r)²), n₀ = √(n_clad² + NA²), g = NA/(n₀ a). A1b에서 g ≈ 5975 /m, 1/4 pitch = π/(2g) = 263 µm.
Field 검산은 2 µm 분할 단계(각스펙트럼 반 단계 → 위상 −k₀(n(r) − n₀)Δz → 반 단계), 근축 추적은 GRIN ABCD 행렬이다. 1/4 pitch에서 두 값이 1e-4 안에서 같다.

**기판 면 위 층 Lens.** 층 굴절률이 공기·기판과 다르면(차 > 1e-3) 입사 면은 곡면(공기 → 층) 다음 평면(층 → 기판), 출사 면은 평면(기판 → 층) 다음 곡면(층 → 공기)이다.
원뿔 상수는 곡면 양쪽 굴절률로 κ = −(n₁/n₂)².

**한쪽 면 Lens.** 평면을 Port 쪽에 두고 반대 면 하나로 평행광을 만든다(`fit_collimator`). 가장자리 두께 ≥ 5 µm가 될 때까지 중심 두께를 최대 5번 늘리고,
그래도 면이 꺾이면(가장자리 < −두께) 실패로 둔다. 저굴절률 재료는 SSC 발산에서 이 조건에 걸리고 Si는 통과한다.

## Sampled Field·Grating Port, 타원 근접장, Fold 반사면 (P10)

**Sampled Field.** E[s, t](행 = Sagittal, 열 = Tangential, 간격 Δt·Δs)를 G = exp(−Δt²/w_t² − Δs²/w_s² − ik(c_tΔt²/2 + c_sΔs²/2 + θ_t t + θ_s s))와
겹친 |⟨E, G⟩|²/(⟨E, E⟩⟨G, G⟩)를 최대화한다(초기값: 강도 2차 Moment, 위상 펼침 없이 k_local = −Im(E*∂E)/|E|²의 직선 맞춤, 128 샘플로 거칠게 맞춘 뒤 전체 격자에서 다듬음).
Port는 그 Gaussian(MFD = 2w, 곡률 c, 중심 이동, 기울기)으로 바뀌고, 최대 Overlap(Gaussian 성분)은 손실 분해에 곱한다.

**Grating Coupler.** 방출각 n_cover sin θ = n_eff + mλ/Λ(m = −1). 균일 격자 근접장은 도파로 방향으로 E ∝ e^{−u/L_d}(0 ≤ u ≤ L_g), 폭 방향 Gaussian이고, 빔에 수직인 면으로
투영(t = u cos θ)한 뒤 위 맞춤을 쓴다. 지수 꼬리와 Gaussian의 최대 Overlap은 0.80098(1D 해석 최적, Taillaert 2006의 약 80 %)이다. `position_mm`은 격자 위 빔 중심,
Target은 방출의 반대 방향(상반성)으로 도착하는 빔이다.

**타원 근접장.** 회전 대칭 소자를 지나는 타원(비점) Mode는 t 축 q로 만든 원형 빔과 s 축 q로 만든 원형 빔을 각각 반경 방향 검산해 η = √(η_t² η_s²)로 합친다.
분리 가능한(근축) 계에서는 정확하며 수차의 두 축 교차 항은 넣지 않는다.

**Fold 반사면.** 두 Port 축이 한 점 M에서 만나면(최근접 거리 ≤ 1 µm, 둘 다 앞쪽) 법선 N ∝ d_s − d_t인 평면 반사면을 M에 두고, Target 쪽을 반사면에 대해 펼쳐
동축 근접 Lens 설계·근축·근접장 검산을 그대로 쓴다(평면 반사는 펼친 공간에서 항등). World 좌표는 z > z_M에서 x − 2((x − M)·N)N. 반사면 반폭은 빔 × 여유 /cos θ,
Lens는 반사면 깊이(반폭 × sin θ) 안에 들어가면 안 된다. 반사율·편광은 P9 손실이 처리한다.

## 손실·Total Coupling (P9)

**Total Coupling = Mode η × T**, T는 후보 Scene 주광선을 따라 만나는 모든 면의 전력 투과의 곱이다(평면파, 주광선 입사각).

- **굴절**(경로 구간의 굴절률이 바뀌는 곳): 법선 N ∝ n₁d_in − n₂d_out(벡터 Snell), Fresnel r_s, r_p, t_s, t_p와 T = Re(n₂cosθ_t)/(n₁cosθ_i)·|t|².
  AR 코팅 면은 T_s = T_p = 1 − R_ar(R_ar 기본 0.25 %, 가정). Lens 면(Lens 구간에 닿는 면)과 그 밖의 면(기판·Glass·매질 경계)은 코팅을 따로 고른다.
- **반사면**: 금속은 복소 굴절률 ñ = n + ik로 r_s, r_p(Au·Ag Johnson & Christy 1972, Al Rakić 1995, 0.97~1.94 µm 표 선형 보간). 기판 안에서 임계각을 넘으면 TIR(|r| = 1, 위상 있음), 이상 반사는 r_s = −1, r_p = +1.
- **Port 끝면**: Fiber Port는 SMF-28 n 1.4677(Corning)에서 Port 매질로(무코팅). 다른 Port는 굴절률을 주면 같은 식.
- **흡수**: 매질 종류(lens·block·ambient·relay)별 dB/mm × 주광선 길이(기본 0, 입력).
- **편광**: 면마다 Chipman P = a_s ŝŝᵀ + a_p p̂_out p̂_inᵀ + k̂_out k̂_inᵀ(ŝ = k̂_in × N̂, p̂ = k̂ × ŝ; 투과는 a = √T, 반사는 복소 r)를 곱한 P_total로
  E_in ∥ Source Sagittal·Tangential의 전력과 PDL = 10 log(λ_max/λ_min)(M^H M, M = P_total[ŝ₀ t̂₀]). 평면 밖 꺾임은 편광을 돌리고, 출력 E가 Target Sagittal 축에 남는 비율을 함께 준다.
- 분해표 항목은 면마다 s·p 평균 투과의 곱, 합계(편광별)는 편광 광선 추적이다. 배열 채널별 Budget = 채널 η(근접 Lens 배열은 위치 오차 p90) + 가운데 채널 고정 손실.

## 2D 배열, 위치 오차, 이웃 Lens Crosstalk (P8)

**배열 기하.** 채널 (i, j)의 Source 위치 = (j − (열−1)/2)·pitch·a + (i − (행−1)/2)·행 pitch·b, a = 열 방향(기본 Sagittal), b = 진행 방향 × a.
공유 광학은 소자를 a·b 두 방향으로 배열 반폭만큼 넓히고, 채널별 광학은 두 방향 각각 ±pitch/2로 자른다. 근접 Lens 지름 상한은 fill × min(열 pitch, 행 pitch).

**위치 오차 Monte Carlo**(근접 Lens 배열). 시행마다 채널별(Source 코어, Lens 배열 두 개, Target 도파로의 횡위치)과 배열 공통(Source 배열 횡이동·축방향·광축 회전, 회전은
채널 반경 ρ에서 ρθ)을 Gaussian으로 뽑는다(고정 Seed). Beam 무게중심은 축소 광선 (y, u = nθ)으로 설계 쌍을 지난다: 전파 y += (d/n)u, 면 u −= φ(y − δ)(δ = 그 Lens의 편심),
GRIN은 같은 ABCD를 (y − δ, u)에. q는 같은 소자를 지나며 축방향 오차만 q를 바꾼다(시행마다 한 번 추적). 결합은 offset Δ·tilt θ가 있는 두 Gaussian의 정확한 Overlap(축마다 닫힌 식):

η₁ = 2√(Re A₁ Re A₂)/|a| · exp(2 Re(b²/4a + c)), A = ik/2q, a = A₁ + A₂*, b = 2A₁Δ − ikθ, c = −A₁Δ².

전체 η = 공칭 근접장 η × η_근축(오차)/η_근축(공칭). 오차별 기여는 그 오차만 켠 같은 Monte Carlo다.

**이웃 Lens Crosstalk 상한.** 한 채널의 빛 중 가장 가까운 이웃 Lens(거리 = 작은 pitch, 반경 = 그 Lens 유효 반경)에 떨어지는 전력. Source 쪽은 Port Gaussian 꼬리의 원판 적분
∫ 4ρ/w² e^{−2(ρ²+d²)/w²} I₀(4ρd/w²) dρ, Target 쪽은 근접장 Field를 이웃 Target Lens 면 바로 앞까지 넓은 창(d + R + 6w)으로 옮긴 |E(r)|²에
원판이 반경 r 원을 덮는 비율(arccos 식)을 곱해 적분한다. Source Lens에서 잘린 Beam의 테두리 회절이 여기에 들어간다. 이웃 Lens가 그 빛을 자기 Target으로 모두 보낼 수는 없으므로 상한이다.

**FAU 몸체.** Fiber 배열 Port는 Ø125 µm Fiber 원통 대신 채널 범위 + 위아래 1.0 mm·옆 0.5 mm 상자(V-groove 기판과 Lid, 가정)다.

## 문헌 비교용 결상 Lens, Lens 없는 Port, 재료 지정, Total Coupling 순위 (P11)

**한 면 콜리메이터의 Conic 수정.** 점(Port)이 n₁ 안에 있고 평면파가 n₂로 나가는 한 굴절면은 κ = −(n₂/n₁)²인 Conic이다
(같은 광로 조건 n₂z + n₁|P − F| = 상수에서 바로 나옴; n₁ > n₂면 타원면, n₁ < n₂면 쌍곡면). P7a~P10은 κ = −(n₁/n₂)²를 써서
`bonded`(끝면 접합)·`surface`(기판 면) Lens가 높은 NA에서 구면수차를 냈다. 수정 후 SSC 2.5 µm Port(Lens 안 NA 0.26)의 평행광 Field η는
0.46 → 0.97이다. 낮은 NA(SMF 등)에서는 차이가 작아 이전 시나리오의 상태는 그대로다. 타원면은 r = 1/(|c|√(1+κ))에서 끝나므로,
접합 Lens의 유효 반경은 **면 위치에서의** Beam 반경으로 정한다(타원면은 Port 쪽으로 휘어 Beam이 더 좁다): R = 여유 × 2.63 w(z(R))를
풀고, Beam 꼬리가 면 끝을 넘으면 그 형태를 거절한다(Aperture tail Guard 10⁻⁶ 유지).

**Lens 없는 Port(`forms`에 `none`)와 한 개의 결상 접합 Lens.** Port 하나에만 Lens를 두는 구성(문헌의 Fiber 끝면 Lens 등).
상대 Port의 Gaussian을 그대로 받아 Port Mode로 결상하는 접합 Lens는 몸체 길이 t와 굴절력 φ가 근축에서 정확히 정해진다:
Im(1/q̂_in(t)) = Im(1/q̂_req(t))(Beam 크기 일치)를 t에 대해 풀고 φ = Re(1/q̂_in − 1/q̂_req)(곡률 일치). 면은 두 Gaussian 파면의
곡률 중심 사이 Cartesian Oval을 Conic + r⁴…r¹⁰로 맞춘 뒤, 근접장 η로 Conic·r⁴·r⁶·곡률·위치를 Nelder–Mead로 다듬는다(≤ 600회).
결과는 근접장 검산을 다시 거친다(채택 η ≥ 0.95).

**재료 지정.** `lens_design.material_index`(+ 이름·출처)가 있으면 기본 재료 선택 대신 이 굴절률을 쓴다(문헌의 Resist 굴절률 등).

**Family 순위 `families.rank`.** 기본(`mode`)은 Mode η로 Family를 고른다. `total`이면 손실 예산의 Total Coupling(Fresnel·반사면·
끝면·흡수 포함)으로 고른다. 예: L1에서 Mode η만 보면 Silicon Lens 쌍(η 0.998, 무코팅 Fresnel 3.5 dB)이 뽑히지만, Total Coupling으로는
인쇄 Lens 쌍(0.42 dB)이 뽑힌다. 기본값은 이전 결과와 같게 `mode`로 두었다.

## 광선 검산의 유효범위, 반사면 하나의 Physical Optics, Mode Profile 변화 (P12)

**광선(Debye) 검산의 유효범위.** `nonparaxial.check`는 Port Mode의 각스펙트럼 성분 하나를 Port 점에서 나가는 광선 하나로 바꾼다.
이 사상은 곡면 소자가 Waist에서 멀 때(원거리, a ≫ z_R)만 맞다. 근축 곡률로 설계한 곡면 반사면이 Waist 가까이 있으면
점광원의 파면 곡률(1/a)과 Gaussian 파면 곡률(a/(a² + z_R²))이 달라 검산이 크게 **낮게** 나온다(SMF 45° Fold, 공기: a = z_R에서
광선 0.009 대 Physical Optics 0.996; 표는 [VALIDATION](VALIDATION.md)의 P12). 평면 반사면은 두 방법이 같다.
그래서 P12부터 검산 전에 거리를 본다: Source Waist에서 첫 곡면 **반사면**까지, 마지막 곡면 반사면에서 Target Waist까지의 경로 길이를
각 주축의 z_R로 나눈 값의 최솟값이 10(`DEBYE_MIN_RAYLEIGH`, 기존 `direct.FAR_ZONE`과 같은 값)보다 작으면 검산을 돌리지 않고
`Outside domain`으로 표시한다. 이때 Mode η는 근축 값을 쓰고, 근축 오차를 보정하는 곡면 보정(P3)도 하지 않는다(보정 목표가 틀린 검산이므로).
Lens는 이 시험에 넣지 않는다. Lens는 Port 점에서 나온 광선으로 설계되므로 광선 검산과 같은 모델이고, Field 비교(P7a)에서
6 z_R 1.0000 대 0.99998, 2 z_R 1.000 대 0.980으로 오차가 작고 방향이 반대(약간 높게)다. 근접 Lens는 원래 Field 검산(P7a)을 쓴다.
첫(마지막) 곡면 소자가 Lens인 쪽은 Lens가 Waist를 다시 만들므로 그쪽은 시험하지 않는다. Lens Family(Lens + 반사면)는 P4 규칙(광선 검산 η ≥ 0.95로 채택,
곡면 보정 포함)을 그대로 두고, Lens 없는 쪽 반사면이 10 z_R 안이면 `debye_domain` 경고만 붙인다(S3 등: 그 쪽 광선 검산은 보통 낮게 나오므로 채택은 보수적이지만,
보정 곡면은 그 검산에 맞춘 것이다).

**반사면 하나의 Physical Optics(P12).** 범위 밖인 단일 반사면 후보는 독립 계산으로 η를 낸다(`physical_optics.check_single`).
근축 Gaussian Port Mode를 **실제 반사면 곡면 위**(이차곡면 + 고차항)에서 표본화하고, Scalar Kirchhoff 적분
E(P) ∝ ∫ E_inc(S) e^{−ik|P−S|}/|P−S| dS로 Target 면의 창(반 폭 = 4 × max(도착 Beam 반경, Target Mode 반경), 도착 Beam은 반사면의 Coddington 굴절력으로
구한 근축 값)까지 보낸 뒤 Target Mode와 Overlap을 구한다. 정규화는 도착 Field 자신의 전력이다(창 밖 손실은 창 크기로 작게 둔다).
반사면 표본 수는 Target 창 끝까지의 위상 기울기 k·창/거리에서 파장당 3점, 격자 n과 1.5n의 η 차이가 10⁻³ 이하면 Computed.
한 축 401점을 넘으면 Uncomputed(두 반사면 이상은 반사면 사이 표본이 너무 많아 하지 않는다). 편광·Fresnel 계수·경사 인자는 넣지 않는다
(손실 예산이 따로 다룬다). 결과는 `nonparaxial_check`에 `method = physical optics …`로, 광선 검산 판정은 `ray_check`로 남긴다.

**Mode Profile 변화(P12).** 후보마다 주광선을 따라 근축 Beam(각 주축의 1/e² 반경 w와 파면 곡률 1/R)을 기록하고
(`scene.beam.samples`의 `curvature_ts_per_m`), 소자를 만날 때마다 직전·직후 값을 뽑는다(`modeview.trace`): Source Port Mode → 반사면·Lens 면·
매질 경계 직전/직후 → Target 직전 도착 Beam → Target Port Mode. 반사면 하나 Family는 P12부터 반사면 뒤 Beam을 Target Mode의 역전파가 아니라
반사면 굴절력(t: 2κ/cosθ, s: 2κ·cosθ)을 지난 **정방향** Beam으로 그린다. 도착 Beam과 Target Mode의 축별 Overlap은
η_axis = 2/√((w₁/w₂ + w₂/w₁)² + (k w₁ w₂ Δ(1/R)/2)²)이고, 크기 인자 η_size = 2/(w₁/w₂ + w₂/w₁), 곡률 인자 η_curv = η_axis/η_size로
나눈다(k는 **도착 매질**의 k₀n). 두 축 곱은 분리 가능한 Gaussian 추정이며, 축 회전이 없으면 엔진 근축 η와 같다(L3·L4에서 차 < 10⁻³).
최종 Mode η는 검산값(광선·Field·Physical Optics)이고, 차이는 근축 모델이 보지 못하는 수차·근접장 효과로 설명한다.
화면·보고서에는 이 값들과 한국어 설명(`summary_ko`)을 함께 보인다.

## Port 내부 손실(Edge coupler·Taper)과 Lens 형상 공차 (P12)

**Port 내부 손실(입력값).** 엔진은 Port Mode를 끝면에서 주어진 Mode(Gaussian 또는 Sampled Field)로 둔다. 그래서 SSC·Inverse taper 안에서
도파로 Mode가 끝면 Mode로 바뀌는 전이 손실은 계산하지 않는다(Taper 구조·Mode Solver가 필요). P11 문헌 비교에서 실측과의 차이 대부분(L1 ≈ 1.0 dB)이 이 항목이었다.
P12는 이 손실을 Port별 **입력값**으로 손실 예산에 넣는다: `losses.port_internal.{source|target} = {db}` 또는 편광별 `{db_s, db_t}`(Port의 s·t 축 방향 E),
출처 문자열 `source`. Total Coupling과 PDL에 곱해지고, 손실 분해표에 "Port 내부(입력값)"으로 출처와 함께 표시된다. 값 자체는 엔진이 검증하지 않는다.

**Lens 형상 공차.** 근접 Lens Family(P7a)의 선택 후보에 대해, Lens 형상을 바꿔 **같은 근접장 Field 검산**(QDHT 각스펙트럼 + 면 Slab 광선, 같은 창)을
다시 돌린다(한 번에 0.01~0.1 s). 손실은 같은 표본화의 기준 η 대비 dB다. 항목(Lens마다, ± 균일, 서로 독립):

| 항목 | 바꾸는 것 | 기본 공차 | 출처 |
|---|---|---|---|
| 곡률 반경 | 곡면마다 c → c(1 + δ) | ±1 % | 가정 |
| Conic | κ → κ + Δκ | ±0.05 | 가정 |
| 형상 오차 | 곡면마다 Δz = e·(r/R)⁴ (R = 유효 반경) | ±0.3 µm | 문헌 PV 0.22~0.38 µm(Gao 2025, 성형 비구면 MLA)을 모든 방식에 적용, r⁴ 모양은 가정 |
| 두께·높이 | 독립 Lens 중심 두께(Port에서 먼 면 이동), 접합 Lens 몸체 길이, GRIN 길이 | ±1 µm | 가정 |
| GRIN 기울기 | g → g(1 + δ) | 곡률 공차와 같은 % | 가정 |
| 등방 수축 | Lens 몸체를 바닥 기준으로 (1 − s)배(z·r 축소, c·비구면 계수 재조정) | 0(보정됨) | 설정 |

기판 면 Lens(`surface`)는 테두리가 면에 있으므로 높이 항목이 없다(곡률 오차에 포함). 결과는 세 가지다.
① 항목 하나씩 공차 끝(±)의 손실. ② 항목 하나씩 ±1 dB 허용치: 공차 끝과 loss ∝ x² 추정에서 시작해 log-log Secant로 Field 검산 손실이 1 ± 0.05 dB가 되는 값을
찾는다(최대 6회; 50 × 공차를 넘으면 "> 50×"). ③ 모든 항목을 동시에 뽑은 Monte Carlo(기본 100회, 고정 Seed): 손실 중앙값·p90·p99·최대, 1 dB·0.5 dB 이내 비율.
선택 후보 하나만 계산한다(2 vCPU에서 0.3~9 s). Lens 위치 오차는 P8 배열 Monte Carlo가, 비회전 형상 오차(비점·Coma)·거칠기·재료 굴절률 오차는 다루지 않는다.

## 장면 편집이 계산에 주는 영향 (P13)

P13은 조작성 기능이지만 아래 네 가지는 계산 결과를 바꾸거나 새 값을 낸다.

**재질 라이브러리.** `materials.LIBRARY`(공개 문헌·데이터시트만)의 분산식으로 파장별 굴절률을 계산한다. 브라우저도 서버가 준 같은 계수로 계산한다(`/api/materials`).

| 재질 | 모델 | 자료 범위 | 출처 |
|---|---|---|---|
| Fused silica | 3항 Sellmeier | 0.21~3.71 µm | Malitson, JOSA 55, 1205 (1965) |
| N-BK7 | 3항 Sellmeier | 0.3~2.5 µm | SCHOTT 데이터시트 |
| BOROFLOAT 33 | 2항 Cauchy(표 6점 최소제곱) | 435.8~656.3 nm | SCHOTT technical details(참고값) |
| Silicon | Li 식 | 1.2~14 µm | Li, J. Phys. Chem. Ref. Data 9, 561 (1980) |
| IP-Dip, IP-S, IP-L, OrmoComp | 3항 Cauchy | 450~850 nm | Gissibl et al., Opt. Mater. Express 7, 2293 (2017), UV 경화 |
| 공기 | 상수 1.000 | — | 근사 |

자료 범위 밖은 외삽이고 화면에 표시한다(예: IP-Dip @ 1550 nm). 2광자 노광 조건에 따른 폴리머 굴절률 변화(문헌상 ~5×10⁻³)는 들어 있지 않다. 사용자 재질은 상수 굴절률로 브라우저에만 저장된다.

**물체 Keep-out.** `bodies`의 상자·원기둥(축 정렬, 원기둥은 외접 상자)은 역할이 `keepout`이면 기존 Keep-out 상자와 똑같이 탐색 제약(반사면 Patch 상자·주광선 선분)과 Package 검사에 들어간다. Port 위치를 1 µm 안에 포함하는 물체는 그 Port의 몸체로 보고 제외한다(Port 몸체는 P4c 규칙이 따로 다룬다). 원기둥을 외접 상자로 보므로 보수적이다.

**크기 있는 Substrate.** `medium_block.size_mm = [a, b]`는 상면 중심(`surface_point_mm`)에서 면 안 두 축(`block_axes`: 법선 ±Z면 X·Y, ±X면 Y·Z, ±Y면 X·Z)으로 ±a/2, ±b/2다. 광학 계산(상면 굴절, 등가 Port)은 그대로 평면 한 장이고, 설계 뒤에 후보마다 다음을 검사한다(`api.substrate_review`).
① 주광선이 상면을 지나는 점이 가로·세로 안인가.
② Substrate 안 반사면 Sag 격자의 모든 점이 옆면 안, 두께 안인가.
③ Substrate 안 Lens 꼭짓점이 옆면 안인가.
밖인 후보는 표시하고 목록 뒤로 보내며, 선택 후보가 밖이면 같은 Family의 첫 통과 후보로 바꾼다. Beam 폭(1/e² 반경)은 검사에 넣지 않는다(주광선과 실제 면 기준). 옆면에서의 반사·굴절은 모델 밖이다.

**결과 편집(요소 이동 평가).** 선택 후보의 정렬 모델(P4b `alignment.System`)을 서버가 설계마다 기억하고(최근 4개 문서), 사용자가 준 이동(반사면: 세계 X·Y·Z와 면 안 두 축 기울기, Lens: 옆 2축·축과 기울기 2축)을 요소에 적용한다.
- 중심 광선을 **정확히** 다시 추적해 Target에서의 위치·각 어긋남 e를 구하고, P4b의 정확한 Gaussian Overlap 이차형식 eᵀGe로 손실을 낸다. 초점·크기 변화는 들어가지 않는다.
- 같은 이동의 선형 모델(Jacobian) 값을 함께 준다. 작은 이동에서 두 값은 5 % 안에서 같다(S1, 2 µm).
- 광선 검산(P3)이 적용되는 후보는 옮긴 요소로 η를 다시 계산해 초점 변화까지 포함한 변화를 준다.
- 보정: 한 요소의 5 자유도를 선형 모델 최소제곱으로 다시 맞추고 정확 추적으로 확인한다(곡률은 그대로).
- 근접 Lens 후보는 Lens 축 방향 이동만 근접장 Field 검산(P7a)으로 계산한다.

## Mode Overlap

η_mode=|∫E_target* E_incident dA|² / (∫|E_target|² dA ∫|E_incident|² dA).
동일 transverse plane의 두 정규화된 Gaussian을 두 1D complex integral로 계산합니다.
두 field의 radius와 curvature를 모두 보존합니다. Low-level overlap 함수는
offset과 small-angle phase ramp도 지원하지만 M1 path solver는 vertex closure를
요구하며 alignment sweep을 제공하지 않습니다. Log overlap은 underflow 시에도
유한한 mismatch dB를 보존합니다. Mode mismatch dB는 physical insertion loss가 아닙니다.

## 유효범위와 미계산 항목 (v1.0 기준)

Guard 수치는 [Frozen Benchmark](M1_BENCHMARK.md)를 따른다(발산각 0.1 rad, 3w·|κ| 0.15, 입사각 70°, Aperture tail 10⁻⁶).
Guard는 보수적인 Screening 규칙이며 수차·Overlap 오차의 엄밀한 상한이 아니다.

| 항목 | 상태 | 모델 |
|---|---|---|
| 후보 생성 | Computed | Scalar Paraxial Gaussian(동일평면 분리형, 비동일평면 2×2 q-tensor), 균질 Glass 한 덩어리 |
| 비근축 η | Computed | 각스펙트럼 + 기하광학 반사·굴절(Debye), 근접 Lens는 QDHT 근접장(회전 대칭, 동축 + Fold 반사면 1개). Waist에서 10 z_R 안의 곡면 반사면은 `Outside domain`(근축 η 사용), 반사면 하나는 Physical Optics(Kirchhoff) (P12) |
| Fresnel·반사면·끝면·흡수·편광 | Computed | 주광선 따라 Fresnel(무코팅·AR 가정 0.25 %), 금속 반사(J&C·Rakić 표), TIR, P-matrix 편광, 사용자 흡수 dB/mm (P9) |
| 위치 오차·수율 | Computed | 근축 중심 추적 + 닫힌 식 Gaussian Overlap Monte Carlo (P8), 정렬 연구 (P4) |
| Sampled Field·Grating | Computed | 최적 Overlap Gaussian 성분 + 손실 예산의 성분 항목 (P10) |
| 3D 형상 | Computed | glTF·STL·Faceted STEP(곡면은 삼각형 면, 제작 데이터 아님) |
| Vector 근접장·Aperture 모서리 회절 | Uncomputed | 근접장은 Scalar, Aperture 밖은 잘림으로만 처리 |
| 다층 코팅·거칠기·산란 | Uncomputed | AR은 단일 반사율 가정 |
| 제작 형상 오차 | 부분 (P12) | 근접 Lens의 곡률·Conic·r⁴ 형상·두께·수축 공차(Field 검산). 반사면·P4 Lens Family의 형상 오차, 비회전 오차는 없음 |
| Edge coupler·Taper 내부 손실 | 입력값 (P12) | Port Mode는 끝면에서 주어진 Gaussian(또는 Sampled Field). 내부 전이는 계산하지 않고 문헌·측정값을 `losses.port_internal`로 넣는다 |
| 기계 간섭 전체(Package Clearance) | 부분 | 반사면 Patch 교차·Lens 몸체·Cavity·FAU 몸체 상자만 |
| 특허성·FTO | 판단하지 않음 | — |

공개 문헌과의 비교(P11)는 [VALIDATION](VALIDATION.md)의 L1·L2에 있다: 모델이 다루는 성분(Mode·Fresnel·끝면)은 문헌의 분해와 맞고,
남는 차이는 모델 밖 항목(Edge coupler 전이, 인쇄 형상 오차, 정렬)으로 설명된다.

## 공개 이론 Reference

- E. Hecht, *Optics*, 5th ed., Ch. 5 — 한 굴절면의 무수차 Conic(κ = −(n₂/n₁)²), Cartesian Oval.
- Y. Xu et al., "3D-printed facet-attached microlenses for advanced photonic system assembly," Light: Adv. Manuf. 4, 3 (2023) — L1.
- P.-I. Dietrich et al., "In situ 3D nanoprinting of free-form coupling elements for hybrid photonic integration," Nat. Photon. 12, 241 (2018) — L2, L3·L4(TIR 반사면, P12).

- J. A. Arnaud, H. Kogelnik, "Gaussian light beams with general astigmatism," Appl. Opt. 8, 1687 (1969) — 일반 비점수차 Beam.
- B. Richards, E. Wolf, Proc. R. Soc. A 253, 358 (1959) — 각스펙트럼 + 기하광학(Debye) 결상 계산.
- I. H. Malitson, "Interspecimen comparison of the refractive index of fused silica," J. Opt. Soc. Am. 55, 1205 (1965) — Fused silica Sellmeier.
- SCHOTT D 263 T eco data sheet (nC, nd, nF) — 1550 nm 값은 2항 Cauchy 외삽 가정(±0.01).

Franz X. Kärtner, MIT 6.977 *Ultrafast Optics*, Spring 2005,
§7.1.1, Eqs. (7.4)–(7.10), Table 7.1 (printed pp. 258–262):
[공식 MIT OCW 교재](https://ocw.mit.edu/courses/6-977-ultrafast-optics-spring-2005/f806ff596f9bffb74003360e2c05c086_MIT6_977S05_textbook.pdf).
Mirror tangential/sagittal ABCD와 ordinary Gaussian propagation을 확인했습니다.
Principal curvatures가 다른 경우는 local surface의 두 축 curvature를 각각
적용한 확장이며 exact-surface differential ray test로 독립 확인합니다.
Overlap은 위 normalized Gaussian integral에서 직접 유도하고 quadrature로 검증합니다.
