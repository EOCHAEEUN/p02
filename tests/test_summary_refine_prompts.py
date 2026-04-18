"""prompts/summary_refine 로드·유저 메시지 조립·스키마 검증(가벼운 단위 테스트)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from prompts.summary_refine import (  # noqa: E402
    build_refine_user_message,
    get_summary_refine_prompts,
)


def test_get_summary_refine_prompts_non_empty() -> None:
    system, header = get_summary_refine_prompts()
    assert len(system) > 200
    assert "{title}" in header and "{notes}" in header


def test_build_refine_user_message_no_format_collision() -> None:
    """JSON 안의 중괄호가 .format과 충돌하지 않아야 함."""
    processed = {
        "summary": [
            {"label": "테스트", "content": "본문에 {중괄호} 포함"},
        ],
        "meta": {"x": 1},
    }
    msg = build_refine_user_message(
        title="제목",
        notes="메모",
        processed=processed,
    )
    assert "[현재 processed JSON]" in msg
    assert '"summary"' in msg
    assert "{중괄호}" in msg


def test_build_refine_user_message_roundtrip_json() -> None:
    processed = {"a": 1, "b": [1, 2, 3]}
    msg = build_refine_user_message(title="", notes="", processed=processed)
    idx = msg.index("{")
    tail = msg[idx:]
    assert json.loads(tail) == processed


@pytest.mark.skipif(
    not (_ROOT / "schemas.py").exists(),
    reason="schemas.py 없음",
)
def test_sample_processed_validates_against_kpop_summary() -> None:
    """최소 샘플이 스키마를 통과하는지(1-1차 입·출력 계약 확인용)."""
    from schemas import KpopNewsSummary  # type: ignore

    sample = {
        "summary": [
            {"label": "포인트1", "content": "내용 한 줄입니다."},
            {"label": "포인트2", "content": "내용 두 줄입니다."},
            {"label": "포인트3", "content": "내용 세 줄입니다."},
            {"label": "포인트4", "content": "내용 네 줄입니다."},
        ],
        "summary_en": [
            {"label": "P1", "content": "One sentence."},
            {"label": "P2", "content": "One sentence."},
            {"label": "P3", "content": "One sentence."},
            {"label": "P4", "content": "One sentence."},
        ],
        "artist_tags": [],
        "keywords": ["a", "b", "c", "d", "e"],
        "category": "비즈니스 & 행사",
        "sub_category": "기타",
        "source_name": "",
        "language": "ko",
        "ko_title": "테스트용 한국어 제목",
        "is_k_ent": True,
        "sentiment": "중립",
        "importance": 1,
        "importance_reason": "[IP0+사건0+파급0+기본1=1] 근거",
        "trend_insight": "",
        "timeline": [],
        "chart_data": None,
        "rag_sources": None,
        "is_rag_used": False,
        "tts_text": "구어체로 한 줄 이상 브리핑합니다.",
    }
    obj = KpopNewsSummary.model_validate(sample)
    assert obj.ko_title == "테스트용 한국어 제목"
    assert len(obj.summary) == 4


def test_refine_prompts_forbid_null_on_string_fields() -> None:
    """스키마 수정 없이: 리파인 프롬프트에 문자열 필드 null 금지 문구가 포함돼 있어야 함."""
    system, _ = get_summary_refine_prompts()
    assert "null" in system.lower() or "NULL" in system


def test_refine_prompts_summary_card_band_and_trend_rag() -> None:
    """요약 4~6·trend_insight 는 RAG에서 채움 안내가 시스템 프롬프트에 있다."""
    system, _ = get_summary_refine_prompts()
    assert "4" in system and "6" in system
    assert "trend_insight" in system
    assert "RAG" in system or "Chroma" in system
