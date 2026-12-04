# message markers and shared wording

from __future__ import annotations

import re

# marker format around a symbol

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

# indent of continuation lines

INDENT = " " * (len(MARKER_FORMAT.format("i")) + 1)

# colors by name, 256 color codes except the terminal's faint grey

COLOR_LAVENDER = "38;5;141"
COLOR_TAN = "38;5;180"
COLOR_GREEN = "38;5;114"
COLOR_GREY = "2"
COLOR_SLATE = "38;5;237"
STYLE_BOLD = "1"

# colors by use

COLOR_MARKER = COLOR_LAVENDER
COLOR_FADED = COLOR_SLATE
COLOR_LABEL = COLOR_TAN

# label that opens every tool call line

LABEL_TOOL = "Tool"

# separator between statistic items

SEPARATOR_VALUES = " · "

# session line status while the model preloads

STATUS_PRELOAD_REQUESTED = "Preload requested"
STATUS_PRELOAD_PROGRESS = "Preload in progress"
STATUS_PRELOAD_PENDING = "Preload pending"
DETAIL_SETTINGS_READY = "settings ready"
DETAIL_WORKSPACE_READY = "workspace ready"

# session line status while a request runs

STATUS_LOAD_PROGRESS = "Load in progress"
STATUS_REQUEST_PROGRESS = "Request in progress"
STATUS_THINKING_PROGRESS = "Thinking in progress"
STATUS_ANSWER_PROGRESS = "Answer in progress"
STATUS_TOOL_PROGRESS = "Tool in progress"
STATUS_APPROVAL_PENDING = "Approval pending"
STATUS_QUESTION_PENDING = "Question pending"
STATUS_UNLOAD_PROGRESS = "Unload in progress"

# ticker beside the elapsed time, a quarter turning clockwise

TICKER_ELAPSED = ("◴", "◷", "◶", "◵")
SECONDS_TICKER = 0.25

# errno prefix of an error text

PATTERN_ERRNO = re.compile(r"^\[Errno -?\d+\]\s*")

# words that keep their capital

WORDS_CAPITAL = ("Ollama", "ADA")

def marker_build(kind: str) -> str:

	# use to build the marker of one message kind

	return MARKER_FORMAT.format(MARKERS[kind])

def detail_format(error: object) -> str:

	# use to turn an error into a short detail

	text = PATTERN_ERRNO.sub("", str(error)).strip().rstrip(".")
	if text and not text.startswith(WORDS_CAPITAL) and not text[:2].isupper():
		text = text[0].lower() + text[1:]
	return text or "unknown reason"
