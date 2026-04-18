"""Few-shot — 재가공 전(레이블 품질 나쁨) / 후(동일 키·구조 유지)."""

from __future__ import annotations

# 주의: 순수 JSON만 (주석 없음). 키는 예시이며 실제 입력에 맞춰 유지한다.
FEWSHOT_REFINE_BLOCK = r"""
[FEW-SHOT — 재가공 1]
입력 일부가 나쁜 label 을 포함한 경우 → label·ko_title 중심으로 고친 출력 예시다.

[재가공 전 — 나쁜 예 (발췌)]
{
  "summary": [
    {"label": "기자:", "content": "소속사는 공식 입장을 발표했습니다."},
    {"label": "4대 합작, 글로벌 페스티벌, 일정 미정", "content": "업계는 추가 협의를 기다리고 있습니다."},
    {"label": "내용", "content": "티켓 정책은 아직 확정되지 않았습니다."},
    {"label": "HYBE reported to police", "content": "경찰 조사 가능성이 거론되었습니다."}
  ],
  "ko_title": "Article about industry"
}

[재가공 후 — 좋은 예 (4칸·키 유지)]
{
  "summary": [
    {"label": "소속사 입장", "content": "소속사는 공식 입장을 발표했습니다."},
    {"label": "합작 페스티벌", "content": "업계는 추가 협의를 기다리고 있습니다."},
    {"label": "티켓 정책", "content": "티켓 정책은 아직 확정되지 않았습니다."},
    {"label": "경찰 고발 보도", "content": "경찰 조사 가능성이 거론되었습니다."}
  ],
  "ko_title": "대형 기획사 간 합작 페스티벌 추진과 법적 공방 가능성"
}

[FEW-SHOT — 재가공 2]
summary_en 이 summary 와 톤만 어긋난 경우 → 같은 사실·같은 순서로 영어 카드만 정돈.

- 입력: summary_en.label 이 `"Auto"` 이거나 content 가 `"Auto generated."` 인 경우
- 출력: **모든** 카드를 주제형 영어 label·완결 문장으로 교체 · **`Auto` 완전 금지**

[FEW-SHOT — 재가공 3 — 카드 수]
- 입력 summary 가 **8장**(규약 초과) → 유사 항목 병합해 **4~6장**으로 줄이고, summary_en 도 같은 개수로 맞춘다.
- `trend_insight` 는 항상 `""` (RAG 단계에서 채움).
"""
