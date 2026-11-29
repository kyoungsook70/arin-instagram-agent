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
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]

ANCHOR_IMAGES = [
    "assets/model/laura_training_01.jpg",
    "assets/model/01_bright_smile_portrait.png",
    "assets/model/03_peaceful_closeup.png",
    "assets/model/05_side_profile_hopeful.png",
]

PRODUCTS_ROOT = PROJECT_ROOT / "assets" / "products"
PRODUCTS_CLOUD_ROOT = PROJECT_ROOT / "assets" / "products_cloud"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

# 주제 키워드 -> 넥스젠화장품 제품 카테고리 자동 매칭 규칙
PRODUCT_CATEGORY_RULES = [
    ("마스크팩", ["마스크", "팩", "진정", "시술", "재생"]),
    ("비비크림", ["비비", "BB", "메이크업", "톤업", "선크림", "자외선"]),
    ("세럼", ["세럼", "앰플", "수부지", "탄력", "동안", "주름", "모공"]),
    ("에센스", ["에센스", "속건조", "수분", "결", "이너뷰티"]),
    ("크림", ["크림", "장벽", "건성", "겨울", "보습", "당김"]),
]


def select_product_asset(topic: str, seed: str, date_str: str) -> dict[str, Any]:
    """오늘의 주제에 맞는 assets/products/<카테고리>/ 실제 제품 사진을 자동 선택합니다."""
    combined = f"{topic} {seed}".lower()
    matched_category = "세럼"
    for cat, keywords in PRODUCT_CATEGORY_RULES:
        if any(k.lower() in combined for k in keywords):
            matched_category = cat
            break

    def _list_images(cat_name: str) -> list[Path]:
        target_nfc = unicodedata.normalize("NFC", cat_name)
        for root in (PRODUCTS_ROOT, PRODUCTS_CLOUD_ROOT):
            if not root.is_dir():
                continue
            for entry in sorted(root.iterdir()):
                if entry.is_dir() and unicodedata.normalize("NFC", entry.name) == target_nfc:
                    found = sorted(
                        p for p in entry.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS
                    )
                    if found:
                        return found
        return []

    candidates = _list_images(matched_category)
    chosen_category = matched_category
    if not candidates:
        # 해당 카테고리가 비어 있으면 다른 카테고리에서 있는 제품 사진을 폴백 탐색
        for cat, _ in PRODUCT_CATEGORY_RULES:
            alt = _list_images(cat)
            if alt:
                candidates = alt
                chosen_category = cat
                break

    if not candidates:
        return {
            "category": matched_category,
            "product_file": None,
            "product_name": None,
            "note": f"assets/products/{matched_category}/ 폴더에 제품 사진을 넣으면 자동으로 화보에 반영됩니다.",
        }

    idx = dt.date.fromisoformat(date_str).toordinal() % len(candidates)
    chosen = candidates[idx]
    return {
        "category": chosen_category,
        "product_file": str(chosen),
        "product_name": chosen.stem,
        "note": f"실제 넥스젠화장품 제품 사진 선택됨 ({chosen_category}/{chosen.name})",
    }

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


def get_nexgen_scale_spec(category: str, product_name: str) -> tuple[str, str]:
    """실물 사진 기준 넥스젠화장품 5대 패키지 유형별 정확한 크기(cm)와 손 포즈를 반환합니다."""
    name = unicodedata.normalize("NFC", product_name).lower()
    cat = unicodedata.normalize("NFC", category)

    # 1) 안개가인 (슬림하고 긴 실버 미스트 보틀)
    if "안개가인" in name or "미스트" in name or "뿌리는" in name:
        return (
            "slim tall cylindrical silver spray mist bottle, about 18-19cm tall and 4cm wide "
            "(noticeably taller than a human palm, sleek slender proportion)",
            "Arin holds the bottom half of the tall slim silver mist bottle gently with one hand (or holds the clear cap with the other hand) near chest/collarbone height",
        )

    # 2) 긴상자 (토마호크 등 가로로 긴 직사각 박스)
    if "토마호크" in name or "긴상자" in name or "tomahawk" in name:
        return (
            "long horizontal rectangular luxury box, about 20-22cm wide and 6-7cm tall "
            "(roughly 60% of Arin's shoulder width)",
            "Arin holds both ends of the long rectangular box horizontally in front of her chest with both hands",
        )

    # 3) 스포이드 병제품 (엔진텐, 아미노에센스, 다이하드 등 콤팩트 사각 스포이드 병)
    if any(k in name for k in ("엔진텐", "다이하드", "아미노", "병")) or cat in ("세럼", "에센스"):
        return (
            "compact square glass dropper bottle, about 9-10cm tall including the dropper cap and 3.5-4cm wide "
            "(small luxury 30ml bottle, about the height of Arin's cheek to chin, fits neatly inside fingertips)",
            "Arin holds the small square glass dropper bottle lightly between her thumb and fingertips right beside her cheek",
        )

    # 4) 1회용 멸균 미니 파우치 / 정사각 멸균 박스 (스파이더크림, 수퍼크림, 재생비비 등)
    if "파우치" in name or "오일러" in name:
        return (
            "tiny square single-use sterile cosmetic sachet pouch, about 5x5cm "
            "(small enough to pinch lightly between thumb and index finger beside the cheek)",
            "Arin pinches the tiny 5x5cm square sterile pouch delicately between her thumb and index finger beside her cheek",
        )

    if cat in ("크림", "비비크림"):
        return (
            "compact cube-shaped flip-top skincare box (about 10x10x8cm, fits in one palm) OR its tiny 5x5cm square single-use sterile pouch inside "
            "— match the exact packaging type shown in the 3rd reference image strictly without enlarging it",
            "Arin holds the compact palm-sized box with one hand (or delicately pinches the tiny 5x5cm square sterile pouch between fingertips if the reference shows a single pouch)",
        )

    # 5) 마스크팩 (방패 마스크팩 등)
    if cat == "마스크팩" or "방패" in name or "마스크" in name:
        return (
            "realistic single sheet mask pouch (about 13-15cm wide and 17-19cm tall, or compact box if reference is a box) "
            "matching the exact packaging shape in the 3rd reference image",
            "Arin holds the mask pack cleanly near her shoulder/chest with both fingertips so the front design stays flat and undistorted",
        )

    return (
        "realistic true-to-life cosmetic package size strictly proportional to Arin's hand and face (never oversized, never tiny)",
        "Arin holds the product naturally near her cheek or collarbone",
    )


def build_image_prompt(strategy: dict[str, Any], product_info: dict[str, Any]) -> str:
    sel = strategy["selection"]
    scene = sel["selected_format"]["scene"]
    topic = sel["chosen_topic"]
    if product_info.get("product_file"):
        cat = product_info["category"]
        scale_guide, hold_pose = get_nexgen_scale_spec(cat, product_info["product_name"])
        product_clause = (
            f"{hold_pose}, featuring the EXACT real Nexgen Cosmetics {cat} product "
            f"('{product_info['product_name']}') from the 3rd reference image in sharp focus. "
            f"STRICT REAL-WORLD SCALE LOCK: {scale_guide} relative to Arin's hand and face (never oversized, never tiny). "
            "Preserve the EXACT packaging shape, cap, color, and original label design from the product reference photo "
            "(do NOT replace it with a generic bottle and do NOT invent extra text). "
        )
    else:
        product_clause = "Include a clean unbranded minimalist frosted glass skincare bottle on the counter. "

    return (
        "Photorealistic 4:5 vertical editorial Instagram photograph (1080x1350) of the exact same "
        "Korean woman in her early-to-mid 20s from the reference anchors (Arin): soft oval face, "
        "natural thin double eyelids, dark brown eyes, straight-arched eyebrows, smooth nose bridge, "
        "MLBB coral-rose lips, clear luminous light-ivory skin with subtle natural dewy skincare glow, "
        "dark brown loose wavy long hair past chest. "
        f"Concept inspired by '{topic}': {scene}. "
        f"{product_clause}"
        "Shot on 35mm DSLR lens, soft natural daylight, shallow depth of field, authentic skin texture "
        "(no plastic AI over-smoothing), clean minimalist luxury skincare brand mood for Nexgen Cosmetics. "
        "STRICT RULES: zero watermarks, no Genspark mark, zero extra overlay text."
    )


def generate_viral_copy_with_gemini(
    strategy: dict[str, Any],
    product_info: dict[str, Any],
    tags: list[str],
) -> tuple[str, str] | None:
    """Gemini(gemini-2.5-flash)로 2026 인스타·스레드 바이럴 공식 기반의 트렌디한 글을 매일 새로 생성합니다."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    sel = strategy["selection"]
    topic = sel["chosen_topic"]
    candidates = [c["term"] for c in sel.get("top_candidates", [])[:5]]
    product_cat = product_info.get("category") or "스킨케어"
    product_name = product_info.get("product_name") or "넥스젠 제품"
    tag_str = " ".join(tags)

    system_prompt = f"""너는 2026년 한국 뷰티·스킨케어 인스타그램과 스레드에서 조회수·저장·공유를 폭발시키는 최상위 SNS 카피라이터다.
브랜드: 넥스젠화장품 (무방부제 멸균·고기능성 스킨케어, 10년 에스테틱 노하우 기반이지만 말투는 절대 올드하거나 교과서적이면 안 됨).

오늘의 실시간 검색 트렌드 주제: {topic}
연관 급상승 키워드: {', '.join(candidates)}
오늘 화보에 등장하는 실제 제품: {product_cat} / {product_name}

[절대 금지 - 올드한 옛날 방식]
- "요즘 ~ 고민으로 검색하는 분들이 많아졌어요" 같은 뻔한 도입 금지
- "10년 넘게 수많은 피부를 보면서 느낀 건..." 같은 장황한 자기소개 금지
- "결론적으로", "요약하자면", "꿀팁 대방출", "강력 추천", "완치", "100% 효과", "맞팔" 금지
- 길고 빽빽한 설명문 금지

[2026 조회수 폭발 공식 - 반드시 적용]
1. 첫 줄(스크롤 스톱 훅): 기존 상식을 깨는 반전, 뼈 때리는 팩트, 혹은 호기심 갭으로 1초 만에 멈추게 만들기
   (예: "수분크림 3통째 바꾸고도 속당김 그대로면, 크림이 문제가 아닙니다." / "겨울에 미스트 뿌릴수록 더 건조해지는 이유, 딱 1가지입니다.")
2. 리듬감: 1~2문장마다 시원하게 줄바꿈. "틀린 습관 vs 진짜 기준" 대비 또는 숫자 3개로 빠르게 읽히게 구성.
3. DM 공유·저장 트리거: "오늘 밤 세안 후 30초만 체크해 보세요(저장 필수)" 또는 친구 태그/공유 유도.
4. 인스타그램 캡션(450~750자): 훅 -> 뼈 때리는 원인 -> 오늘 바로 바꿀 3단계 -> 저장/댓글 CTA -> 마지막 줄에 반드시 다음 해시태그만 정확히 포함: {tag_str}
5. 스레드(Threads) 본문(180~360자, 해시태그 0개): 인스타 글 복붙 금지! 훨씬 짧고 직설적인 구어체(친근한 ~해요/~거든요/~인가요? 톤), 댓글 논쟁/공감 투표 유도("여러분은 A인가요 B인가요?" 또는 "저만 이런 거 아니죠?").

반드시 아래 JSON 형식으로만 응답해라 (마크다운 코드블록 없이 순수 JSON):
{{"instagram_caption": "...", "threads_text": "..."}}"""

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={urllib.parse.quote(api_key)}"
    )
    payload = {
        "contents": [{"parts": [{"text": system_prompt}]}],
        "generationConfig": {
            "temperature": 0.9,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        parsed = json.loads(text)
        ig = str(parsed.get("instagram_caption", "")).strip()
        th = str(parsed.get("threads_text", "")).strip()[:490]
        if ig and th:
            print("[김작가 AI 카피] Gemini 2026 바이럴 카피 생성 완료")
            return ig, th
    except Exception as exc:
        print(f"[김작가 AI 카피] 폴백 사용 ({exc})")
    return None


def build_caption(strategy: dict[str, Any], product_info: dict[str, Any] | None = None) -> tuple[str, list[str]]:
    sel = strategy["selection"]
    topic = sel["chosen_topic"]
    seed = sel["seed"]
    tags = _make_clean_hashtags(topic, seed)
    cat = (product_info or {}).get("category") or "스킨케어"

    caption = (
        f"화장품 3통째 바꿨는데도 '{topic}' 그대로면, 제품이 문제가 아닙니다.\n\n"
        "대부분 더 비싼 크림부터 찾는데,\n"
        "실제로 무너지는 지점은 딱 3곳이에요.\n\n"
        "1. 세안 후 물기 마르고 나서 바르기 (이미 수분 절반 날아감)\n"
        "2. T존·U존 똑같은 양으로 덮기 (유분은 뜨고 속은 당김)\n"
        f"3. 피부 컨디션 안 보고 {cat} 단계만 겹쳐 바르기\n\n"
        "오늘 밤 세안 직후 딱 30초만 순서 바꿔 보세요.\n"
        "내일 아침 화장 먹는 느낌부터 달라집니다.\n\n"
        "오늘 저녁 바로 써먹으려면 저장해 두고,\n"
        "지금 1·2·3번 중 내 얘기인 번호 댓글로 남겨 주세요.\n\n"
        + " ".join(tags)
    )
    return caption, tags


def build_threads_post(strategy: dict[str, Any], product_info: dict[str, Any]) -> str:
    """스레드(500자 제한) 알고리즘에 맞춘 직설적 반전 훅·댓글 유도형 본문 (폴백)."""
    sel = strategy["selection"]
    topic = sel["chosen_topic"]

    text = (
        f"솔직히 '{topic}' 때문에 화장품만 계속 갈아타는 분들 많죠.\n\n"
        "근데 현장서 보면 제품 탓보다 '세안 직후 30초' 놓쳐서 속당김 오는 경우가 훨씬 많더라고요.\n\n"
        "세수하고 수건 닦자마자 바로 바르는 편이세요, 아니면 머리 말리고 나중에 바르는 편이세요?\n"
        "(후자면 오늘 밤만 반대로 해보세요 진짜 달라요)"
    )
    return text[:490]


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
    sel = strategy["selection"]
    product_info = select_product_asset(sel["chosen_topic"], sel["seed"], strategy["date"])
    prompt = build_image_prompt(strategy, product_info)
    fallback_caption, tags = build_caption(strategy, product_info)
    fallback_threads = build_threads_post(strategy, product_info)

    ai_pair = generate_viral_copy_with_gemini(strategy, product_info, tags)
    if ai_pair:
        caption, threads_text = ai_pair
    else:
        caption, threads_text = fallback_caption, fallback_threads

    warnings = audit_caption_safety(caption, tags)

    # image-generator 최대 3장 제한에 맞춰: 모델 2장 + 실제 제품 1장 자동 구성
    if product_info.get("product_file"):
        selected_refs = [
            str(PROJECT_ROOT / "assets/model/laura_training_01.jpg"),
            str(PROJECT_ROOT / "assets/model/01_bright_smile_portrait.png"),
            product_info["product_file"],
        ]
    else:
        selected_refs = [str(PROJECT_ROOT / rel) for rel in ANCHOR_IMAGES]

    package = {
        "date": strategy["date"],
        "agent": "아린이 (Arin · Fixed Model Image & Copy Agent)",
        "brand": "넥스젠화장품",
        "aspect_ratio": "4:5",
        "resolution": "1080x1350",
        "product_asset": product_info,
        "anchor_images": selected_refs,
        "image_file": image_file,
        "image_prompt": prompt,
        "caption": caption,
        "threads_text": threads_text,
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
    (output_dir / "03_threads.txt").write_text(threads_text + "\n", encoding="utf-8")
    (output_dir / "03_image_prompt.txt").write_text(prompt + "\n", encoding="utf-8")
    render_preview_html(output_dir, strategy, best_time, package)
    return package
