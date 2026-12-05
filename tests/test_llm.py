from radar.llm import _message_text


def test_message_text_joins_only_text_chunks():
    content = [
        {"type": "thinking", "thinking": ["private reasoning"]},
        {"type": "text", "text": '{"briefing":'},
        {"type": "other", "text": "ignored"},
        {"type": "text", "text": '"ready"}'},
    ]

    assert _message_text(content) == '{"briefing":"ready"}'


def test_message_text_preserves_string_content():
    assert _message_text('{"briefing":"ready"}') == '{"briefing":"ready"}'
