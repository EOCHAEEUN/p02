"""
프롬프트 랩 — DB(raw_news)에 있는 기사로 요약 프롬프트만 테스트 (저장 없음)

실행: 프로젝트 루트에서
  streamlit run streamlit_app.py
→ 사이드바에서「01_prompt_lab」또는「prompt」페이지 선택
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

# 프로젝트 루트를 import 경로에 고정 (pages/ 실행 시)
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from database import RawNews, get_session
from prompts.summary import get_summary_prompts
from schemas import KpopNewsSummary

SUMMARY_SYSTEM_PROMPT, SUMMARY_USER_TEMPLATE = get_summary_prompts()


def _extract_json_object(text: str) -> str | None:
    """마크다운 펜스/앞뒤 잡담 속에서 첫 번째 완전한 JSON 객체 `{...}` 문자열을 꺼낸다."""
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
    """
    json.loads 시도 → 실패 시 추출 서브스트링으로 재시도.
    반환: (dict, 힌트 메시지 또는 None)
    """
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


@st.cache_data(ttl=30)
def _raw_rows(limit: int) -> list[tuple[int, str, str | None]]:
    """(id, title_snippet, category_hint) 최신순."""
    out: list[tuple[int, str, str | None]] = []
    with get_session() as session:
        rows = (
            session.query(RawNews)
            .order_by(RawNews.id.desc())
            .limit(limit)
            .all()
        )
        for r in rows:
            title = (r.title or "")[:120]
            hint = r.category or r.sub_category
            out.append((r.id, title, hint))
    return out


def _load_raw(raw_id: int) -> RawNews | None:
    with get_session() as session:
        return session.query(RawNews).filter(RawNews.id == raw_id).first()


def main() -> None:
    st.title("프롬프트 랩 (DB → LLM → 스키마 검증)")
    st.caption("processor와 동일한 `get_summary_prompts()` + `KpopNewsSummary` 검증. DB에는 쓰지 않습니다.")

    with st.sidebar:
        st.subheader("LLM")
        model = st.text_input(
            "모델",
            value=os.getenv("LLM_MODEL", "gemma3:latest"),
            help="Ollama 모델 태그",
        )
        temperature = st.slider("temperature", 0.0, 1.0, 0.3, 0.05)
        timeout = st.number_input("timeout (초)", min_value=30, max_value=600, value=180, step=30)
        max_tokens = st.number_input(
            "max_tokens (출력 상한)",
            min_value=256,
            max_value=131072,
            value=int(os.getenv("LLM_MAX_TOKENS", "8192")),
            step=256,
            help="짧게 잘리면 `{`만 오는 것처럼 보일 수 있음. Ollama는 여유 있게(4096~8192+).",
        )
        use_json_mode = st.checkbox(
            'response_format "json_object"',
            value=True,
            help="일부 로컬 모델(gemma 등)은 이 모드에서 출력이 비거나 `{`만 나올 수 있음. 끄고 재시도해 보세요.",
        )
        auto_retry = st.checkbox(
            "JSON 실패 시 자동 재시도 (temperature=0, json 모드 끔)",
            value=True,
        )
        base_url = st.text_input(
            "Base URL",
            value=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        )
        max_content = st.number_input("본문 최대 글자", min_value=500, max_value=8000, value=3000, step=100)

        st.subheader("프롬프트")
        st.text_area(
            "시스템 프롬프트 (앞부분)",
            value=SUMMARY_SYSTEM_PROMPT[:2500]
            + ("\n… (중략) …\n" if len(SUMMARY_SYSTEM_PROMPT) > 2500 else ""),
            height=160,
            disabled=True,
        )
        st.metric("시스템 프롬프트 글자 수", f"{len(SUMMARY_SYSTEM_PROMPT):,}")

    src = st.radio("기사 지정", ["DB 목록에서 선택", "raw_news.id 직접"], horizontal=True)
    raw_id: int
    if src == "DB 목록에서 선택":
        n_fetch = st.number_input("불러올 raw 최대 개수", 10, 2000, 300, 10)
        rows = _raw_rows(int(n_fetch))
        if not rows:
            st.warning("raw_news에 행이 없습니다.")
            return
        labels = {f"id={rid} | {tit[:70]}": rid for rid, tit, _ in rows}
        choice = st.selectbox("기사 선택", list(labels.keys()))
        raw_id = int(labels[choice])
    else:
        raw_id = int(st.number_input("raw_news.id", min_value=1, value=1, step=1))

    raw = _load_raw(int(raw_id))
    if not raw:
        st.error(f"raw_news id={raw_id} 를 찾을 수 없습니다.")
        return

    st.subheader("입력 미리보기")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**제목**")
        st.write(raw.title or "(없음)")
    with c2:
        st.markdown("**메타**")
        st.json(
            {
                "id": raw.id,
                "category": raw.category,
                "sub_category": raw.sub_category,
                "url": raw.url,
            }
        )
    body = raw.content or ""
    st.markdown(f"**본문** ({len(body):,}자, 전송 시 앞 {int(max_content)}자)")
    st.text_area("본문", value=body[:8000], height=220, disabled=len(body) > 8000)

    validate_schema = st.checkbox("KpopNewsSummary(Pydantic) 검증", value=True)
    run = st.button("LLM 호출", type="primary")

    if not run:
        return

    content = body[: int(max_content)]
    raw_hint = f"{raw.category or ''} / {raw.sub_category or ''}".strip() or "기타"
    user_message = SUMMARY_USER_TEMPLATE.format(
        title=raw.title or "",
        content=content,
        raw_category_hint=raw_hint,
    )

    client = _make_client(base_url)

    def _call_llm(
        *,
        temp: float,
        json_mode: bool,
        user_extra: str = "",
    ):
        u = user_message + user_extra
        kwargs = dict(
            model=model,
            temperature=float(temp),
            timeout=float(timeout),
            max_tokens=int(max_tokens),
            extra_body={"keep_alive": 0},
            messages=[
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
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
            "응답이 거의 비었습니다. 로컬 모델이 `json_object` 모드와 맞지 않거나, "
            "max_tokens/컨텍스트 부족일 수 있습니다. 사이드바에서 **json_object 끄기**·**max_tokens 늘리기**를 시도하세요."
        )
    st.code(raw_text[:20000] if len(raw_text) > 20000 else raw_text, language="json")

    parse_hint: str | None = None
    try:
        parsed, parse_hint = _parse_llm_json(raw_text)
    except json.JSONDecodeError as e:
        parsed = None
        err_first = e

        if auto_retry:
            with st.spinner("JSON 파싱 실패 → 재시도 (temperature=0, json 모드 OFF)…"):
                try:
                    response2 = _call_llm(
                        temp=0.0,
                        json_mode=False,
                        user_extra="\n\n[출력 규칙] 위 스키마에 맞는 JSON 객체 하나만 출력. "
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
