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
import urllib.error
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


def select_product_asset(
    topic: str,
    seed: str,
    date_str: str,
    preferred_category: str | None = None,
) -> dict[str, Any]:
    """오늘의 로테이션 카테고리 및 주제에 맞는 실제 넥스젠 제품 사진을 자동 선택합니다."""
    combined = f"{topic} {seed}".lower()
    matched_category = preferred_category or "세럼"
    if not preferred_category:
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

    # 같은 카테고리 안에서도 제품 라인(예: 엔진텐, 다이하드, 안개가인, 아미노에센스)별로 그룹화해 매일 다른 라인이 나오게 순환
    groups: dict[str, list[Path]] = {}
    for p in candidates:
        line_key = re.sub(r"\d+$", "", unicodedata.normalize("NFC", p.stem)).strip()
        groups.setdefault(line_key, []).append(p)
    group_keys = sorted(groups.keys())
    day_ord = dt.date.fromisoformat(date_str).toordinal()
    chosen_group = groups[group_keys[day_ord % len(group_keys)]]
    chosen = chosen_group[(day_ord // max(len(group_keys), 1)) % len(chosen_group)]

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

    # 3) 스포이드 병제품 (실제 병 형태인 엔진텐·다이하드만 지정; 아미노에센스는 정사각 박스!)
    if any(k in name for k in ("엔진텐", "다이하드", "병")):
        return (
            "EXACT same packaging shown in the 3rd reference image (if it is a small box, keep it as a compact 10x10x8cm palm-sized box; "
            "if it is a compact glass dropper bottle, keep it about 9-10cm tall)",
            "Arin holds the exact product from the 3rd reference image naturally with one hand beside her cheek/collarbone",
        )

    # 4) 1회용 멸균 미니 파우치 / 정사각 멸균 박스 (아미노에센스, 스파이더크림, 수퍼크림, 재생비비 등)
    if "파우치" in name or "오일러" in name:
        return (
            "tiny square single-use sterile cosmetic sachet pouch, about 5x5cm "
            "(small enough to pinch lightly between thumb and index finger beside the cheek)",
            "Arin pinches the tiny 5x5cm square sterile pouch delicately between her thumb and index finger beside her cheek",
        )

    if cat in ("크림", "비비크림") or "아미노" in name or "수퍼" in name or "스파이더" in name:
        return (
            "compact cube-shaped luxury skincare box (about 10x10x8cm, fits neatly in one palm) "
            "— match the EXACT box shape, color, and design shown in the 3rd reference image strictly; "
            "NEVER turn this box into a glass bottle or dropper bottle",
            "Arin holds the exact compact palm-sized box from the 3rd reference image gently near her collarbone with one hand",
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


VOICE_GUIDE_FILE = PROJECT_ROOT / "assets" / "model" / "ARIN_VOICE.md"
PRODUCTS_KB_FILE = PROJECT_ROOT / "assets" / "products" / "PRODUCTS_KB.md"
CONTENT_BANK_FILE = PROJECT_ROOT / "assets" / "content_bank_300.json"
USED_BANK_IDS_FILE = PROJECT_ROOT / "daily_runs" / "used_bank_ids.json"

# 유입(TOFU 100) : 설득(MOFU 100) : 전환(BOFU 100) = 1 : 1 : 1 로테이션 (300일 중복 0회)
FUNNEL_ROTATION = ("TOFU", "MOFU", "BOFU")


def load_used_bank_ids(path: Path = USED_BANK_IDS_FILE) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("used", []) if isinstance(data, dict) else []
    except Exception:
        return []


def record_used_bank_id(
    date_str: str,
    item: dict[str, Any],
    path: Path = USED_BANK_IDS_FILE,
) -> None:
    """이미 발행·생성한 질문 ID를 누적 기록해 300일간 중복을 방지합니다."""
    records = load_used_bank_ids(path)
    qid = item.get("id")
    if not qid:
        return
    # 같은 날짜 재실행 시 중복 append 방지
    records = [r for r in records if not (r.get("date") == date_str and r.get("id") == qid)]
    records.append(
        {
            "date": date_str,
            "id": qid,
            "funnel": item.get("funnel"),
            "question": item.get("question"),
            "source_url": item.get("source_url"),
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"total_used": len(records), "used": records}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def select_daily_content_bank_item(
    date_str: str,
    product_info: dict[str, Any],
    used_ids_override: set[str] | None = None,
) -> dict[str, Any] | None:
    """300개 질문 콘텐츠 뱅크에서 1:1:1 퍼널과 미사용 ID 이력을 기준으로 비중복 질문 1개를 선택합니다."""
    if not CONTENT_BANK_FILE.is_file():
        return None
    try:
        data = json.loads(CONTENT_BANK_FILE.read_text(encoding="utf-8"))
        items = data.get("items") or []
    except Exception:
        return None
    if not items:
        return None

    try:
        day_ord = dt.date.fromisoformat(date_str).toordinal()
    except Exception:
        day_ord = dt.date.today().toordinal()

    target_funnel = FUNNEL_ROTATION[day_ord % len(FUNNEL_ROTATION)]
    funnel_items = [it for it in items if it.get("funnel") == target_funnel]
    if not funnel_items:
        funnel_items = items

    # 이미 발행/사용된 질문 ID는 완전히 제외 (해당 퍼널 100개를 모두 소진했을 때만 새 사이클 시작)
    if used_ids_override is not None:
        used_ids = used_ids_override
    else:
        used_ids = {
            r.get("id")
            for r in load_used_bank_ids()
            if r.get("id") and r.get("date") != date_str
        }
    available = [it for it in funnel_items if it.get("id") not in used_ids]
    if not available:
        available = funnel_items

    # 오늘 제품/카테고리와 연관된 미사용 질문을 우선 선택
    cat = unicodedata.normalize("NFC", str(product_info.get("category") or ""))
    pname = unicodedata.normalize("NFC", str(product_info.get("product_name") or "")).lower()
    hints = [cat]
    if "안개가인" in pname or "미스트" in pname:
        hints += ["안개가인", "미스트", "거미독", "전갈독", "보툴레닌"]
    elif "스파이더" in pname or "거미" in pname:
        hints += ["거미줄", "스파이더", "탄력", "콜라겐", "크림"]
    elif "엔진텐" in pname or "egf" in pname:
        hints += ["EGF", "성장인자", "1ppm", "삶은 달걀", "세럼"]
    elif "아미노" in pname:
        hints += ["아미노산", "인공세포액", "분자화장품", "pH"]
    elif "비비" in pname or "bb" in pname:
        hints += ["무방부제", "멸균", "식물추출물", "피부 장벽", "민감"]
    elif "마스크" in pname or "방패" in pname:
        hints += ["장벽", "진정", "보습", "흡수", "500달톤", "팽윤법"]

    def _relevance(item: dict[str, Any]) -> int:
        blob = f"{item.get('category', '')} {item.get('question', '')} {item.get('answer', '')} {item.get('hook_point', '')}".lower()
        return sum(1 for h in hints if h and h.lower() in blob)

    ordered = sorted(available, key=lambda it: (-_relevance(it), it.get("id", "")))
    return ordered[0]


def _read_optional_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    except Exception:
        return ""


def _friendly_product_label(product_info: dict[str, Any]) -> str:
    raw = unicodedata.normalize("NFC", str(product_info.get("product_name") or ""))
    raw = re.sub(r"\d+$", "", raw).replace("_", " ").strip()
    return raw or str(product_info.get("category") or "넥스젠 스킨케어")


def generate_viral_copy_with_gemini(
    strategy: dict[str, Any],
    product_info: dict[str, Any],
    tags: list[str],
    extra_instruction: str = "",
    bank_item: dict[str, Any] | None = None,
) -> tuple[str, str, str] | None:
    """Gemini로 아린이 1인칭 데일리 리뷰(인스타 캡션 + 스레드 본문)를 매일 새로 생성합니다."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    sel = strategy["selection"]
    topic = sel["chosen_topic"]
    candidates = [c["term"] for c in sel.get("top_candidates", [])[:5]]
    product_cat = product_info.get("category") or "스킨케어"
    product_label = _friendly_product_label(product_info)
    short_tags = " ".join(tags[:3])

    voice_guide = _read_optional_text(VOICE_GUIDE_FILE)
    products_kb = _read_optional_text(PRODUCTS_KB_FILE)
    extra_block = f"\n[사용자 추가 수정 요청]\n{extra_instruction}\n" if extra_instruction else ""
    bank_block = ""
    if bank_item:
        bank_block = (
            f"\n[오늘의 300선 콘텐츠 뱅크 소재 ({bank_item.get('id')} · {bank_item.get('funnel_label')})]\n"
            f"- 일반인 궁금증 질문: {bank_item.get('question')}\n"
            f"- 검증된 핵심 팩트: {bank_item.get('answer')}\n"
            f"- 후킹/반전 포인트: {bank_item.get('hook_point')}\n"
            f"- 확인 가능한 출처: {bank_item.get('source')} ({bank_item.get('source_url')})\n"
            "※ 위 검증된 팩트와 출처를 중심으로 일반인이 쉽게 이해할 수 있는 뷰티 큐레이터·에디터 톤으로 풀어내라.\n"
        )

    system_prompt = f"""너는 넥스젠화장품의 공식 AI 뷰티 큐레이터이자 스킨케어 에디터 '아린(Arin)'이다.
어려운 바이오·피부과학 정보와 넥스젠화장품의 검증된 제품 스펙을 일반인이 10초 만에 이해하고 저장하고 싶게 풀어주는 인스타그램 피드를 작성해라.

[아린 보이스 & 신뢰 원칙]
{voice_guide}

[절대 금지 — 브랜드 신뢰 & 화장품 표시·광고 준수]
- AI 가상 모델이 실제로 제품을 사용해 본 것처럼 꾸미는 **가상 체험담·허위 사용 후기 절대 금지**!
  (예: "내가 직접 2주 써봤는데", "어제 밤에 발랐더니 아침에 피부가", "오후 3시에 거울 보고 놀랐다", "내 화장대 필수템" 같은 1인칭 가상 체험 표현 사용 금지)
- 대신 **검증된 성분 원리, 특허·임상 수치, 제품 설계 특징, 사용 가이드**를 친근하고 세련된 큐레이터 톤("~알고 계셨나요?", "핵심만 정리해 드릴게요", "이런 피부 고민이라면 체크해 보세요")으로 전달해라.

[넥스젠화장품 실제 제품 정보]
{products_kb}

[오늘의 포스팅 조건]
- 오늘 트렌드 키워드: {topic} (연관 키워드: {', '.join(candidates)})
- 오늘 소개할 실제 제품: {product_cat} / {product_label}
- 인스타그램 마지막 줄에 넣을 해시태그 (3~4개): {short_tags}
{bank_block}{extra_block}
[반드시 지켜야 할 작성 기준 — 2026 인스타그램 가독성 & 트렌드]
1. 인스타그램 캡션(240~380자, 모바일 초가독성 줄바꿈 필수):
   - 첫 줄 훅(24자 이내): "더 보기" 전에 스크롤을 멈추는 강력한 팩트·반전 1줄 훅 + 바로 빈 줄(\n\n). (밋밋한 날씨 인사·가상 체험담 절대 금지!)
   - **짧은 호흡 줄바꿈**: 한 줄 18~26자 내외로 짧게 끊고, **2줄마다 반드시 빈 줄(\n\n)**로 여백 확보! (3줄 이상 빽빽한 벽돌 문단 절대 금지!)
   - **핵심 팩트 3줄 정리**: 중간에 `✔️` 기호로 오늘의 300선 검증 팩트와 오늘 제품({product_label})의 핵심 설계 특징(무방부제 멸균, 특허 단백질 등)을 3줄로 깔끔하게 요약 (총 이모지 2~3개로 절제).
   - 마지막: 팔로워가 1초 만에 댓글·저장하고 싶어지는 가벼운 질문 1줄 + 빈 줄(\n\n) + 정예 해시태그 3~4개({short_tags}).
2. 스레드(Threads) 본문(180~320자, 해시태그 0개, 이모지 0~1개):
   - 인스타 글 복붙 절대 금지!
   - **무조건 친근한 반말체**(~지?, ~거든, ~더라, ~잖아, ~해봐, ~야) 사용! 해요체 절대 금지!
   - **짧은 줄바꿈**: 한 줄 15~22자 내외로 호흡을 짧게 끊고, 2~3줄마다 빈 줄(\n\n)로 여백 확보.
   - 4단계 구조: (1) 첫 줄 공감/팩폭 훅 -> (2) 내 솔직한 경험/실패 -> (3) 핵심 포인트 따옴표(" ") 강조 -> (4) 답글을 부르는 가벼운 질문 또는 A/B 선택!

반드시 마크다운 없이 아래 순수 JSON만 반환해라:
{{"instagram_caption": "...", "threads_text": "..."}}"""

    for model in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash-lite"):
        gen_cfg: dict[str, Any] = {
            "temperature": 0.9,
            "responseMimeType": "application/json",
        }

        payload = {
            "contents": [{"parts": [{"text": system_prompt}]}],
            "generationConfig": gen_cfg,
        }
        body = json.dumps(payload).encode("utf-8")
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
            match = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if match:
                raw_text = match.group(0)
            parsed = json.loads(raw_text)
            ig = str(parsed.get("instagram_caption", "")).strip()
            th = str(parsed.get("threads_text", "")).strip()[:490]
            if ig and th:
                print(f"[아린 AI 카피] {model} 1인칭 데일리 리뷰 생성 완료")
                return ig, th, model
        except urllib.error.HTTPError as exc:
            err_detail = exc.read().decode("utf-8", errors="replace")[:300]
            print(f"[아린 AI 카피] {model} HTTP {exc.code}: {err_detail}")
        except Exception as exc:
            print(f"[아린 AI 카피] {model} 실패: {exc}")
    return None


def build_caption(strategy: dict[str, Any], product_info: dict[str, Any] | None = None) -> tuple[str, list[str]]:
    sel = strategy["selection"]
    topic = sel["chosen_topic"]
    seed = sel["seed"]
    tags = _make_clean_hashtags(topic, seed)[:3]
    label = _friendly_product_label(product_info or {})

    caption = (
        f"“피부 왜 이렇게 좋아졌어?” 겨울마다 화장 뜨던 내가 요즘 제일 많이 듣는 말 ✨\n\n"
        f"솔직히 {topic} 때문에 좋다는 거 다 써봤는데, 오후 3시만 되면 사막처럼 당기는 건 똑같더라고요.\n"
        f"근데 {label}으로 바꾸고 나서는 겉만 번들거리는 게 아니라 속광이 쫀쫀하게 잡히는 느낌 💧\n\n"
        "📌 내가 제일 효과 본 루틴\n"
        "• 세안 직후 물기 닦자마자 첫 단계로 바로 얹기\n"
        "• 오후에 건조할 땐 수정 화장 전에 한 번만 톡톡\n\n"
        "다들 요즘 같은 히터 바람 속에서 오후까지 안 뜨는 최애 템 있으세요? 👀\n\n"
        + " ".join(tags)
    )
    return caption, tags


def build_threads_post(strategy: dict[str, Any], product_info: dict[str, Any]) -> str:
    """한국 스레드 바이럴 공식 기반 친근한 반말체·짧은 줄바꿈·답글 유도형 폴백."""
    label = _friendly_product_label(product_info)

    text = (
        "겨울에 건조하다고 미스트만\n"
        "계속 뿌리다 더 당긴 적 많지?\n\n"
        "나도 예전엔 오후 3시마다\n"
        "화장 다 떠서 진짜 현타 왔거든.\n\n"
        f"알고 보니 물만 뿌리는 게 아니라\n"
        f"\"{label}\"처럼 수분막을 잡아줘야\n"
        "속당김이 안 올라오더라.\n\n"
        "너네는 오후에 얼굴 당길 때\n"
        "미스트 뿌려, 아니면 그냥 버텨?"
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
    product_info = select_product_asset(
        sel["chosen_topic"],
        sel["seed"],
        strategy["date"],
        preferred_category=sel.get("target_category"),
    )
    prompt = build_image_prompt(strategy, product_info)
    fallback_caption, tags = build_caption(strategy, product_info)
    fallback_threads = build_threads_post(strategy, product_info)

    bank_item = select_daily_content_bank_item(strategy["date"], product_info)
    if bank_item:
        record_used_bank_id(strategy["date"], bank_item)
    ai_triple = generate_viral_copy_with_gemini(
        strategy, product_info, tags, bank_item=bank_item
    )
    if ai_triple:
        caption, threads_text, copy_source = ai_triple
    else:
        caption, threads_text, copy_source = fallback_caption, fallback_threads, "fallback"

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
        "copy_source": copy_source,
        "content_bank_item": bank_item,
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
