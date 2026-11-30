"""Sanitising untrusted tool output before it reaches the operator's terminal.

Output from scanners is partly controlled by the scanned target (banners, HTTP
titles, service names). A malicious server could embed ESC sequences to rewrite
the operator's terminal, change its title, or inject OSC clipboard sequences.
We therefore strip every C0/C1 control character except TAB, LF and CR, and
convert line endings to CRLF for xterm.js.
"""

from __future__ import annotations

import re

# Everything in C0 except \t (0x09), \n (0x0a) and \r (0x0d), plus DEL and C1 controls.
# This includes ESC (0x1b), which removes every escape sequence.
_UNSAFE_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_LINE_END = re.compile(r"\r?\n")


def sanitize_terminal_text(text: str) -> str:
    """Strip unsafe control characters from a decoded chunk of tool output."""
    return _UNSAFE_CONTROL.sub("", text)


def to_terminal_text(text: str) -> str:
    """Sanitise and convert LF line endings to CRLF (xterm.js does not add a carriage return itself)."""
    return _LINE_END.sub("\r\n", sanitize_terminal_text(text))
