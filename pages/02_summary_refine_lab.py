"""
1-1차 요약 재가공 랩 — DB의 processed JSON(또는 붙여넣기) → refine 프롬프트 → LLM → KpopNewsSummary 검증

실행: 프로젝트 루트에서
  streamlit run streamlit_app.py
→ 사이드바에서「02_summary_refine_lab」선택
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import streamlit as st
from openai import OpenAI
from pydantic import ValidationError

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from database import ProcessedNews, RawNews, get_session
from prompts.summary_refine import SUMMARY_REFINE_SYSTEM_PROMPT, build_refine_user_message
from schemas import KpopNewsSummary

# ── JSON 파싱 (01_prompt_lab과 동일; 해당 모듈은 import 시 main() 실행되므로 복제) ──


def _extract_json_object(text: str) -> str | None:
    t = text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", t, re.IGNORECASE)
    if m:
        t = m.group(1).strip()
    start = t.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    quote: str | None = None
    for i in range(start, len(t)):
        c = t[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif quote and c == quote:
                in_str = False
                quote = None
            continue
        if c in ('"', "'"):
            in_str = True
            quote = c
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return t[start : i + 1]
    return None


def _parse_llm_json(raw_text: str) -> tuple[dict, str | None]:
    raw_text = (raw_text or "").strip()
    if not raw_text:
        raise json.JSONDecodeError("empty response", raw_text, 0)

    try:
        out = json.loads(raw_text)
        if isinstance(out, dict):
            return out, None
        raise json.JSONDecodeError("root is not an object", raw_text, 0)
    except json.JSONDecodeError:
        pass

    sub = _extract_json_object(raw_text)
    if sub and sub != raw_text:
        try:
            out = json.loads(sub)
            if isinstance(out, dict):
                return out, "마크다운/주변 텍스트에서 JSON 객체 블록만 추출해 파싱했습니다."
        except json.JSONDecodeError:
            pass
    elif sub:
        try:
            out = json.loads(sub)
            if isinstance(out, dict):
                return out, None
        except json.JSONDecodeError:
            pass

    raise json.JSONDecodeError("no valid JSON object", raw_text, 0)


def _make_client(base_url: str) -> OpenAI:
    return OpenAI(
        api_key=os.getenv("OPENAI_API_KEY", "ollama"),
        base_url=base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
    )


_EXCLUDE_FROM_DUMP = frozenset({"id", "processed_at"})


def _processed_row_to_dict(p: ProcessedNews) -> dict:
    """DB 행 → refine 입력용 dict (스키마 필드 + 메타)."""
    out: dict = {}
    for c in p.__table__.columns:
        if c.name in _EXCLUDE_FROM_DUMP:
            continue
        v = getattr(p, c.name)
        if hasattr(v, "isoformat") and v is not None:
            out[c.name] = v.isoformat()
        else:
            out[c.name] = v
    return out


@st.cache_data(ttl=30)
def _processed_rows(limit: int) -> list[tuple[int, str, int]]:
    """(processed_id, title_snippet, raw_news_id) 최신순."""
    out: list[tuple[int, str, int]] = []
    with get_session() as session:
        rows = (
            session.query(ProcessedNews, RawNews.title)
            .join(RawNews, ProcessedNews.raw_news_id == RawNews.id)
            .order_by(ProcessedNews.id.desc())
            .limit(limit)
            .all()
        )
        for proc, title in rows:
            t = (title or "")[:120]
            out.append((proc.id, t, proc.raw_news_id))
    return out


def _load_processed(processed_id: int) -> tuple[ProcessedNews | None, str]:
    with get_session() as session:
        row = session.query(ProcessedNews).filter(ProcessedNews.id == processed_id).first()
        if not row:
            return None, ""
        title = ""
        if row.raw:
            title = row.raw.title or ""
        else:
            r = session.query(RawNews).filter(RawNews.id == row.raw_news_id).first()
            title = (r.title or "") if r else ""
        return row, title


def main() -> None:
    st.title("1-1차 요약 재가공 랩")
    st.caption(
        "`prompts/summary_refine` + `build_refine_user_message()` · DB에는 쓰지 않습니다 "
        "(미리보기·스키마 검증만)."
    )

    with st.sidebar:
        st.subheader("LLM")
        model = st.text_input(
            "모델",
            value=os.getenv("LLM_MODEL", "gemma3:latest"),
            help="Ollama 모델 태그 등",
        )
        temperature = st.slider("temperature", 0.0, 1.0, 0.3, 0.05)
        timeout = st.number_input("timeout (초)", min_value=30, max_value=600, value=180, step=30)
        max_tokens = st.number_input(
            "max_tokens (출력 상한)",
            min_value=256,
            max_value=131072,
            value=int(os.getenv("LLM_MAX_TOKENS", "8192")),
            step=256,
        )
        use_json_mode = st.checkbox(
            'response_format "json_object"',
            value=True,
            help="로컬 모델이 빈 응답을 내면 끄고 재시도.",
        )
        auto_retry = st.checkbox(
            "JSON 실패 시 자동 재시도 (temperature=0, json 모드 끔)",
            value=True,
        )
        base_url = st.text_input(
            "Base URL",
            value=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        )
        st.subheader("프롬프트")
        st.text_area(
            "시스템 프롬프트 (앞부분)",
            value=SUMMARY_REFINE_SYSTEM_PROMPT[:2200]
            + ("\n… (중략) …\n" if len(SUMMARY_REFINE_SYSTEM_PROMPT) > 2200 else ""),
            height=140,
            disabled=True,
        )
        st.metric("시스템 프롬프트 글자 수", f"{len(SUMMARY_REFINE_SYSTEM_PROMPT):,}")

    src = st.radio("입력", ["DB에서 processed 선택", "JSON 붙여넣기"], horizontal=True)
    notes = st.text_input("팀 메모 (선택)", value="", help="refine 유저 메시지 [팀 메모] 칸")

    processed_dict: dict
    ref_title: str

    if src == "DB에서 processed 선택":
        n_fetch = st.number_input("불러올 최대 개수", 10, 2000, 300, 10)
        rows = _processed_rows(int(n_fetch))
        if not rows:
            st.warning("processed_news에 행이 없습니다.")
            return
        labels = {f"id={pid} | raw={rid} | {tit[:60]}": pid for pid, tit, rid in rows}
        choice = st.selectbox("processed_news 선택", list(labels.keys()))
        pid = int(labels[choice])
        proc, ref_title = _load_processed(pid)
        if not proc:
            st.error(f"processed_news id={pid} 없음")
            return
        processed_dict = _processed_row_to_dict(proc)
        st.subheader("참고 제목 (raw 기사)")
        st.write(ref_title or "(없음)")
    else:
        ref_title = st.text_input("참고 제목 (수동)", value="", help="refine 헤더 [참고 제목]")
        raw_json = st.text_area(
            "processed JSON (객체 1개)",
            value='{\n  "summary": [],\n  "ko_title": ""\n}',
            height=280,
        )
        try:
            loaded = json.loads(raw_json)
            if not isinstance(loaded, dict):
                raise ValueError("루트는 객체여야 합니다.")
            processed_dict = loaded
        except (json.JSONDecodeError, ValueError) as e:
            st.error(f"JSON 오류: {e}")
            return

    with st.expander("refine 입력 JSON 미리보기 (일부)", expanded=False):
        preview = json.dumps(processed_dict, ensure_ascii=False, indent=2)
        st.code(preview[:12000] + ("…" if len(preview) > 12000 else ""), language="json")

    validate_schema = st.checkbox("KpopNewsSummary(Pydantic) 검증", value=True)
    run = st.button("1-1차 LLM 호출", type="primary")

    if not run:
        return

    user_message = build_refine_user_message(
        title=ref_title,
        notes=notes,
        processed=processed_dict,
    )
    client = _make_client(base_url)

    def _call_llm(*, temp: float, json_mode: bool, user_extra: str = ""):
        u = user_message + user_extra
        kwargs = dict(
            model=model,
            temperature=float(temp),
            timeout=float(timeout),
            max_tokens=int(max_tokens),
            extra_body={"keep_alive": 0},
            messages=[
                {"role": "system", "content": SUMMARY_REFINE_SYSTEM_PROMPT},
                {"role": "user", "content": u},
            ],
        )
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        return client.chat.completions.create(**kwargs)

    with st.spinner("LLM 호출 중…"):
        try:
            response = _call_llm(temp=temperature, json_mode=use_json_mode)
        except Exception as e:
            st.error(f"API 오류: {e}")
            return

    choice = response.choices[0]
    raw_text = (choice.message.content or "").strip()
    finish = getattr(choice, "finish_reason", None)

    st.subheader("원문 응답")
    st.caption(
        f"응답 길이: {len(raw_text):,}자 · finish_reason: {finish!r} "
        "(length면 max_tokens 늘리기)"
    )
    if len(raw_text) < 30:
        st.warning(
            "응답이 거의 비었습니다. 사이드바에서 **json_object 끄기**·**max_tokens 늘리기**를 시도하세요."
        )
    st.code(raw_text[:20000] if len(raw_text) > 20000 else raw_text, language="json")

    parse_hint: str | None = None
    try:
        parsed, parse_hint = _parse_llm_json(raw_text)
    except json.JSONDecodeError as err_first:
        parsed = None
        if auto_retry:
            with st.spinner("JSON 파싱 실패 → 재시도…"):
                try:
                    response2 = _call_llm(
                        temp=0.0,
                        json_mode=False,
                        user_extra="\n\n[출력 규칙] 위와 동일한 키 구조의 JSON 객체 하나만 출력. "
                        "설명·마크다운·코드펜스 금지.",
                    )
                    raw_text2 = (response2.choices[0].message.content or "").strip()
                    st.subheader("재시도 원문 응답")
                    st.caption(
                        f"응답 길이: {len(raw_text2):,}자 · "
                        f"finish_reason: {getattr(response2.choices[0], 'finish_reason', None)!r}"
                    )
                    st.code(
                        raw_text2[:20000] if len(raw_text2) > 20000 else raw_text2,
                        language="json",
                    )
                    parsed, parse_hint = _parse_llm_json(raw_text2)
                except json.JSONDecodeError as e2:
                    st.error(f"첫 응답 JSON 파싱 실패: {err_first}")
                    st.error(f"재시도 응답 JSON 파싱 실패: {e2}")
                    return
                except Exception as e2:
                    st.error(f"첫 응답 JSON 파싱 실패: {err_first}")
                    st.error(f"재시도 API/기타 오류: {e2}")
                    return
        else:
            st.error(f"JSON 파싱 실패: {err_first}")
            return

    if parsed is None:
        st.error("JSON 객체를 찾지 못했습니다.")
        return

    if parse_hint:
        st.info(parse_hint)

    st.subheader("파싱된 JSON")
    st.json(parsed)

    if not validate_schema:
        return

    try:
        validated = KpopNewsSummary(**parsed)
    except ValidationError as e:
        st.error("스키마 검증 실패")
        st.json(e.errors())
        return

    st.success("스키마 검증 통과")
    st.json(validated.model_dump())


main()
