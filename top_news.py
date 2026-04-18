"""
top_news.py

- importance 단순 정렬 Top-N 대신, "대분류 쿼터"로 Top-N을 구성한다.
- DB에 category_major가 아직 비어 있어도 category(=중분류/레거시)로부터 대분류를 추론한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Sequence

from categories import resolve_row_categories


@dataclass(frozen=True)
class MajorQuota:
    major: str
    quota: int


DEFAULT_MAJOR_QUOTAS_4_4_2: tuple[MajorQuota, ...] = (
    MajorQuota("인물 & 아티스트", 4),
    MajorQuota("컨텐츠 & 작품", 4),
    MajorQuota("비즈니스 & 행사", 2),
)

DEFAULT_SCANDAL_SUBCATEGORIES: tuple[str, ...] = ("스캔들/논란",)
DEFAULT_SCANDAL_IMPORTANCE_CAP = 7
DEFAULT_MAX_SCANDAL_IN_TOP = 2

DEFAULT_FOREIGN_KEYWORDS: tuple[str, ...] = (
    # ko
    "할리우드",
    "외국",
    "팝스타",
    "인플루언서",
    "틱톡",
    "tiktok",
    # en
    "hollywood",
    "nba",
    "influencer",
    "pop star",
    "popstar",
)

_RE_HANGUL = re.compile(r"[가-힣]")
_RE_LATIN = re.compile(r"[A-Za-z]")


def _as_row_dict(obj: Any) -> dict:
    """SQLAlchemy model / dict 어떤 형태든 categories.resolve_row_categories 입력으로 맞춘다."""
    if isinstance(obj, dict):
        d = obj
        return {
            "category_major": d.get("category_major"),
            "category_sub": d.get("category_sub") or d.get("sub_category") or d.get("category"),
            "category": d.get("category"),
        }

    get = lambda k: getattr(obj, k, None)
    return {
        "category_major": get("category_major"),
        "category_sub": get("category_sub") or get("sub_category") or get("category"),
        "category": get("category"),
    }


def infer_major(obj: Any) -> str:
    major, _sub = resolve_row_categories(_as_row_dict(obj))
    return major


def infer_subcategory(obj: Any) -> str:
    """
    '스캔들/논란' 같은 중분류 판단용.
    - dict: sub_category / category_sub / category 순서로 우선
    - model: category_sub / sub_category / category 순서로 우선
    """
    if isinstance(obj, dict):
        s = (obj.get("sub_category") or obj.get("category_sub") or obj.get("category") or "").strip()
        return s
    s = (getattr(obj, "category_sub", None) or getattr(obj, "sub_category", None) or getattr(obj, "category", None) or "").strip()
    return s


def is_k_ent_like(
    obj: Any,
    *,
    foreign_keywords: Sequence[str] = DEFAULT_FOREIGN_KEYWORDS,
    min_hangul_chars_in_title: int = 1,
    latin_ratio_threshold: float = 0.75,
) -> bool:
    """
    해외/외국인 위주 기사로 보이면 후보에서 제외하는 '간단 휴리스틱'.
    - 출처 컷이 불가능한 상황에서, 제목/아티스트 태그 기반으로만 1차 방어한다.
    """
    if isinstance(obj, dict):
        title = (obj.get("title") or "").strip()
        artist_tags = obj.get("artist_tags") or []
    else:
        raw = getattr(obj, "raw", None)
        title = ((getattr(raw, "title", None) if raw else None) or "").strip()
        artist_tags = getattr(obj, "artist_tags", None) or []

    low = title.lower()
    for kw in foreign_keywords:
        if kw and kw.lower() in low:
            return False

    # 아티스트 태그에 한글이 있으면 K-엔터 가능성이 높다고 보고 통과
    try:
        for a in artist_tags:
            if _RE_HANGUL.search(str(a or "")):
                return True
    except Exception:
        pass

    # 제목에 한글이 최소 1글자도 없고, 라틴 비중이 높으면 제외
    hangul_cnt = len(_RE_HANGUL.findall(title))
    if hangul_cnt >= min_hangul_chars_in_title:
        return True

    latin_cnt = len(_RE_LATIN.findall(title))
    total_cnt = len([c for c in title if not c.isspace()])
    if total_cnt <= 0:
        return True

    latin_ratio = latin_cnt / max(1, total_cnt)
    if latin_ratio >= latin_ratio_threshold:
        return False

    return True


def _importance(obj: Any) -> int:
    v = obj["importance"] if isinstance(obj, dict) else getattr(obj, "importance", None)
    try:
        return int(v or 0)
    except Exception:
        return 0


def select_top_with_major_quota(
    candidates: Sequence[Any],
    *,
    total: int = 10,
    quotas: Sequence[MajorQuota] = DEFAULT_MAJOR_QUOTAS_4_4_2,
    filter_fn=is_k_ent_like,
    scandal_subcategories: Sequence[str] = DEFAULT_SCANDAL_SUBCATEGORIES,
    scandal_importance_cap: int = DEFAULT_SCANDAL_IMPORTANCE_CAP,
    max_scandal_in_top: int = DEFAULT_MAX_SCANDAL_IN_TOP,
) -> list[Any]:
    """
    쿼터 방식 Top-N 선택.

    - 각 대분류 안에서는 importance 내림차순으로 뽑는다.
    - 어떤 대분류에 물량이 부족해서 쿼터를 못 채우면, 남은 슬롯은 전체 importance 순으로 메꾼다.
    - (보조) 해외/외국인 기사로 보이는 후보는 filter_fn으로 컷한다.
    - (보조) 스캔들/논란 카테고리는 importance 상한 + Top-N 내 최대 개수 제한을 적용한다.
    """
    if total <= 0:
        return []

    pool = list(candidates)
    if filter_fn is not None:
        pool = [x for x in pool if bool(filter_fn(x))]

    scandal_set = {str(x).strip() for x in scandal_subcategories if str(x).strip()}

    def _adj_importance(x: Any) -> int:
        base = _importance(x)
        sub = infer_subcategory(x)
        if sub in scandal_set:
            return min(base, int(scandal_importance_cap))
        return base

    # 전체 importance 정렬(큰 값 먼저). tie-break는 입력 순서를 유지(stable sort).
    ordered = sorted(pool, key=_adj_importance, reverse=True)
    if not ordered:
        return []

    by_major: dict[str, list[Any]] = {}
    for item in ordered:
        mj = infer_major(item)
        by_major.setdefault(mj, []).append(item)

    selected: list[Any] = []
    selected_ids: set[int] = set()
    scandal_picked = 0

    def _id(x: Any) -> int | None:
        if isinstance(x, dict):
            v = x.get("id")
        else:
            v = getattr(x, "id", None)
        try:
            return int(v) if v is not None else None
        except Exception:
            return None

    def _can_pick(x: Any) -> bool:
        nonlocal scandal_picked
        sub = infer_subcategory(x)
        if sub in scandal_set and max_scandal_in_top is not None:
            if scandal_picked >= int(max_scandal_in_top):
                return False
        return True

    def _after_pick(x: Any) -> None:
        nonlocal scandal_picked
        sub = infer_subcategory(x)
        if sub in scandal_set:
            scandal_picked += 1

    # 1) 쿼터 충족
    for q in quotas:
        if len(selected) >= total:
            break
        pool = by_major.get(q.major, [])
        need = min(q.quota, total - len(selected))
        got = 0
        for item in pool:
            if got >= need:
                break
            iid = _id(item)
            if iid is not None and iid in selected_ids:
                continue
            if not _can_pick(item):
                continue
            selected.append(item)
            if iid is not None:
                selected_ids.add(iid)
            _after_pick(item)
            got += 1

    # 2) 남는 슬롯 importance 순으로 채우기
    if len(selected) < total:
        for item in ordered:
            if len(selected) >= total:
                break
            iid = _id(item)
            if iid is not None and iid in selected_ids:
                continue
            if not _can_pick(item):
                continue
            selected.append(item)
            if iid is not None:
                selected_ids.add(iid)
            _after_pick(item)

    return selected[:total]

