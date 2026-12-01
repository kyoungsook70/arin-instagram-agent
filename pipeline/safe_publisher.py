#!/usr/bin/env python3
"""
안전 인스타그램 업로드 게이트 (safe_publisher.py).

Meta가 AI 자동화·매크로 업로드에 민감한 환경에서 계정 정지/섀도우밴 위험을 최소화하기 위한
5중 안전장치 업로더입니다:
  1. 공식 Meta Graph API v23.0 우선 사용 (비공식 브라우저 매크로 클릭 회피)
  2. 하루 1건 하드 캡 (MAX_POSTS_PER_DAY = 1) 및 중복 발행 방지 이력 관리
  3. 캡션/해시태그 안전 검수 통과 필수 (경고 존재 시 발행 차단)
  4. 기본값은 검토 대기(review) — 명시적 --approve 없이 절대 자동 발행하지 않음
  5. 공개 HTTPS URL 변환 훅(IMAGE_HOST_CMD) 또는 ELDO 반자동 확인 모드 지원
"""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOADER_DIR = PROJECT_ROOT / ".agent" / "skills" / "insta-uploader" / "scripts"
if str(UPLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(UPLOADER_DIR))

from upload import InstaUploader, load_dotenv  # type: ignore  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
HISTORY_FILE = PROJECT_ROOT / "daily_runs" / "publish_history.json"
MAX_POSTS_PER_DAY = 1


def _load_history() -> list[dict[str, Any]]:
    if not HISTORY_FILE.is_file():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_history(records: list[dict[str, Any]]) -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


def count_posts_on_date(date_str: str) -> int:
    return sum(
        1
        for r in _load_history()
        if r.get("date") == date_str and r.get("status") == "PUBLISHED"
    )


def resolve_public_image_url(image_url: str | None, image_file: str | None) -> str:
    """공개 HTTPS URL을 반환합니다. 로컬 파일만 있으면 IMAGE_HOST_CMD 훅을 사용합니다."""
    if image_url:
        if not image_url.startswith("https://"):
            raise ValueError("Meta Graph API는 공개 HTTPS URL(https://...)만 허용합니다.")
        return image_url

    host_cmd = os.getenv("IMAGE_HOST_CMD", "").strip()
    if image_file and host_cmd:
        # 사용자가 .env에 설정한 안전한 정적 호스팅 업로드 명령(예: R2/S3/Cloudinary CLI)
        proc = subprocess.run(
            f"{host_cmd} {json.dumps(image_file)}",
            shell=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"IMAGE_HOST_CMD 실패: {proc.stderr.strip()}")
        out_url = proc.stdout.strip().splitlines()[-1].strip()
        if not out_url.startswith("https://"):
            raise RuntimeError(f"IMAGE_HOST_CMD 출력이 HTTPS URL이 아닙니다: {out_url}")
        return out_url

    raise ValueError(
        "공식 Meta Graph API 발행을 위해서는 공개 HTTPS 이미지 URL(--image-url) 또는 "
        ".env의 IMAGE_HOST_CMD(예: R2/S3/Cloudinary 업로드 스크립트)가 필요합니다."
    )


def publish_safely(
    run_dir: Path,
    image_url: str | None = None,
    image_urls: list[str] | None = None,
    approve: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    pkg_path = run_dir / "03_arin_package.json"
    if not pkg_path.is_file():
        raise FileNotFoundError(f"아린 패키지가 없습니다: {pkg_path}")

    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    date_str = pkg["date"]

    # 안전장치 1: 캡션/해시태그 검수 경고 확인
    if pkg.get("safety_warnings"):
        raise RuntimeError(f"안전 검수 경고가 있어 발행을 중단했습니다: {pkg['safety_warnings']}")

    # 안전장치 2: 하루 1건 하드 캡
    already = count_posts_on_date(date_str)
    if already >= MAX_POSTS_PER_DAY:
        raise RuntimeError(
            f"{date_str}에 이미 {already}건 발행되었습니다. "
            "Meta 계정 보호를 위해 하루 최대 1건 제한이 적용되어 있습니다."
        )

    # 안전장치 3: 명시적 승인 없는 발행 차단
    if not approve:
        return {
            "status": "WAITING_APPROVAL",
            "date": date_str,
            "preview_html": str(run_dir / "preview.html"),
            "recommended_upload_kst": pkg.get("recommended_upload_kst"),
            "message": "검토 대기 상태입니다. preview.html 확인 후 --approve 옵션으로 공식 Meta Graph API 발행을 실행하세요.",
        }

    load_dotenv(PROJECT_ROOT / ".env")

    valid_carousel = [u for u in (image_urls or pkg.get("public_image_urls") or []) if isinstance(u, str) and u.startswith("https://")]
    if len(valid_carousel) >= 2:
        resolved_urls = valid_carousel
    else:
        resolved_urls = [resolve_public_image_url(image_url, pkg.get("image_file"))]

    if dry_run:
        return {
            "status": "DRY_RUN_OK",
            "date": date_str,
            "media_format": "CAROUSEL" if len(resolved_urls) >= 2 else "IMAGE",
            "image_urls": resolved_urls,
            "caption_len": len(pkg["caption"]),
            "hashtags": pkg["hashtags"],
        }

    account_id = os.getenv("INSTAGRAM_ACCOUNT_ID")
    access_token = os.getenv("INSTAGRAM_ACCESS_TOKEN")
    if not account_id or not access_token:
        raise RuntimeError(".env에 INSTAGRAM_ACCOUNT_ID와 INSTAGRAM_ACCESS_TOKEN이 필요합니다.")

    uploader = InstaUploader(account_id=account_id, access_token=access_token)
    if len(resolved_urls) >= 2:
        post_id = uploader.upload_carousel(image_urls=resolved_urls, caption=pkg["caption"])
        media_format = "CAROUSEL"
    else:
        post_id = uploader.upload_image(image_url=resolved_urls[0], caption=pkg["caption"])
        media_format = "IMAGE"

    record = {
        "date": date_str,
        "platform": "instagram",
        "media_format": media_format,
        "slide_count": len(resolved_urls),
        "published_at_kst": dt.datetime.now(KST).isoformat(),
        "method": "meta_graph_api_v23",
        "post_id": post_id,
        "image_urls": resolved_urls,
        "topic": pkg.get("hashtags", []),
        "status": "PUBLISHED",
    }
    history = _load_history()
    history.append(record)
    _save_history(history)

    pkg["status"] = "PUBLISHED"
    pkg["post_id"] = post_id
    pkg_path.write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding="utf-8")
    return record
