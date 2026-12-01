#!/usr/bin/env python3
"""
아린 인스타 업로더 (insta-uploader)
Instagram Graph API v23.0 기반 이미지/릴스 자동 업로드 스크립트.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

try:
    import requests
except ImportError:
    requests = None

VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".avi", ".webm")

ERROR_HINTS = {
    190: "액세스 토큰이 만료되었거나 유효하지 않습니다. Meta 개발자 콘솔에서 새 장기 토큰을 발급해 주세요.",
    10: "권한이 부족합니다. instagram_content_publish 권한이 포함되어 있는지 확인해 주세요.",
    9007: "미디어 컨테이너가 아직 준비되지 않았습니다. 잠시 후 다시 시도해 주세요.",
    2207001: "미디어 URL에 접근할 수 없습니다. 외부에서 공개 접근 가능한 HTTPS URL인지 확인해 주세요.",
    2207003: "미디어 다운로드 시간이 초과되었습니다. 더 빠른 호스팅 URL을 사용해 주세요.",
    2207006: "지원하지 않는 미디어 형식입니다. 이미지는 JPEG, 영상은 MP4/MOV 형식을 권장합니다.",
}


def load_dotenv(env_path: Optional[Path] = None) -> None:
    """프로젝트 루트의 .env 파일을 외부 의존성 없이 로드합니다."""
    candidates = [env_path] if env_path else [Path.cwd() / ".env", Path(__file__).resolve().parents[4] / ".env"]
    for path in candidates:
        if path and path.is_file():
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
            break


def detect_media_type(url: str) -> str:
    """URL 확장자를 기반으로 IMAGE 또는 REELS를 자동 판별합니다."""
    parsed = urllib.parse.urlparse(url)
    path_lower = parsed.path.lower()
    if any(path_lower.endswith(ext) for ext in VIDEO_EXTENSIONS):
        return "REELS"
    return "IMAGE"


class InstaAPIError(RuntimeError):
    """Instagram Graph API 호출 에러."""

    def __init__(self, payload: dict):
        error = payload.get("error", {}) if isinstance(payload, dict) else {}
        self.code = error.get("code")
        self.subcode = error.get("error_subcode")
        self.message = error.get("message", str(payload))
        hint = ERROR_HINTS.get(self.subcode) or ERROR_HINTS.get(self.code)
        detail = f"[API Error code={self.code}, subcode={self.subcode}] {self.message}"
        if hint:
            detail += f"\n💡 해결 가이드: {hint}"
        super().__init__(detail)


class InstaUploader:
    def __init__(self, account_id: str, access_token: str, version: str = "v23.0", graph_host: Optional[str] = None):
        if not account_id or not access_token:
            raise ValueError("account_id와 access_token은 필수입니다.")
        self.acc_id = account_id.strip()
        self.token = access_token.strip()
        self.version = version
        if graph_host:
            host = graph_host.rstrip("/")
        elif os.getenv("INSTAGRAM_GRAPH_HOST"):
            host = os.getenv("INSTAGRAM_GRAPH_HOST", "").rstrip("/")
        elif self.token.startswith("EAA"):
            # Facebook Login 기반 Instagram Graph API 토큰
            host = "https://graph.facebook.com"
        else:
            # Instagram Login 기반 토큰
            host = "https://graph.instagram.com"
        self.graph_root = f"{host}/{self.version}"
        self.base_url = f"{self.graph_root}/{self.acc_id}"

    def _request(self, method: str, url: str, data: Optional[dict] = None, params: Optional[dict] = None) -> dict:
        if requests is not None:
            resp = requests.request(method, url, data=data, params=params, timeout=60)
            payload = resp.json()
            if resp.status_code >= 400 or "error" in payload:
                raise InstaAPIError(payload)
            return payload

        # requests 미설치 환경용 표준 라이브러리 폴백
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        encoded_data = urllib.parse.urlencode(data).encode("utf-8") if data else None
        req = urllib.request.Request(url, data=encoded_data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                payload = {"error": {"code": exc.code, "message": body}}
            raise InstaAPIError(payload) from exc

        if "error" in payload:
            raise InstaAPIError(payload)
        return payload

    def create_container(self, media_url: str, caption: str = "", media_type: Optional[str] = None) -> str:
        resolved_type = (media_type or detect_media_type(media_url)).upper()
        payload = {
            "caption": caption,
            "access_token": self.token,
        }
        if resolved_type == "REELS":
            payload["media_type"] = "REELS"
            payload["video_url"] = media_url
        else:
            payload["image_url"] = media_url

        print(f"📦 미디어 컨테이너 생성 중... (유형: {resolved_type})")
        res = self._request("POST", f"{self.base_url}/media", data=payload)
        creation_id = res.get("id")
        if not creation_id:
            raise InstaAPIError(res)
        print(f"✅ 컨테이너 생성 완료 (ID: {creation_id})")
        return creation_id

    def wait_for_processing(self, creation_id: str, timeout_sec: int = 180, poll_interval: int = 5) -> None:
        print(f"⏳ 인스타그램 서버 처리 대기 중... (ID: {creation_id})")
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            status_res = self._request(
                "GET",
                f"{self.graph_root}/{creation_id}",
                params={"fields": "status_code,status", "access_token": self.token},
            )
            status_code = status_res.get("status_code")
            if status_code == "FINISHED":
                print("✅ 서버 처리 완료!")
                return
            if status_code in ("ERROR", "EXPIRED"):
                raise InstaAPIError({"error": {"message": f"컨테이너 처리 실패: {status_res}"}})
            time.sleep(poll_interval)
        raise TimeoutError(f"컨테이너({creation_id}) 처리 시간이 {timeout_sec}초를 초과했습니다.")

    def publish_container(self, creation_id: str) -> str:
        print(f"🚀 피드 발행 중... (ID: {creation_id})")
        res = self._request(
            "POST",
            f"{self.base_url}/media_publish",
            data={"creation_id": creation_id, "access_token": self.token},
        )
        post_id = res.get("id")
        if not post_id:
            raise InstaAPIError(res)
        print(f"🎉 업로드 완료! 게시물 ID: {post_id}")
        return post_id

    def upload_image(self, image_url: str, caption: str = "") -> str:
        creation_id = self.create_container(image_url, caption=caption, media_type="IMAGE")
        self.wait_for_processing(creation_id)
        return self.publish_container(creation_id)

    def upload_carousel(self, image_urls: list[str], caption: str = "") -> str:
        """공식 Meta Graph API v23.0 캐러셀(2~10장) 발행."""
        if len(image_urls) < 2:
            return self.upload_image(image_urls[0], caption=caption)

        child_ids: list[str] = []
        for idx, img_url in enumerate(image_urls[:10], 1):
            print(f"📦 캐러셀 슬라이드 {idx}/{len(image_urls)} 등록 중...")
            res = self._request(
                "POST",
                f"{self.base_url}/media",
                data={
                    "image_url": img_url,
                    "is_carousel_item": "true",
                    "access_token": self.token,
                },
            )
            cid = res.get("id")
            if not cid:
                raise InstaAPIError(res)
            self.wait_for_processing(cid)
            child_ids.append(cid)

        print(f"📚 캐러셀 부모 컨테이너 생성 중... ({len(child_ids)}장)")
        parent_res = self._request(
            "POST",
            f"{self.base_url}/media",
            data={
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": caption,
                "access_token": self.token,
            },
        )
        parent_id = parent_res.get("id")
        if not parent_id:
            raise InstaAPIError(parent_res)
        self.wait_for_processing(parent_id)
        return self.publish_container(parent_id)

    def upload_reel(self, video_url: str, caption: str = "") -> str:
        creation_id = self.create_container(video_url, caption=caption, media_type="REELS")
        self.wait_for_processing(creation_id, timeout_sec=300, poll_interval=10)
        return self.publish_container(creation_id)

    def upload(self, media_url: str, caption: str = "", media_type: Optional[str] = None) -> str:
        resolved_type = (media_type or detect_media_type(media_url)).upper()
        if resolved_type == "REELS":
            return self.upload_reel(media_url, caption=caption)
        return self.upload_image(media_url, caption=caption)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="아린 인스타 업로더 (Instagram Graph API v23.0)")
    parser.add_argument("--url", required=True, help="외부에서 공개 접근 가능한 이미지 또는 영상 HTTPS URL")
    parser.add_argument("--caption", default="", help="게시물 캡션 (해시태그 포함 가능)")
    parser.add_argument("--type", choices=["IMAGE", "REELS"], default=None, help="미디어 유형 (미지정 시 URL 확장자로 자동 판별)")
    parser.add_argument("--account-id", default=None, help="인스타그램 비즈니스 계정 ID (미지정 시 INSTAGRAM_ACCOUNT_ID 사용)")
    parser.add_argument("--access-token", default=None, help="Meta Graph API 액세스 토큰 (미지정 시 INSTAGRAM_ACCESS_TOKEN 사용)")
    return parser.parse_args()


def main() -> int:
    load_dotenv()
    args = parse_args()

    account_id = args.account_id or os.getenv("INSTAGRAM_ACCOUNT_ID")
    access_token = args.access_token or os.getenv("INSTAGRAM_ACCESS_TOKEN")

    if not account_id or not access_token:
        print(
            "❌ 계정 정보가 설정되지 않았습니다.\n"
            "   .env 파일에 INSTAGRAM_ACCOUNT_ID 와 INSTAGRAM_ACCESS_TOKEN 을 입력하거나,\n"
            "   --account-id / --access-token 옵션을 전달해 주세요.",
            file=sys.stderr,
        )
        return 1

    if not args.url.startswith(("http://", "https://")):
        print("❌ 미디어 URL은 외부에서 접근 가능한 공개 HTTP/HTTPS URL이어야 합니다.", file=sys.stderr)
        return 1

    try:
        uploader = InstaUploader(account_id=account_id, access_token=access_token)
        uploader.upload(media_url=args.url, caption=args.caption, media_type=args.type)
        return 0
    except Exception as exc:
        print(f"❌ 업로드 실패: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
