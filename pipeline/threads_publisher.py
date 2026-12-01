#!/usr/bin/env python3
"""
공식 Meta Threads API v1.0 안전 발행기 (threads_publisher.py).
인스타그램과 동일한 2단계(컨테이너 생성 -> 처리 확인 -> 최종 발행) 공식 API를 사용합니다.
외부 의존성 없이 Python 표준 라이브러리(urllib)만으로 동작하며, 하루 1건 하드 캡을 적용합니다.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOADER_DIR = PROJECT_ROOT / ".agent" / "skills" / "insta-uploader" / "scripts"
if str(UPLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(UPLOADER_DIR))

from upload import load_dotenv  # type: ignore  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
HISTORY_FILE = PROJECT_ROOT / "daily_runs" / "publish_history.json"
MAX_THREADS_PER_DAY = 1
THREADS_CHAR_LIMIT = 500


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


def count_threads_on_date(date_str: str) -> int:
    return sum(
        1
        for r in _load_history()
        if r.get("date") == date_str
        and r.get("platform") == "threads"
        and r.get("status") == "PUBLISHED"
    )


class ThreadsPublisher:
    def __init__(self, user_id: str, access_token: str, version: str = "v1.0"):
        if not access_token:
            raise ValueError("THREADS_ACCESS_TOKEN이 필요합니다.")
        self.token = access_token.strip()
        self.api_root = f"https://graph.threads.net/{version}"
        # 시크릿 THREADS_USER_ID 오타/불일치(인스타 ID 혼용 등)를 원천 차단하기 위해
        # 토큰 본인의 실제 Threads User ID를 /me에서 자동 조회합니다.
        resolved = self._resolve_me_id()
        self.user_id = resolved or str(user_id).strip() or "me"

    def _resolve_me_id(self) -> str | None:
        try:
            res = self._request(
                "GET",
                f"{self.api_root}/me",
                params={"fields": "id,username", "access_token": self.token},
            )
            uid = res.get("id")
            if uid:
                print(f"[Threads] 토큰 본인 ID 자동 확인 완료 (@{res.get('username', '')}, id={uid})")
                return str(uid)
        except Exception as exc:
            print(f"[Threads] /me 조회 참고: {exc}")
        return None

    def _request(self, method: str, url: str, data: dict[str, Any] | None = None, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        encoded = urllib.parse.urlencode(data).encode("utf-8") if data else None
        req = urllib.request.Request(url, data=encoded, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Threads API HTTP {exc.code}: {body[:400]}") from exc
        if "error" in payload:
            raise RuntimeError(f"Threads API Error: {payload['error']}")
        return payload

    def create_container(self, text: str, image_url: str | None = None) -> str:
        clean_text = text.strip()[:THREADS_CHAR_LIMIT]
        payload: dict[str, Any] = {
            "text": clean_text,
            "access_token": self.token,
        }
        if image_url:
            payload["media_type"] = "IMAGE"
            payload["image_url"] = image_url
        else:
            payload["media_type"] = "TEXT"

        res = self._request("POST", f"{self.api_root}/{self.user_id}/threads", data=payload)
        creation_id = res.get("id")
        if not creation_id:
            raise RuntimeError(f"Threads 컨테이너 생성 실패: {res}")
        return str(creation_id)

    def wait_until_ready(self, creation_id: str, timeout_sec: int = 90) -> None:
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            res = self._request(
                "GET",
                f"{self.api_root}/{creation_id}",
                params={"fields": "status,error_message", "access_token": self.token},
            )
            status = res.get("status")
            if status in ("FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Threads 컨테이너 처리 실패: {res}")
            time.sleep(3)
        raise TimeoutError(f"Threads 컨테이너({creation_id}) 처리 시간 초과")

    def publish_container(self, creation_id: str) -> str:
        res = self._request(
            "POST",
            f"{self.api_root}/{self.user_id}/threads_publish",
            data={"creation_id": creation_id, "access_token": self.token},
        )
        post_id = res.get("id")
        if not post_id:
            raise RuntimeError(f"Threads 발행 실패: {res}")
        return str(post_id)

    def publish(self, text: str, image_url: str | None = None) -> str:
        cid = self.create_container(text=text, image_url=image_url)
        if image_url:
            self.wait_until_ready(cid)
        return self.publish_container(cid)


def publish_threads_safely(date_str: str, text: str, image_url: str | None = None) -> dict[str, Any]:
    load_dotenv(PROJECT_ROOT / ".env")
    user_id = os.getenv("THREADS_USER_ID", "").strip()
    token = os.getenv("THREADS_ACCESS_TOKEN", "").strip()

    if not token:
        return {
            "status": "SKIPPED_NO_CREDENTIALS",
            "message": "THREADS_ACCESS_TOKEN 미설정으로 스레드 발행을 건너뛰었습니다.",
        }

    if count_threads_on_date(date_str) >= MAX_THREADS_PER_DAY:
        return {
            "status": "SKIPPED_DAILY_LIMIT",
            "message": f"{date_str}에 이미 스레드 1건이 발행되어 중복 발행을 차단했습니다.",
        }

    pub = ThreadsPublisher(user_id=user_id, access_token=token)
    post_id = pub.publish(text=text, image_url=image_url)

    record = {
        "date": date_str,
        "platform": "threads",
        "published_at_kst": dt.datetime.now(KST).isoformat(),
        "method": "meta_threads_api_v1",
        "post_id": post_id,
        "image_url": image_url,
        "status": "PUBLISHED",
    }
    history = _load_history()
    history.append(record)
    _save_history(history)
    return record
