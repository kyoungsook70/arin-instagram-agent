#!/usr/bin/env python3
"""
인스타그램 3장 4:5(1080x1350) 뷰티 캐러셀 빌더 (carousel_builder.py).
  - Slide 1: 아린 × 넥스젠 화보 + 하단 소프트 그라데이션 + 1초 스크롤 스톱 훅 + '밀어서 보기 →'
  - Slide 2: 100% 실제 넥스젠화장품 원본 제품 컷(왜곡 0%) + 제품명·핵심 포인트 에디토리얼 카드
  - Slide 3: 저장을 부르는 '아린의 데일리 루틴 3단계' 요약 카드
"""

from __future__ import annotations

import re
import textwrap
import unicodedata
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350

FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
]

FONT_CANDIDATES_REG = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
]

PRODUCT_HIGHLIGHTS = {
    "안개가인": ("THE MiST 안개가인", "물 미스트가 아닌 뿌리는 세럼 타입", "히터 바람에도 겉돌지 않고 쫀쫀하게 밀착되는 수분광"),
    "엔진텐": ("EGF 수분세럼 엔진텐", "EGF 고기능성 수분·탄력 집중 세럼", "세안 직후 첫 단계에 얇게 깔아 속당김 없이 매끈한 결"),
    "아미노에센스": ("아미노산 영양세럼", "피부 구성 성분 아미노산 데일리 케어", "무겁지 않게 윤기와 생기를 채워주는 산뜻한 영양감"),
    "다이하드": ("펩타이드 세럼 다이하드", "탄력과 피부결을 잡아주는 집중 세럼", "밤사이 무너진 피부 컨디션을 탄탄하게 정돈"),
    "스파이더크림": ("무방부제 멸균 스파이더크림", "방부제 0% · 1회용 멸균 파우치 포장", "예민하고 장벽이 약해진 날 매번 새 제품처럼 위생적으로"),
    "수퍼크림": ("고성능 안티에이징 수퍼크림", "1회용 멸균 포장의 깊은 보습·탄력 케어", "겨울철 건조함과 탄력 고민을 한 번에 감싸주는 쫀쫀함"),
    "방패": ("수분진정 방패마스크팩", "찬 바람·열감 진정 집중 수분 마스크", "15분 얹어두면 차분하게 가라앉고 촉촉하게 차오르는 피부"),
    "비비": ("무방부제 멸균 재생비비", "피부 부담 줄인 맑고 자연스러운 톤 정돈", "두껍게 덮지 않고 원래 좋은 피부결처럼 가벼운 밀착"),
}


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES_REG
    for path in candidates:
        p = Path(path)
        if p.is_file():
            try:
                idx = 6 if (bold and "AppleSDGothicNeo" in path) else (2 if "AppleSDGothicNeo" in path else 0)
                return ImageFont.truetype(str(p), size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(str(p), size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def _wrap_ko(text: str, width: int) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    return textwrap.wrap(clean, width=width) or [clean]


def _get_product_copy(product_name: str, category: str) -> tuple[str, str, str]:
    norm = unicodedata.normalize("NFC", product_name or "")
    for key, triple in PRODUCT_HIGHLIGHTS.items():
        if key in norm:
            return triple
    clean = re.sub(r"\d+$", "", norm).replace("_", " ").strip() or f"넥스젠 {category}"
    return (clean, "무방부제·고기능성 바이오 스킨케어", "건조한 계절에도 편안하게 유지되는 맑은 피부 컨디션")


def _extract_cover_hook(caption: str, topic: str) -> str:
    first_line = (caption.strip().splitlines() or [topic])[0].strip()
    # 이모지 제거(폰트 깨짐 방지) 후 28자 안팎으로 깔끔하게
    clean = re.sub(r"[^\w\s가-힣.,?!'\"·~%()\-]", "", first_line).strip()
    if len(clean) > 38:
        clean = clean[:37].rstrip() + "…"
    return clean or f"요즘 가장 많이 찾는 {topic}"


def make_slide_1_cover(hero_image: Path, hook_text: str, product_title: str, out_path: Path) -> Path:
    im = Image.open(hero_image).convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)

    # 하단 고급 다크 그라데이션 오버레이
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    grad_start = int(H * 0.56)
    for y in range(grad_start, H):
        ratio = (y - grad_start) / (H - grad_start)
        alpha = int(205 * (ratio ** 1.35))
        draw_ov.line([(0, y), (W, y)], fill=(18, 15, 13, alpha))

    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(im)

    font_tag = _load_font(28, bold=True)
    font_hook = _load_font(48, bold=True)
    font_sub = _load_font(28, bold=False)

    # 상단 미니 배지
    badge_text = "ARIN'S DAILY PICK"
    draw.rounded_rectangle([(60, 56), (370, 108)], radius=26, fill=(255, 255, 255))
    draw.text((84, 67), badge_text, font=font_tag, fill=(38, 32, 26))

    # 하단 훅 텍스트 (문장이 중간에 잘리지 않도록 최대 3줄까지 자연스럽게 배치)
    lines = _wrap_ko(hook_text, width=19)[:3]
    y_cursor = H - (140 + len(lines) * 66)
    for line in lines:
        draw.text((64, y_cursor), line, font=font_hook, fill=(255, 255, 255))
        y_cursor += 66

    draw.text((64, H - 102), f"{product_title}  |  밀어서 보기 →", font=font_sub, fill=(238, 228, 214))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, "JPEG", quality=94)
    return out_path


def make_slide_2_product(product_image: Path | None, product_title: str, subtitle: str, detail: str, out_path: Path) -> Path:
    bg = Image.new("RGB", (W, H), (247, 243, 237))
    draw = ImageDraw.Draw(bg)

    font_kicker = _load_font(26, bold=True)
    font_title = _load_font(50, bold=True)
    font_sub = _load_font(32, bold=True)
    font_body = _load_font(30, bold=False)

    # 상단 라벨
    draw.text((72, 72), "02  TODAY'S REAL ITEM", font=font_kicker, fill=(145, 118, 84))
    draw.line([(72, 118), (W - 72, 118)], fill=(224, 215, 202), width=2)

    # 중앙 화이트 카드 + 실제 원본 제품 사진 (왜곡 0%)
    card_box = (72, 160, W - 72, 870)
    draw.rounded_rectangle(card_box, radius=32, fill=(255, 255, 255), outline=(232, 224, 212), width=2)

    if product_image and product_image.is_file():
        prod = Image.open(product_image)
        if prod.mode in ("RGBA", "LA", "P"):
            white = Image.new("RGB", prod.size, (255, 255, 255))
            if prod.mode == "P":
                prod = prod.convert("RGBA")
            white.paste(prod, mask=prod.split()[-1] if "A" in prod.mode else None)
            prod = white
        else:
            prod = prod.convert("RGB")
        max_w, max_h = (W - 220), 630
        prod.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        px = (W - prod.width) // 2
        py = 160 + (710 - prod.height) // 2
        bg.paste(prod, (px, py))

    # 하단 제품 설명
    draw.text((76, 922), product_title, font=font_title, fill=(32, 27, 22))
    draw.text((76, 998), subtitle, font=font_sub, fill=(134, 102, 64))
    y = 1068
    for line in _wrap_ko(detail, width=26)[:3]:
        draw.text((76, y), line, font=font_body, fill=(74, 68, 62))
        y += 46

    draw.text((76, H - 86), "NEXGEN COSMETICS", font=font_kicker, fill=(160, 146, 128))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out_path, "JPEG", quality=94)
    return out_path


def make_slide_3_routine(topic: str, product_title: str, out_path: Path) -> Path:
    bg = Image.new("RGB", (W, H), (29, 25, 22))
    draw = ImageDraw.Draw(bg)

    font_kicker = _load_font(26, bold=True)
    font_h1 = _load_font(52, bold=True)
    font_step_num = _load_font(28, bold=True)
    font_step_title = _load_font(36, bold=True)
    font_step_desc = _load_font(28, bold=False)

    draw.text((76, 84), "03  SAVE THIS ROUTINE", font=font_kicker, fill=(214, 185, 140))
    draw.text((76, 142), f"아린의 {topic} 루틴", font=font_h1, fill=(255, 255, 255))
    draw.line([(76, 232), (W - 76, 232)], fill=(70, 62, 54), width=2)

    steps = [
        ("STEP 01", "세안 직후 30초 수분 타이밍", "수건으로 물기만 가볍게 누른 뒤 바로 첫 단계 시작"),
        ("STEP 02", f"{product_title} 얇게 레이어링", "한 번에 두껍게 덮지 않고 필요한 부위에 톡톡 밀착"),
        ("STEP 03", "오후 3시 건조할 때 가볍게 보충", "히터 바람에 들뜨기 전 수분막을 살짝 채워 마무리"),
    ]

    y = 290
    for num, title, desc in steps:
        draw.rounded_rectangle([(72, y), (W - 72, y + 250)], radius=28, fill=(43, 38, 33), outline=(74, 65, 56), width=2)
        draw.text((112, y + 36), num, font=font_step_num, fill=(214, 185, 140))
        draw.text((112, y + 84), title, font=font_step_title, fill=(255, 255, 255))
        dy = y + 148
        for line in _wrap_ko(desc, width=28)[:2]:
            draw.text((112, dy), line, font=font_step_desc, fill=(210, 202, 192))
            dy += 40
        y += 286

    draw.text((76, H - 92), "저장해 두고 오늘 저녁 바로 써먹어 보세요  |  NEXGEN COSMETICS", font=font_kicker, fill=(180, 165, 145))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out_path, "JPEG", quality=94)
    return out_path


def build_carousel_slides(
    run_dir: Path,
    hero_image: Path,
    pkg: dict[str, Any],
    topic: str,
) -> list[Path]:
    product_info = pkg.get("product_asset") or {}
    prod_file = Path(product_info["product_file"]) if product_info.get("product_file") else None
    prod_name = str(product_info.get("product_name") or "")
    prod_cat = str(product_info.get("category") or "스킨케어")

    product_title, subtitle, detail = _get_product_copy(prod_name, prod_cat)
    hook_text = _extract_cover_hook(pkg.get("caption", ""), topic)

    slides_dir = run_dir / "carousel"
    s1 = make_slide_1_cover(hero_image, hook_text, product_title, slides_dir / "01_cover.jpg")
    s2 = make_slide_2_product(prod_file, product_title, subtitle, detail, slides_dir / "02_product.jpg")
    s3 = make_slide_3_routine(topic, product_title, slides_dir / "03_routine.jpg")
    print(f"[캐러셀] 3장 생성 완료 -> {slides_dir}")
    return [s1, s2, s3]
