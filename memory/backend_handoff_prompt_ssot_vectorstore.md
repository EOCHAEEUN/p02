---
title: Backend Handoff - Prompt SSOT & Vectorstore 개선
date: 2026-04-15
owner: Prompt Team
scope: processor.py, prompts/summary, vectorstore.py, evals
---

## 목적(왜 하는가)
- **프롬프트 SSOT(Single Source of Truth)**: 제품에서 사용하는 시스템 프롬프트가 `processor.py` 내부 하드코딩으로 분리돼 있어, 프롬프트팀 개선이 제품 품질로 연결되지 않음.
- **RAG 검색 품질 개선**: `vectorstore.py` 문서 content가 요약/태그 나열 중심으로 빈약해 임베딩이 문맥을 충분히 반영하지 못함(특정 토큰/아티스트로 쏠림 가능).
- **회귀 방지 최소 장치**: 프롬프트 변경 시 스키마 계약이 깨지는지 빠르게 확인할 수 있는 검증 스크립트 제공.

## 변경 요약
### 1) Prompt SSOT 연결 (processor.py)
- **기존**: `processor.py` 내부에 거대한 `SYSTEM_PROMPT` 문자열을 직접 정의하고 LLM 호출에 사용.
- **변경**: `prompts/summary/__init__.py`에서 조립된 프롬프트를 import해서 사용.
  - Import: `from prompts.summary import get_summary_prompts`
  - 사용: `SUMMARY_SYSTEM_PROMPT, SUMMARY_USER_PROMPT = get_summary_prompts()`
  - LLM messages에서 system content는 `SUMMARY_SYSTEM_PROMPT`를 사용.
  - user message는 `SUMMARY_USER_PROMPT.format(...)` 기반으로 구성.

**효과**
- 프롬프트팀이 `prompts/summary/*`를 변경하면 제품이 그대로 반영(SSOT).
- 프롬프트/스키마/퓨샷/카테고리 목록이 모듈 단위로 유지되어 변경 추적/리뷰가 쉬워짐.

### 2) Vectorstore content 강화 (vectorstore.py)
#### recent_news (processed_news → recent_news)
- **기존 content**: summary + 아티스트/키워드/카테고리 나열
- **변경 content**: 제목 + 요약카드(평탄화 텍스트) + 아티스트/키워드 + 중분류(sub_category) + 중요도/근거 + 트렌드 인사이트
- 데이터 소스:
  - `processed_news`에서 주요 컬럼 가져오고
  - `raw_news`와 JOIN해 `title`을 안정적으로 확보 (`r.title AS title`)

#### past_news (past_news → past_news)
- **기존 content**: summary(or content/or title) + 아티스트/키워드/카테고리/관계유형
- **변경 content**: 제목 + 요약(없으면 content) + 아티스트/키워드 + 중분류 + 관계유형
- metadata에 `relevance_score`, `relation_type` 추가.

**content 설계 원칙**
- 검색 단서가 되는 핵심은 **텍스트(page_content)에 1회 자연스럽게 포함**.
- 필터/정렬/후처리용 값은 **metadata로 유지**.

### 3) 스키마 검증용 회귀 테스트 스크립트 추가
- 파일: `evals/validate_summary_output.py`
- 역할: JSONL로 저장된 LLM 출력이 `schemas.KpopNewsSummary`를 통과하는지 일괄 검증

## 실행/운영 가이드
### Vectorstore 재빌드
- 벡터 DB를 새 content로 반영하려면 `vectorstore.py`를 재실행 필요

### 스키마 검증(Evals)
1) 샘플 출력 JSONL 준비 (예: `evals/samples/summary_outputs.jsonl`)
   - 각 줄 형식:
     - `{"id":"case-001","output":{...}}`
     - 또는 `{"id":"case-001", ...스키마... }`
2) 실행:
   - `python evals/validate_summary_output.py --input evals/samples/summary_outputs.jsonl`
3) 결과:
   - 전체 통과 시 exit code 0, 실패가 있으면 1

## 리스크/주의사항
- `processed_news.summary`는 JSON 컬럼이며 상태에 따라 리스트/문자열이 섞일 수 있어, `vectorstore.py`에서 안전 평탄화 로직을 추가함.
- `processor.py`의 프롬프트 변경은 LLM 출력 분포를 바꿀 수 있으므로, 초기에는 소량 배치로 돌리며 스키마 통과율/실패 로그를 확인 권장.

## 파일별 변경 포인트(코드 리뷰 체크)
- `processor.py`
  - `get_summary_prompts()` import 및 `SUMMARY_SYSTEM_PROMPT` 사용 여부
  - user prompt가 `SUMMARY_USER_PROMPT.format(...)` 기반인지
- `vectorstore.py`
  - processed_news 쿼리 JOIN 및 content 템플릿 반영 여부
  - summary cards → 텍스트 평탄화 로직(`_summary_cards_to_text`) 존재 여부
  - past_news metadata에 `relevance_score/relation_type` 포함 여부
- `evals/validate_summary_output.py`
  - JSONL 입력 지원 및 스키마 통과/실패 리포트 출력 여부

