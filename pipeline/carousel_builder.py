#!/usr/bin/env python3
"""
Vogue / Allure 매거진급 HTML/CSS -> Headless Chrome 인스타그램 4장 캐러셀 빌더 (carousel_builder.py).
- 단순한 Pillow 네모 박스 대신 실제 웹 타이포그래피(Noto Serif KR + Pretendard/Noto Sans KR),
  글래스모피즘(backdrop-filter), 매거진 헤어라인 그리드, 4가지 데일리 컬러 테마 로테이션을 적용합니다.
- 4장 구성 (1080x1350, 4:5):
  01_cover.jpg      : 아린 화보 + 매거진 마스트헤드 + 스크롤 스톱 대형 훅 카피 + 스와이프 큐
  02_editorial.jpg  : AI로 새로 생성한 하이퍼-센서리 럭셔리 제품 화보(원본 누끼 금지!) + 글래스 포인트 카드
  03_compare.jpg    : 저장·공유 폭발하는 '❌ 흔한 실수 vs ✅ 진짜 기준' 매거진 비교 스프레드
  04_closing.jpg    : 체크리스트 요약 + 저장/DM 공유 CTA + @withnexgen 엔딩 카드
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

W, H = 1080, 1350
REFS_DIR = Path(__file__).resolve().parents[1] / "assets" / "carousel_refs"

THEMES = [
    {
        "id": "warm_editorial",
        "name": "Warm Minimalist",
        "bg": "#F6F2EB",
        "surface": "#FFFFFF",
        "ink": "#1E1915",
        "muted": "#6E655B",
        "accent": "#A6824C",
        "accent_soft": "#EDE4D5",
        "line": "#DDD3C4",
        "dark_bg": "#1A1613",
        "dark_ink": "#F8F5F0",
    },
    {
        "id": "apothecary_sage",
        "name": "Apothecary Sage",
        "bg": "#F3F5F0",
        "surface": "#FFFFFF",
        "ink": "#1D241E",
        "muted": "#5E6B60",
        "accent": "#5A7058",
        "accent_soft": "#E2E9E0",
        "line": "#CFD8CC",
        "dark_bg": "#1B231C",
        "dark_ink": "#F4F6F2",
    },
    {
        "id": "dusty_rose",
        "name": "Dusty Rose Editorial",
        "bg": "#FAF4F3",
        "surface": "#FFFFFF",
        "ink": "#261E20",
        "muted": "#756569",
        "accent": "#AD6E72",
        "accent_soft": "#F1E1E2",
        "line": "#E5D3D4",
        "dark_bg": "#241B1D",
        "dark_ink": "#FAF4F3",
    },
    {
        "id": "vogue_noir",
        "name": "Vogue Noir",
        "bg": "#151312",
        "surface": "#211E1C",
        "ink": "#F7F4EF",
        "muted": "#ABA298",
        "accent": "#CFAF7E",
        "accent_soft": "#2E2924",
        "line": "#38322C",
        "dark_bg": "#0F0E0D",
        "dark_ink": "#F7F4EF",
    },
]

PRODUCT_HIGHLIGHTS = {
    "안개가인": (
        "THE MiST 안개가인",
        "물 미스트가 아닌 뿌리는 세럼",
        "정제수 미스트처럼 10분 뒤 더 당기지 않고, 세럼 입자가 쫀쫀한 속광막을 채워줘요.",
    ),
    "엔진텐": (
        "EGF 수분세럼 엔진텐",
        "EGF 고기능성 수분·탄력 세럼",
        "세안 직후 첫 단계에 얇게 깔아주면 속당김 없이 결이 매끈하게 정리돼요.",
    ),
    "아미노에센스": (
        "아미노산 영양세럼",
        "피부 구성 성분 아미노산 케어",
        "푸석해 보이기 쉬운 계절, 무겁지 않게 윤기와 생기를 채워주는 데일리 영양 세럼이에요.",
    ),
    "다이하드": (
        "펩타이드 세럼 다이하드",
        "탄력·피부결 집중 펩타이드",
        "밤사이 무너진 피부 컨디션을 탄탄하게 잡아주는 집중 케어 세럼이에요.",
    ),
    "스파이더크림": (
        "무방부제 멸균 스파이더크림",
        "방부제 0% · 1회용 멸균 포장",
        "매번 새 제품처럼 위생적으로, 예민하고 장벽이 약해진 날 안심하고 바르기 좋아요.",
    ),
    "수퍼크림": (
        "안티에이징 수퍼크림",
        "1회용 멸균 고영양 탄력 크림",
        "깊은 겨울 건조함과 탄력 고민을 쫀쫀하게 감싸주는 고기능성 크림이에요.",
    ),
    "방패": (
        "수분진정 방패마스크팩",
        "찬 바람·열감 진정 수분 마스크",
        "피부가 달아오른 저녁 15분만 얹어두면 차분하게 가라앉고 촉촉하게 차올라요.",
    ),
    "비비": (
        "무방부제 멸균 재생비비",
        "맑고 가벼운 피부결 톤 정돈",
        "두껍게 덮지 않고 원래 좋은 피부처럼 자연스럽게 밀착되는 데일리 비비예요.",
    ),
}


def find_chrome_binary() -> str | None:
    env_bin = os.getenv("CHROME_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    candidates = [
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    # ELDO 내장 Chrome for Testing 폴백
    eldo_engine = Path.home() / ".connect-ai" / "browser" / "engine"
    if eldo_engine.is_dir():
        for match in eldo_engine.rglob("Google Chrome for Testing"):
            if match.is_file():
                candidates.append(str(match))
                break
    for c in candidates:
        if c and Path(c).is_file():
            return c
    return None


def _img_to_data_uri(img_path: Path | None) -> str:
    if not img_path or not img_path.is_file():
        return ""
    mime = mimetypes.guess_type(str(img_path))[0] or "image/jpeg"
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _get_product_copy(product_name: str, category: str) -> tuple[str, str, str]:
    norm = unicodedata.normalize("NFC", product_name or "")
    for key, triple in PRODUCT_HIGHLIGHTS.items():
        if key in norm:
            return triple
    clean = re.sub(r"\d+$", "", norm).replace("_", " ").strip() or f"넥스젠 {category}"
    return (clean, "무방부제·고기능성 바이오 스킨케어", "건조한 계절에도 편안하게 유지되는 맑은 피부 컨디션이에요.")


def _extract_cover_hook(caption: str, topic: str) -> str:
    first_line = (caption.strip().splitlines() or [topic])[0].strip()
    clean = re.sub(r"[^\w\s가-힣.,?!'\"“”·~%()\-]", "", first_line).strip()
    if len(clean) > 58:
        clean = clean[:57].rstrip() + "…"
    return clean or f"요즘 가장 많이 찾는 {topic}"


def _base_css(theme: dict[str, str]) -> str:
    return f"""
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;700;900&family=Noto+Serif+KR:wght@500;700;900&family=Playfair+Display:ital,wght@0,500;0,700;1,500&display=swap');
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {W}px; height: {H}px; overflow: hidden;
      font-family: 'Noto Sans KR', 'Apple SD Gothic Neo', sans-serif;
      background: {theme['bg']}; color: {theme['ink']};
      -webkit-font-smoothing: antialiased;
    }}
    .serif {{ font-family: 'Playfair Display', 'Noto Serif KR', serif; }}
    .ko-serif {{ font-family: 'Noto Serif KR', serif; }}
    """


def _render_html_to_jpg(chrome_bin: str, html_str: str, out_jpg: Path) -> Path:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = out_jpg.with_suffix(".html")
    tmp_png = out_jpg.with_suffix(".png")
    tmp_html.write_text(html_str, encoding="utf-8")

    cmd = [
        chrome_bin,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--hide-scrollbars",
        f"--window-size={W},{H}",
        "--force-device-scale-factor=1",
        f"--screenshot={tmp_png}",
        f"file://{tmp_html.resolve()}",
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=45)

    from PIL import Image

    im = Image.open(tmp_png).convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    im.save(out_jpg, "JPEG", quality=94)
    tmp_png.unlink(missing_ok=True)
    tmp_html.unlink(missing_ok=True)
    return out_jpg


def build_slide_1_html(theme: dict[str, str], hero_uri: str, hook: str, product_title: str, vol_num: str) -> str:
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
    {_base_css(theme)}
    .wrap {{ position:relative; width:100%; height:100%; background:#141210; }}
    .bg-img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }}
    .top-grad {{ position:absolute; top:0; left:0; right:0; height:260px; background:linear-gradient(to bottom, rgba(16,13,11,0.52), rgba(16,13,11,0)); }}
    .bot-grad {{ position:absolute; bottom:0; left:0; right:0; height:640px; background:linear-gradient(to top, rgba(14,12,10,0.88) 0%, rgba(14,12,10,0.48) 55%, rgba(14,12,10,0) 100%); }}
    .masthead {{
      position:absolute; top:48px; left:58px; right:58px;
      display:flex; justify-content:space-between; align-items:center;
      color:rgba(255,255,255,0.92); font-size:22px; letter-spacing:0.18em; font-weight:500;
      border-bottom:1px solid rgba(255,255,255,0.28); padding-bottom:18px;
    }}
    .bottom {{ position:absolute; left:58px; right:58px; bottom:56px; color:#fff; }}
    .pill {{
      display:inline-block; padding:10px 22px; border-radius:999px;
      background:rgba(255,255,255,0.16); backdrop-filter:blur(14px);
      border:1px solid rgba(255,255,255,0.34);
      font-size:22px; font-weight:500; letter-spacing:0.06em; margin-bottom:26px;
    }}
    .hook {{
      font-size:56px; line-height:1.28; font-weight:800; letter-spacing:-0.025em;
      text-shadow:0 6px 24px rgba(0,0,0,0.35); margin-bottom:34px; word-break:keep-all;
    }}
    .foot {{
      display:flex; justify-content:space-between; align-items:center;
      border-top:1px solid rgba(255,255,255,0.25); padding-top:22px;
      font-size:24px; color:rgba(255,255,255,0.88);
    }}
    .swipe {{ font-weight:700; letter-spacing:0.08em; }}
    </style></head><body>
      <div class="wrap">
        <img class="bg-img" src="{hero_uri}" />
        <div class="top-grad"></div>
        <div class="bot-grad"></div>
        <div class="masthead">
          <span class="serif">ARIN BEAUTY EDIT</span>
          <span>VOL. {html.escape(vol_num)} &nbsp;//&nbsp; 01 / 04</span>
        </div>
        <div class="bottom">
          <div class="pill">REAL DAILY PICK · {html.escape(product_title)}</div>
          <div class="hook">{html.escape(hook)}</div>
          <div class="foot">
            <span class="serif" style="letter-spacing:0.14em;">NEXGEN COSMETICS</span>
            <span class="swipe">SWIPE TO READ →</span>
          </div>
        </div>
      </div>
    </body></html>"""


def build_slide_2_html(theme: dict[str, str], editorial_uri: str, product_title: str, subtitle: str, detail: str) -> str:
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
    {_base_css(theme)}
    .wrap {{
      position:relative; width:100%; height:100%;
      background:linear-gradient(165deg, {theme['bg']} 0%, {theme['surface']} 100%);
      padding:48px 58px 52px; display:flex; flex-direction:column; justify-content:space-between;
    }}
    .masthead {{
      display:flex; justify-content:space-between; align-items:center;
      color:{theme['muted']}; font-size:22px; letter-spacing:0.18em;
      border-bottom:1.5px solid {theme['line']}; padding-bottom:18px;
    }}
    .photo-frame {{
      position:relative; width:100%; height:700px; margin:28px 0;
      border-radius:30px; overflow:hidden; background:#FFFFFF;
      border:1.5px solid {theme['line']};
      box-shadow:0 24px 54px rgba(24,20,16,0.10);
      display:flex; align-items:center; justify-content:center;
    }}
    .photo-frame img {{
      width:100%; height:100%; object-fit:cover; object-position:center;
    }}
    .photo-tag {{
      position:absolute; top:24px; left:24px;
      background:rgba(22,19,17,0.72); color:#F4E6CE;
      padding:9px 20px; border-radius:999px;
      font-size:19px; font-weight:700; letter-spacing:0.12em;
    }}
    .info-card {{
      background:{theme['dark_bg']}; color:{theme['dark_ink']};
      border-radius:28px; padding:34px 40px;
    }}
    .kicker {{ font-size:20px; letter-spacing:0.18em; color:#E4C796; font-weight:700; margin-bottom:10px; }}
    .title {{ font-size:44px; font-weight:800; letter-spacing:-0.02em; margin-bottom:8px; }}
    .sub {{ font-size:26px; font-weight:600; color:#F2E4CE; margin-bottom:12px; }}
    .desc {{ font-size:25px; line-height:1.52; color:rgba(255,255,255,0.88); word-break:keep-all; }}
    </style></head><body>
      <div class="wrap">
        <div class="masthead">
          <span class="serif">REAL PRODUCT CLOSE-UP</span>
          <span>02 / 04</span>
        </div>
        <div class="photo-frame">
          <img src="{editorial_uri}" />
          <div class="photo-tag">NEXGEN OFFICIAL PRODUCT</div>
        </div>
        <div class="info-card">
          <div class="kicker">WHY THIS ONE WORKS</div>
          <div class="title">{html.escape(product_title)}</div>
          <div class="sub">{html.escape(subtitle)}</div>
          <div class="desc">{html.escape(detail)}</div>
        </div>
      </div>
    </body></html>"""


def build_slide_3_html(
    theme: dict[str, str],
    topic: str,
    product_title: str,
    bank_item: dict[str, Any] | None = None,
) -> str:
    if bank_item and bank_item.get("question") and bank_item.get("answer"):
        eyebrow = f"FACT CHECK · {bank_item.get('funnel_label') or topic}"
        q_text = str(bank_item["question"]).strip()
        a_text = str(bank_item["answer"]).strip()
        hook_pt = str(bank_item.get("hook_point") or product_title).strip()
        if len(q_text) > 54:
            q_text = q_text[:53].rstrip() + "…"
        if len(a_text) > 135:
            a_text = a_text[:134].rstrip() + "…"
        card1_badge, card1_title, card1_desc = "Q. 궁금증", "많이 물어보는 질문", q_text
        card2_badge, card2_title, card2_desc = "✓ 검증된 팩트", hook_pt[:34], a_text
        headline = "알고 쓰면 피부가 달라지는<br/>오늘의 스킨케어 팩트체크"
    else:
        eyebrow = f"SKINCARE CHECK · {topic}"
        headline = "딱 한 끗 차이가<br/>피부 컨디션을 갈라요"
        card1_badge, card1_title = "✕ 흔한 실수", "수분 날아간 뒤 무겁게 덧바르기"
        card1_desc = "세안 후 건조해진 피부에 유분만 얹으면 겉돌고 속당김이 쉽게 반복됩니다."
        card2_badge, card2_title = "✓ 큐레이터 기준", f"{product_title}으로 첫 단계 밀착"
        card2_desc = "피부 구성과 유사한 베이스를 세안 직후 얇게 밀착시켜 장벽 밸런스를 지켜주세요."

    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
    {_base_css(theme)}
    .wrap {{ width:100%; height:100%; padding:54px 62px; display:flex; flex-direction:column; justify-content:space-between; }}
    .masthead {{
      display:flex; justify-content:space-between; align-items:center;
      font-size:22px; letter-spacing:0.18em; color:{theme['muted']};
      border-bottom:1.5px solid {theme['line']}; padding-bottom:18px;
    }}
    .head {{ margin-top:34px; }}
    .eyebrow {{ font-size:23px; font-weight:700; letter-spacing:0.10em; color:{theme['accent']}; margin-bottom:14px; }}
    .h1 {{ font-size:52px; line-height:1.25; font-weight:900; letter-spacing:-0.03em; word-break:keep-all; }}
    .grid {{ display:flex; flex-direction:column; gap:26px; margin:34px 0; flex:1; justify-content:center; }}
    .card {{
      background:{theme['surface']}; border:1.5px solid {theme['line']}; border-radius:28px;
      padding:36px 40px;
    }}
    .card.good {{ border:2px solid {theme['accent']}; background:{theme['accent_soft']}; }}
    .badge {{
      display:inline-block; padding:8px 18px; border-radius:999px;
      font-size:22px; font-weight:800; margin-bottom:18px;
    }}
    .badge.bad {{ background:rgba(180,60,60,0.12); color:#A63A3A; }}
    .badge.ok {{ background:{theme['accent']}; color:#FFFFFF; }}
    .card-title {{ font-size:32px; font-weight:800; margin-bottom:14px; letter-spacing:-0.02em; word-break:keep-all; }}
    .card-desc {{ font-size:26px; line-height:1.55; color:{theme['muted']}; word-break:keep-all; }}
    .card.good .card-desc {{ color:{theme['ink']}; }}
    .foot {{
      display:flex; justify-content:space-between; align-items:center;
      border-top:1.5px solid {theme['line']}; padding-top:20px;
      font-size:22px; color:{theme['muted']}; letter-spacing:0.1em;
    }}
    </style></head><body>
      <div class="wrap">
        <div class="masthead">
          <span class="serif">BEAUTY FACT CHECK</span>
          <span>03 / 04</span>
        </div>
        <div class="head">
          <div class="eyebrow">{html.escape(eyebrow)}</div>
          <div class="h1">{headline}</div>
        </div>
        <div class="grid">
          <div class="card">
            <div class="badge bad">{html.escape(card1_badge)}</div>
            <div class="card-title">{html.escape(card1_title)}</div>
            <div class="card-desc">{html.escape(card1_desc)}</div>
          </div>
          <div class="card good">
            <div class="badge ok">{html.escape(card2_badge)}</div>
            <div class="card-title">{html.escape(card2_title)}</div>
            <div class="card-desc">{html.escape(card2_desc)}</div>
          </div>
        </div>
        <div class="foot">
          <span>@WITHNEXGEN</span>
          <span>NEXT: SAVE SUMMARY →</span>
        </div>
      </div>
    </body></html>"""


def build_slide_4_html(
    theme: dict[str, str],
    topic: str,
    product_title: str,
    bank_item: dict[str, Any] | None = None,
) -> str:
    hook_pt = str((bank_item or {}).get("hook_point") or f"{product_title} 핵심 성분 체크").strip()
    if len(hook_pt) > 34:
        hook_pt = hook_pt[:33].rstrip() + "…"
    step1 = f"오늘의 핵심 키워드: {hook_pt}"
    step2 = f"추천 케어: {product_title}으로 자극 없이 얇게 레이어링"
    step3 = "방부제·식물추출물 부담 없는 정량 스킨케어 루틴 유지"
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
    {_base_css(theme)}
    body {{ background:{theme['dark_bg']}; color:{theme['dark_ink']}; }}
    .wrap {{ width:100%; height:100%; padding:56px 64px; display:flex; flex-direction:column; justify-content:space-between; }}
    .masthead {{
      display:flex; justify-content:space-between; align-items:center;
      font-size:22px; letter-spacing:0.18em; color:rgba(255,255,255,0.62);
      border-bottom:1px solid rgba(255,255,255,0.18); padding-bottom:18px;
    }}
    .center {{ margin:auto 0; }}
    .kicker {{ font-size:23px; letter-spacing:0.2em; color:#D8BA88; font-weight:700; margin-bottom:22px; }}
    .quote {{ font-size:54px; line-height:1.34; font-weight:700; letter-spacing:-0.025em; margin-bottom:44px; word-break:keep-all; }}
    .steps {{ display:flex; flex-direction:column; gap:20px; margin-bottom:46px; }}
    .step {{
      display:flex; align-items:flex-start; gap:22px;
      padding:24px 28px; border-radius:22px;
      background:rgba(255,255,255,0.06); border:1px solid rgba(255,255,255,0.12);
      font-size:26px; line-height:1.45; word-break:keep-all;
    }}
    .num {{ color:#D8BA88; font-weight:800; font-size:26px; min-width:44px; }}
    .cta-box {{
      background:#D8BA88; color:#191512; border-radius:22px;
      padding:28px 34px; font-size:28px; font-weight:800; text-align:center;
      letter-spacing:-0.01em;
    }}
    .foot {{
      display:flex; justify-content:space-between; align-items:center;
      border-top:1px solid rgba(255,255,255,0.18); padding-top:20px;
      font-size:22px; color:rgba(255,255,255,0.65); letter-spacing:0.14em;
    }}
    </style></head><body>
      <div class="wrap">
        <div class="masthead">
          <span class="serif">SAVE &amp; SHARE</span>
          <span>04 / 04</span>
        </div>
        <div class="center">
          <div class="kicker">CURATOR'S 3-POINT MEMO</div>
          <div class="quote ko-serif">저장해 두고 체크하는<br/>오늘의 스킨케어 핵심</div>
          <div class="steps">
            <div class="step"><span class="num">01</span><span>{html.escape(step1)}</span></div>
            <div class="step"><span class="num">02</span><span>{html.escape(step2)}</span></div>
            <div class="step"><span class="num">03</span><span>{html.escape(step3)}</span></div>
          </div>
          <div class="cta-box">나중에 다시 보려면 저장 · 피부 고민 친구에게 공유해 보세요</div>
        </div>
        <div class="foot">
          <span class="serif">NEXGEN COSMETICS</span>
          <span>@WITHNEXGEN</span>
        </div>
      </div>
    </body></html>"""


def extract_theme_from_reference(day_ord: int, fallback_theme: dict[str, str]) -> dict[str, str]:
    """assets/carousel_refs/ 의 인기 뷰티 캐러셀 레퍼런스 색감·무드를 Gemini 비전으로 참고해 팔레트를 생성합니다."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not REFS_DIR.is_dir():
        return fallback_theme
    refs = sorted(p for p in REFS_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
    if not refs:
        return fallback_theme

    chosen = refs[day_ord % len(refs)]
    mime = mimetypes.guess_type(str(chosen))[0] or "image/jpeg"
    b64 = base64.b64encode(chosen.read_bytes()).decode("ascii")

    prompt = (
        "Analyze ONLY the visual design mood and color palette of this high-performing Korean beauty Instagram carousel reference "
        "(do NOT copy any text or brand). Return a harmonious luxury skincare editorial color palette JSON with these exact hex keys: "
        "bg (soft light editorial background), surface (clean card background), ink (high-contrast dark text), "
        "muted (secondary text), accent (signature highlight color inspired by the reference), "
        "accent_soft (very soft tint of accent), line (subtle hairline border), dark_bg (rich dark closing slide background), "
        "dark_ink (crisp light text on dark_bg). Return pure JSON only."
    )
    payload = {
        "contents": [{"parts": [{"inline_data": {"mime_type": mime, "data": b64}}, {"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={urllib.parse.quote(api_key)}"
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0]["content"]["parts"]
            raw = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip()
            parsed = json.loads(raw)
            hex_re = re.compile(r"^#[0-9A-Fa-f]{6}$")
            merged = dict(fallback_theme)
            for k in ("bg", "surface", "ink", "muted", "accent", "accent_soft", "line", "dark_bg", "dark_ink"):
                if isinstance(parsed.get(k), str) and hex_re.match(parsed[k].strip()):
                    merged[k] = parsed[k].strip()
            merged["name"] = f"Ref-Inspired ({chosen.stem})"
            print(f"[디자인 레퍼런스 참고] {chosen.name} 무드 반영 완료 ({model})")
            return merged
        except Exception as exc:
            print(f"[디자인 레퍼런스 참고] {model} 시도 실패 ({exc})")
    return fallback_theme


def build_carousel_slides(
    run_dir: Path,
    hero_image: Path,
    pkg: dict[str, Any],
    topic: str,
    editorial_product_image: Path | None = None,
) -> list[Path]:
    chrome_bin = find_chrome_binary()
    if not chrome_bin:
        raise RuntimeError("HTML/CSS 매거진 캐러셀 렌더링용 Chrome을 찾을 수 없습니다.")

    date_str = str(pkg.get("date") or dt.date.today().isoformat())
    day_ord = dt.date.fromisoformat(date_str).toordinal()
    base_theme = THEMES[day_ord % len(THEMES)]
    theme = extract_theme_from_reference(day_ord, base_theme)
    vol_num = f"{(day_ord % 89) + 10:02d}"

    product_info = pkg.get("product_asset") or {}
    prod_name = str(product_info.get("product_name") or "")
    prod_cat = str(product_info.get("category") or "스킨케어")
    product_title, subtitle, detail = _get_product_copy(prod_name, prod_cat)
    hook_text = _extract_cover_hook(pkg.get("caption", ""), topic)

    hero_uri = _img_to_data_uri(hero_image)
    slide2_src = editorial_product_image if (editorial_product_image and editorial_product_image.is_file()) else hero_image
    editorial_uri = _img_to_data_uri(slide2_src)

    bank_item = pkg.get("content_bank_item")
    slides_dir = run_dir / "carousel"
    s1 = _render_html_to_jpg(chrome_bin, build_slide_1_html(theme, hero_uri, hook_text, product_title, vol_num), slides_dir / "01_cover.jpg")
    s2 = _render_html_to_jpg(chrome_bin, build_slide_2_html(theme, editorial_uri, product_title, subtitle, detail), slides_dir / "02_editorial.jpg")
    s3 = _render_html_to_jpg(chrome_bin, build_slide_3_html(theme, topic, product_title, bank_item=bank_item), slides_dir / "03_compare.jpg")
    s4 = _render_html_to_jpg(chrome_bin, build_slide_4_html(theme, topic, product_title, bank_item=bank_item), slides_dir / "04_closing.jpg")

    print(f"[매거진 캐러셀] 4장 생성 완료 (테마: {theme['name']}) -> {slides_dir}")
    return [s1, s2, s3, s4]
