#!/usr/bin/env python3
"""
아린이 (Arin) - 고정 모델 인스타그램 이미지 프롬프트 & 캡션/해시태그 빌더.
assets/model/MODEL_PROFILE.md의 고정 모델 기준과 김작가의 트렌드·알고리즘 전략을 결합해
4:5 실사 이미지 생성 브리프, 2026 알고리즘 최적화 캡션, 정예 해시태그(4~5개),
그리고 눈으로 바로 검수할 수 있는 preview.html을 생성합니다.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]

ANCHOR_IMAGES = [
    "assets/model/laura_training_01.jpg",
    "assets/model/01_bright_smile_portrait.png",
    "assets/model/03_peaceful_closeup.png",
    "assets/model/05_side_profile_hopeful.png",
]

# Meta 스팸·과장 광고 필터 회피를 위한 금지 표현
BANNED_SPAM_PHRASES = [
    "100% 효과",
    "무조건",
    "기적의",
    "완치",
    "즉각 치료",
    "맞팔",
    "선팔",
    "좋아요반사",
    "팔로우반사",
]


def _make_clean_hashtags(topic: str, seed: str) -> list[str]:
    """스팸 필터를 피하기 위해 핵심 태그 4~5개만 정예화합니다."""
    raw = [
        re.sub(r"\s+", "", topic),
        re.sub(r"\s+", "", seed),
        "피부컨디션",
        "넥스젠화장품",
        "스킨케어루틴",
    ]
    seen: set[str] = set()
    tags: list[str] = []
    for item in raw:
        cleaned = re.sub(r"[^0-9A-Za-z가-힣_]", "", item)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        tags.append(f"#{cleaned}")
        if len(tags) == 5:
            break
    return tags


def build_image_prompt(strategy: dict[str, Any]) -> str:
    sel = strategy["selection"]
    scene = sel["selected_format"]["scene"]
    topic = sel["chosen_topic"]
    return (
        "Photorealistic 4:5 vertical editorial Instagram photograph (1080x1350) of the exact same "
        "Korean woman in her early-to-mid 20s from the reference anchors (Arin): soft oval face, "
        "natural thin double eyelids, dark brown eyes, straight-arched eyebrows, smooth nose bridge, "
        "MLBB coral-rose lips, clear luminous light-ivory skin with subtle natural dewy skincare glow, "
        "dark brown loose wavy long hair past chest. "
        f"Concept inspired by '{topic}': {scene}. "
        "Shot on 35mm DSLR lens, soft natural daylight, shallow depth of field, authentic skin texture "
        "(no plastic AI over-smoothing), clean minimalist luxury skincare brand mood for Nexgen Cosmetics. "
        "STRICT RULES: zero watermarks, zero logos, zero text overlays, no Genspark mark."
    )


def build_caption(strategy: dict[str, Any]) -> tuple[str, list[str]]:
    sel = strategy["selection"]
    topic = sel["chosen_topic"]
    seed = sel["seed"]
    hook = sel["hook_line"]
    cta = sel["cta_line"]
    tags = _make_clean_hashtags(topic, seed)

    caption = (
        f"{hook}\n\n"
        f"요즘 '{topic}' 고민으로 검색하는 분들이 정말 많아졌어요.\n"
        "10년 넘게 수많은 피부를 가까이서 보면서 느낀 건, "
        "비싼 제품을 여러 개 겹치는 것보다 지금 내 피부 컨디션에 맞는 기본 순서가 먼저라는 점이에요.\n\n"
        "오늘 바로 점검해 볼 3가지 기준:\n"
        "1. 세안 직후 당김이 시작되기 전에 가벼운 수분층 먼저 채우기\n"
        "2. 유분이 많은 부위와 건조한 부위의 크림 양을 다르게 조절하기\n"
        "3. 바르는 케어와 함께 미지근한 물·수면 리듬으로 회복 컨디션 지키기\n\n"
        f"{cta}\n"
        "지금 가장 신경 쓰이는 피부 고민이 있다면 댓글로 편하게 남겨 주세요.\n\n"
        + " ".join(tags)
    )
    return caption, tags


def audit_caption_safety(caption: str, tags: list[str]) -> list[str]:
    warnings: list[str] = []
    if len(tags) > 5:
        warnings.append(f"해시태그가 {len(tags)}개입니다. 2026 인스타 안전 기준(3~5개)을 초과했습니다.")
    if len(caption) > 2200:
        warnings.append("캡션이 인스타그램 최대 길이(2,200자)를 초과했습니다.")
    for phrase in BANNED_SPAM_PHRASES:
        if phrase in caption:
            warnings.append(f"스팸/과장 광고 위험 표현 감지: '{phrase}'")
    return warnings


def render_preview_html(
    output_dir: Path,
    strategy: dict[str, Any],
    best_time: dict[str, Any],
    package: dict[str, Any],
) -> Path:
    img_path = package.get("image_file")
    if img_path and Path(img_path).is_file():
        img_tag = f'<img src="file://{html.escape(str(Path(img_path).resolve()))}" alt="Arin preview" style="width:100%;border-radius:12px;display:block;" />'
    else:
        img_tag = (
            '<div style="aspect-ratio:4/5;background:#f4efe8;border:2px dashed #c8a97e;border-radius:12px;'
            'display:flex;align-items:center;justify-content:center;padding:24px;text-align:center;color:#6b5740;">'
            "<div><strong>아린 4:5 이미지 생성 대기 중</strong><br/><br/>"
            "아래 프롬프트와 모델 레퍼런스 4장으로 생성한 이미지를 연결해 주세요.</div></div>"
        )

    warnings_html = (
        "<p style='color:#1b7f4b;font-weight:600;'>안전 검수 통과 (스팸·금지어·해시태그 기준 0건 위반)</p>"
        if not package["safety_warnings"]
        else "<ul style='color:#b42318;'>"
        + "".join(f"<li>{html.escape(w)}</li>" for w in package["safety_warnings"])
        + "</ul>"
    )

    page_html = f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <title>아린 인스타그램 데일리 검수 · {html.escape(package['date'])}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", sans-serif; background:#faf8f5; color:#1f1d1a; margin:0; padding:28px; }}
    .wrap {{ max-width:920px; margin:0 auto; display:grid; grid-template-columns:360px 1fr; gap:28px; }}
    .card {{ background:#fff; border:1px solid #e7e1d8; border-radius:16px; padding:20px; box-shadow:0 4px 18px rgba(0,0,0,0.04); }}
    h1 {{ font-size:20px; margin:0 0 12px; }}
    h2 {{ font-size:15px; margin:18px 0 8px; color:#7a5c38; }}
    pre {{ white-space:pre-wrap; word-break:break-word; background:#f8f6f2; padding:14px; border-radius:10px; font-size:13px; line-height:1.6; }}
    .badge {{ display:inline-block; background:#f3eadc; color:#6b4e24; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:600; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <span class="badge">넥스젠화장품 · 아린 에이전트</span>
      <h1 style="margin-top:10px;">4:5 피드 미리보기</h1>
      {img_tag}
      <h2>추천 업로드 시각 (자동 지터 적용)</h2>
      <p><strong>{html.escape(best_time['recommended_human'])}</strong><br/>
      <small style="color:#666;">{html.escape(best_time['rationale'])}</small></p>
      <h2>안전 검수</h2>
      {warnings_html}
    </div>
    <div class="card">
      <h1>오늘의 주제: {html.escape(strategy['selection']['chosen_topic'])}</h1>
      <p style="color:#555;font-size:13px;">포맷: {html.escape(strategy['selection']['selected_format']['name'])}</p>
      <h2>인스타그램 캡션 & 정예 해시태그 ({len(package['hashtags'])}개)</h2>
      <pre>{html.escape(package['caption'])}</pre>
      <h2>아린 고정 모델 이미지 생성 프롬프트</h2>
      <pre>{html.escape(package['image_prompt'])}</pre>
      <h2>필수 레퍼런스 앵커</h2>
      <ul style="font-size:13px;color:#444;">
        {''.join(f'<li><code>{html.escape(a)}</code></li>' for a in package['anchor_images'])}
      </ul>
    </div>
  </div>
</body>
</html>
"""
    preview_path = output_dir / "preview.html"
    preview_path.write_text(page_html, encoding="utf-8")
    return preview_path


def build_arin_package(
    output_dir: Path,
    strategy: dict[str, Any],
    best_time: dict[str, Any],
    image_file: str | None = None,
) -> dict[str, Any]:
    prompt = build_image_prompt(strategy)
    caption, tags = build_caption(strategy)
    warnings = audit_caption_safety(caption, tags)

    package = {
        "date": strategy["date"],
        "agent": "아린이 (Arin · Fixed Model Image & Copy Agent)",
        "brand": "넥스젠화장품",
        "aspect_ratio": "4:5",
        "resolution": "1080x1350",
        "anchor_images": [str(PROJECT_ROOT / rel) for rel in ANCHOR_IMAGES],
        "image_file": image_file,
        "image_prompt": prompt,
        "caption": caption,
        "hashtags": tags,
        "safety_warnings": warnings,
        "recommended_upload_kst": best_time["recommended_kst"],
        "status": "READY_FOR_REVIEW",
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "03_arin_package.json").write_text(
        json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "03_caption.txt").write_text(caption + "\n", encoding="utf-8")
    (output_dir / "03_image_prompt.txt").write_text(prompt + "\n", encoding="utf-8")
    render_preview_html(output_dir, strategy, best_time, package)
    return package
