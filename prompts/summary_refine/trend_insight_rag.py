"""trend_insight — 랭그래프/RAG·Chroma 등에서 별도로 채움. 1-1차 리파인에서는 비움."""

from __future__ import annotations

TREND_INSIGHT_REFINE_RULE = """
[trend_insight — 1-1차에서 채우지 않음]
- 이 필드는 **서비스 파이프라인의 RAG·Chroma(또는 유사) 단계**에서 과거 뉴스·컨텍스트를 붙여 **별도로 생성**한다. (`prompts/rag_widgets/` 등과 연동되는 구간과 동일한 역할.)
- **1-1차(리파인) 출력에서는 `trend_insight`를 항상 빈 문자열 `""`만 넣는다.** 여기서 한 줄 인사이트를 새로 쓰지 않는다.
- JSON **`null` 금지** — `str` 필드라 Pydantic 검증이 실패한다.
"""
