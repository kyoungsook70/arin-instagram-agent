#!/usr/bin/env python3
"""
김작가 (Kim Writer) - 매일 뷰티·스킨케어·헬스 트렌드 및 인스타그램 알고리즘 전략가.
외부 유료 API 없이 Google Trends RSS + Google/Naver/YouTube 검색 자동완성으로
오늘의 실시간 뷰티/건강 신호를 수집하고, 2026 인스타그램 알고리즘 기준의 기획안을 생성합니다.
"""

from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# 넥스젠화장품 5대 제품군에 맞춘 요일/날짜별 순환 시드 (매일 다른 제품군 + 다른 주제 보장!)
DAILY_CATEGORY_SEEDS = [
    ("크림", ["피부 장벽 크림", "겨울 재생크림", "안티에이징 크림"]),
    ("세럼", ["EGF 수분세럼", "펩타이드 탄력세럼", "뿌리는 미스트세럼"]),
    ("마스크팩", ["겨울 수분진정 마스크팩", "피부 진정 팩", "시술 후 진정 관리"]),
    ("비비크림", ["촉촉한 재생비비", "겨울 비비크림 추천", "피부결 톤업 비비"]),
    ("세럼", ["아미노산 영양세럼", "속건조 세럼 추천", "동안 피부 루틴"]),
]

DEFAULT_SEEDS = [
    "겨울 피부 장벽",
    "EGF 수분세럼",
    "겨울 진정 마스크팩",
    "촉촉한 비비크림",
    "아미노산 영양세럼",
    "동안 피부 습관",
]

# 2026 인스타그램 알고리즘 핵심 가중치(Meta 공식 발표 기반 안전 전략)
ALGORITHM_PLAYBOOK = {
    "version": "2026-safe-growth",
    "core_signals": [
        {
            "signal": "DM 공유 (Sends per Reach)",
            "why": "인스타그램 비팔로워 추천(탐색/릴스)에서 가장 가중치가 높은 핵심 지표",
            "tactic": "친구·가족에게 바로 보내고 싶은 '내 피부 타입 체크리스트' 또는 '흔한 실수 3가지' 구조 사용",
        },
        {
            "signal": "저장수 (Saves)",
            "why": "정보성 뷰티·건강 콘텐츠의 롱테일 노출을 결정하는 지표",
            "tactic": "캡션에 '아침/저녁 3단계 루틴'이나 '성분 선택 기준'을 한눈에 보이게 정리하고 저장 유도 문구 추가",
        },
        {
            "signal": "초반 체류시간 (Dwell Time)",
            "why": "스크롤을 멈추고 3초 이상 머무르게 해야 알고리즘이 추가 노출을 부여",
            "tactic": "4:5 세로 꽉 찬 실사 인물 화보(아린 고정 모델) + 첫 125자 안에 공감 질문·숫자 훅 배치",
        },
        {
            "signal": "Meta AI/스팸 정책 안전성",
            "why": "과도한 해시태그·기계적 반복 문구·과장 광고는 도달 제한(섀도우밴) 원인",
            "tactic": "해시태그 3~5개 정예화, 의학적 효능 과장 금지, 자연스러운 대화체, 하루 1건 업로드 준수",
        },
    ],
    "formats": [
        {
            "id": "mistake_fix",
            "name": "흔한 피부 실수 교정형",
            "hook_template": "{topic}, 아직도 이렇게 하고 계신가요?",
            "cta": "오늘 저녁 세안 전에 한 번 더 보시려면 저장해 두세요.",
            "scene": "bright morning bathroom vanity with soft natural sunlight, clean glass skincare bottle, fresh hydrated skin",
        },
        {
            "id": "routine_checklist",
            "name": "3단계 루틴 체크리스트형",
            "hook_template": "요즘 가장 많이 찾는 {topic}, 딱 3가지만 기억하세요.",
            "cta": "피부 고민 비슷한 친구에게 이 글 보내서 같이 체크해 보세요.",
            "scene": "minimalist warm ivory studio bedroom, morning sunlight through sheer linen curtains, calm skincare ritual",
        },
        {
            "id": "inner_beauty_habit",
            "name": "이너뷰티·생활건강 연결형",
            "hook_template": "바르는 것만으로 부족할 때, {topic}부터 점검해 보세요.",
            "cta": "이번 주 내 피부 컨디션 체크용으로 저장해 두시면 편해요.",
            "scene": "cozy sunlit modern cafe or home table with herbal tea glass, glowing natural makeup, relaxed wellness vibe",
        },
    ],
}


def _fetch_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_google_trends_rss(geo: str = "KR") -> list[dict[str, str]]:
    url = f"https://trends.google.com/trending/rss?geo={urllib.parse.quote(geo)}"
    items: list[dict[str, str]] = []
    try:
        xml_text = _fetch_text(url)
        root = ET.fromstring(xml_text)
        for item in root.findall(".//item")[:10]:
            title = (item.findtext("title") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            if title:
                items.append({"title": title, "pub_date": pub_date})
    except Exception as exc:
        items.append({"error": f"Google Trends RSS 조회 실패: {exc}"})
    return items


def fetch_google_suggestions(keyword: str) -> list[str]:
    url = (
        "https://suggestqueries.google.com/complete/search?client=firefox&hl=ko&q="
        + urllib.parse.quote(keyword)
    )
    try:
        data = json.loads(_fetch_text(url))
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
            return [str(x).strip() for x in data[1][:8] if str(x).strip()]
    except Exception:
        pass
    return []


def fetch_youtube_suggestions(keyword: str) -> list[str]:
    url = (
        "https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&hl=ko&q="
        + urllib.parse.quote(keyword)
    )
    try:
        data = json.loads(_fetch_text(url))
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
            return [str(x).strip() for x in data[1][:8] if str(x).strip()]
    except Exception:
        pass
    return []


def fetch_naver_suggestions(keyword: str) -> list[str]:
    url = (
        "https://ac.search.naver.com/nx/ac?q="
        + urllib.parse.quote(keyword)
        + "&con=1&frm=nv&ans=2&r_format=json&r_enc=UTF-8&r_unicode=0&t_koreng=1&run=2&rev=4&q_enc=UTF-8&st=100"
    )
    try:
        data = json.loads(_fetch_text(url))
        groups = data.get("items", [])
        out: list[str] = []
        if groups and isinstance(groups[0], list):
            for row in groups[0][:8]:
                if isinstance(row, list) and row:
                    out.append(str(row[0]).strip())
        return [x for x in out if x]
    except Exception:
        return []


def score_and_select_topic(signals: dict[str, dict[str, list[str]]], today: dt.date) -> dict[str, Any]:
    """네이버·구글·유튜브 3개 채널에서 동시에 잡힌 키워드를 우선 선정합니다."""
    freq: dict[str, dict[str, Any]] = {}
    for seed, channels in signals.items():
        for channel_name, terms in channels.items():
            for rank, term in enumerate(terms):
                norm = term.strip()
                if not norm or len(norm) < 3:
                    continue
                entry = freq.setdefault(
                    norm,
                    {"term": norm, "seed": seed, "channels": set(), "score": 0.0},
                )
                entry["channels"].add(channel_name)
                # 상위 순위일수록 가중치 부여 + 다중 채널 중복 가산
                entry["score"] += (10 - min(rank, 9)) * (1.3 if channel_name == "naver" else 1.0)

    ranked = []
    for entry in freq.values():
        channel_bonus = len(entry["channels"]) * 8.0
        ranked.append(
            {
                "term": entry["term"],
                "seed": entry["seed"],
                "channels": sorted(entry["channels"]),
                "score": round(entry["score"] + channel_bonus, 1),
            }
        )
    ranked.sort(key=lambda x: (-x["score"], x["term"]))

    # 매일 같은 1위 키워드만 반복되지 않도록 날짜 기반 로테이션(상위 5개 후보 중 선택)
    top_candidates = ranked[:5]
    if top_candidates:
        chosen = top_candidates[today.toordinal() % len(top_candidates)]
    else:
        fallback_seed = DEFAULT_SEEDS[today.toordinal() % len(DEFAULT_SEEDS)]
        chosen = {
            "term": fallback_seed,
            "seed": fallback_seed,
            "channels": ["fallback"],
            "score": 10.0,
        }

    fmt = ALGORITHM_PLAYBOOK["formats"][today.toordinal() % len(ALGORITHM_PLAYBOOK["formats"])]
    return {
        "chosen_topic": chosen["term"],
        "seed": chosen["seed"],
        "matched_channels": chosen["channels"],
        "score": chosen["score"],
        "top_candidates": top_candidates,
        "selected_format": fmt,
        "hook_line": fmt["hook_template"].format(topic=chosen["term"]),
        "cta_line": fmt["cta"],
    }


def run_trend_strategy(output_dir: Path, seeds: list[str] | None = None, today: dt.date | None = None) -> dict[str, Any]:
    today = today or dt.date.today()
    target_category, cat_seeds = DAILY_CATEGORY_SEEDS[today.toordinal() % len(DAILY_CATEGORY_SEEDS)]
    active_seeds = seeds or cat_seeds

    signals: dict[str, dict[str, list[str]]] = {}
    for seed in active_seeds:
        signals[seed] = {
            "naver": fetch_naver_suggestions(seed),
            "google": fetch_google_suggestions(seed),
            "youtube": fetch_youtube_suggestions(seed),
        }

    rss_trends = fetch_google_trends_rss("KR")
    selection = score_and_select_topic(signals, today)
    selection["target_category"] = target_category

    result = {
        "date": today.isoformat(),
        "agent": "김작가 (Kim Writer · Trend & Algorithm Strategist)",
        "domain": "뷰티 · 스킨케어 · 헬스 · 건강 · 미용 (넥스젠화장품)",
        "active_seeds": active_seeds,
        "signals": signals,
        "google_trending_kr": rss_trends,
        "selection": selection,
        "algorithm_playbook": ALGORITHM_PLAYBOOK,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "01_trend_strategy.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md_lines = [
        f"# 김작가 데일리 트렌드 & 인스타 알고리즘 전략 ({today.isoformat()})",
        "",
        f"- **오늘 선정된 핵심 주제**: `{selection['chosen_topic']}` (점수 {selection['score']}, 채널: {', '.join(selection['matched_channels'])})",
        f"- **추천 포맷**: {selection['selected_format']['name']}",
        f"- **첫 줄 훅(125자 핵심)**: {selection['hook_line']}",
        f"- **저장/공유 유도 CTA**: {selection['cta_line']}",
        "",
        "## 상위 후보 키워드",
    ]
    for idx, cand in enumerate(selection["top_candidates"], 1):
        md_lines.append(
            f"{idx}. **{cand['term']}** (점수 {cand['score']} · {', '.join(cand['channels'])})"
        )
    md_lines.append("")
    md_lines.append("## 적용된 2026 인스타그램 알고리즘 안전 전략")
    for item in ALGORITHM_PLAYBOOK["core_signals"]:
        md_lines.append(f"- **{item['signal']}**: {item['tactic']}")

    (output_dir / "01_trend_strategy.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    out = Path.cwd() / "daily_runs" / dt.date.today().isoformat()
    res = run_trend_strategy(out)
    print(f"[김작가] 오늘의 선정 주제: {res['selection']['chosen_topic']}")
    print(f"[김작가] 저장 위치: {out / '01_trend_strategy.md'}")
