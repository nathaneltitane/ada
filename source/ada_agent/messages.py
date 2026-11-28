# message markers and wording shared by every module

from __future__ import annotations

import re

# markers built as [  symbol  ] like frobulator's line markers

MARKER_FORMAT = "[  {}  ]"

MARKERS = {
	"information": "i",
	"action": "▷",
	"question": "?",
	"warning": "!",
	"error": "𐄂",
	"success": "✓",
	"input": ">",
}

# continuation lines line up with the text after a marker

INDENT = " " * (len(MARKER_FORMAT.format("i")) + 1)

# marker color, the header's lavender

COLOR_MARKER = "38;5;141"

PATTERN_ERRNO = re.compile(r"^\[Errno -?\d+\]\s*")

# words that keep their capital inside a sentence

WORDS_CAPITAL = ("Ollama", "ADA")

def marker_build(kind: str) -> str:

	# use to build the marker of one message kind

	return MARKER_FORMAT.format(MARKERS[kind])

def detail_format(error: object) -> str:

	# use to turn an error into a lowercase detail without a final period

	text = PATTERN_ERRNO.sub("", str(error)).strip().rstrip(".")
	if text and not text.startswith(WORDS_CAPITAL) and not text[:2].isupper():
		text = text[0].lower() + text[1:]
	return text or "unknown reason"
