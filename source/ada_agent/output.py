# terminal output, the one place that writes lines

from __future__ import annotations

import os
import shutil
import sys
from typing import Callable

from . import screen as module_screen
from .messages import COLOR_FADED, COLOR_MARKER, COLOR_OUTPUT, INDENT, SEPARATOR_VALUES, SEPARATOR_WRAPPED, marker_build

# the blank line above the next block is only written when none sits there

state_output = {"is_spaced": True}

# colors by line kind

COLOR_KIND_OUTPUT = COLOR_OUTPUT
COLOR_KIND_SUMMARY = COLOR_FADED
COLOR_KIND_PREVIEW = COLOR_FADED

# widest a line goes without a terminal size

WIDTH_MINIMUM = len(INDENT) + 1

# readline hides these around color codes

TEXT_HIDE_START = "\001"
TEXT_HIDE_END = "\002"
TEXT_RESET = "\033[0m"

def color_check(stream) -> bool:

	# use to check that a stream takes color

	return stream.isatty() and "NO_COLOR" not in os.environ

def color_apply(code: str, text: str, is_color: bool) -> str:

	# use to color text when allowed

	return f"\033[{code}m{text}{TEXT_RESET}" if is_color and text else text

def width_get() -> int:

	# use to read the window width

	return shutil.get_terminal_size().columns

def line_overflows(column: int, length: int, width: int) -> bool:

	# use to check that text after a column goes past the window width

	return column + length > width

def text_write(text: str, stream=None) -> None:

	# use to write text as it is and flush

	stream = stream or sys.stdout
	stream.write(text)
	stream.flush()

def machine_print(text: str) -> None:

	# use to write machine output on stdout, plain and unformatted

	text_write(text + "\n", sys.stdout)

def space_set(is_spaced: bool) -> None:

	# use to tell that a blank line sits above, or does not

	state_output["is_spaced"] = is_spaced

def line_space() -> None:

	# use to write a counted blank line

	sys.stdout.flush()
	text_write("\n", sys.stderr)
	space_set(True)

def block_space() -> None:

	# use to part blocks with one blank line

	if not state_output["is_spaced"]:
		sys.stdout.flush()
		text_write("\n", sys.stderr)
	space_set(False)

def words_wrap(text: str, room: int) -> list[str]:

	# use to wrap text at words, a word longer than the room stays whole

	lines, line = [], ""
	for word in text.split(" "):
		if line and module_screen.width_measure(line) + 1 + module_screen.width_measure(word) > room:
			lines.append(line)
			line = word
		else:
			line = f"{line} {word}" if line else word
	lines.append(line)
	return lines

def lines_wrap(text: str, width: int, indent: str = INDENT) -> list[str]:

	# use to wrap one line, it ends with the separator or at a word and the next starts at the indent

	if width <= 0:
		return [indent + text]
	room = max(WIDTH_MINIMUM, width) - len(indent)
	length_separator = len(SEPARATOR_VALUES)
	length_wrapped = len(SEPARATOR_WRAPPED)
	tokens = text.split(SEPARATOR_VALUES)
	lines, line = [], ""
	for index, token in enumerate(tokens):
		length_token = module_screen.width_measure(token)
		length_after = length_wrapped if index < len(tokens) - 1 else 0
		if line and module_screen.width_measure(line) + length_separator + length_token + length_after <= room:
			line += SEPARATOR_VALUES + token
			continue
		if line:
			lines.append(indent + line + SEPARATOR_WRAPPED)
			line = ""

		# a value wider than the room wraps at its words

		if length_token + length_after > room:
			pieces = words_wrap(token, room)
			lines.extend(indent + piece for piece in pieces[:-1])
			token = pieces[-1]
		line = token
	lines.append(indent + line)
	return lines

def block_build(text: str, width: int, is_wrapped: bool = True) -> list[str]:

	# use to build the lines of text with newlines, indented

	lines = []
	for text_line in text.split("\n"):
		if not text_line:
			lines.append("")
		elif is_wrapped:
			lines.extend(lines_wrap(text_line, width))
		else:
			lines.append(INDENT + text_line)
	return lines

def message_format(kind: str, text: str, is_color: bool, width: int = 0) -> str:

	# use to put a marker before text, wrapped when a width is given

	marker = marker_build(kind)
	marker = color_apply(COLOR_MARKER, marker, is_color)
	lines = block_build(text, width, bool(width))
	if lines:
		lines[0] = f"{marker} " + lines[0][len(INDENT):]
	else:
		lines = [marker]
	return "\n".join(lines)

def detail_build(lines: list[str], width: int, is_color: bool, code: str = "", is_wrapped: bool = True) -> str:

	# use to build detail lines at the indent, wrapped or kept as they are

	lines_built = []
	for text_line in lines:
		for text_part in block_build(text_line, width, is_wrapped):
			lines_built.append(color_apply(code, text_part, is_color) if code else text_part)
	return "\n".join(lines_built)

def block_print(stream, builder: Callable[[int], str]) -> None:

	# use to write one block built per width, kept for resize repaints

	module_screen.text_built(stream, builder, width_get())
	stream.write("\n")
	stream.flush()

def message_print(kind: str, text: str, stream=None, is_color: bool | None = None) -> None:

	# use to print a message with its marker

	stream = stream or sys.stderr
	is_color = color_check(stream) if is_color is None else is_color
	block_space()
	block_print(stream, lambda width: message_format(kind, text, is_color, width))

def output_print(lines: list[str], stream=None, is_color: bool | None = None, is_wrapped: bool = True) -> None:

	# use to print command output, no marker

	stream = stream or sys.stdout
	is_color = color_check(stream) if is_color is None else is_color
	block_space()
	block_print(stream, lambda width: detail_build(lines, width, is_color, COLOR_KIND_OUTPUT, is_wrapped))

def summary_print(text: str | list[str], stream=None, is_color: bool | None = None) -> None:

	# use to print the closing summary and timings of a request, several lines together without a blank line between them

	stream = stream or sys.stderr
	is_color = color_check(stream) if is_color is None else is_color
	lines = [text] if isinstance(text, str) else list(text)
	block_space()
	block_print(stream, lambda width: detail_build(lines, width, is_color, COLOR_KIND_SUMMARY))

def detail_print(lines: list[str], stream=None, is_color: bool | None = None, code: str = "", is_wrapped: bool = True) -> None:

	# use to print detail lines under a message

	stream = stream or sys.stderr
	is_color = color_check(stream) if is_color is None else is_color
	block_space()
	block_print(stream, lambda width: detail_build(lines, width, is_color, code, is_wrapped))

def prompt_format(text: str) -> str:

	# use to put the indent before a prompt

	return INDENT + text

def prompt_print(text: str, reader: Callable[[str], str]) -> str:

	# use to ask on an input line at the indent and return the answer

	block_space()
	return reader(prompt_format(text))

def prompt_marker_build(is_color: bool, is_hidden: bool) -> str:

	# use to build the marked prompt of the main input line

	marker = marker_build("input")
	if is_color:
		text_start, text_end = (TEXT_HIDE_START, TEXT_HIDE_END) if is_hidden else ("", "")
		marker = f"{text_start}\033[{COLOR_MARKER}m{text_end}{marker}{text_start}{TEXT_RESET}{text_end}"
	return f"{marker} "
