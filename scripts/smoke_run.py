"""
scripts/smoke_run.py

목적:
  1) 소량 배치로 processor 가공 실행
  2) vectorstore 재빌드(ChromaDB)
  3) 간단 질의로 recent/past top-k 검색 결과 확인

권장 사용(가장 기본):
  python scripts/smoke_run.py

옵션 예시:
  python scripts/smoke_run.py --batch-size 10 --topk 8 --query "BLACKPINK 컴백"
  python scripts/smoke_run.py --no-process --rebuild-vectorstore
  python scripts/smoke_run.py --query-file evals/samples/queries.txt
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable


# 프로젝트 루트 import 경로 보장
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _iter_queries(args) -> list[str]:
    qs: list[str] = []
    if args.query:
        qs.extend(args.query)

    if args.query_file:
        p = Path(args.query_file)
        if not p.exists():
            raise SystemExit(f"[FAIL] query-file not found: {p}")
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            qs.append(s)

    # 기본 스모크 쿼리
    if not qs:
        qs = [
            "BTS",
            "드라마 시청률",
            "콘서트 투어 일정",
            "스캔들 논란",
            "빌보드 차트",
        ]
    return qs


def _print_hits(label: str, hits: Iterable[tuple[object, float]]):
    print(f"\n=== {label} ===")
    for i, (doc, score) in enumerate(hits, start=1):
        meta = getattr(doc, "metadata", {}) or {}
        content = (getattr(doc, "page_content", "") or "").strip()
        first_line = content.splitlines()[0] if content else ""
        url = meta.get("url", "")
        cat = meta.get("sub_category") or meta.get("category") or ""
        print(f"{i:>2}. score={score:.4f} | {cat} | {first_line}")
        if url:
            print(f"    url={url}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-size", type=int, default=5, help="processor batch size (default: 5)")
    ap.add_argument("--topk", type=int, default=5, help="top-k for similarity search (default: 5)")
    ap.add_argument("--query", action="append", help="add a query (repeatable)")
    ap.add_argument("--query-file", help="text file with one query per line (# comments allowed)")
    ap.add_argument("--no-process", action="store_true", help="skip processor step")
    ap.add_argument("--rebuild-vectorstore", action="store_true", help="rebuild chroma vectorstore")
    args = ap.parse_args()

    # 1) processor (optional)
    if not args.no_process:
        from database import get_session
        from processor import process_and_save

        print(f"[STEP] processor: process_and_save(batch_size={args.batch_size})")
        with get_session() as session:
            n = process_and_save(session, batch_size=args.batch_size)
        print(f"[OK] processor processed={n}")
    else:
        print("[SKIP] processor (no-process)")

    # 2) vectorstore rebuild (optional)
    if args.rebuild_vectorstore:
        from vectorstore import build_and_save

        print("[STEP] vectorstore: build_and_save() (this may take time)")
        build_and_save()
        print("[OK] vectorstore rebuilt")
    else:
        print("[SKIP] vectorstore rebuild (use --rebuild-vectorstore to rebuild)")

    # 3) search smoke
    from vectorstore import get_stores

    recent, past = get_stores()
    queries = _iter_queries(args)

    print("\n[STEP] similarity search smoke test")
    for q in queries:
        print(f"\n--- Query: {q!r} ---")
        try:
            recent_hits = recent.similarity_search_with_score(q, k=args.topk)
        except Exception:
            # 일부 버전에선 similarity_search_with_relevance_scores 이름일 수 있음
            recent_hits = recent.similarity_search_with_relevance_scores(q, k=args.topk)

        try:
            past_hits = past.similarity_search_with_score(q, k=args.topk)
        except Exception:
            past_hits = past.similarity_search_with_relevance_scores(q, k=args.topk)

        _print_hits("recent_news", recent_hits)
        _print_hits("past_news", past_hits)

    print("\n[DONE] smoke run complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

