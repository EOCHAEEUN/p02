"""SUMMARY_USER_PROMPT .format() 이 깨지지 않는지 회귀 방지."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def test_summary_user_template_format_with_braces_in_json_skeleton() -> None:
    from prompts.summary import get_summary_prompts

    _, user_template = get_summary_prompts()
    out = user_template.format(
        title="제목",
        content="본문" * 10,
        raw_category_hint="힌트",
    )
    assert "{title}" not in out
    assert "제목" in out
    assert "summary" in out
