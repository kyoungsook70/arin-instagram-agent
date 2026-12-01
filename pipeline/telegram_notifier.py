#!/usr/bin/env python3
"""
텔레그램 알림 발송기 (telegram_notifier.py).
외부 패키지 없이 Python 표준 라이브러리(urllib)만으로 Telegram Bot API를 호출합니다.
매일 아침 생성된 김작가 × 아린이 보고서(이미지 + 캡션 + 추천 시각)를 사용자 폰으로 보냅니다.
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOADER_DIR = PROJECT_ROOT / ".agent" / "skills" / "insta-uploader" / "scripts"
if str(UPLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(UPLOADER_DIR))

from upload import load_dotenv  # type: ignore  # noqa: E402


class TelegramClient:
    def __init__(self, bot_token: str, chat_id: str):
        if not bot_token or not chat_id:
            raise ValueError("TELEGRAM_BOT_TOKEN과 TELEGRAM_CHAT_ID가 필요합니다.")
        self.bot_token = bot_token.strip()
        self.chat_id = str(chat_id).strip()
        self.api_base = f"https://api.telegram.org/bot{self.bot_token}"

    def _post_json(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.api_base}/{method}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def send_message(self, text: str) -> dict[str, Any]:
        return self._post_json(
            "sendMessage",
            {
                "chat_id": self.chat_id,
                "text": text[:4096],
                "disable_web_page_preview": True,
            },
        )

    def send_photo_file(self, image_path: Path, caption: str = "") -> dict[str, Any]:
        """로컬 이미지 파일을 multipart/form-data로 텔레그램에 전송합니다."""
        boundary = f"----ArinTelegram{uuid.uuid4().hex}"
        mime_type = mimetypes.guess_type(str(image_path))[0] or "image/jpeg"
        img_bytes = image_path.read_bytes()

        parts: list[bytes] = []
        fields = {
            "chat_id": self.chat_id,
            "caption": caption[:1024],
        }
        for name, val in fields.items():
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{val}\r\n".encode("utf-8")
            )

        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="photo"; filename="{image_path.name}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8")
            + img_bytes
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(parts)

        req = urllib.request.Request(
            f"{self.api_base}/sendPhoto",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def get_updates(self, offset: int | None = None, limit: int = 20) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        res = self._post_json("getUpdates", params)
        return res.get("result", []) if isinstance(res, dict) else []


def send_daily_report(run_dir: Path) -> bool:
    """오늘 생성된 데일리 패키지를 텔레그램으로 전송합니다. 설정 미입력 시 안전하게 건너뜁니다."""
    load_dotenv(PROJECT_ROOT / ".env")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[텔레그램] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 미설정 -> 알림 건너뜀")
        return False

    pkg_path = run_dir / "03_arin_package.json"
    best_path = run_dir / "02_best_time.json"
    strat_path = run_dir / "01_trend_strategy.json"
    if not pkg_path.is_file():
        raise FileNotFoundError(f"패키지 파일 없음: {pkg_path}")

    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    best = json.loads(best_path.read_text(encoding="utf-8")) if best_path.is_file() else {}
    strat = json.loads(strat_path.read_text(encoding="utf-8")) if strat_path.is_file() else {}

    topic = strat.get("selection", {}).get("chosen_topic", "스킨케어")
    product = pkg.get("product_asset", {})
    product_label = (
        f"{product.get('category')}/{product.get('product_name')}"
        if product.get("product_name")
        else "제품 사진 대기 중"
    )
    rec_time = best.get("recommended_human", pkg.get("recommended_upload_kst", ""))

    threads_text = pkg.get("threads_text", "").strip()
    threads_block = (
        f"\n\n--- 스레드(Threads) 본문 ---\n{threads_text}" if threads_text else ""
    )

    header = (
        f"[김작가 × 아린이 데일리 보고 · {pkg['date']}]\n"
        f"• 오늘 주제: {topic}\n"
        f"• 매칭 제품: {product_label}\n"
        f"• 추천 업로드 시각: {rec_time}\n\n"
        f"--- 인스타그램 캡션 ---\n"
        f"{pkg['caption']}"
        f"{threads_block}\n\n"
        f"✅ 인스타+스레드 함께 올리기: '승인'\n"
        f"📸 하나만 올리기: '인스타만' 또는 '스레드만'\n"
        f"🎨 사진 수정: '수정 제품 조금 더 작게'\n"
        f"✍️ 글 수정: '글수정 조금 더 발랄하게'\n"
        f"❌ 건너뛰기: '취소'"
    )

    client = TelegramClient(token, chat_id)
    carousel_files = [Path(p) for p in (pkg.get("carousel_files") or []) if Path(p).is_file()]
    if carousel_files:
        labels = [
            "[1/4] 매거진 커버 (아린 + 훅)",
            "[2/4] AI 에디토리얼 제품 화보",
            "[3/4] 흔한 실수 vs 아린 기준 비교",
            "[4/4] 저장·공유 루틴 카드",
        ]
        for idx, slide_path in enumerate(carousel_files):
            lbl = labels[idx] if idx < len(labels) else f"[{idx+1}/{len(carousel_files)}]"
            client.send_photo_file(slide_path, caption=f"{lbl} · {topic}")
    else:
        img_file = pkg.get("image_file")
        if img_file and Path(img_file).is_file():
            client.send_photo_file(
                Path(img_file),
                caption=f"[{pkg['date']}] {topic} · 추천시각 {rec_time}",
            )
    client.send_message(header)
    print(f"[텔레그램] 데일리 보고서 전송 완료 (chat_id={chat_id})")
    return True


if __name__ == "__main__":
    import datetime as dt

    date_arg = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
    send_daily_report(PROJECT_ROOT / "daily_runs" / date_arg)
