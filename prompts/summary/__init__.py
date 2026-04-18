"""
prompts/summary_v1 — 1-pass(좌측 패널) 프롬프트 조립본.

목표
- json_object + json.loads 파이프라인에서도 안정적으로 파싱되게: JSON-only, few-shot, 빈값 규칙.
- 나중에 부분 수정이 쉽도록 rules/schema/categories/fewshot 분리.

확정 스키마(합의 반영) — SSOT는 `schemas.KpopNewsSummary`
- summary: List[{label, content},{label, content},{label, content},{label, content}] (기본 4~6, 단 본문 700자 미만이면 3~5 허용. 한국어 요약 카드)
- summary_en: List[{label, content},{label, content},{label, content},{label, content}](summary와 동일 개수, 1:1 대응. 영어 요약 카드)
- artist_tags: List[str]
- keywords: List[str] (정확히 5개)
- category: 허용 목록 중 1개(필수, 중분류)
- sub_category: Optional[str] (선택, 보통 category와 동일 문자열)
- sentiment: 한글(긍정/부정/중립)
- sentiment_score: null
- importance, importance_reason
- trend_insight, timeline, chart_data
- rag_sources, is_rag_used
- source_name, language
- tts_text (220자 이하 hard rule)

금지:
- briefing 필드 출력 금지
"""

from __future__ import annotations

from .categories import CATEGORY_LIST_BLOCK
from .fewshot import FEWSHOT_BLOCK
from .rules_core import RULES_CORE
from .rules_left_panel import RULES_LEFT_PANEL
from .schema import OUTPUT_SCHEMA_BLOCK

# .format(title, content, raw_category_hint) 에 걸리지 않도록 중괄호는 전부 이중 {{ }}
# 유저 메시지 끝에 붙여 모델이 "summary" 키·4칸을 빼먹지 않게 함 (로컬 LLM 안정화)
_SUM_USER_JSON_SKELETON = """
---
[아래 뼈대와 동일한 키·배열 길이로, 값만 본문·제목 근거로 채운 JSON 1개를 출력하라]
[주의1] 루트에 "summary" 키가 없거나 출력이 거의 비어 있으면(토큰 부족 등) → 서버가 「원문 참고」「요약 내용 확보 불가」 더미로 덮어쓴다.
[주의2] max_tokens 부족이면 문장을 짧게 줄여도, **이 뼈대 구조는 끝까지 유지**하고 JSON 한 덩어리를 끝까지 출력하라.
[주의3] **timeline 은 항상 `[]`** — 연혁은 RAG에서 처리; 날짜 항목을 넣지 마라.
{{
  "summary": [
    {{"label": "", "content": ""}},
    {{"label": "", "content": ""}},
    {{"label": "", "content": ""}},
    {{"label": "", "content": ""}}
  ],
  "summary_en": [
    {{"label": "", "content": ""}},
    {{"label": "", "content": ""}},
    {{"label": "", "content": ""}},
    {{"label": "", "content": ""}}
  ],
  "artist_tags": [],
  "keywords": ["", "", "", "", ""],
  "category": "비즈니스 & 행사",
  "sub_category": "기타",
  "source_name": "",
  "language": "ko",
  "ko_title": "",
  "is_k_ent": true,
  "sentiment": "중립",
  "importance": 1,
  "importance_reason": "[IP0+사건0+파급0+기본1=1] 본문 근거 한 문장",
  "trend_insight": "",
  "timeline": [],
  "chart_data": null,
  "rag_sources": null,
  "is_rag_used": false,
  "tts_text": ""
}}
"""

# 짧게 유지 (토큰·주의력 절약). 상세는 RULES_LEFT_PANEL
SUMMARY_GATE_SHORT = """
[출력 전 체크] (0) **빈 `{}` / 출력 중단 금지** — 잘리면 더미 요약으로 바뀐다 (0-1) **입력이 영어여도** summary.label·ko_title·tts_text·keywords 는 반드시 **한국어**. 영어 기사 → 한국어 요약이 핵심. (1) "summary" 키·길이≥4 (2) summary_en 동일 개수·keywords 5개 (3) **category = `컨텐츠 & 작품` / `인물 & 아티스트` / `비즈니스 & 행사` 중 하나(줄임 금지)** · sub_category = 허용 18개 중 하나 (4) **timeline 은 `[]` 고정** (5) summary.label 한글 **구체 주제**·쉼표 금지·**`기자:`/`내용:`/콜론 머리말 금지** (6) importance_reason 총합 = importance
금지: 「원문 참고」「요약 내용 확보 불가」를 네가 출력하는 것 (시스템 전용).
"""

SUMMARY_SYSTEM_PROMPT = "\n\n".join(
    [
        "최우선: `{}` 단독·거의 빈 응답 금지 → 서버가 더미(원문 참고)로 치환한다. 반드시 summary 4칸 포함 완전한 JSON 1개를 끝까지 출력.",
        "중요: 반드시 JSON 객체 1개만 출력. JSON 바깥 텍스트/마크다운/코드펜스 금지.",
        RULES_CORE.strip(),
        "허용 sub_category 목록(정확히 1개만 선택):",
        CATEGORY_LIST_BLOCK.strip(),
        OUTPUT_SCHEMA_BLOCK.strip(),
        FEWSHOT_BLOCK.strip(),
        RULES_LEFT_PANEL.strip(),
        SUMMARY_GATE_SHORT.strip(),
        "최종 확인: JSON만. 빈 루트 금지. summary 배열(길이≥4) 필수. 로컬 모델은 max_tokens를 충분히.",
    ]
)

SUMMARY_USER_PROMPT = (
    """[제목]
{title}

[본문]
{content}

[크롤러 힌트(참고만)]
{raw_category_hint}

"""
    + _SUM_USER_JSON_SKELETON
)


def get_summary_prompts() -> tuple[str, str]:
    return SUMMARY_SYSTEM_PROMPT, SUMMARY_USER_PROMPT
