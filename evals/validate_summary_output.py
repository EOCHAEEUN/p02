"""
evals/validate_summary_output.py

목표:
- LLM 출력(JSON)이 스키마 계약(KpopNewsSummary)을 만족하는지 빠르게 검증한다.
- 프롬프트 변경 시 회귀(형식 붕괴/키 누락/카드 수 규칙 위반 등)를 로컬에서 즉시 잡는다.

사용법(예시):
  python evals/validate_summary_output.py --input evals/samples/summary_outputs.jsonl

입력 포맷(JSONL):
  각 줄은 JSON 객체 1개.
  {"id": "...", "output": { ...LLM JSON... }}
  또는 {"id": "...", ...LLM JSON... } (output 키 없이 바로 스키마)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from schemas import KpopNewsSummary  # noqa: E402


def _iter_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            s = line.strip()
            if not s:
                continue
            try:
                yield idx, json.loads(s)
            except json.JSONDecodeError as e:
                raise SystemExit(f"[FAIL] JSON 파싱 실패: line={idx} err={e}") from e


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="JSONL path")
    args = ap.parse_args()

    path = Path(args.input)
    if not path.exists():
        raise SystemExit(f"[FAIL] 입력 파일 없음: {path}")

    total = 0
    ok = 0
    for line_no, obj in _iter_jsonl(path):
        total += 1
        sample_id = obj.get("id", f"line:{line_no}")
        payload = obj.get("output", obj)
        try:
            KpopNewsSummary(**payload)
            ok += 1
        except Exception as e:
            print(f"[FAIL] id={sample_id} line={line_no} err={e}")

    print(f"[DONE] ok={ok}/{total}")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())

