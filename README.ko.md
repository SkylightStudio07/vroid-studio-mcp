# vroid-studio-mcp

[한국어](README.ko.md) | [English](README.md) | [Русский](README.ru.md)

![vroid-studio-mcp 작업 과정](docs/media/promo.gif)

`vroid-studio-mcp`는 **MCP 인터페이스를 제공하는 VRoid Studio 2.14.0 확장 도구**입니다.
앱 내부의 BepInEx 플러그인을 통해 AI 에이전트가 VRoid의 내부 API를 호출하여 캐릭터를 만들고
편집합니다. 실험적 기능으로 ComfyUI를 이용한 텍스처 작업과 Blender를 이용한 얼굴 형상·액세서리
작업도 연결합니다.

MCP는 편집 명령을 주고받는 인터페이스입니다. 플러그인은 추가 형상을 VRoid Studio 안에서 표시하고,
저장한 모델을 다시 열 때 복원하는 역할도 합니다.

## 원화와 VRM 모델 비교

각 캐릭터의 첫 줄은 왼쪽부터 **2D 참고 그림**, **비슷한 각도에서 본 3D 얼굴**, **같은 모델의 상반신**입니다.
두 캐릭터 모두 원화와 대조하며 여러 차례 다듬었습니다. 3D 이미지는 내보낸 VRM을 웹 뷰어에서 촬영했습니다.

### 시리우스 · 벽람항로 · v41

얼굴은 NovelAI로 생성한 정면화를 기준으로 맞췄습니다. 홍채와 눈꺼풀을 별도 메시로 만들어
홍채는 시선을 따라 움직이고, 눈을 감으면 속눈썹은 눈꺼풀을 따라 내려옵니다.

![시리우스의 NovelAI 정면화, v41 모델 정면, 레이스 머리띠와 메이드복이 보이는 사선 모습](docs/images/studies/sirius-v41.jpg)

<details>
<summary>벽람항로 의상 원화와 모델 앞뒤 비교</summary>

메이드복을 중심으로 제작했고 원화 속 함선 장비와 검은 생략했습니다.

![벽람항로 시리우스 원화와 앞치마, 허리 리본이 보이는 모델의 앞모습과 뒷모습](docs/images/studies/sirius-outfit.jpg)

</details>

### 엔지니어 · Vertex Headset · v48

금빛 눈매와 헤드셋 주변의 머리카락을 비교할 수 있도록 원화에 맞춰 얼굴 각도를 기울였습니다.
오른쪽은 Blender로 제작한 렌치를 손에 쥔 모습입니다.

![엔지니어 원화, 같은 각도로 얼굴을 기울인 v48 모델, 헤드셋과 파란 손잡이 렌치가 보이는 상반신](docs/images/studies/engineer-v48.jpg)

<details>
<summary>엔지니어 전신 원화와 모델 앞뒤 비교</summary>

![엔지니어 전신 원화와 긴 포니테일, 공구 벨트, 꼬리가 보이는 모델의 앞모습과 뒷모습](docs/images/studies/engineer-outfit.jpg)

</details>

[이미지 출처와 렌더링 환경](docs/images/studies/README.md) · 캐릭터 모델 파일은 저장소에 포함하지 않습니다.

## 무엇이 저장되고, 언제 플러그인이 필요한가요?

| 구분 | 역할 | 다시 열 때 |
|---|---|---|
| VRoid 기본 편집 | 프리셋, 파라미터, 색상, 기본 머리카락, 편집 가능한 텍스처 | 일반 모델 데이터로 저장되며, 추가 형상 표시 기능과 별개로 유지됩니다. |
| 실험적 형상 확장 | 동일한 원본 메시를 바탕으로 한 얼굴 수정과 아이라인·속머리층·옷깃·리본·헤일로 등 | 패키지와 텍스처가 `.vroid` 안에 저장됩니다. 표시하려면 이 플러그인이 로드되어야 합니다. |
| 외부 제작 도구 | ComfyUI 텍스처 워크플로, Blender 메시 제작·베이킹 | 해당 제작 단계에서 사용합니다. 저장된 내장 결과를 다시 열기만 할 때는 필요하지 않습니다. |

### 확장 모델을 여는 순서

1. **BepInEx와 `VroidStudioMcp.dll`이 설치된 VRoid Studio**를 실행합니다. 작업용 복사본을 따로
   두었다면 그 폴더의 `VRoidStudio.exe`를 직접 실행하세요. `.vroid`를 더블클릭하면 파일 연결 설정에
   따라 플러그인이 없는 다른 설치본이 실행될 수 있습니다.
2. 앱 안에서 저장한 `.vroid`를 열고 모델 로딩이 끝날 때까지 기다립니다. 플러그인이 내장 형상을
   자동으로 복원합니다. 이미 저장된 내장 결과를 여는 데 JSON을 따로 가져오거나 Blender·ComfyUI를
   켤 필요는 없습니다.
3. 추가 파츠가 보이지 않으면 플러그인이 로드되었는지 확인하고 MCP의 `face_bridge_status`를
   조회합니다. 정상적으로 활성화된 패키지는 저장된 해시와 활성 해시가 같고 실행 오류가 없어야 합니다.
   원본 메시가 바뀌었거나 패키지를 담은 데이터가 사라졌다면
   [복구 절차](docs/face-bridge.md#compatibility-and-recovery)를 따릅니다.

**플러그인이 없는 일반 VRoid Studio에서는 추가 형상이 활성화되지 않습니다.** `.vroid`에 저장했다고
해서 추가 파츠가 VRoid의 기본 편집 아이템으로 바뀌는 것은 아닙니다. 임의의 Blender 장면 가져오기,
추가 형상을 포함한 기본 VRM 내보내기, 천 시뮬레이션, 모든 표정·애니메이션 조합은 검증 범위 밖입니다.
기본 편집을 더 진행하기 전에 확장 모델과 체크포인트를 따로 보관하세요.

## 주요 기능

- **의상 메시 편집** — Blender에서 [vroid_garment.py](tools/garment-bridge/vroid_garment.py)를
  설치하고 오브젝트 모드의 **N → VRoid → Refresh layers**에서 상의·하의·신발 레이어를
  불러옵니다. 정점 위치만 편집하고 오브젝트 모드로 돌아와 전송하세요. 면 연결과 UV를
  유지해야 합니다. Blender 없이 [MCP 브러시](docs/external-api.md#garment-mesh-editing)도
  사용할 수 있습니다. 체크포인트를 보존하려면 전송 후 **다른 이름으로 저장**하세요.
  편집 결과를 다시 열 때는 플러그인이 필요합니다.
- **[새 의상 제작](docs/external-api.md#custom-outfits)** — 같은 애드온의
  **N → VRoid → Custom Outfit → Load body reference**에서 몸을 불러오세요.
  Blender에서 만든 여러 메시를 한 벌로 선택해 미리 보거나 실시간으로 동기화할 수 있습니다.
  본 가중치를 자동으로 적용하며 불투명 재질과 기본 자세의 신체 관통 검사를 지원합니다.
  적용 후 **다른 이름으로 저장**하고 원본 `.blend`도 보관하세요. 다시 열 때는 플러그인이
  필요합니다. VRM 0.x와 1.0은 `vrm_export`로 내보내세요.
- **[치마와 코트 자락 물리](docs/external-api.md#spring-panels)** — Blender 애드온 1.4의
  **Custom Outfit**에서 **Spring skirt** 또는 **Coat tails**를 선택하세요. 기존 옷도 함께
  선택해 적용한 뒤 **다른 이름으로 저장**하세요. MCP `vrm_export`로 내보낸 VRM 0.x와 1.0에
  물리가 적용됩니다. 별도 동작 검사 도구로 관통을 확인하고 개선된 복사본을 저장할 수 있습니다.
  큰 동작에서는 관통이 남을 수 있습니다.
- **[밀착 의상](docs/external-api.md#body-fit)** — **N → VRoid → Body Fit**에서 수트·상의·
  레깅스 또는 선택한 신체 면으로 의상을 만듭니다. 신체 본 가중치를 그대로 쓰고 간격을
  mm 단위로 조절합니다. 가려진 피부를 숨기고 정지 자세 7개에서 교차를 검사할 수 있습니다.
  체형 변경 후 면 구성이 같으면 다시 연결해 맞추세요. 기존 의상은 자동으로 벗기지 않습니다.
  Blender 애드온 1.5의 **Correct in 7 poses on copy**는 부위별 간격을 조절해 일곱 자세 중
  어느 하나도 교차가 늘지 않고 합계가 줄어들 때만 복사본을 만듭니다. 관통이 남을 수 있습니다.
- **[Unity 장비·표정 제어](docs/engine-handoff.md#avatar-runtime)** — UniVRM 1.0이 설치된 Unity 6
  프로젝트에 로컬 패키지를 추가하세요. 재질 단위로 겉옷과 장비를 켜고 끄거나 가려지는 안쪽 옷을
  숨길 수 있습니다. 단일 본에 고정된 장비를 다른 본으로 옮기고 감정·모음·깜빡임·시선을 조합합니다.
  씬 인스턴스에서 동작하며 원본 VRM은 그대로 유지됩니다.
- **[몸 피부 음영](docs/external-api.md#editable-textures)** — `texture_prepare`에
  `TransferableGroupType.N00.Level1.BodySkin`을 지정하면 노멀맵은 유지하고 피부 기본 이미지만 편집할 수 있습니다.
- **[원피스 텍스처](docs/external-api.md#editable-textures)** — `texture_prepare`에
  `TransferableGroupType.N00.Level1.Onepiece`를 지정하세요. 원단과 신체 가림 마스크를 구분해 확인하세요.
  변환하면 저장 경로가 체크포인트로 바뀌므로 편집 후 **다른 이름으로 저장**하세요.
- **[원화 텍스처 맞추기](docs/external-api.md#reference-projection)** — 앱에서 모델을 열고
  Node.js 22 이상으로 `node tools/texture-studio/studio.mjs`를 실행한 뒤 출력된 로컬 주소를 여세요.
  원화와 레이어의 대응점을 맞춰 색·선·하이라이트를 옮기거나 원화 색으로 홍채를 다시 그립니다.
  양쪽 자동 맞춤은 좌우로 분리된 홍채용입니다. 별도 반사광이 있으면 반사광을 0으로 설정하세요.
  후보 확인 후 적용하고 **다른 이름으로 저장**하세요. 눈매 형상은 유지되며 재질 색의 영향을 받습니다.
  **윗속눈썹 추출**은 지정한 한쪽 눈에서 어두운 윗선을 추적해 두께와 끝 길이를 조절합니다.
  **헤어 채색**은 원화에서 다섯 가지 색을 뽑아 기존 가닥의 명암에 맞춥니다. 공유 재질은 함께 바뀝니다.
  별도 [VRM 피팅 도구](docs/face-bridge.md#portrait-fitting)는 호환되는 얼굴 스타일의 VRM 1.0
  복사본에서 위 눈꺼풀과 눈 감기·윙크를 함께 보정합니다. 원화와 렌더의 눈 위치를 먼저 맞춰 주세요.
  헤드셋 캐릭터용 [헤어·의상 도구](docs/face-bridge.md#hair-and-fabric-finish)는 앞머리 빛띠,
  포니테일 광택, 의상 주름과 봉제선을 VRM 복사본에 적용합니다. 시점별 반사는 MToon이 필요하며
  주름은 텍스처에 그려집니다. 얼굴 실험 도구의 네온 검토는 선택 사항이며 활성화하면 원화와 렌더를 외부로 보냅니다.
  오프라인 [재질·카메라 도구](docs/face-bridge.md#surface-style-and-review-camera)는 MToon 재질 이름으로
  종류를 분류하고 원화에서 뽑은 색과 다른 캐릭터의 명암 설정을 조합합니다. 수동으로 표시한 관절에 맞춘
  자세는 미리보기에만 쓰고 재질은 VRM 1.0 복사본에 저장합니다. 적용 전에 분류 목록을 확인하세요.
  로즈와 헤드셋용 [채색 프로파일](docs/face-bridge.md#illustrated-hair-and-contact-shadows)은 VRM 복사본에
  머리 빛띠와 고정된 접촉 그림자, 부위별 MToon 윤곽색을 적용합니다. 그림자는 백그라운드에서 Blender로 계산하고
  지원하는 색상표의 같은 행 안에서 UV를 조정합니다. 두 프로파일 모두 얼굴과 눈 재질을 유지합니다.
  후속 [셀 채색 도구](docs/face-bridge.md#cel-shading-and-projected-bangs)는 피부 혈색과 MToon 명암을 조절합니다.
  고정된 앞머리 그림자에는 Cel.vrm을 사용하세요. UnityBase.vrm에
  [VertexCelLighting](docs/engine-handoff.md#vertex-cel-lighting)을 붙이면 조명 방향에 따라 그림자와 림라이트가
  바뀝니다. Unity 6 내장 렌더 파이프라인과 D3D11에서 확인했습니다.
  오프라인 [원화 비교 도구](docs/face-bridge.md#illustration-comparison)에서 같은 구도의 VRM 렌더 두 장과
  부위별 색차, 원화와 겹친 면적, 장비 누락을 확인할 수 있습니다. 로즈와 헤드셋 예제에는
  해당 원화와 구도를 맞춘 카메라 설정이 필요합니다. 최종 버전은 작업자가 직접 선택합니다.
  [턱선 피팅](docs/face-bridge.md#jaw-fitting)은 원화에서 표시한 윤곽을 읽어 VRM 복사본의 하관을 조정합니다.
  제공된 설정은 로즈와 헤드셋의 해당 얼굴 메시에서만 동작합니다. 메시 경계와 눈 모양, 표정 변형값은 유지합니다.
  [얼굴 선화 도구](docs/face-bridge.md#portrait-line-pass)는 턱선을 조정한 VRM 복사본의 부위별 외곽선 굵기와
  코, 입술, 홍조, 목 그림자, 머릿결을 다듬습니다. 목 그림자는 텍스처에 고정되며 눈 재질과 표정 변형값은 유지됩니다.
  오프라인 [공통 그림체 도구](docs/face-bridge.md#shared-illustration-profile)는 로즈와 헤드셋 원화에
  표시한 영역에서 공통 특징을 측정해 검토된 아이보리 VRM 복사본의 홍채, 피부, 머리카락과 의상을
  조정합니다. 얼굴 메시, 아이라인과 표정은 유지합니다.
  [헤어 조형 도구](docs/face-bridge.md#reference-guided-hair-flow)는 이 아이보리 복사본에서 검은 앞머리와
  긴 머리의 좌우 폭을 원화에 맞추고 Blender 베지어 곡선을 따라 가닥을 생성합니다. 뒷머리 물리 체인
  세 개의 움직임도 검사합니다. 현재 조형 설정은 아이보리 전용입니다.
  [아이보리 눈 도구](docs/face-bridge.md#ivory-eye-finish)는 시선과 눈꺼풀 형태를 유지하면서 보라색 홍채에
  깊이를 더하고 흰자 그림자와 붉은 아이라인을 다듬습니다. 일반 VRM의 반사광은 고정됩니다.
  [Unity 눈 조명](docs/engine-handoff.md#ivory-iris-lighting)을 추가하면 카메라와 방향광에 따라 반사광이 움직입니다.
  [아이보리 눈꺼풀 보정](docs/face-bridge.md#ivory-lid-fit)은 속눈썹의 깊이와 눈 감김을 다듬고
  상하 시선용 표정 두 개를 추가합니다. [Unity 얼굴 조명](docs/engine-handoff.md#ivory-portrait-lighting)은
  눈꺼풀을 시선에 연동하고 볼과 코, 턱 아래에 방향광에 따른 그림자를 만듭니다.
  [아이보리 눈매와 앞머리 보정](docs/face-bridge.md#ivory-lash-and-fringe-fit)은 앞꼬리와
  바깥 속눈썹, 쌍꺼풀을 표정에 맞춰 움직이는 메시로 만듭니다. Unity에서는 앞머리 모양을 따라
  얼굴에 그림자가 생기며 다른 뷰어에서는 옅은 고정 그림자가 남습니다.
  [아이보리 피부와 머릿결 보정](docs/face-bridge.md#ivory-skin-and-silk)은 피부색과
  머리카락 하이라이트를 VRM 사본에 저장합니다. Unity 내장 렌더 파이프라인에서는
  조명에 따라 피부 음영이 변하고 시점에 따라 머리 광택이 움직입니다.
  [헤드셋 선화 보정](docs/face-bridge.md#headset-contours)은 VRM 사본의 앞머리 끝과
  턱선을 가늘게 만듭니다. Unity 컴포넌트를 추가하면 거리에 따라 선 굵기가 달라지고
  빛을 받는 볼의 선이 옅어지며 역광에서 윤곽선 색이 바뀝니다.
  [헤드셋 시점별 얼굴 보정](docs/face-bridge.md#headset-view-fit)은 먼 쪽 눈과 볼,
  턱끝, 옆얼굴을 다듬는 Blender 셰이프 키 7개를 추가합니다. 자동 적용하려면
  제공된 Unity 컴포넌트나 three-vrm 모듈을 연결하세요.
  [헤드셋 얼굴 조형](docs/face-bridge.md#headset-face-sculpt)은 Blender에서
  19차 얼굴과 셰이프 키 76개를 함께 다듬습니다. 버전별로 전신 VRM과 얼굴만
  편집할 수 있는 Blender 파일을 내보냅니다.
  [헤드셋 21차](docs/face-bridge.md#headset-midface)는 20c의 코끝을 옅게 하고
  홍조를 조금 올립니다. Unity와 전용 브라우저 뷰어에서는 카메라와 주광에 반응하는
  코 음영을 켤 수 있습니다. 일반 VRM 뷰어는 저장된 색을 사용합니다.
  [헤드셋 22차](docs/face-bridge.md#headset-smile)는 VRM과 편집용 Blender 얼굴의
  입매와 입술 선 농도를 다듬습니다. 비교 뷰어에서 표정 강도를 조절하고 한쪽 웃음과
  다섯 모음 발음을 확인할 수 있습니다.
  [헤드셋 23차](docs/face-bridge.md#headset-smile-motion)는 여섯 표정에서
  입꼬리 움직임에 맞춰 볼과 아래 눈꺼풀을 조절합니다. 대표 표정, 한쪽 웃음,
  대화에서는 뷰어에서 입 모양을 유지한 채 눈 감기를 조절할 수 있습니다.
  [헤드셋 24차](docs/face-bridge.md#headset-reactions)는 독립형 360° 뷰어와
  Unity에서 대표 미소, 한쪽 웃음, 대화를 재생합니다. 시선이 먼저 움직이고
  고개와 표정이 뒤따릅니다. 대화는 음성 없는 예시입니다.
  [헤드셋 25차](docs/face-bridge.md#headset-jaw)는 정면과 아래에서 본 턱선을
  24차와 비교합니다. 아래 각도 보정은 뷰어나 Unity의 VertexViewFit에서 작동합니다.
  [헤드셋 25b](docs/face-bridge.md#headset-cheek)는 볼 뒤쪽과 목이 이어지는
  윤곽을 다듬고 좌우 10° 비교를 추가합니다.
  [헤드셋 25c](docs/face-bridge.md#headset-curve)는 볼 아래를 둥글게 다듬고
  턱을 조금 짧게 만듭니다. 표정별 변형값은 유지합니다.
  [헤드셋 25d](docs/face-bridge.md#headset-edge)는 원화의 사선 구도에 맞춰
  턱끝을 날렵하게 다듬고 볼의 윤곽을 조정합니다.
  [헤드셋 25e](docs/face-bridge.md#headset-neon)는 네온이 설계한 얼굴선입니다.
  뷰어에서 슬라이더로 25d와 25e 사이를 조절할 수 있습니다.
  [헤드셋 25f](docs/face-bridge.md#headset-upper-cheek)는 25e 턱선을 유지하고
  윗볼의 툰 음영과 단색 메시 윤곽을 다섯 각도에서 비교합니다.
  [헤드셋 26](docs/face-bridge.md#headset-face-outline)은 25e를 유지하면서 웹 뷰어와
  Unity 빌트인 포워드 렌더러에서 얼굴 부위별 외곽선과 턱 선압을 조절합니다.
  [헤드셋 27](docs/face-bridge.md#headset-face-sdf)은 두 환경에서 광원 방향에 따라
  얼굴 음영을 바꾸고 강도와 경계 흐림을 조절합니다. VRM 파일은 그대로 유지합니다.
  [헤드셋 28](docs/face-bridge.md#headset-hair-shader)은 두 환경에 앞머리 하이라이트와
  포니테일 음영을 추가합니다. 웹에서 볼·턱선 보정 시안을 비교할 수 있고, 25개 각도에서
  무채색 음영과 깊이, 표면 방향을 확인할 수 있습니다.
  [헤드셋 29](docs/face-bridge.md#headset-multiview-fit)는 원화에 보이는 볼과 턱선을 맞추고
  8개 시점에서 형태가 과하게 바뀌지 않도록 조절합니다. 별도 VRM으로 저장하며 웹에서
  25e·28차·29차를 같은 구도로 전환해 볼 수 있습니다.
  [헤드셋 42](docs/face-bridge.md#headset-cinema) 웹 뷰어에서 촬영 구도 4개와 색보정 3종을 선택할 수 있습니다.
  [헤드셋 47](docs/face-bridge.md#headset-hybrid-lighting)에서는 46C 웹 뷰어와 Unity Built-in Forward에서 여섯 가지 재질의 반사 강도, 직조 결, 스튜디오 환경광을 조절할 수 있습니다. 이 효과는 앱 밖에서 동작하며 VRM에 저장되지 않습니다.
  [헤드셋 48](docs/face-bridge.md#headset-ear-sculpt)은 검증한 VRM 두 버전의 귀를 다시 만들고 헤드폰 위에 옆머리를 추가합니다. 웹 뷰어에서 기존 형태와 비교할 수 있습니다.
  [헤드셋 45](docs/face-bridge.md#headset-toon-lighting) 웹 뷰어와 Unity에서 피부·머리·의상의 음영을 따로 조절할 수 있습니다.
  Windows용 VRoid Studio에서는 업데이트한 DLL 옆에 45차 선택 번들 `vertexcinema`를 설치하고 재시작한 뒤
  모델을 열고 [shader_preview](docs/external-api.md#shader-preview)로 툰 조명이나 색보정을 시험하세요.
  저장 파일과 내보낸 모델에는 적용되지 않습니다. 작업실 배경과 윤곽광은 웹 전용입니다.
  [헤드셋 41](docs/face-bridge.md#headset-coverage-checks)은 이어컵 주변과 목덜미의 빈 곳을 채우고
  40b와 10개 각도에서 비교합니다. 지정 자세에서의 메시 교차, 머리카락 부착과 시선 정렬을 검사합니다.
  [헤드셋 40](docs/face-bridge.md#headset-adjustable-wrench)에는 왼손 렌치와 Blender 리그가 포함됩니다.
  웹 뷰어와 Unity에서 손가락이 손잡이를 감싸고 나사와 렌치 턱이 함께 움직입니다. 일반 VRM 뷰어에서는 손이 펴져 보일 수 있습니다.
  [40b 보정판](docs/face-bridge.md#headset-gaze-alignment)에서는 동공을 홍채 가로 중심에 맞췄습니다.
  웹 뷰어의 시선 정렬을 끄면 같은 구도에서 40차와 비교할 수 있습니다.
  [헤드셋 39](docs/face-bridge.md#headset-gold-iris)는 금빛 홍채의 윗그림자와 각진 동공,
  부드러운 반사광을 구현합니다. 일반 VRM 뷰어에서는 기본 텍스처가 보이며 웹과 업데이트한
  Unity 런타임에서는 카메라와 조명에 따라 반사광이 움직입니다.
  [헤드셋 38](docs/face-bridge.md#procedural-headset-lashes)은 검증된 37차 복사본에 표정을 따라
  움직이는 윗눈꺼풀 선과 속눈썹 메시를 만듭니다. 웹에서 같은 각도와 눈 감기 정도로 비교할 수
  있습니다. 아래 눈매와 눈 위 주름, 홍채 그림은 유지합니다.
  [헤드셋 37](docs/face-bridge.md#headset-orbit-stabilization)은 웹과 Unity에서 카메라를 돌릴 때
  눈꼬리가 과도하게 기울어지는 현상을 줄입니다. 같은 각도에서 36차와 비교할 수 있습니다.
  시점 보정을 지원하지 않는 뷰어에서는 기본 눈매가 그대로 보입니다.
  [헤드셋 36](docs/face-bridge.md#headset-eyeliner-and-lashes)은 검증된 35차 복사본에 편집 가능한
  SVG로 그린 아이라인과 속눈썹을 적용합니다. 웹 뷰어와 Unity 눈가 셰이더가 앞꼬리를 가늘게
  다듬습니다. 일반 VRM 뷰어는 새 텍스처만 표시하며 피부 쪽 앞꼬리 보정은 지원하지 않습니다.
  [헤드셋 35](docs/face-bridge.md#headset-eye-opening)는 검증된 34차 복사본의 눈매를 다듬고
  완전히 감은 눈 형태를 유지합니다. 웹 뷰어와 VertexViewFit을 적용한 Unity에서 시점에 따라
  눈꺼풀 기울기가 달라집니다. 홍채 텍스처와 시선 조작은 그대로입니다.
  [헤드셋 34](docs/face-bridge.md#headset-ponytail-shape-and-light)는 33차 포니테일의 윤곽과
  움직임을 다듬습니다. 오프라인 뷰어에서 모양과 빛띠, 머리 다발 사이의 그림자를 비교할 수
  있습니다. 새 조명 효과에는 뷰어 또는 Unity 컴포넌트가 필요합니다.
  [헤드셋 33](docs/face-bridge.md#headset-hairdeck-ponytail)은 HairDeck으로 만든 긴 머리를
  기존 포니테일 스프링에 연결해 별도 VRM으로 저장합니다. 오프라인 뷰어에서 32차와
  8방향 및 고개 움직임을 비교할 수 있습니다. 제작에는 Blender와 검증된 헤드셋 모델이 필요합니다.
  [헤드셋 32](docs/face-bridge.md#headset-eyelid-shading)는 31차 홍채를 유지하면서 웹 뷰어와
  Unity에서 눈꺼풀 그림자, 흰자 색감, 속눈썹과 눈앞머리를 조절할 수 있습니다.
  [헤드셋 31](docs/face-bridge.md#headset-iris-lighting)은 웹 뷰어와 Unity에서 금빛 홍채에
  진한 테두리와 작게 움직이는 반사광을 더합니다. VRM 파일의 눈은 30차 그대로입니다.
  [헤드셋 30](docs/face-bridge.md#headset-vertical-view-correction)은 위에서 보이는 턱끝과
  아래에서 보이는 턱 밑 굴곡을 다듬습니다. 웹과 Unity에서 시점 보정을 켜면 작동하며
  수평 시점은 29차와 같습니다.
- **실험적 눈화장 편집** — 알파 채널을 명시적으로 교체하여 아이라인의 불투명도와 외곽 형태를
  바꾸고, RGBA 원본을 정확히 백업·복원합니다. 기본 아이라인·속눈썹·FacePaint 아이섀도의 편집,
  화면 변화, 저장 후 재열기를 검증했습니다. FacePaint를 편집 가능한 레이어로 준비할 때는 모델
  체크포인트를 먼저 만듭니다. [범위와 예시](docs/makeup-editing.md).
- **[Blender 헤어 메시](docs/external-api.md#hair-mesh-bridge)** — 기본 헤어를 적용한 뒤
  **N → VRoid → Hair Mesh**에서 기존 가닥의 정점을 편집하거나 앞머리·옆머리·뒷머리·포니테일을
  생성합니다. 선택한 메시를 앱에 동기화하거나 앱의 변경을 별도 미리보기로 받습니다.
  적용 후 **다른 이름으로 저장**하세요. 다시 열 때는 플러그인이 필요합니다.
  편집기에서는 새 가닥이 머리 본을 따라갑니다. `vrm_export`로 VRM 0.x 또는 1.0을 내보내면
  생성한 긴 가닥에 물리 본을 붙이고 어깨와 등에 충돌체를 추가합니다. `hair_physics`는
  `auto`(기본), `soft`, `firm`, `off` 중 선택하세요. 사용할 뷰어에서 움직일 때 관통 여부를 확인하세요.
- **실험적 머리카락 형상 편집** — 그룹과 가닥을 조회하고 브러시 가닥의 루트 이외 제어점을
  이동·복원합니다. 백업, 리비전 검사, 렌더 확인을 포함합니다. 앞머리 테스트 모델의 저장·재열기를
  검증했으며, 이미지에서 자동으로 헤어스타일을 재구성하거나 가이드를 편집하는 기능은 아직 없습니다.
  [API와 렌더 요구 사항](docs/external-api.md#hair-geometry).
- **VRM 내보내기와 Unity 전달** — `vrm_export`가 파일 대화상자 없이 앱의 자체 내보내기 기능으로
  VRM 0.x/1.0을 쓰고, `tools/engine-handoff`가 그 파일을 Unity 프로젝트에 넣습니다. Blender 추가
  형상이 있는 모델은 VRM 1.0 파일에 합쳐 넣어 Unity에서도 앱과 같은 모습이 나옵니다.
  다시 내보낼 때 `--expressions-from`으로 같은 얼굴과 같은 규격 버전의 VRM에서 단일 모프 타깃을
  쓰는 추가 표정을 복원할 수 있습니다. 앱의 표정 편집기에는 기존 항목만 표시됩니다. 프로젝트에
  UniVRM이 필요하며 Unreal은 아직 지원하지 않습니다. [작업 흐름과 한계](docs/engine-handoff.md).
- **캐릭터 생성·편집·저장** — 새 캐릭터를 만들거나 기존 모델을 열고 편집한 뒤 `.vroid`로 저장합니다.
- **에디터 제어** — 지원되는 `Face`, `Hairstyle`, `Body`, `Outfit` 섹션의 카테고리, 프리셋,
  개별 슬라이더와 색상을 다룹니다.
- **체형 조절** — 골반과 허리의 너비·두께, 허리선의 높이와 곡률, 허벅지와 종아리의 굵기를 조절합니다.
  허벅지가 무릎 쪽으로 가늘어지는 정도와 안쪽·바깥쪽 볼륨도 조절할 수 있습니다.
  기본 범위는 −1부터 +1까지이며, `extend=true`를 사용하면 −2부터 +2까지 확장됩니다.
  `bottoms_hem_fit`으로 반바지 밑단의 밀착도를 조절하고 `bottoms_leg_cut`으로 밑단을
  곡선으로 올릴 수 있습니다. `tops_fit`은 하의 허리띠를 덮는 헐렁한 상의를 몸에 맞춥니다.
  단일 재질의 `_Tops_` 메시를 쓰는 상의와 원피스에서는 `tops_center_fit`으로 가슴 중앙의,
  `tops_underbust_fit`으로 밑가슴의 옷 밀착도를 따로 조절합니다.
  `bust_width`와 `bust_projection`은 가슴과 옷의 폭과 앞쪽 돌출량을 함께 조절합니다.
  일곱 값의 범위는 0부터 1까지입니다. `bottoms_leg_cut_shape`으로 밑단을 평평하게 만들거나(−1)
  바깥쪽을 더 높이 올릴 수 있습니다(+1).
  플러그인은 설정을 `.vroid`에 저장하고 미리보기와 VRM 내보내기에서 피부와 의상에 함께 적용합니다.
  [조절 항목과 제한 사항](docs/external-api.md#body-proportions)
- **실시간 시각 피드백** — 모델 렌더와 프리셋 썸네일을 에이전트에 제공하여 결과를 보고 판단하게 합니다.
- **고품질 미리보기** — MSAA, 슈퍼샘플링(SSAA), 이방성 필터링을 설정할 수 있습니다.
- **읽기 쉬운 프리셋 이름** — 기본 내부 ID 대신 의미를 구별할 수 있는 이름을 제공합니다.
- **영어 UI 명칭 보정** — 서로 다른 슬라이더에 같은 이름을 붙인 기본 영어 번역을 보정합니다.

## 동작 방식

- 플러그인이 **VRoid Studio 내부 API**를 직접 호출합니다. 마우스·키보드를 흉내 내는 대신 엔진의
  메서드를 사용하고, 렌더된 미리보기에서 시각 피드백을 얻습니다.
- Blender에서 만든 추가 형상은 플러그인의 별도 렌더러가 표시합니다. 대응하는 패키지는 앱의
  직렬화 기능을 통해 저장하고, 모델을 열거나 지원되는 재구성이 끝나면 복원합니다.
  [얼굴·액세서리 브리지](docs/face-bridge.md)를 참고하세요.
- **[원화 기반 얼굴 피팅](docs/face-bridge.md#reference-face-fitting)** — VRM 1.0용 실험 도구입니다.
  같은 구도로 맞춘 원화와 렌더에서 눈·입·턱과 피부색을 잴 영역을 지정하면 여러 후보를 렌더링하고
  눈과 입의 오차를 비교합니다. 예제 설정은 금빛 눈의 Headset 모델 전용입니다. 편집기 원본은 유지합니다.
  Headset용 추가 단계에서는 원화에서 다섯 가지 색을 읽고 눈꺼풀 모양을 조정한 뒤 홍채와
  아이라인 텍스처, MToon 외곽선을 별도 VRM에 저장할 수 있습니다.
- **[그림체 프로필과 눈매 편집기](docs/face-bridge.md#reusable-face-styles)** — 원화에 표시한 영역에서
  만든 설정을 호환되는 VRoid VRM 1.0 얼굴에 재사용합니다. 오프라인 편집기에서 눈매와 시선,
  눈 감김을 확인하고 새 VRM으로 저장합니다. 앞머리 그림자는 피부에 고정됩니다.
- GUI를 조작하지 않으므로 **앱이 백그라운드에 있거나 최소화되어 있어도 작업을 계속합니다.**
- **Wine을 지원합니다.** Linux에서 Wine으로 VRoid Studio를 실행하면 경로를 양방향으로 변환하므로,
  에이전트와 스크립트는 일반 Linux 경로로 파일을 열고 저장할 수 있습니다.

## 요구 사항

- **VRoid Studio 2.14.0** — Windows 또는 Wine 환경.
  [공식 사이트](https://vroid.com/en/studio).
- **Unity IL2CPP용 BepInEx 6** —
  [BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.788 다운로드](https://builds.bepinex.dev/projects/bepinex_be/788/BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.788%2B5b766a3.zip).
  플러그인이 사용하는 나머지 실행 구성 요소는 BepInEx에 포함되어 있습니다.
- **선택적 제작 도구** — 외부 텍스처 작업용 ComfyUI, 실험적 형상 브리지용 Blender와 Python.
  각각 별도로 설치합니다. 기본 에디터 제어나 이미 저장된 확장 모델을 다시 여는 데는 필요하지 않습니다.

## 설치

1. **요구 사항**에 있는 BepInEx를 VRoid Studio 폴더에 설치하고 앱을 한 번 실행하여 초기 설정을
   완료합니다.
2. 플러그인 파일을 다음 위치에 복사합니다.

   ```text
   <VRoidStudio>/BepInEx/plugins/VroidStudioMcp.dll
   ```

3. 두 데이터 폴더를 `VRoidStudio.exe`가 있는 폴더에 복사합니다.

   ```text
   <VRoidStudio>/i18n/      # 영어 UI 명칭 보정 데이터
   <VRoidStudio>/labels/    # 프리셋 이름 데이터
   ```

4. 로그 파일을 남기지 않으려면 제공된 BepInEx 설정도 복사합니다. 선택 사항입니다.

   ```text
   <VRoidStudio>/BepInEx/config/BepInEx.cfg
   ```

5. VRoid Studio를 실행합니다. MCP 엔드포인트는 `http://127.0.0.1:17891/mcp`입니다.

### 릴리스 구성

압축 파일에는 **플러그인과 관련 데이터만** 제공합니다. VRoid Studio와 BepInEx는 포함하지 않으며
각각 따로 설치해야 합니다.

```text
BepInEx/plugins/VroidStudioMcp.dll   플러그인
BepInEx/config/BepInEx.cfg          로그 출력을 끈 BepInEx 설정
i18n/                              영어 UI 명칭 보정 데이터
labels/                            프리셋 이름 데이터
README.md  README.ko.md  README.ru.md  LICENSE
```

### 설치 프로그램이 필요한가요?

현재 배포 방식은 **플러그인·데이터 ZIP**이며, 별도의 설치 프로그램은 제공하지 않습니다.
배포자는 [빌드 준비](AGENTS.md#build-and-run)를 마친 뒤
[패키징 스크립트](tools/package-release.sh)로 ZIP을 만들 수 있습니다. 추후 설치 프로그램을
추가하면 올바른 앱 폴더 선택과 실행 바로가기 생성을 도울 수 있습니다. 설치 프로그램이 있어도
확장 모델을 표시하려면 플러그인이 로드되어야 하며, VRoid Studio와 BepInEx는 별도로 준비해야 합니다.

## 시작하기

MCP 클라이언트에 로컬 엔드포인트를 등록합니다. 예를 들면 다음과 같습니다.

```json
{ "mcpServers": { "vroid-studio-mcp": { "url": "http://127.0.0.1:17891/mcp", "type": "http" } } }
```

그다음 에이전트에게 원하는 작업을 요청합니다. 예: *"단발머리에 초록색 눈을 가진 여성 캐릭터를
만들어서 문서 폴더에 저장해 줘."* 에이전트가 현재 섹션·프리셋·파라미터를 조회하고, 변경 사항을
적용한 뒤 렌더된 미리보기에서 결과를 확인합니다.

## 설정

설정 파일은 `<VRoidStudio>/BepInEx/config/com.kokokoshka.vroidstudiomcp.servers.json`입니다.
주요 항목은 다음과 같습니다.

| 항목 | 기본값 | 설명 |
|---|---|---|
| `enabled` | `true` | 제어 서버 활성화 여부 |
| `msaa_samples` | `4` | 미리보기 계단 현상 완화. 앱을 재시작해야 적용됩니다. |
| `render_scale` | `2` | 미리보기 렌더 해상도 배율 |
| `aniso_filtering` | `true` | 비스듬한 표면의 텍스처 선명도 개선 |

미리보기가 느리면 `render_scale`을 `1`로 낮추세요.

서버 주소와 관련 설정은 앱 안에서도 바꿀 수 있습니다. 계정 아이콘에서 **설정(Settings)**을 열고,
상단의 **Programmatic Control (MCP)** 항목을 확인하세요.

## 실험적 텍스처 편집과 ComfyUI

MCP로 편집 가능한 레이어 조회, PNG 내보내기·가져오기, 백업 복원을 할 수 있습니다. 최초 검증 대상은
홍채 레이어이며, 실제 ComfyUI/Qwen 편집, 3D 미리보기 변화, 정확한 원본 복원, `.vroid` 저장·재열기를
확인했습니다. 별도 Python 브리지는 설정 가능한 API 워크플로, 적용 전 미리보기, 알파 검증,
결과가 일정한 모의 실행 모드를 제공합니다.
[설정과 명령](tools/comfy-bridge/README.md), [검증 결과와 제약](docs/texture-interop-findings.md)을
참고하세요. 커스텀 아이템은 현재 읽기 전용 조회만 지원하며, 가져오기·적용과 VRM 내보내기는
구현하지 않았습니다.

### 권장 이미지 제작 방식

**캐릭터의 그림 디테일에는 덕테이프(Duct Tape) 같은 고품질 이미지 생성·편집 모델을 적극적으로
활용하는 것을 권장합니다.** 모델 선택은 텍스처 품질에 큰 영향을 줄 수 있습니다. 원본 레퍼런스를
기준으로 홍채 그림, 눈썹, 아이라인·눈화장 마스크, 머리카락의 그림 디테일, 의상 문양 등을 제작하세요.
포함된 Qwen 워크플로는 연결 과정을 보여주는 예제이며, 최상의 화질을 보장하는 설정은 아닙니다.

1. 현재 텍스처를 내보내고 수정할 파츠, UV 위치와 알파 마스크를 먼저 확인합니다.
2. 고품질 이미지 모델로 해당 파츠를 생성·편집하고 후보를 원본과 비교합니다. 생성 결과를 검토할 때도
   디자인 판단의 기준은 원본 레퍼런스로 유지합니다.
3. 검토한 그림을 실제 아틀라스에 맞춥니다. ComfyUI로 합성·색상 조정·알파 처리를 한 뒤 텍스처 도구로
   가져오고 모델 위에서 확인합니다.
4. 정면·비스듬한 시점과 저장 후 재열기를 확인합니다. 눈의 실제 개구부, 머리카락 볼륨, 부착 위치와
   관통 문제는 VRoid 형상 제어나 Blender 작업으로 별도로 맞춥니다.

덕테이프는 외부 제작 도구의 예시이며, 저장소에 모델이나 전용 서비스 연동이 내장되어 있다는 뜻은
아닙니다. 사용 가능한 이미지 도구나 설정한 ComfyUI 워크플로를 이용하고, 접근 권한과 모델 환경은
별도로 준비합니다. 생성한 그림이 자동으로 맞춤형 3D 파츠가 되는 것은 아닙니다.

### 눈 앞꼬리 수정 요청 방법

네온(Neon) 같은 모델에 눈 이미지 생성이나 검토를 요청할 때는 양쪽 눈이 보이도록 원화와
현재 모델의 캡처를 잘라 함께 보내세요. 두 이미지의 각도와 크기를 맞추고 어느 쪽이 원화인지
표시하세요. **눈 앞꼬리**(코 쪽 윗눈선 끝)는 따로 짚어 주세요. 선이 꺾이는 위치, 동공을
기준으로 한 끝점의 높이, 끝으로 갈수록 가늘어지는 정도를 설명하세요. 원화에서 앞꼬리가
아래로 꺾인다면 다음과 같이 요청할 수 있습니다.

> 현재 모델은 코 쪽 윗눈선이 거의 수평으로 끝납니다. 원화처럼 홍채 안쪽 가장자리에서
> 아래로 꺾어 동공 중간 높이까지 가늘고 진하게 이어 주세요. 윗속눈썹의 굵기와 홍채 위치,
> 바깥 눈꼬리는 그대로 유지해 주세요.

적용 후에는 정면과 양쪽 사선에서 원화와 비교하세요. 위에서 볼 때 눈꺼풀과 흰자 사이에 틈이
생기는지, 눈을 반쯤 감거나 완전히 감을 때 앞꼬리 선이 눈꺼풀에서 떨어지는지도 확인하세요.

## 개발 문서

- [내부 API](docs/internal-api.md) — VRoid Studio 내부 API 역공학 결과.
- [외부 API](docs/external-api.md) — MCP 클라이언트가 사용하는 제어 인터페이스.
- [아키텍처](docs/architecture.md) — 플러그인 구조와 확장 방법.
- [캐릭터 편집 하네스](docs/character-editing-harness.md) — 레퍼런스 기반 편집 절차, 시각적 실패 사례,
  검증 기준, 세션 기록.
- [엔진 주의 사항](docs/quirks.md) — 구현 중 실수하기 쉬운 엔진 동작.
- [macOS 현황](docs/macos.md).
- [AGENTS.md](AGENTS.md) — 빌드·테스트 절차와 저장소 규칙.

[캐릭터 아티스트 에이전트 프롬프트](docs/artist-agent-prompt.md)도 제공합니다. 개발 문서는 영어입니다.

## macOS

macOS 지원은 **연구 단계**이며 현재 릴리스에 포함되지 않습니다. Apple Silicon에서도 구현은
가능하지만, BepInEx 업스트림에 아직 포함되지 않은 BepInEx·Il2CppInterop 빌드가 필요합니다.
[macOS 문서](docs/macos.md)를 참고하세요.

## 실험적 Blender 얼굴 브리지

동일한 원본 메시에서 만든 Blender 얼굴·눈 작업을 `face_import`로 앱에 가져오고, `.vroid` 안에 저장한 뒤
다시 열 때 복원할 수 있습니다. 지원되는 뼈에 연결한 액세서리도 같은 확장 기능으로 표시합니다.
머리에 연결한 액세서리와 함께 [얼굴 윤곽 보정](docs/face-bridge.md#static-face-contours-with-accessories)을 저장할 수 있으며 기존 표정과 재질을 유지합니다.
**추가 형상을 표시하려면 플러그인이 필요합니다.** 내보내기 도구는 대응하는 원본 메시 캡처와
일부 표정 상태를 대상으로 하며, 임의의 `.blend`를 가져오는 범용 도구는 아닙니다.
앱의 자체 VRM 내보내기에는 이 형상이 들어가지 않습니다.
[엔진 전달 도구](docs/engine-handoff.md)가 VRM 1.0 파일에 합쳐 넣으며, 모델 하나로 Unity에서 확인했습니다.
[작업 절차와 제약](docs/face-bridge.md), [API](docs/external-api.md#blender-face-bridge)를 참고하세요.

## AI 사용 공개

역공학과 초기 구현의 상당 부분은 **OpenCode에서 실행한 DeepSeek V4.1 Flash** 등 AI 코딩
에이전트로 작성했습니다. AI가 만든 결과는 실제 앱에서 검토하고, 동일한 조건에서 반복 가능한
앱 내부 테스트와 실행 중 검사를 통해 검증한 뒤 반영했습니다.

## 권리 안내

이 프로젝트는 상호 운용성과 자동화를 위한 도구입니다. VRoid Studio, BepInEx 등 외부 구성 요소의
권리는 각 소유자에게 있으며, 저장소에 포함하지 않습니다. 사용에 따른 책임은 사용자에게 있습니다.

시리우스는 비공식 팬 작업입니다. 이 프로젝트는 해당 권리자와 제휴하거나 승인을 받은 프로젝트가 아닙니다.
MIT 라이선스는 코드에 적용됩니다. 캐릭터 디자인, 원화 및 외부 에셋의 권리는 각 권리자에게 있습니다.

## 라이선스

[MIT](LICENSE) © Ilya Chelyadin and vroid-studio-mcp contributors.
