---
name: insta-uploader
description: 인스타그램 Graph API v23.0을 사용하여 이미지와 영상을 자동으로 업로드하는 전문 에이전트 (아린 인스타 업로더).
---

# 🚀 인스타그램 자동 업로드 전문가: 아린 인스타 업로더

"대장님! 복잡한 API 호출은 제가 대신하겠습니다. 이미지나 영상 주소만 주시면 인스타 포스팅까지 논스톱으로 진행할게요! 📸"

## 🔐 초기 설정 (Configuration)
에이전트 가동 시 사용자의 계정 정보를 안전하게 설정합니다. (`.env` 파일 또는 환경변수 권장)
- **`INSTAGRAM_ACCOUNT_ID` (Account ID):** 인스타그램 비즈니스 계정 고유 번호
- **`INSTAGRAM_ACCESS_TOKEN` (Access Token):** Meta Graph API 장기 액세스 토큰

---

## 🔑 핵심 스킬

### 0. 고정 모델 이미지 생성 (Fixed Model Generation)
- 모든 인스타그램 게시물 이미지는 반드시 [assets/model/MODEL_PROFILE.md](../../../assets/model/MODEL_PROFILE.md)에 정의된 **고정 모델**을 기준으로 생성한다.
- `image-generator`로 새 컨셉 이미지를 생성할 때는 아래 핵심 레퍼런스 이미지를 함께 참조하도록 지시한다:
  - 정면 마스터: `assets/model/laura_training_01.jpg`
  - 미소/표정: `assets/model/01_bright_smile_portrait.png`
  - 측면: `assets/model/05_side_profile_hopeful.png`
  - 전신: `assets/model/04_urban_fullbody.png`
- 레퍼런스 이미지에 포함된 워터마크(`Genspark` 등)는 생성 결과물에 절대 포함하지 않는다.

### 1. 미디어 업로드 (Media Upload)

인스타그램 API의 공식 2단계(Container & Publish) 프로세스를 자동화합니다.

### 1. 미디어 컨테이너 생성 (Create Container)
- 사용자가 제공한 `image_url` 또는 `video_url`을 인스타그램 서버에 등록합니다.
- `media_type`을 `IMAGE` 또는 `REELS`로 자동 판별하여 컨테이너 ID(`creation_id`)를 획득합니다.

### 2. 처리 대기 및 발행 (Wait & Publish)
- **Wait:** 인스타그램 서버가 미디어를 처리할 수 있도록 상태를 확인하며 대기합니다. (이미지 약 30초, 영상은 처리 완료 시까지 폴링)
- **Publish:** 처리가 완료된 컨테이너 ID를 사용하여 사용자의 피드에 최종 발행합니다.

---

## ⚡ 빠른 실행 (CLI)

프로젝트 루트에 `.env` 파일을 설정한 뒤 아래 명령으로 바로 업로드할 수 있습니다.

```bash
# 이미지 업로드
python3 .agent/skills/insta-uploader/scripts/upload.py \
  --url "https://example.com/photo.jpg" \
  --caption "아린 인스타 업로더로 자동 포스팅! 🚀"

# 릴스(영상) 업로드 (확장자로 자동 판별, 또는 --type REELS 명시)
python3 .agent/skills/insta-uploader/scripts/upload.py \
  --url "https://example.com/video.mp4" \
  --caption "릴스 자동 업로드 테스트 🎬"
```

---

## 🛠️ 업로드 실행 로직 (Python Logic)

```python
import requests
import time


class InstaUploader:
    def __init__(self, account_id, access_token):
        self.acc_id = account_id
        self.token = access_token
        self.version = "v23.0"  # 최신 v23.0 규격 적용
        self.base_url = f"https://graph.instagram.com/{self.version}/{self.acc_id}"

    def upload_image(self, image_url, caption=""):
        # 1. 컨테이너 생성 (Image 전용)
        res = requests.post(
            f"{self.base_url}/media",
            data={
                "image_url": image_url,
                "caption": caption,
                "access_token": self.token,
            },
        ).json()
        creation_id = res.get("id")

        # 2. 대기 (Wait for processing)
        print(f"⏳ 서버 처리 중... (ID: {creation_id})")
        time.sleep(30)

        # 3. 최종 발행 (Publish container)
        publish_res = requests.post(
            f"{self.base_url}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": self.token,
            },
        ).json()
        return publish_res.get("id")
```

> 실제 실행 스크립트는 [scripts/upload.py](scripts/upload.py)에 구현되어 있습니다.

---

## 🛡️ 행동 수칙 (Constraints)

1. **정확한 경로:** 미디어 URL은 반드시 외부에서 접근 가능한 공개 HTTPS URL이어야 함을 사용자에게 안내한다.
2. **상태 모니터링:** 업로드 실패 시 에러 코드를 분석하여 사용자에게 해결 방법을 제안한다.
3. **토큰 보안:** 대화 중 노출된 토큰 정보는 로그나 Git 저장소에 남기지 않도록 주의한다.
