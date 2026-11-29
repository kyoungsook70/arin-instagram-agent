#!/usr/bin/env python3
"""
텔레그램 승인 감지 & 안전 발행 워커 (telegram_approval_worker.py).
GitHub Actions가 주기적으로 실행해 사용자님의 텔레그램 채팅방에서
'승인' (또는 '승인 https://...') 답장을 감지하면 공식 Meta Graph API v23.0으로
안전하게 발행하고 완료 메시지를 텔레그램으로 회신합니다.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PIPELINE_DIR.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from safe_publisher import count_posts_on_date, publish_safely  # noqa: E402
from telegram_notifier import TelegramClient  # noqa: E402

UPLOADER_DIR = PROJECT_ROOT / ".agent" / "skills" / "insta-uploader" / "scripts"
if str(UPLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(UPLOADER_DIR))
from upload import load_dotenv  # type: ignore  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
APPROVE_KEYWORDS = ("승인", "발행", "올려", "approve")
CANCEL_KEYWORDS = ("취소", "패스", "건너뛰", "cancel")


def check_and_publish(target_date: str | None = None) -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[승인 워커] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 미설정 -> 종료")
        return 0

    now_kst = dt.datetime.now(KST)
    date_str = target_date or now_kst.date().isoformat()
    run_dir = PROJECT_ROOT / "daily_runs" / date_str
    pkg_path = run_dir / "03_arin_package.json"

    if count_posts_on_date(date_str) >= 1:
        print(f"[승인 워커] {date_str} 이미 발행 완료됨 -> 종료")
        return 0

    client = TelegramClient(token, chat_id)
    updates = client.get_updates(limit=25)

    # 오늘(KST) 해당 채팅방에서 사용자가 보낸 메시지만 필터링
    today_start_ts = dt.datetime(
        now_kst.year, now_kst.month, now_kst.day, 0, 0, 0, tzinfo=KST
    ).timestamp()

    decision: str | None = None
    supplied_url: str | None = None

    for upd in updates:
        msg = upd.get("message") or {}
        if str(msg.get("chat", {}).get("id", "")) != chat_id:
            continue
        if float(msg.get("date", 0)) < today_start_ts:
            continue
        text = (msg.get("text") or "").strip()
        if not text:
            continue
        lower = text.lower()
        if any(k in lower for k in CANCEL_KEYWORDS):
            decision = "CANCEL"
        elif any(k in lower for k in APPROVE_KEYWORDS):
            decision = "APPROVE"
            url_match = re.search(r"https://\S+", text)
            if url_match:
                supplied_url = url_match.group(0).rstrip(".,)")

    if decision is None:
        print(f"[승인 워커] {date_str} 아직 승인 답장 없음 (대기 중)")
        return 0

    if decision == "CANCEL":
        print(f"[승인 워커] {date_str} 사용자 취소 감지")
        return 0

    # 패키지가 아직 없으면(클라우드 러너가 새로 시작된 경우) 오늘 날짜로 즉시 재생성
    if not pkg_path.is_file():
        from run_daily import main as _unused  # noqa: F401
        from arin_content_builder import build_arin_package
        from best_time_analyzer import analyze_best_upload_time
        from kim_trend_strategist import run_trend_strategy

        d_obj = dt.date.fromisoformat(date_str)
        strat = run_trend_strategy(run_dir, today=d_obj)
        best = analyze_best_upload_time(run_dir, target_date=d_obj)
        build_arin_package(run_dir, strategy=strat, best_time=best)

    try:
        res = publish_safely(run_dir, image_url=supplied_url, approve=True)
        client.send_message(
            f"🎉 넥스젠화장품 인스타그램 업로드 완료!\n"
            f"• 날짜: {date_str}\n"
            f"• 게시물 ID: {res.get('post_id')}\n"
            f"• 방식: 공식 Meta Graph API v23.0"
        )
        print(f"[승인 워커] 발행 성공: {res.get('post_id')}")
        return 0
    except Exception as exc:
        client.send_message(
            f"⚠️ 승인 확인되었으나 발행을 완료하지 못했습니다:\n{exc}\n\n"
            "이미지 공개 URL이 필요하다면 '승인 https://이미지주소' 형식으로 보내주세요."
        )
        print(f"[승인 워커] 발행 실패: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    arg_date = sys.argv[1] if len(sys.argv) > 1 else None
    sys.exit(check_and_publish(arg_date))
