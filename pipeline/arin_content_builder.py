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
    """Gemini로 2026년 진짜 요즘 인스타·스레드 감성(짧고 툭 던지는 구어체)의 글을 매일 새로 생성합니다."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    sel = strategy["selection"]
    topic = sel["chosen_topic"]
    candidates = [c["term"] for c in sel.get("top_candidates", [])[:5]]
    product_cat = product_info.get("category") or "스킨케어"
    product_name = product_info.get("product_name") or "넥스젠 제품"
    short_tags = " ".join(tags[:3])

    system_prompt = f"""너는 2026년 한국에서 가장 감각적인 뷰티 브랜드(넥스젠화장품)의 인스타그램·스레드 에디터다.
오늘 트렌드 키워드: {topic} (연관: {', '.join(candidates)})
오늘 사진 속 실제 제품: {product_cat} / {product_name}

[절대 금지 — 10년 전 촌스러운 스타일]
- "1. ~ 2. ~ 3. ~" 번호 매겨서 가르치는 강의록·체크리스트 금지!
- "저장해 두고 댓글로 남겨 주세요", "공유해 보세요", "꿀팁", "강력 추천", "요즘 ~ 고민 많으시죠?" 금지!
- "10년 넘게...", "에스테틱에서..." 같은 자기소개·훈계조 금지!
- 길고 빽빽한 설명문, 이모지 남발, 느낌표 남발 금지!

[2026년 요즘 실제로 터지는 스타일 — 반드시 이 톤으로]
1. 인스타그램 캡션 (120~240자, 아주 짧고 시크하게 4~6줄):
   - 사진이 주인공이므로 글은 짧고 임팩트 있게!
   - 친구한테 툭 던지는 솔직한 관찰/반전 한 줄로 시작 ("~라는 말, 반은 맞고 반은 틀림.", "파데 바꾸기 전에 이거부터 체크해 봐요.")
   - 제품 이름이나 제형을 광고 같지 않게 자연스럽게 한 줄만 녹이기
   - 마지막 줄에 해시태그 딱 3개만: {short_tags}

2. 스레드(Threads) 본문 (90~200자, 해시태그 0개):
   - 인스타 복붙 절대 금지!
   - 진짜 사람이 폰으로 툭 써서 올린 것 같은 날것의 2~4줄 ("~나만 그런 거 아니죠?", "이거 알고 나니까 아까웠음", "~임 / ~거든요" 자연스러운 요즘 구어체)
   - 가르치지 말고, 공감이 터져서 댓글을 안 달 수 없게 한 줄로 끝내기

반드시 순수 JSON만 출력해라:
{{"instagram_caption": "...", "threads_text": "..."}}"""

    payload = {
        "contents": [{"parts": [{"text": system_prompt}]}],
        "generationConfig": {
            "temperature": 0.95,
            "responseMimeType": "application/json",
        },
    }
    body = json.dumps(payload).encode("utf-8")

    for model in ("gemini-2.5-flash", "gemini-2.0-flash"):
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={urllib.parse.quote(api_key)}"
        )
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0]["content"]["parts"]
            raw_text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text).strip()
            parsed = json.loads(raw_text)
            ig = str(parsed.get("instagram_caption", "")).strip()
            th = str(parsed.get("threads_text", "")).strip()[:490]
            if ig and th:
                print(f"[김작가 AI 카피] {model} 2026 트렌디 카피 생성 완료")
                return ig, th
        except Exception as exc:
            print(f"[김작가 AI 카피] {model} 실패: {exc}")
    return None


def build_caption(strategy: dict[str, Any], product_info: dict[str, Any] | None = None) -> tuple[str, list[str]]:
    sel = strategy["selection"]
    topic = sel["chosen_topic"]
    seed = sel["seed"]
    tags = _make_clean_hashtags(topic, seed)[:3]
    cat = (product_info or {}).get("category") or "세럼"

    caption = (
        f"'{topic}', 비싼 크림으로 덮는다고 해결 안 됨.\n\n"
        "겉에만 번들거리고 속은 계속 당기는 날엔\n"
        f"파데 바꾸기 전에 세안 직후 {cat} 한 겹부터 바꿔봐요.\n\n"
        "화장 뜨는 오후 3시가 제일 먼저 달라짐.\n\n"
        + " ".join(tags)
    )
    return caption, tags


def build_threads_post(strategy: dict[str, Any], product_info: dict[str, Any]) -> str:
    """스레드(500자 제한) 진짜 요즘 구어체·짧은 공감형 폴백."""
    sel = strategy["selection"]
    topic = sel["chosen_topic"]

    text = (
        f"솔직히 '{topic}' 고민할 때\n"
        "좋다는 크림만 계속 쟁이다가 화장대만 터져나간 사람 나뿐인가요.\n\n"
        "결국 바르는 개수가 아니라 씻고 나온 직후 30초가 전부였음.\n"
        "어제부터 순서만 바꿨는데 아침 피부결이 확실히 다르네요."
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
