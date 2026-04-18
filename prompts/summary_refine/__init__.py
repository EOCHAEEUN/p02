"""
prompts/summary_refine — 1-1차 재가공(덮어쓰기 전)

입력: 1차에서 나온 processed dict (또는 DB에서 복원한 동일 구조).
출력: 같은 스키마의 JSON 1개 — **summary / summary_en / ko_title** 품질 위주로 수정.

구조: `prompts/summary/`와 같이 categories / fewshot / schema / rules_* 로 분리해 조정 가능.

주의: `processed` 전체를 `.format()`에 넣지 않는다(중괄호 파싱 오류 방지).
      `build_refine_user_message()`로 유저 메시지를 조립한다.
"""

from __future__ import annotations

import json
from typing import Any

from .categories import REFINE_CATEGORY_RULES
from .fewshot import FEWSHOT_REFINE_BLOCK
from .rules_core import RULES_REFINE_CORE
from .rules_refine_panel import RULES_REFINE_PANEL
from .schema import OUTPUT_SCHEMA_REFINE_BLOCK
from .trend_insight_rag import TREND_INSIGHT_REFINE_RULE

REFINE_GATE_SHORT = """
[출력 전 체크] (1) JSON 1개만 (2) 입력과 동일 키 집합
(3) **summary 4~6칸** (7칸 이상 입력이면 병합) · summary_en = summary 와 같은 개수 · **`Auto` 라벨·`News Summary` 류 금지**
(4) ko_title 비어 있지 않음 (5) label 쉼표/메타 머리말 금지
(6) **trend_insight 는 `""`만** (RAG가 따로 채움) · tts_text/ko_title 에 `null` 금지 (7) 새 사실·수치 환각 금지
"""

SUMMARY_REFINE_SYSTEM_PROMPT = "\n\n".join(
    [
        "중요: 반드시 JSON 객체 1개만 출력. JSON 바깥 텍스트/마크다운/코드펜스 금지.",
        RULES_REFINE_CORE.strip(),
        TREND_INSIGHT_REFINE_RULE.strip(),
        REFINE_CATEGORY_RULES.strip(),
        OUTPUT_SCHEMA_REFINE_BLOCK.strip(),
        FEWSHOT_REFINE_BLOCK.strip(),
        RULES_REFINE_PANEL.strip(),
        REFINE_GATE_SHORT.strip(),
        "최종 확인: 입력에 있던 키를 빼먹지 말 것. 로컬 모델은 max_tokens를 충분히.",
    ]
)

# 플레이스홀더: title, notes 만 format 허용. processed JSON 은 본문에 이어 붙임.
_REFINE_USER_HEADER = """[참고 제목]
{title}

[팀 메모(없으면 빈 문자열)]
{notes}

아래 [현재 processed JSON] 전체를 읽고, 동일한 키 구조로 **품질만 개선한 JSON 1개**를 출력하라.
특히 summary 각 카드의 label·content, summary_en, ko_title 을 우선 다듬는다.

[현재 processed JSON]
"""


def build_refine_user_message(
    *,
    title: str,
    notes: str,
    processed: dict[str, Any],
) -> str:
    """
    1-1차 LLM 유저 메시지. `processed`는 json.dumps로 붙여 `.format`과 분리한다.
    """
    header = _REFINE_USER_HEADER.format(
        title=title or "",
        notes=notes or "",
    )
    body = json.dumps(processed, ensure_ascii=False, indent=2)
    return header + body


def get_summary_refine_prompts() -> tuple[str, str]:
    """
    반환:
      - system_prompt: 시스템 프롬프트 전체
      - user_header_template: `build_refine_user_message`가 쓰는 헤더와 동일한 format용 문자열의 상수 부분은 아님 —
        외부에서는 `build_refine_user_message()`만 쓰는 것을 권장.

    하위 호환: user 문자열이 필요하면 `build_refine_user_message` 결과를 사용한다.
    """
    return SUMMARY_REFINE_SYSTEM_PROMPT, _REFINE_USER_HEADER
