from app.security.sanitize import sanitize_terminal_text, to_terminal_text


def test_escape_sequences_are_removed():
    assert sanitize_terminal_text("\x1b]0;pwned\x07hi\x1b[31mred\x1b[0m") == "]0;pwnedhi[31mred[0m"


def test_c0_and_c1_controls_are_removed_but_whitespace_kept():
    raw = "a\x00b\x08c\x0bd\x7fe\x9bf\tg\nh\ri"
    assert sanitize_terminal_text(raw) == "abcdef\tg\nh\ri"


def test_lf_is_converted_to_crlf_for_xterm():
    assert to_terminal_text("one\ntwo\r\nthree") == "one\r\ntwo\r\nthree"
