#!/usr/bin/env python3
"""
최적 인스타그램 업로드 시간 분석기 (best_time_analyzer.py).
1) Meta Graph API로 내 계정(넥스젠화장품)의 최근 게시물 성과(좋아요·댓글·게시시각 KST)를 조회해
   실제 반응이 가장 좋은 시간대를 계산합니다.
2) 데이터가 부족할 경우 한국 뷰티·스킨케어 타깃 골든타임 데이터로 안전하게 폴백합니다.
3) Meta 봇 탐지 회피를 위해 정각(00분) 업로드를 피하고 ±7~18분의 자연스러운 랜덤 지터를 적용합니다.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

# 기존 insta-uploader의 load_dotenv, InstaUploader 재사용
PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOADER_DIR = PROJECT_ROOT / ".agent" / "skills" / "insta-uploader" / "scripts"
if str(UPLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(UPLOADER_DIR))

from upload import InstaUploader, load_dotenv  # type: ignore  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))

# 한국 뷰티·스킨케어·건강 타깃 기준 기본 골든타임 (요일별, KST 시(hour))
# 월(0)~일(6)
BEAUTY_BENCHMARK_HOURS = {
    0: [20, 12, 8],   # 월: 저녁 퇴근 후 스킨케어 루틴 탐색
    1: [20, 21, 12],  # 화: 저녁 뷰티 정보 소비 피크
    2: [20, 12, 21],  # 수: 주중 피부 컨디션 점검
    3: [20, 21, 12],  # 목: 주말 전 쇼핑·관리 탐색
    4: [19, 12, 20],  # 금: 저녁 약속 전후
    5: [11, 20, 14],  # 토: 늦은 오전 여유 시간
    6: [20, 11, 19],  # 일: 일요일 밤 다음 주 피부관리 준비
}


def _deterministic_jitter_minutes(date_str: str) -> int:
    """날짜마다 재현 가능하면서도 정각(00분)을 피하는 7~49분 사이의 자연스러운 분(minute) 생성."""
    digest = hashlib.sha256(f"nexgen-arin-{date_str}".encode("utf-8")).hexdigest()
    val = int(digest[:8], 16)
    # 07~24 또는 33~52분 선택 (정각·30분 기계적 패턴 회피)
    slots = list(range(7, 25)) + list(range(33, 53))
    return slots[val % len(slots)]


def fetch_account_media_performance(limit: int = 40) -> tuple[list[dict[str, Any]], str | None]:
    """Meta Graph API로 내 인스타그램 계정의 최근 게시물 성과를 조회합니다."""
    load_dotenv(PROJECT_ROOT / ".env")
    account_id = os.getenv("INSTAGRAM_ACCOUNT_ID")
    access_token = os.getenv("INSTAGRAM_ACCESS_TOKEN")
    if not account_id or not access_token:
        return [], "계정 .env 미설정으로 벤치마크 폴백 사용"

    try:
        uploader = InstaUploader(account_id=account_id, access_token=access_token)
        res = uploader._request(
            "GET",
            f"{uploader.base_url}/media",
            params={
                "fields": "id,media_type,timestamp,like_count,comments_count",
                "limit": str(limit),
                "access_token": uploader.token,
            },
        )
        items = res.get("data", []) if isinstance(res, dict) else []
        return items, None
    except Exception as exc:
        return [], f"계정 인사이트 조회 생략(벤치마크 폴백): {exc}"


def analyze_best_upload_time(output_dir: Path, target_date: dt.date | None = None) -> dict[str, Any]:
    now_kst = dt.datetime.now(KST)
    target_date = target_date or now_kst.date()

    media_items, api_note = fetch_account_media_performance(limit=40)

    # 시간대별 반응 점수 집계 (댓글은 좋아요 대비 3배 가중치)
    hour_scores: dict[int, list[float]] = {}
    parsed_count = 0
    for item in media_items:
        ts = item.get("timestamp")
        if not ts:
            continue
        try:
            # 예: 2026-11-28T11:30:00+0000
            dt_obj = dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z").astimezone(KST)
        except Exception:
            continue
        likes = float(item.get("like_count") or 0)
        comments = float(item.get("comments_count") or 0)
        engagement = likes + comments * 3.0
        hour_scores.setdefault(dt_obj.hour, []).append(engagement)
        parsed_count += 1

    hour_averages = [
        {
            "hour_kst": h,
            "avg_engagement": round(sum(vals) / len(vals), 2),
            "sample_posts": len(vals),
        }
        for h, vals in hour_scores.items()
    ]
    hour_averages.sort(key=lambda x: (-x["avg_engagement"], -x["sample_posts"]))

    # 실데이터가 5개 이상이면 내 계정 데이터 우선, 아니면 뷰티 타깃 벤치마크 사용
    if parsed_count >= 5 and hour_averages:
        best_hour = hour_averages[0]["hour_kst"]
        source = "account_insights"
        rationale = (
            f"넥스젠화장품 계정 최근 {parsed_count}건 분석 결과, "
            f"KST {best_hour:02d}시 게시물의 평균 반응 점수({hour_averages[0]['avg_engagement']})가 가장 높았습니다."
        )
    else:
        weekday = target_date.weekday()
        best_hour = BEAUTY_BENCHMARK_HOURS[weekday][0]
        source = "beauty_kr_benchmark"
        rationale = (
            f"계정 게시물 샘플({parsed_count}건)이 적어 한국 뷰티·스킨케어 타깃 골든타임"
            f"(KST {best_hour:02d}시대)을 적용했습니다."
        )

    minute = _deterministic_jitter_minutes(target_date.isoformat())
    scheduled_dt = dt.datetime(
        target_date.year, target_date.month, target_date.day, best_hour, minute, tzinfo=KST
    )

    # 만약 오늘 추천 시각이 이미 지났다면 내일 같은 최적 시간대로 자동 이동
    if scheduled_dt <= now_kst + dt.timedelta(minutes=5):
        next_day = target_date + dt.timedelta(days=1)
        next_hour = best_hour if source == "account_insights" else BEAUTY_BENCHMARK_HOURS[next_day.weekday()][0]
        next_minute = _deterministic_jitter_minutes(next_day.isoformat())
        scheduled_dt = dt.datetime(
            next_day.year, next_day.month, next_day.day, next_hour, next_minute, tzinfo=KST
        )

    result = {
        "analyzed_at_kst": now_kst.isoformat(),
        "source": source,
        "api_note": api_note,
        "analyzed_posts": parsed_count,
        "recommended_kst": scheduled_dt.isoformat(),
        "recommended_human": scheduled_dt.strftime("%Y-%m-%d %H:%M KST"),
        "jitter_note": "Meta 봇 패턴 탐지 회피를 위해 정각(00분) 대신 자연스러운 분 단위 지터를 적용했습니다.",
        "rationale": rationale,
        "top_hours": hour_averages[:5],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "02_best_time.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    out = PROJECT_ROOT / "daily_runs" / dt.date.today().isoformat()
    res = analyze_best_upload_time(out)
    print(f"[최적시간] 추천 업로드 시각: {res['recommended_human']} ({res['source']})")
    print(f"[최적시간] 근거: {res['rationale']}")
