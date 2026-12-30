# terminal output: the session line and the interface the agent talks to

from __future__ import annotations

import os
import re
import sys
from typing import Callable

from . import __version__, configuration as module_configuration, output as module_output, screen as module_screen
from .render import MarkdownRender
from .terminal_input import answer_match, editor_find, editor_run, question_read
from .messages import (ANSWERS_APPROVAL, ANSWERS_CONFIRM, COLOR_FADED, COLOR_LABEL, COLOR_MARKER, DETAIL_PREVIEW_MORE, ERROR_EDIT_DROPPED, ERROR_EDIT_EDITOR, ERROR_REFUSED, INDENT, ITEM_OPTION, LABEL_TOOL,
	LABEL_VERSION, MESSAGE_RESULT_SHORTENED, PROMPT_ALLOW, PROMPT_ANSWER, PROMPT_ANSWER_OPTIONS, PROMPT_KEEP, QUESTION_CHOICES, QUESTION_CHOICE_DIFF,
	QUESTION_CHOICE_EDIT, SEPARATOR_VALUES, STATUS_ANSWER_PROGRESS, STATUS_APPROVAL_PENDING, STATUS_QUESTION_PENDING, STATUS_REQUEST_PROGRESS,
	STATUS_THINKING_PROGRESS, STATUS_TOOL_PROGRESS, STYLE_BOLD, UNIT_SECOND, UNIT_SECONDS, WARNING_ALWAYS_RISK, WARNING_DECLINED_UNATTENDED,
	detail_format)

# a chat's session key

WORKSPACE_CHAT = "chat"

# session line pieces

BRACKET_LEFT = "[ "
BRACKET_RIGHT = " ]"
GLYPH_RULE = "─"
MARKER_CUT = "..."
LENGTH_RULE_MINIMUM = 3

def header_build(text_information: str, text_path: str, text_session: str, width: int, is_color: bool) -> str:

	# use to build the session line

	color_start, color_end = (f"\033[{COLOR_MARKER}m", "\033[0m") if is_color else ("", "")
	length_brackets = len(BRACKET_LEFT) + len(BRACKET_RIGHT)
	room_session = width - 2 * length_brackets - len(text_session) - 2 - LENGTH_RULE_MINIMUM - len(text_information)
	text_session_visible = text_session if room_session > len(MARKER_CUT) + 2 * LENGTH_RULE_MINIMUM and width >= LENGTH_RULE_MINIMUM + 1 + length_brackets + len(text_session) else "..."
	text_part_session = f"{color_start}{BRACKET_LEFT}{color_end}{text_session_visible}{color_start}{BRACKET_RIGHT}{color_end}"
	room = width - 2 * length_brackets - len(text_session_visible) - 2 - LENGTH_RULE_MINIMUM - len(text_information)

	# narrow terminal shortens the path

	if len(text_path) > room:
		text_path = MARKER_CUT + text_path[len(text_path) - room + len(MARKER_CUT):] if room > len(MARKER_CUT) else ""
	if not text_path and room <= len(MARKER_CUT):
		count_rule = max(LENGTH_RULE_MINIMUM, width - length_brackets - len(text_session_visible) - 1)
		return f"{color_start}{GLYPH_RULE * count_rule}{color_end} {text_part_session}"
	text_left = text_information + text_path
	count_rule = max(LENGTH_RULE_MINIMUM, width - 2 * length_brackets - len(text_left) - len(text_session_visible) - 2)
	return (f"{color_start}{BRACKET_LEFT}{color_end}{text_left}{color_start}{BRACKET_RIGHT} {GLYPH_RULE * count_rule}{color_end} "
		f"{text_part_session}")

def header_line(root: str, id_session: str, is_color: bool, text_status: str, width: int) -> str:

	# use to build the session line

	# a chat has no directory, its session key is only the name in the record

	text_place = "" if root == WORKSPACE_CHAT else root
	text_information = LABEL_VERSION.format(__version__) + (SEPARATOR_VALUES if text_place or text_status else "")
	text_line = header_build(text_information, text_status or text_place, id_session, width, is_color)
	if text_status and text_status not in text_line:

		# keep the current step visible ahead of the session id

		room = max(0, width - len(BRACKET_LEFT) - len(BRACKET_RIGHT))
		text_visible = text_status if len(text_status) <= room else text_status[:max(0, room - 1)] + MARKER_CUT
		text_line = (BRACKET_LEFT + text_visible + BRACKET_RIGHT)[:width]
		if is_color:
			text_line = f"\033[{COLOR_MARKER}m{text_line}\033[0m"
	return text_line

def header_print(root: str, id_session: str, is_color: bool, text_status: str = "", is_final: bool = True) -> None:

	# use to print the session line

	# under the wrapper the session line has its own row

	if module_screen.screen_active():
		module_screen.header_draw(lambda width: header_line(root, id_session, is_color, text_status, width))
		return
	text_clear = "\r\033[K" if sys.stdout.isatty() else ""
	module_output.text_write(text_clear, sys.stdout)
	module_screen.text_built(sys.stdout, lambda width: header_line(root, id_session, is_color, text_status, width), module_output.width_get())
	module_output.text_write("\n\n" if is_final else "", sys.stdout)

def elapsed_build(seconds: int) -> str:

	# use to write the elapsed time at a fixed width

	return f"{seconds:2d} {UNIT_SECOND if seconds == 1 else UNIT_SECONDS}"

def sentence_build(text: str) -> str:

	# use to turn a lowercase detail into a sentence

	text = text.strip().rstrip(".")
	return f"{text[:1].upper()}{text[1:]}." if text else ""

# terminal interface

class Terminal:
	def __init__(self, configuration: dict, interactive: bool = True):

		# use to set up the terminal

		self.configuration, self.interactive = configuration, interactive
		setting_color = configuration.get("color", "auto")
		self.color = setting_color == "always" or (setting_color == "auto" and module_output.color_check(sys.stdout))
		self._streaming = False
		self._thinking = False

		# the session line follows what happens

		self.on_phase: Callable[[str], None] | None = None

		# blank line sits above

		module_output.space_set(True)

		# indent answers on a terminal, or when color is forced

		self.is_indented = sys.stdout.isatty() or setting_color == "always"
		self._line_start = True
		self._column = 0
		self._word = ""
		self._spaces = ""

		# markdown styling on color terminals

		self.render = MarkdownRender()

	def phase_set(self, text: str) -> None:

		# use to pass the current activity to the session line

		if self.on_phase is not None:
			self.on_phase(text)

	def line_space(self) -> None:

		# use to write a counted blank line

		module_output.line_space()

	def _color(self, code: str, text: str) -> str:

		# use to color text when allowed

		return module_output.color_apply(code, text, self.color)

	def stream(self, text: str) -> None:

		# use to print streamed text

		self.phase_set(STATUS_ANSWER_PROGRESS)
		if self._thinking:
			self.thinking_end()
			module_output.text_write("\n\n")
			self._streaming = False
			module_output.space_set(True)
		if not self._streaming:
			module_output.block_space()
			self._streaming = True
			self._line_start, self._column, self._word, self._spaces = True, 0, "", ""
			self.render.state_reset()
		if self.is_indented:
			text = self.text_indent(text)
		module_output.text_write(text)

	def thinking_stream(self, text: str) -> None:

		# use to print streamed thinking, dimmed

		self.phase_set(STATUS_THINKING_PROGRESS)
		if not self._thinking:
			self.stream_end()
			module_output.block_space()
			self._thinking, self._streaming = True, True
			self._line_start, self._column, self._word, self._spaces = True, 0, "", ""
		if self.is_indented:
			text = self.text_indent(text)
		module_output.text_write(self._color(COLOR_FADED, text) if text else "")

	def thinking_end(self) -> None:

		# use to write the last thinking word

		if self.is_indented:
			text_word = self.word_flush()
			if text_word:
				module_output.text_write(self._color(COLOR_FADED, text_word))
		self._thinking = False

	def text_indent(self, text: str) -> str:

		# use to indent and wrap answer lines

		list_parts = []
		for character in text:
			if character == "\n":
				list_parts.append(self.word_flush())
				list_parts.append("\n")
				self._line_start, self._column, self._spaces = True, 0, ""
				self.render.line_end()
			elif character == " ":
				list_parts.append(self.word_flush())
				self._spaces += " "
			else:
				self._word += character
		return "".join(list_parts)

	def line_begin(self) -> str:

		# use to put the indent at the start of an answer line

		if not self._line_start:
			return ""
		self._line_start, self._column = False, len(INDENT)
		return INDENT

	def word_flush(self) -> str:

		# use to write the waiting word

		text_word, self._word = self._word, ""
		if not text_word:
			return ""
		is_line_start = self._line_start
		text = self.line_begin()
		text_spaces, self._spaces = self._spaces, ""

		# spaces after a hidden marker go

		if self.render.is_spaces_dropped:
			text_spaces = ""
		length_word = len(text_word)

		# answers get markdown styling, thinking stays plain

		is_rendered = self.color and not self._thinking
		if is_rendered:
			text_word, length_word = self.render.word_render(text_word, is_line_start)

		# code lines keep their length

		is_wrapped = not (is_rendered and (self.render.is_fenced or self.render.is_fence_line))
		if is_wrapped and self._column > len(INDENT) and module_output.line_overflows(self._column, len(text_spaces) + length_word, module_output.width_get()):
			text += "\n" + INDENT
			self._column = len(INDENT)
			text_spaces = ""
		self._column += len(text_spaces) + length_word
		return text + text_spaces + text_word

	def stream_end(self) -> None:

		# use to finish the streamed line

		if self._thinking:
			self.thinking_end()
		elif self._streaming and self.is_indented:
			module_output.text_write(self.word_flush())
		if self._streaming:
			module_output.text_write("\n")
			self._streaming = False

	def message_show(self, kind: str, text: str, stream=None) -> None:

		# use to print a message with its marker

		self.stream_end()
		module_output.message_print(kind, text, stream, self.color)

	def summary_show(self, text: str | list[str]) -> None:

		# use to print the closing summary of a request, faded and indented without a marker

		self.stream_end()
		module_output.summary_print(text, sys.stderr, self.color)

	def output_show(self, lines: list[str], is_wrapped: bool = True) -> None:

		# use to print command output, indented and dim without a marker

		self.stream_end()
		module_output.output_print(lines, sys.stdout, self.color, is_wrapped)

	def information_show(self, text: str) -> None:

		# use to print an information note

		self.message_show("information", text)

	def tool_announce(self, summary: str) -> None:

		# use to announce a tool call

		match = PATTERN_SUMMARY.match(summary)
		name_tool, text_argument = match.groups() if match else (summary, "")
		self.phase_set(STATUS_TOOL_PROGRESS + SEPARATOR_VALUES + name_tool)
		if self.configuration["verbosity"] < 1:
			return
		text = self._color(COLOR_LABEL, LABEL_TOOL) + SEPARATOR_VALUES + self._color(STYLE_BOLD, name_tool)
		if text_argument:
			text += SEPARATOR_VALUES + text_argument
		self.message_show("action", text)

	def result_show(self, text_raw: str, is_truncated: bool, seconds_elapsed: float) -> None:

		# use to show a tool result

		self.phase_set(STATUS_REQUEST_PROGRESS)
		level_verbosity = self.configuration["verbosity"]

		# the result sits apart from its call

		if level_verbosity >= 2:
			self.stream_end()
		if level_verbosity >= 3:
			module_output.detail_print(text_raw.splitlines(), sys.stderr, self.color, is_wrapped=False)
		elif level_verbosity == 2:

			# the first lines of the result, then how many more

			lines_result = text_raw.strip("\n").splitlines()
			count_limit = self.configuration["preview_lines"]
			lines_shown = lines_result[:count_limit]
			if len(lines_result) > count_limit:
				lines_shown.append(DETAIL_PREVIEW_MORE.format(len(lines_result) - count_limit))
			if lines_shown:
				module_output.detail_print(lines_shown, sys.stderr, self.color, module_output.COLOR_KIND_PREVIEW, is_wrapped=False)
		if level_verbosity >= 1 and is_truncated:
			self.message_show("information", MESSAGE_RESULT_SHORTENED.format(len(text_raw), self.configuration["tool_characters"]))

	def denial_show(self, summary: str, reason: str) -> None:

		# use to show a refused call

		self.phase_set(STATUS_REQUEST_PROGRESS)
		self.message_show("error", ERROR_REFUSED.format(summary, detail_format(reason)))

	def approval_ask(self, summary: str, reason: str, text_diff: str, details: dict | None = None) -> str:

		# use to ask for approval

		self.phase_set(STATUS_APPROVAL_PENDING)
		details = details if details is not None else {}
		self.message_show("question", f"{summary}\n{sentence_build(reason)}")
		lines_diff = text_diff.splitlines()[:LINES_DIFF_SHOWN]
		if lines_diff:
			module_output.detail_print(lines_diff, sys.stderr, self.color, is_wrapped=False)
		if not self.interactive:
			self.message_show("warning", WARNING_DECLINED_UNATTENDED)
			return "no"

		# offer the full diff when some is hidden

		lines_full = str(details.get("diff_full") or "").splitlines()
		is_longer = len(lines_full) > len(lines_diff)

		# offer editing for file changes

		is_editable = isinstance(details.get("content"), str) and bool(editor_find())
		text_choices = QUESTION_CHOICES + (QUESTION_CHOICE_DIFF if is_longer else "") + (QUESTION_CHOICE_EDIT if is_editable else "")
		while True:
			try:
				answer = module_output.prompt_print(PROMPT_ALLOW.format(text_choices), question_read).strip().lower()
			except (EOFError, KeyboardInterrupt):
				return "no"
			if is_longer and answer in ("d", "diff"):
				module_output.line_space()
				module_output.detail_print(lines_full, sys.stderr, self.color, is_wrapped=False)
				continue
			if is_editable and answer in ("e", "edit"):
				text_edited = self.content_edit(details["content"], str(details.get("path") or ""))

				# a failed edit asks again

				if text_edited is None:
					continue

				# an unchanged draft is a plain yes

				if text_edited == details["content"]:
					return "yes"
				details["content_edited"] = text_edited
				return "edited"

			# an answer that means nothing asks again

			answer_meant = answer_match(answer, ANSWERS_APPROVAL)
			if answer_meant is not None:
				return answer_meant

	def approval_confirm(self, summary: str, kind_risk: str) -> bool:

		# use to confirm always for a risky call

		self.phase_set(STATUS_APPROVAL_PENDING)
		self.message_show("warning", WARNING_ALWAYS_RISK.format(summary, kind_risk))
		try:

			# an answer that means nothing asks again

			while (answer := answer_match(module_output.prompt_print(PROMPT_KEEP, question_read), ANSWERS_CONFIRM)) is None:
				pass
		except (EOFError, KeyboardInterrupt):
			return False
		return answer == "yes"

	def content_edit(self, text: str, path: str) -> str | None:

		# use to let the user change a proposed file

		directory_draft = os.path.join(module_configuration.data_locate(), "cache")

		# keep the extension for editor highlighting

		path_draft = os.path.join(directory_draft, "approval-draft" + os.path.splitext(path)[1])
		try:
			os.makedirs(directory_draft, mode=0o700, exist_ok=True)
			with open(path_draft, "w", encoding="utf-8") as handle:
				handle.write(text)
			result_editor = editor_run(editor_find() + [path_draft])
			with open(path_draft, encoding="utf-8") as handle:
				text_edited = handle.read()
		except (OSError, UnicodeDecodeError) as error:
			self.message_show("error", ERROR_EDIT_DROPPED.format(detail_format(error)))
			return None
		if result_editor.returncode != 0:
			self.message_show("error", ERROR_EDIT_EDITOR.format(result_editor.returncode))
			return None
		return text_edited

	def question_answer(self, question: str, options: list[str]) -> str | None:

		# use to put the model's question to the user

		self.phase_set(STATUS_QUESTION_PENDING)

		if not self.interactive:
			return None
		self.stream_end()
		self.message_show("question", question)
		if options:
			module_output.detail_print([ITEM_OPTION.format(number, option) for number, option in enumerate(options, 1)], sys.stderr, self.color)
		try:
			answer = module_output.prompt_print(PROMPT_ANSWER + (PROMPT_ANSWER_OPTIONS if options else "") + ": ", question_read).strip()
		except (EOFError, KeyboardInterrupt):
			return None

		# numbers pick an option

		if answer.isdigit() and 1 <= int(answer) <= len(options):
			return options[int(answer) - 1]
		return answer

# diff lines shown before the question

LINES_DIFF_SHOWN = 30

# a call summary: the tool name with its optional [flags], then the argument

PATTERN_SUMMARY = re.compile(r"^(\w+(?:\[[^\]]*\])?)\s*(.*)$", re.DOTALL)
