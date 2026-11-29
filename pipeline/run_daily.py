#!/usr/bin/env python3
"""
김작가 × 아린이 데일리 인스타그램 자동화 오케스트레이터 (run_daily.py).

실행 흐름:
  1) 김작가: 오늘의 뷰티·스킨케어·헬스 실시간 트렌드 수집 + 2026 인스타 알고리즘 전략 수립
  2) 최적시간 분석기: 넥스젠화장품 계정 인사이트(Meta API) + 지터 기반 최적 업로드 시각 계산
  3) 아린이: 고정 모델 4:5 이미지 프롬프트 + 알고리즘 최적화 캡션 + 정예 태그 + preview.html 생성
  4) 안전 업로드 게이트: 기본값은 검토 대기(review), --approve 시 공식 Meta Graph API v23.0 발행

사용 예시:
  # 1) 매일 자동 준비 (가장 안전한 검토 대기 모드)
  python3 pipeline/run_daily.py

  # 2) 생성된 이미지를 연결하고 미리보기 갱신
  python3 pipeline/run_daily.py --image-file outputs/arin_winter_skincare_4x5.jpg

  # 3) 검토 후 공식 Meta Graph API로 안전 발행 (하루 1건 제한 자동 적용)
  python3 pipeline/run_daily.py --approve --image-url "https://your-cdn.example.com/arin.jpg"
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PIPELINE_DIR.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from arin_content_builder import build_arin_package  # noqa: E402
from best_time_analyzer import analyze_best_upload_time  # noqa: E402
from kim_trend_strategist import run_trend_strategy  # noqa: E402
from safe_publisher import publish_safely  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="김작가 × 아린이 데일리 인스타그램 자동화")
    parser.add_argument("--date", default=None, help="실행 날짜 YYYY-MM-DD (기본: 오늘)")
    parser.add_argument("--image-file", default=None, help="아린이 생성 로컬 이미지 파일 경로")
    parser.add_argument("--image-url", default=None, help="공식 Meta API 발행용 공개 HTTPS 이미지 URL")
    parser.add_argument("--approve", action="store_true", help="검토 승인 후 공식 Meta Graph API 발행 실행")
    parser.add_argument("--dry-run", action="store_true", help="실제 API 발행 없이 안전 게이트만 검증")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    target_date = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    run_dir = PROJECT_ROOT / "daily_runs" / target_date.isoformat()

    print(f"=== [1/4] 김작가 트렌드·알고리즘 분석 시작 ({target_date.isoformat()}) ===")
    strategy = run_trend_strategy(run_dir, today=target_date)
    print(f"  -> 선정 주제: {strategy['selection']['chosen_topic']}")
    print(f"  -> 추천 포맷: {strategy['selection']['selected_format']['name']}")

    print("=== [2/4] 넥스젠화장품 최적 업로드 시간 분석 ===")
    best_time = analyze_best_upload_time(run_dir, target_date=target_date)
    print(f"  -> 추천 시각: {best_time['recommended_human']} ({best_time['source']})")
    print(f"  -> 분석 근거: {best_time['rationale']}")

    print("=== [3/4] 아린이 4:5 이미지 프롬프트·캡션·해시태그 패키지 생성 ===")
    package = build_arin_package(
        run_dir,
        strategy=strategy,
        best_time=best_time,
        image_file=args.image_file,
    )
    print(f"  -> 정예 해시태그({len(package['hashtags'])}개): {' '.join(package['hashtags'])}")
    print(f"  -> 미리보기: {run_dir / 'preview.html'}")

    print("=== [4/4] 안전 업로드 게이트 확인 ===")
    try:
        pub_result = publish_safely(
            run_dir,
            image_url=args.image_url,
            approve=args.approve,
            dry_run=args.dry_run,
        )
        print(json.dumps(pub_result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(f"[안전 게이트 중단] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
