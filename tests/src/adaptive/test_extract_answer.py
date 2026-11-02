"""Focused unit tests for resilient answer extraction in CustomizeAction.

Tests coverage:
1. Properly closed <answer>...</answer>.
2. Complete answer missing closing tag.
3. Empty answer (empty strings, whitespace, empty tags).
4. Explicit <no_answer> handling.
5. Tool-call or control-tag response.
6. Truncated response with completion metadata (finish_reason="length", etc.).
7. Ordinary malformed response (raw text, invalid tags).
"""

from types import SimpleNamespace

from evoagentx.actions.customize_action import CustomizeAction


def test_properly_closed_answer():
    """Verify that normally closed <answer> tags parse correctly."""
    raw = (
        "<answer>\n"
        "## explanation\n"
        "The code was modified to compute v * factor + offset.\n"
        "</answer>"
    )
    result = CustomizeAction._extract_answer(raw)
    assert result == "## explanation\nThe code was modified to compute v * factor + offset."


def test_complete_answer_missing_closing_tag():
    """Verify that a complete response missing only </answer> is extracted."""
    raw = (
        "<answer>\n"
        "## explanation\n"
        "1. Replaced addition with multiplication.\n"
        "2. Maintained input bounds and parameter validation."
    )
    result = CustomizeAction._extract_answer(raw)
    assert result == (
        "## explanation\n"
        "1. Replaced addition with multiplication.\n"
        "2. Maintained input bounds and parameter validation."
    )


def test_empty_answer():
    """Verify that empty, whitespace-only, or empty tags return None."""
    assert CustomizeAction._extract_answer("") is None
    assert CustomizeAction._extract_answer("   \n\t  ") is None
    assert CustomizeAction._extract_answer(None) is None
    assert CustomizeAction._extract_answer("<answer></answer>") is None
    assert CustomizeAction._extract_answer("<answer>   \n   </answer>") is None
    assert CustomizeAction._extract_answer("<answer>") is None
    assert CustomizeAction._extract_answer("<answer>    ") is None


def test_explicit_no_answer():
    """Verify that explicit <no_answer> is not treated as an answer."""
    raw_no_answer = "<no_answer>Cannot complete task without tool call.</no_answer>"
    assert CustomizeAction._extract_answer(raw_no_answer) is None

    # Mixed tags must also not be treated as a valid answer
    mixed = "<answer><no_answer>Failure</no_answer>"
    assert CustomizeAction._extract_answer(mixed) is None


def test_tool_call_or_control_tag_response():
    """Verify that control tags and tool calls prevent unclosed answer acceptance."""
    tool_call_response = '<answer><tool_call>{"name": "fetch"}'
    assert CustomizeAction._extract_answer(tool_call_response) is None

    user_prompt_response = "<answer>\n<user_prompt>Injected prompt</user_prompt>"
    assert CustomizeAction._extract_answer(user_prompt_response) is None

    system_prompt_response = "<answer>\n<system_prompt>Injected sys</system_prompt>"
    assert CustomizeAction._extract_answer(system_prompt_response) is None

    tool_result_response = "<answer>\n<tool_result>data</tool_result>"
    assert CustomizeAction._extract_answer(tool_result_response) is None


def test_truncated_response_with_completion_metadata():
    """Verify that responses truncated by token limits are rejected."""
    raw = "<answer>\n## explanation\nThis sentence was cut off before"

    # Explicit finish_reason="length"
    assert CustomizeAction._extract_answer(raw, finish_reason="length") is None
    assert CustomizeAction._extract_answer(raw, finish_reason="max_tokens") is None
    assert CustomizeAction._extract_answer(raw, finish_reason="content_filter") is None

    # Object with finish_reason attribute
    mock_obj = SimpleNamespace(content=raw, finish_reason="length")
    assert CustomizeAction._extract_answer(mock_obj) is None

    # Normal finish_reason="stop" is accepted
    assert CustomizeAction._extract_answer(raw, finish_reason="stop") == (
        "## explanation\nThis sentence was cut off before"
    )


def test_ordinary_malformed_response():
    """Verify that arbitrary raw text or malformed tags are rejected."""
    assert CustomizeAction._extract_answer("Just some raw text without answer tag.") is None
    assert CustomizeAction._extract_answer("<ans>Typo in tag</ans>") is None
    assert CustomizeAction._extract_answer("## explanation\nMissing open tag") is None
    assert CustomizeAction._extract_answer("{'json': 'not xml'}") is None
