"""출력 JSON 스키마 블록(키/타입/필수/예시)."""

from __future__ import annotations

# json_object + json.loads 환경에서 깨지지 않도록 예시는 "순수 JSON"만 포함(주석 금지)
OUTPUT_SCHEMA_BLOCK = r"""
[출력 JSON 스키마 — 키/타입 고정, 누락 및 임의 추가 금지]
**검증 자주 터지는 것:** (A) **category** 가 `작품` 등 **줄임말** — 반드시 `컨텐츠 & 작품` / `인물 & 아티스트` / `비즈니스 & 행사` **세 문자열 중 하나 전체**. (B) sub_category 허용 목록 밖. (C) importance_reason 총합 ≠ importance. **timeline** 은 **`[]`만**.
**루트에 반드시 포함할 키 이름(영문):** summary, summary_en, keywords, category, sub_category, ko_title, tts_text 등 — 특히 "summary" 키 누락 시 파이프라인이 실패 처리한다.
아래는 문법적으로 올바른 JSON 예시다(쉼표·따옴표 준수). summary는 항상 [ {},{},{},{} ] 형태.
{
  "summary": [
    {"label": "2~10자 한글 명사구", "content": "본문 근거 한 줄(존댓말)"},
    {"label": "두번째 포인트", "content": "한 줄"},
    {"label": "세번째 포인트", "content": "한 줄"},
    {"label": "네번째 포인트", "content": "한 줄"}
  ],
  "summary_en": [
    {"label": "English noun phrase", "content": "One complete English sentence."},
    {"label": "Second point", "content": "One sentence."},
    {"label": "Third point", "content": "One sentence."},
    {"label": "Fourth point", "content": "One sentence."}
  ],
  "artist_tags": [],
  "keywords": ["키워드1", "키워드2", "키워드3", "키워드4", "키워드5"],
  "category": "컨텐츠 & 작품", 
  "sub_category": "드라마/방송",
  "source_name": "",
  "language": "ko",
  "ko_title": "기능 내용을 담은 30자 이내의 한국어 번역 제목",
  "is_k_ent": true,
  "sentiment": "중립",
  "importance": 1,
  "importance_reason": "[IP0+사건0+파급0+기본1=1] 근거 한 문장",
  "trend_insight": "",
  "timeline": [],
  "chart_data": null,
  "rag_sources": null,
  "is_rag_used": false,
  "tts_text": "구어체로 말하듯 220자 이내(앵커 톤, 문어 나열 금지)"
}

주의사항:
- **원문이 영어여도** `language` 는 **`"ko"` 고정**, summary·ko_title·tts_text·keywords 등은 **한국어**(summary_en·summary_en.label 만 영어). **`timeline`은 항상 `[]`.**
- **summary 의 label** 은 **한글 명사구·단어만**, **쉼표 금지**, **`기자:`·`내용:`·`상황:` 같은 머리말·콜론형 금지**. **summary_en 의 label** 만 짧은 영어 명사구(`Reporter:`·`Content:` 같은 메타 단어 금지).
- **label** 은 본문이 아니라 **짧은 제목**. 서술·절 단위 문장을 쓰지 말 것. 영어 label 은 **완결된 명사 구절**만(문장 금지).
- summary / summary_en 은 반드시 [{"label","content"}, ...] 객체 배열이다. **summary 필드에 큰따옴표 문자열 하나만 넣지 마라.**
- **일반 기사:** summary·summary_en 각각 **최소 4개 객체**(권장 4~6). 1~3개만 있으면 오류에 가까운 출력이다.
- 각 카드의 본문 필드 키는 **content** (스키마·DB 계약). context 가 아니다.
- summary와 summary_en 카드 개수는 반드시 동일.
- **category** 는 **위 3문자열만**(잘못된 예: `"작품"`). **sub_category** 는 **18개 중분류 중 정확히 하나**(예: "콘서트/투어"). **중분류를 category 칸에 넣지 마라.** **"연예"** 는 어느 칸에도 없음.
- keywords 는 **정확히 5개**, **빈 배열 금지**. 인명·그룹명은 artist_tags 에만 넣고 keywords 와 중복하지 마라.
- tts_text 는 summary 문장을 붙인 것이 아니라 **구어체 브리핑**으로 다시 쓴다.
- timeline: **항상 `[]`** (연혁은 RAG·백엔드에서 처리; 여기서 날짜 추출 안 함).
"""

