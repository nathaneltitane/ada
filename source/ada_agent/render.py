# markdown and code styling for streamed answers

from __future__ import annotations

import re

from .messages import COLOR_GREEN, COLOR_GREY, COLOR_LAVENDER, COLOR_TAN, STYLE_BOLD

# style codes by use

STYLE_HEADING = f"{STYLE_BOLD};{COLOR_LAVENDER}"
STYLE_CODE = COLOR_TAN
STYLE_BULLET = COLOR_LAVENDER
STYLE_QUOTE = COLOR_GREY
STYLE_FENCE = COLOR_GREY
STYLE_KEYWORD = COLOR_LAVENDER
STYLE_STRING = COLOR_GREEN
STYLE_NUMBER = COLOR_TAN
STYLE_COMMENT = COLOR_GREY

GLYPH_BULLET = "•"
GLYPH_QUOTE = "│"

PATTERN_FENCE = re.compile(r"^(```|~~~)([A-Za-z0-9_+#.-]*)$")
PATTERN_HEADING = re.compile(r"^#{1,6}$")
PATTERN_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d[\dA-Fa-fxXoObB_.]*|.", re.S)

# languages by comment style

LANGUAGES_HASH = {"python", "py", "bash", "sh", "shell", "zsh", "console", "yaml", "yml", "toml", "ruby", "rb", "perl", "r", "make", "makefile", "cmake", "dockerfile", "conf", "ini", "nix", "elixir"}
LANGUAGES_SLASH = {"c", "h", "cpp", "c++", "cc", "hpp", "cxx", "java", "javascript", "js", "jsx", "typescript", "ts", "tsx", "go", "rust", "rs", "swift", "kotlin", "kt", "php", "csharp", "cs", "scala", "dart", "json5", "jsonc", "zig", "glsl"}
LANGUAGES_DASH = {"sql", "lua", "haskell", "hs"}

KEYWORDS = frozenset("""
and as assert async await break case catch class const continue def default del do elif else enum except export extends
false final finally fn for from func function global go if impl import in interface is lambda let loop match mod module
mut namespace new nil none not null or package pass private protected pub public raise return self static struct super
switch this throw throws trait true try type typedef typeof unsafe use using var void where while with yield
then fi done esac local echo readonly unset declare elif function
int char float double long short unsigned bool string auto template typename include define
select insert update delete create table values into join on group order by limit having
True False None
""".split())

# answer styling state

class MarkdownRender:
	def __init__(self):

		# use to start with plain text

		self.state_reset()

	def state_reset(self) -> None:

		# use to forget all styling state

		self.language: str | None = None
		self.is_bold = False
		self.is_code = False
		self.line_reset()

	def line_reset(self) -> None:

		# use to forget the state of one line

		self.style_line = ""
		self.is_comment = False
		self.quote_open = ""
		self.is_fence_line = False
		self.is_spaces_dropped = False

	@property
	def is_fenced(self) -> bool:

		# use to tell code block lines apart

		return self.language is not None

	def line_end(self) -> None:

		# use to close the line

		self.line_reset()

		# stray markers end with the line

		self.is_bold = False
		self.is_code = False

	def word_render(self, word: str, is_line_start: bool) -> tuple[str, int]:

		# use to style one word, giving text and visible width

		self.is_spaces_dropped = False

		# fence lines open and close blocks

		match_fence = PATTERN_FENCE.match(word) if is_line_start else None
		if match_fence:
			self.language = None if self.is_fenced else match_fence.group(2).lower()
			self.is_fence_line = True
			return paint(STYLE_FENCE, word), len(word)
		if self.is_fence_line:
			return paint(STYLE_FENCE, word), len(word)
		if self.is_fenced:
			return self.code_render(word), len(word)

		# line markers at the start

		if is_line_start:
			if PATTERN_HEADING.match(word):
				self.style_line = STYLE_HEADING
				self.is_spaces_dropped = True
				return "", 0
			if word in ("-", "*", "+"):
				return paint(STYLE_BULLET, GLYPH_BULLET), len(GLYPH_BULLET)
			if word == ">":
				self.style_line = STYLE_QUOTE
				return paint(STYLE_QUOTE, GLYPH_QUOTE), len(GLYPH_QUOTE)
		return self.inline_render(word)

	def inline_render(self, word: str) -> tuple[str, int]:

		# use to style bold and code spans

		list_parts = []
		text_run = ""
		count_visible = 0
		index = 0
		while index < len(word):

			# code span markers

			if word[index] == "`":
				list_parts.append(paint(self.style_current(), text_run))
				text_run = ""
				self.is_code = not self.is_code
				index += 1
				continue

			# bold markers outside code

			if not self.is_code and word.startswith("**", index) and len(word.strip("*")) > 0:
				list_parts.append(paint(self.style_current(), text_run))
				text_run = ""
				self.is_bold = not self.is_bold
				index += 2
				continue
			text_run += word[index]
			count_visible += 1
			index += 1
		list_parts.append(paint(self.style_current(), text_run))
		return "".join(list_parts), count_visible

	def style_current(self) -> str:

		# use to pick the style of plain text

		if self.is_code:
			return STYLE_CODE
		if self.style_line:
			return self.style_line
		return STYLE_BOLD if self.is_bold else ""

	def code_render(self, word: str) -> str:

		# use to highlight one word of code

		if self.is_comment:
			return paint(STYLE_COMMENT, word)
		list_parts = []
		index = 0
		while index < len(word):

			# inside a string until its quote

			if self.quote_open:
				index_end = string_end(word, index, self.quote_open)
				if index_end < 0:
					list_parts.append(paint(STYLE_STRING, word[index:]))
					break
				list_parts.append(paint(STYLE_STRING, word[index:index_end + 1]))
				self.quote_open = ""
				index = index_end + 1
				continue

			# comments run to the line end

			if comment_starts(word, index, self.language or ""):
				self.is_comment = True
				list_parts.append(paint(STYLE_COMMENT, word[index:]))
				break
			character = word[index]
			if character in "\"'`":
				self.quote_open = character
				list_parts.append(paint(STYLE_STRING, character))
				index += 1
				continue
			match_token = PATTERN_TOKEN.match(word, index)
			token = match_token.group(0)
			if token in KEYWORDS:
				list_parts.append(paint(STYLE_KEYWORD, token))
			elif token[0].isdigit():
				list_parts.append(paint(STYLE_NUMBER, token))
			else:
				list_parts.append(token)
			index = match_token.end()
		return "".join(list_parts)

def paint(style: str, text: str) -> str:

	# use to wrap text in one style

	if not text or not style:
		return text
	return f"\033[{style}m{text}\033[0m"

def string_end(word: str, index: int, quote: str) -> int:

	# use to find the closing quote

	while index < len(word):
		if word[index] == "\\":
			index += 2
			continue
		if word[index] == quote:
			return index
		index += 1
	return -1

def comment_starts(word: str, index: int, language: str) -> bool:

	# use to spot a comment marker

	text_rest = word[index:]
	if language in LANGUAGES_HASH:
		return text_rest.startswith("#")
	if language in LANGUAGES_SLASH:
		return text_rest.startswith(("//", "/*"))
	if language in LANGUAGES_DASH:
		return text_rest.startswith("--")

	# unknown languages take both at a word start

	return index == 0 and (text_rest.startswith("//") or (text_rest.startswith("#") and not text_rest.startswith("#!")))
