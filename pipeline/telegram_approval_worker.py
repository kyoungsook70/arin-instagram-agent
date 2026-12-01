#!/usr/bin/env python3
"""
텔레그램 승인 감지 & 안전 발행 워커 (telegram_approval_worker.py).
GitHub Actions가 주기적으로 실행해 사용자님의 텔레그램 채팅방에서
'승인' 답장을 감지하면 daily_runs/latest_pending.json에 준비된 공개 이미지 URL과 캡션을
공식 Meta Graph API v23.0으로 안전 발행하고 완료 메시지를 텔레그램으로 회신합니다.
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
from threads_publisher import publish_threads_safely  # noqa: E402

UPLOADER_DIR = PROJECT_ROOT / ".agent" / "skills" / "insta-uploader" / "scripts"
if str(UPLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(UPLOADER_DIR))
from upload import load_dotenv  # type: ignore  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
PENDING_FILE = PROJECT_ROOT / "daily_runs" / "latest_pending.json"
APPROVE_KEYWORDS = ("승인", "발행", "올려", "approve")
CANCEL_KEYWORDS = ("취소", "패스", "건너뛰", "cancel")
REVISE_KEYWORDS = ("수정", "다시", "재생성", "크게", "작게", "revise", "retry")


def check_and_publish(target_date: str | None = None) -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[승인 워커] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 미설정 -> 종료")
        return 0

    now_kst = dt.datetime.now(KST)
    date_str = target_date or now_kst.date().isoformat()

    if count_posts_on_date(date_str) >= 1:
        print(f"[승인 워커] {date_str} 이미 발행 완료됨 -> 종료")
        return 0

    pending: dict = {}
    if PENDING_FILE.is_file():
        try:
            pending = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
        except Exception:
            pending = {}

    if pending.get("date") == date_str and pending.get("status") in ("PUBLISHED", "CANCELLED"):
        print(f"[승인 워커] {date_str} 이미 처리됨 ({pending.get('status')}) -> 종료")
        return 0

    client = TelegramClient(token, chat_id)
    updates = client.get_updates(limit=25)

    today_start_ts = dt.datetime(
        now_kst.year, now_kst.month, now_kst.day, 0, 0, 0, tzinfo=KST
    ).timestamp()

    last_seen_id = int(pending.get("last_update_id") or 0)
    decision: str | None = None
    supplied_url: str | None = None
    revise_note: str | None = None
    newest_update_id = last_seen_id

    for upd in updates:
        upd_id = int(upd.get("update_id") or 0)
        if upd_id <= last_seen_id:
            continue
        msg = upd.get("message") or {}
        if str(msg.get("chat", {}).get("id", "")) != chat_id:
            continue
        if float(msg.get("date", 0)) < today_start_ts:
            continue
        text = (msg.get("text") or "").strip()
        if not text:
            continue
        newest_update_id = max(newest_update_id, upd_id)
        lower = text.lower()
        if any(k in lower for k in CANCEL_KEYWORDS):
            decision = "CANCEL"
        elif lower.startswith("글수정") or "글 다시" in lower or "캡션 수정" in lower:
            decision = "REVISE_COPY"
            revise_note = text
        elif any(k in lower for k in REVISE_KEYWORDS):
            decision = "REVISE"
            revise_note = text
        elif "인스타만" in lower:
            decision = "APPROVE_INSTA"
        elif "스레드만" in lower:
            decision = "APPROVE_THREADS"
        elif any(k in lower for k in APPROVE_KEYWORDS):
            decision = "APPROVE_ALL"
            url_match = re.search(r"https://\S+", text)
            if url_match:
                supplied_url = url_match.group(0).rstrip(".,)")

    if decision is None:
        print(f"[승인 워커] {date_str} 아직 새 명령 없음 (대기 중)")
        return 0

    if decision == "REVISE_COPY":
        from arin_content_builder import generate_viral_copy_with_gemini, select_product_asset
        from kim_trend_strategist import run_trend_strategy

        run_dir = PROJECT_ROOT / "daily_runs" / date_str
        d_obj = dt.date.fromisoformat(date_str)
        strat = run_trend_strategy(run_dir, today=d_obj)
        sel = strat["selection"]
        product_info = select_product_asset(sel["chosen_topic"], sel["seed"], date_str)
        tags = pending.get("hashtags") or ["#넥스젠화장품", "#스킨케어", "#피부컨디션"]
        ai_triple = generate_viral_copy_with_gemini(
            strat, product_info, tags, extra_instruction=revise_note or ""
        )
        if not ai_triple:
            client.send_message("⚠️ 글 재생성에 실패했습니다. 잠시 후 다시 '글수정 ...'으로 요청해 주세요.")
            return 1
        new_ig, new_th, model_used = ai_triple
        pending["date"] = date_str
        pending["caption"] = new_ig
        pending["threads_text"] = new_th
        pending["last_update_id"] = newest_update_id
        pending["status"] = "WAITING_APPROVAL"
        PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
        PENDING_FILE.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")

        client.send_message(
            f"✍️ 아린이 글 수정 완료! ({model_used})\n\n"
            f"--- 인스타그램 캡션 ---\n{new_ig}\n\n"
            f"--- 스레드 본문 ---\n{new_th}\n\n"
            f"마음에 드시면 '승인', 다시 고치려면 '글수정 ...'을 보내주세요."
        )
        print(f"[승인 워커] 글 재생성 완료 ({model_used})")
        return 0

    if decision == "REVISE":
        from cloud_image_gen import generate_image_with_gemini, upload_to_cloudinary

        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        cloudinary_url = os.getenv("CLOUDINARY_URL", "").strip()
        if not gemini_key:
            client.send_message("⚠️ GEMINI_API_KEY가 없어 이미지를 재생성할 수 없습니다.")
            return 1

        base_prompt = pending.get("image_prompt") or ""
        anchors = pending.get("anchor_images") or []
        if not base_prompt:
            from arin_content_builder import build_arin_package
            from best_time_analyzer import analyze_best_upload_time
            from kim_trend_strategist import run_trend_strategy

            run_dir = PROJECT_ROOT / "daily_runs" / date_str
            d_obj = dt.date.fromisoformat(date_str)
            strat = run_trend_strategy(run_dir, today=d_obj)
            best = analyze_best_upload_time(run_dir, target_date=d_obj)
            pkg = build_arin_package(run_dir, strategy=strat, best_time=best)
            base_prompt = pkg["image_prompt"]
            anchors = pkg["anchor_images"]

        revised_prompt = (
            f"{base_prompt} "
            f"IMPORTANT USER REVISION REQUEST: {revise_note}. "
            "Apply this exact adjustment carefully while preserving Arin's face and the exact Nexgen product."
        )
        dst = PROJECT_ROOT / "daily_runs" / date_str / f"arin_{date_str}_revised_{newest_update_id}.jpg"
        new_img = generate_image_with_gemini(gemini_key, revised_prompt, anchors, dst)
        new_url = upload_to_cloudinary(new_img, cloudinary_url) if cloudinary_url else None

        pending["date"] = date_str
        pending["public_image_url"] = new_url or pending.get("public_image_url")
        pending["last_update_id"] = newest_update_id
        pending["status"] = "WAITING_APPROVAL"
        PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
        PENDING_FILE.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")

        client.send_photo_file(
            new_img,
            caption=f"✨ 수정 요청 반영 완료! ({revise_note})\n마음에 드시면 '승인', 다시 고치려면 '수정 ...'을 보내주세요.",
        )
        print(f"[승인 워커] 이미지 재생성 완료: {new_img}")
        return 0

    if decision == "CANCEL":
        if pending.get("date") == date_str:
            pending["status"] = "CANCELLED"
            pending["last_update_id"] = newest_update_id
            PENDING_FILE.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")
        client.send_message(f"👌 {date_str} 포스팅을 취소했습니다. 내일 아침 다시 보고드릴게요.")
        print(f"[승인 워커] {date_str} 사용자 취소 처리 완료")
        return 0

    # 승인 확인 -> run_dir 패키지 준비 (latest_pending.json 우선 복원)
    run_dir = PROJECT_ROOT / "daily_runs" / date_str
    run_dir.mkdir(parents=True, exist_ok=True)
    pkg_path = run_dir / "03_arin_package.json"

    final_url = supplied_url or (pending.get("public_image_url") if pending.get("date") == date_str else None)

    if not pkg_path.is_file():
        if pending.get("date") == date_str and pending.get("caption"):
            pkg_path.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            from arin_content_builder import build_arin_package
            from best_time_analyzer import analyze_best_upload_time
            from kim_trend_strategist import run_trend_strategy

            d_obj = dt.date.fromisoformat(date_str)
            strat = run_trend_strategy(run_dir, today=d_obj)
            best = analyze_best_upload_time(run_dir, target_date=d_obj)
            build_arin_package(run_dir, strategy=strat, best_time=best)

    want_insta = decision in ("APPROVE_ALL", "APPROVE_INSTA")
    want_threads = decision in ("APPROVE_ALL", "APPROVE_THREADS")
    threads_text = pending.get("threads_text") or pending.get("caption", "")[:490]

    lines: list[str] = [f"🎉 넥스젠화장품 발행 결과 ({date_str})"]
    any_ok = False
    errors: list[str] = []

    if want_insta:
        try:
            carousel_urls = pending.get("public_image_urls") if pending.get("date") == date_str else None
            res = publish_safely(run_dir, image_url=final_url, image_urls=carousel_urls, approve=True)
            pending["post_id"] = res.get("post_id")
            fmt = res.get("media_format", "IMAGE")
            cnt = res.get("slide_count", 1)
            lines.append(f"• 인스타그램({fmt} {cnt}장): 업로드 완료 (ID: {res.get('post_id')})")
            any_ok = True
        except Exception as exc:
            errors.append(f"인스타그램 실패: {exc}")
            lines.append(f"• 인스타그램: 실패 ({exc})")

    if want_threads:
        try:
            t_res = publish_threads_safely(date_str=date_str, text=threads_text, image_url=final_url)
            if t_res.get("status") == "PUBLISHED":
                pending["threads_post_id"] = t_res.get("post_id")
                lines.append(f"• 스레드(Threads): 업로드 완료 (ID: {t_res.get('post_id')})")
                any_ok = True
            else:
                lines.append(f"• 스레드(Threads): {t_res.get('message')}")
        except Exception as exc:
            errors.append(f"스레드 실패: {exc}")
            lines.append(f"• 스레드(Threads): 실패 ({exc})")

    pending["date"] = date_str
    pending["last_update_id"] = newest_update_id
    if any_ok:
        pending["status"] = "PUBLISHED"
    PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
    PENDING_FILE.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")

    client.send_message("\n".join(lines))
    print("\n".join(lines))
    return 0 if any_ok or not errors else 1


if __name__ == "__main__":
    arg_date = sys.argv[1] if len(sys.argv) > 1 else None
    sys.exit(check_and_publish(arg_date))
