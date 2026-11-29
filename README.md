# 아린 인스타그램 에이전트 (김작가 × 아린이 · 넥스젠화장품)

컴퓨터가 꺼져 있어도 **GitHub Actions 클라우드**에서 매일 오전 **08:13 KST**에 자동 실행되는 뷰티·스킨케어·건강 인스타그램 자동화 파이프라인입니다.

## 매일 자동 실행되는 4단계
1. **김작가 (`pipeline/kim_trend_strategist.py`)**: 네이버·구글·유튜브 뷰티/스킨케어/건강 실시간 검색 신호 수집 + 2026 인스타 알고리즘(DM 공유·저장수·체류시간) 전략 수립
2. **최적 업로드 시각 분석 (`pipeline/best_time_analyzer.py`)**: 공식 Meta Graph API로 넥스젠화장품 최근 게시물 성과를 분석해 최적 시간대 + 자연 지터(정각 회피) 산출
3. **아린이 (`pipeline/arin_content_builder.py`)**: 고정 모델 기준 `4:5` 이미지 프롬프트 + 알고리즘 최적화 캡션 + 정예 해시태그(3~5개) + `preview.html` 생성
4. **안전 업로드 게이트 (`pipeline/safe_publisher.py`)**:
   - 매일 자동 실행 시에는 **절대 자동 발행하지 않고** GitHub Actions 요약(Summary)과 아티팩트로 보고합니다.
   - 발행할 때는 GitHub Actions → **Daily Arin Instagram Pipeline** → **Run workflow**에서 `approve_publish: true`와 `image_url`을 넣어 공식 Meta Graph API v23.0으로 안전하게 발행합니다. (하루 최대 1건 제한 자동 적용)

## GitHub Secrets 설정 (최초 1회)
비공개 저장소의 **Settings → Secrets and variables → Actions → New repository secret**에 아래 2개를 등록하세요 (`.env` 파일은 절대 커밋하지 않습니다):
- `INSTAGRAM_ACCOUNT_ID`
- `INSTAGRAM_ACCESS_TOKEN`
