# command line and terminal output

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from typing import Callable

from . import __version__, configuration as module_configuration, memory as module_memory, ollama as module_ollama, permissions as module_permissions
from . import output as module_output, screen as module_screen, symbols as module_symbols
from .agent import KIND_APPROVAL, KIND_CONTEXT_FULL, KIND_DONE, KIND_LENGTH, KIND_STEP_LIMIT, Agent
from .filesystem import OutsideRootsError, PathError, Workspace
from .messages import (COLOR_FADED, COLOR_LABEL, COLOR_MARKER, DETAIL_INSTALLED_NONE, DETAIL_INSTRUCTIONS_CHAT, DETAIL_PLACE_CHAT,
	DETAIL_PLACE_DIRECTORY, DETAIL_PREVIEW_MORE, DETAIL_SETTINGS_READY, DETAIL_TOPIC_DESCRIPTION, DETAIL_WORKSPACE_READY, ERROR_COMMAND_UNKNOWN,
	ERROR_EDIT_DROPPED, ERROR_EDIT_EDITOR, ERROR_MODEL_MISSING, ERROR_MODEL_UNLOAD, ERROR_REFUSED, ERROR_ROOT_REFUSED, ERROR_SANDBOX_START, ERROR_SAVE_EMPTY,
	ERROR_SESSION_MISSING, ERROR_SESSION_SAVE, ERROR_TOPIC_EDITOR, ERROR_TOPIC_OPEN, ERROR_TYPE_BOOLEAN, ERROR_TYPE_DURATION,
	ERROR_UNEXPECTED, FORMAT_SESSION_STORED, FORMAT_SESSION_TIME, HELP_DESCRIPTION, HELP_GROUP_PROFILE, HELP_OPTION_CHAT, HELP_OPTION_IGNORE,
	HELP_OPTION_JSON_STATISTICS, HELP_OPTION_MODEL, HELP_OPTION_NO_SESSION, HELP_OPTION_PRELOAD, HELP_OPTION_PROMPT, HELP_OPTION_RESUME,
	HELP_OPTION_ROOT, HELP_OPTION_SAVE, HELP_OPTION_THINK, HELP_OPTION_VERBOSITY, HELP_OPTION_WORKSPACE, INDENT, ITEM_CONTEXT_MEASURED,
	ITEM_CONTEXT_PERCENT, ITEM_CONTEXT_TRIM, ITEM_CONTEXT_USE, ITEM_OPTION, ITEM_SESSIONS_COUNT, ITEM_SESSIONS_NONE, ITEM_SESSION_LINE, ITEM_SETTING,
	ITEM_TOPICS_HINT, ITEM_TOPICS_NONE, LABEL_CONTEXT, LABEL_DATA_FOLDER, LABEL_INSTALLED, LABEL_INSTRUCTIONS, LABEL_ITEM_APPROVALS, LABEL_ITEM_BYTES,
	LABEL_ITEM_GENERATED, LABEL_ITEM_INFERENCE, LABEL_ITEM_TOOLS, LABEL_ITEM_WAITING, LABEL_MEMORY, LABEL_MODEL, LABEL_PRELOAD, LABEL_PRELOAD_SHARED,
	LABEL_SESSIONS, LABEL_SETTINGS, LABEL_SETTINGS_FOLDER, LABEL_STATE_OFF, LABEL_STATE_ON, LABEL_STATISTICS_LAST, LABEL_STATISTICS_SESSION,
	LABEL_TIMING_LOAD, LABEL_TIMING_PROMPT, LABEL_TOOL, LABEL_TOPICS, LABEL_VERSION, LENGTH_SESSION_PREVIEW, MESSAGE_MODEL_LOADED, MESSAGE_MODEL_SET,
	MESSAGE_MODEL_UNLOADED, MESSAGE_PRELOAD_BACKGROUND, MESSAGE_READY, MESSAGE_RESULT_SHORTENED, MESSAGE_SESSION_RESUMED, MESSAGE_SESSION_SAVED,
	MESSAGE_SESSION_STARTED, MESSAGE_SETTINGS_SAVED, MESSAGE_STEPS_REPAIRED, MESSAGE_TOPIC_CREATED, MESSAGE_TOPIC_SAVED, MESSAGE_TOPIC_UNCHANGED,
	MESSAGE_TRUST_EFFECT, PROMPT_ALLOW, PROMPT_ANSWER, PROMPT_ANSWER_OPTIONS, PROMPT_KEEP, PROMPT_TRUST, QUESTION_CHOICES, QUESTION_CHOICE_DIFF,
	QUESTION_CHOICE_EDIT, QUESTION_TRUST, SECONDS_TICKER, SEPARATOR_LISTED, SEPARATOR_VALUES, STATUS_ANSWER_PROGRESS, STATUS_APPROVAL_PENDING,
	STATUS_DONE, STATUS_FAILED, STATUS_INTERRUPTED, STATUS_STOPPED, STATUS_UNCHECKED, STATUS_LOAD_PROGRESS, STATUS_MAP_DONE, STATUS_MAP_PROGRESS, STATUS_PRELOAD_PENDING, STATUS_PRELOAD_PROGRESS, STATUS_PRELOAD_REQUESTED,
	STATUS_QUESTION_PENDING, STATUS_REQUEST_PROGRESS, STATUS_THINKING_PROGRESS, STATUS_TOOL_PROGRESS, STATUS_UNLOAD_PROGRESS, STYLE_BOLD,
	TICKER_ELAPSED, UNIT_FILES, UNIT_MESSAGE, UNIT_PASS, UNIT_SECOND, UNIT_SECONDS, UNIT_SECONDS_DECIMAL, UNIT_TOOL, VALUE_SETTING_NONE,
	WARNING_ALWAYS_RISK, WARNING_DECLINED_UNATTENDED, WARNING_INSTRUCTIONS_KEPT, WARNING_MODEL_UNCHECKED,
	WARNING_PRELOAD_FAILED, count_build, detail_format, items_join)
from .messages import (DETAIL_DONE, DETAIL_FAILED, DETAIL_INTERRUPTED, DETAIL_STOP_APPROVAL, DETAIL_STOP_CONTEXT_FULL, DETAIL_STOP_LENGTH,
	DETAIL_STOP_STEP_LIMIT, DETAIL_UNCHECKED, FORMAT_STATUS_CODE, FORMAT_STATUS_MESSAGE, LABEL_STOP_APPROVAL, LABEL_STOP_CONTEXT_FULL, LABEL_STOP_LENGTH,
	LABEL_STOP_STEP_LIMIT)
from .ollama import OllamaError, OllamaUnreachableError
from .render import MarkdownRender
from .sandbox import sandbox_check
from .session import SessionError, SessionStore
from .statistics import Statistics
from .tools import Tools

# preload wait for ollama

SECONDS_OLLAMA_WAIT = 120
SECONDS_OLLAMA_RETRY = 5

# shortest model wait the done line names

SECONDS_WAITING_SHOWN = 1.0

# exit codes of a request: done, stopped or failed, and stopped by Ctrl+C as shells report it

CODE_DONE = 0
CODE_STOPPED = 1
CODE_FAILED = 1
CODE_INTERRUPTED = 130

# label and reason of each early stop

STOPS_SHOWN = {
	KIND_CONTEXT_FULL: (LABEL_STOP_CONTEXT_FULL, DETAIL_STOP_CONTEXT_FULL),
	KIND_LENGTH: (LABEL_STOP_LENGTH, DETAIL_STOP_LENGTH),
	KIND_APPROVAL: (LABEL_STOP_APPROVAL, DETAIL_STOP_APPROVAL),
	KIND_STEP_LIMIT: (LABEL_STOP_STEP_LIMIT, DETAIL_STOP_STEP_LIMIT),
}


def outcome_build(result: dict) -> tuple[str, str, str, int]:

	# use to find the status, message kind, message line and exit code of a finished request

	if result["kind"] == KIND_DONE and result["checked"]:
		return STATUS_DONE, "information", DETAIL_DONE, CODE_DONE
	if result["kind"] == KIND_DONE:
		return STATUS_UNCHECKED, "warning", DETAIL_UNCHECKED, CODE_DONE
	label_stop, detail_stop = STOPS_SHOWN[result["kind"]]
	return STATUS_STOPPED.format(label_stop), "warning", detail_stop.format(result["value"]), CODE_STOPPED

HELP = """/help            show this help
/cd [directory]  switch directory and start a new session, a plain 'cd directory' works too
/statistics      statistics for the last request and the session, also /stats or /info
/context         context use, measured and estimated
/history         read back the conversation in a pager, also Page Up
/reset           start a fresh session in this directory
/save            save the session now, it also saves after every step
/sessions        list the sessions of this directory
/resume [id]     resume the latest or a given session
/model [model]   show or set the model for this session
/unload          free the model's memory, the next request loads it again
/configuration   settings and file locations, also /config
/memory [topic]  show the memory index, or edit a topic in your editor
/exit            end the session"""

# help for chat sessions

HELP_CHAT = "\n".join(line for line in HELP.splitlines() if not line.startswith(("/cd ", "/memory "))).replace(" in this directory", "").replace(" of this directory", "")
WORKSPACE_CHAT = "chat"

# commands for tab completion

COMMANDS = [line.split()[0] for line in HELP.splitlines()] + ["/quit"]

# short names people type

ALIASES = {"/stats": "/statistics", "/info": "/statistics", "/config": "/configuration"}
COMMANDS_CHAT = [line.split()[0] for line in HELP_CHAT.splitlines()] + ["/quit"]
commands_active = COMMANDS

def command_complete(text, state):

	# use to complete slash commands

	import readline
	text_line = readline.get_line_buffer()
	if not text_line.startswith("/") or " " in text_line[:readline.get_begidx()]:
		return None
	list_matches = [command for command in commands_active if command.startswith(text)]
	return list_matches[state] if state < len(list_matches) else None

# Page Up and the mark it leaves in the line

KEY_PAGE_UP = "\\e[5~"
CHARACTER_PAGER = "\ue000"

# readline setting for completion lists

CONFIGURATION_READLINE_AMBIGUOUS = "set show-all-if-ambiguous on"

def completion_setup(commands: list[str] = COMMANDS):

	# use to bind tab to slash command completion

	global commands_active
	commands_active = commands
	try:
		import readline
	except ImportError:
		return
	readline.set_completer(command_complete)

	# keep the slash inside the word

	readline.set_completer_delims(readline.get_completer_delims().replace("/", ""))
	readline.parse_and_bind("tab: complete")
	readline.parse_and_bind(CONFIGURATION_READLINE_AMBIGUOUS)

	# Page Up marks the draft and hands it back for the pager

	if module_screen.screen_active():
		readline.parse_and_bind(f'"{KEY_PAGE_UP}": "{CHARACTER_PAGER}\\n"')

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

	# a chat has no folder, its session key is only the name in the record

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

# prompt waiting for input

state_input = {"prompt": None}

def prompt_visible(prompt: str) -> str:

	# use to drop readline markers

	return prompt.replace("\001", "").replace("\002", "")

def input_read(prompt: str) -> str:

	# use to read a line, Page Up pages back and keeps the draft

	text_draft = ""
	index_point = 0
	while True:
		text_line = input_once(prompt, text_draft, index_point)
		if CHARACTER_PAGER not in text_line:
			return text_line
		index_point = text_line.index(CHARACTER_PAGER)
		text_draft = text_line.replace(CHARACTER_PAGER, "")
		history_drop_last()
		history_show()

def input_once(prompt: str, text_draft: str, index_point: int) -> str:

	# use to read and record one line

	state_input["prompt"] = prompt
	text_line = None
	draft_put(text_draft, index_point)
	try:
		text_line = input(prompt)
		return text_line
	finally:
		state_input["prompt"] = None

		# record what readline drew, a paging line is not part of the conversation

		if text_line is not None:
			if CHARACTER_PAGER not in text_line:
				module_screen.text_record(prompt_visible(prompt) + text_line + "\n")
		else:
			module_screen.text_record(prompt_visible(prompt) + input_buffer()[0])

def history_drop_last() -> None:

	# use to keep the paging line out of the Up arrow history

	readline = sys.modules.get("readline")
	if readline is None:
		return
	count_items = readline.get_current_history_length()
	if count_items > 0 and CHARACTER_PAGER in (readline.get_history_item(count_items) or ""):
		readline.remove_history_item(count_items - 1)

def draft_put(text_draft: str, index_point: int) -> None:

	# use to put a draft back in the next prompt, cursor where it was

	readline = sys.modules.get("readline")
	if readline is None:
		return
	if not text_draft:
		readline.set_pre_input_hook(None)
		return

	def draft_insert() -> None:

		# use to type the draft once

		readline.set_pre_input_hook(None)
		readline.insert_text(text_draft)
		library = readline_library()
		if library is not None:
			try:
				import ctypes
				ctypes.c_int.in_dll(library, "rl_point").value = len(text_draft[:index_point].encode("utf-8"))
			except (ValueError, AttributeError):
				pass
		readline.redisplay()

	readline.set_pre_input_hook(draft_insert)

def readline_library():

	# use to reach readline's own variables, none when it cannot load

	try:
		import ctypes
		import ctypes.util
		return ctypes.CDLL(ctypes.util.find_library("readline") or "libreadline.so.8")
	except (OSError, ImportError):
		return None

def history_show() -> None:

	# use to page back through the conversation and repaint after

	text_reason = module_screen.pager_show()
	if text_reason:
		module_output.message_print("information", text_reason, sys.stdout)
		return
	module_screen.screen_repaint(lambda: ("", 0))

def input_buffer() -> tuple[str, int]:

	# use to get typed text and cursor

	readline = sys.modules.get("readline")
	if readline is None:
		return "", 0
	text_typed = readline.get_line_buffer()
	count_point = len(text_typed)

	# readline cursor byte offset

	library = readline_library()
	if library is not None:
		try:
			import ctypes
			bytes_typed = text_typed.encode("utf-8")
			count_point = len(bytes_typed[:ctypes.c_int.in_dll(library, "rl_point").value].decode("utf-8", "ignore"))
		except (ValueError, AttributeError, TypeError):
			pass
	return text_typed, module_screen.width_measure(text_typed[:count_point])

def input_state() -> tuple[str, int]:

	# use to describe the waiting input

	prompt = state_input["prompt"]
	if prompt is None:
		return "", 0
	text_prompt = prompt_visible(prompt)
	text_typed, column_point = input_buffer()
	return text_prompt + text_typed, module_screen.width_measure(text_prompt) + column_point

def screen_redraw_setup() -> bool:

	# use to repaint on request

	if not module_screen.screen_setup():
		return False

	def screen_redraw(number_signal: int, frame_stack: object) -> None:

		# repaint for the new size

		module_screen.screen_repaint(input_state)

	signal.signal(module_screen.SIGNAL_REPAINT, screen_redraw)
	return True

def editor_run(command: list[str]) -> subprocess.CompletedProcess:

	# use to run the editor

	with module_screen.screen_lent():
		result = subprocess.run(command)
	module_screen.screen_repaint(input_state)
	return result

def echo_set(is_echo: bool) -> list | None:

	# use to hide typing while the session line is redrawn, returns the settings to put back

	try:
		import termios
		settings = termios.tcgetattr(sys.stdin)
		settings_new = list(settings)
		settings_new[3] = settings_new[3] | termios.ECHO if is_echo else settings_new[3] & ~termios.ECHO
		termios.tcsetattr(sys.stdin, termios.TCSANOW, settings_new)
		return settings
	except (ImportError, OSError, ValueError, AttributeError):
		return None

def echo_restore(settings: list | None) -> None:

	# use to put terminal settings back

	if settings is None:
		return
	try:
		import termios
		termios.tcsetattr(sys.stdin, termios.TCSANOW, settings)
	except (ImportError, OSError, ValueError):
		pass

def editor_find() -> list[str]:

	# use to find the user's editor command

	command_editor = shlex.split(os.environ.get("VISUAL") or os.environ.get("EDITOR") or "")
	if not command_editor or not shutil.which(command_editor[0]):
		return []
	return command_editor

def command_expand(command: str, commands: list[str]) -> str:

	# use to expand a unique short command, /stats runs /statistics

	command = ALIASES.get(command, command)
	if command in commands:
		return command
	matches = [name_command for name_command in commands if name_command.startswith(command)]
	return matches[0] if len(matches) == 1 else command

# settings the configuration command leaves out

SETTINGS_HIDDEN = ("system", "context_auto", "output_set")

def setting_format(value: object) -> str:

	# use to write a setting value as plain words

	if isinstance(value, bool):
		return LABEL_STATE_ON if value else LABEL_STATE_OFF
	if isinstance(value, (list, tuple)):
		return SEPARATOR_LISTED.join(str(item) for item in value) or VALUE_SETTING_NONE
	if isinstance(value, dict):
		return SEPARATOR_LISTED.join(ITEM_SETTING.format(name_item, setting_format(value_item)) for name_item, value_item in value.items()) or VALUE_SETTING_NONE
	if value is None or value == "":
		return VALUE_SETTING_NONE
	return str(value)

def session_line_build(entry_session: dict) -> str:

	# use to write one session as an item line

	text_updated = entry_session["updated"]
	try:
		text_updated = time.strftime(FORMAT_SESSION_TIME, time.strptime(text_updated, FORMAT_SESSION_STORED))
	except ValueError:
		pass
	items_session = [count_build(entry_session["messages"], *UNIT_MESSAGE), text_updated]
	if entry_session["preview"]:
		items_session.append(entry_session["preview"][:LENGTH_SESSION_PREVIEW])
	return items_join(ITEM_SESSION_LINE.format(entry_session["id"]), items_session)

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
				answer = module_output.prompt_print(PROMPT_ALLOW.format(text_choices), input_read).strip().lower()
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
			return {"y": "yes", "yes": "yes", "a": "always", "always": "always"}.get(answer, "no")

	def approval_confirm(self, summary: str, kind_risk: str) -> bool:

		# use to confirm always for a risky call

		self.phase_set(STATUS_APPROVAL_PENDING)
		self.message_show("warning", WARNING_ALWAYS_RISK.format(summary, kind_risk))
		try:
			answer = module_output.prompt_print(PROMPT_KEEP, input_read).strip().lower()
		except (EOFError, KeyboardInterrupt):
			return False
		return answer in ("y", "yes")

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
			answer = module_output.prompt_print(PROMPT_ANSWER + (PROMPT_ANSWER_OPTIONS if options else "") + ": ", input_read).strip()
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

PATTERN_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

def question_ask(lines: list[str], prompt: str) -> str:

	# use to ask and redraw on resize

	text_block = "".join(f"{line_text}\n" for line_text in lines)
	module_output.text_write(text_block, sys.stderr)

	def block_redraw(number_signal: int, frame_stack: object) -> None:

		# redraw the block after a resize

		count_columns = max(1, shutil.get_terminal_size().columns)
		count_rows = sum(max(1, -(-len(PATTERN_ESCAPE.sub("", line_text)) // count_columns)) for line_text in lines)
		sequence_up = f"\x1b[{count_rows}A" if count_rows else ""
		module_output.text_write(f"\r{sequence_up}\x1b[J{text_block}{prompt}", sys.stderr)

	is_redrawn = sys.stdin.isatty() and hasattr(signal, "SIGWINCH") and "readline" not in sys.modules and not module_screen.screen_active()
	handler_previous = signal.signal(signal.SIGWINCH, block_redraw) if is_redrawn else None
	try:
		return input_read(prompt)
	finally:
		if is_redrawn:
			signal.signal(signal.SIGWINCH, handler_previous if handler_previous is not None else signal.SIG_DFL)

def trust_ask(path: str) -> str:

	# use to ask before trusting a directory

	is_color = module_output.color_check(sys.stderr)
	width = module_output.width_get()
	lines_question = [
		*module_output.message_format("question", QUESTION_TRUST.format(path), is_color, width).split("\n"),
		*module_output.detail_build([MESSAGE_TRUST_EFFECT], width, is_color).split("\n"),
		"",
	]
	try:
		answer = question_ask(lines_question, module_output.prompt_format(PROMPT_TRUST)).strip().lower()
	except (EOFError, KeyboardInterrupt):
		return "no"
	finally:

		# blank line after the question

		module_output.line_space()
	return {"y": "yes", "yes": "yes", "a": "always", "always": "always"}.get(answer, "no")

def parser_build() -> argparse.ArgumentParser:

	# use to define the options

	parser = argparse.ArgumentParser(prog="ada", description=HELP_DESCRIPTION)
	parser.add_argument("--workspace", "-w", help=HELP_OPTION_WORKSPACE)
	parser.add_argument("--model", "-m", help=HELP_OPTION_MODEL)
	parser.add_argument("--chat", "-c", action="store_true", help=HELP_OPTION_CHAT)
	parser.add_argument("--think", "-t", nargs="?", const="true", choices=("true", "false"), help=HELP_OPTION_THINK)
	parser.add_argument("--resume", "-r", nargs="?", const="latest", metavar="ID", help=HELP_OPTION_RESUME)
	parser.add_argument("--prompt", "-p", help=HELP_OPTION_PROMPT)
	parser.add_argument("--verbosity", "-v", type=int, choices=range(0, 4), help=HELP_OPTION_VERBOSITY)
	parser.add_argument("--json-statistics", "-j", action="store_true", help=HELP_OPTION_JSON_STATISTICS)
	parser.add_argument("--no-session", "-n", action="store_true", help=HELP_OPTION_NO_SESSION)
	parser.add_argument("--preload", "-l", action="store_true", help=HELP_OPTION_PRELOAD)
	parser.add_argument("--version", "-V", action="version", version=f"ada {__version__}")

	# one option per setting

	group_profile = parser.add_argument_group("profile", HELP_GROUP_PROFILE)
	for name_setting, (kind, text_help) in module_configuration.PROFILE_OPTIONS.items():
		name_option = "--" + name_setting.replace("_", "-")
		if kind in module_configuration.CHOICES:
			group_profile.add_argument(name_option, choices=module_configuration.CHOICES[kind], help=text_help)
		else:
			group_profile.add_argument(name_option, type=PROFILE_TYPES[kind], metavar=kind.upper(), help=text_help)
	group_profile.add_argument("--root", action="append", metavar="DIRECTORY", help=HELP_OPTION_ROOT)
	group_profile.add_argument("--ignore", action="append", metavar="PATTERN", help=HELP_OPTION_IGNORE)
	group_profile.add_argument("--save", "-s", action="store_true", help=HELP_OPTION_SAVE)
	return parser

def keep_alive_type(text: str):

	# use to check a keep-alive value

	value = module_configuration.keep_alive_parse(text)
	if value is None:
		raise argparse.ArgumentTypeError(ERROR_TYPE_DURATION.format(text))
	return value

def boolean_type(text: str) -> bool:

	# use to read true or false

	if text.lower() in ("true", "on", "yes"):
		return True
	if text.lower() in ("false", "off", "no"):
		return False
	raise argparse.ArgumentTypeError(ERROR_TYPE_BOOLEAN.format(text))

PROFILE_TYPES = {"number": int, "decimal": float, "text": str, "duration": keep_alive_type, "boolean": boolean_type}

class MapProgress:

	# use to show the mapping as it happens, on one line overwritten in place

	def __init__(self, root: str, stream=None):
		self.root, self.stream = root, stream or sys.stdout
		self.time_started = time.monotonic()
		self.count_files, self.is_shown = 0, False

	def __call__(self, count_files: int) -> None:

		# use to redraw the line once the mapping takes long enough to notice

		self.count_files = count_files
		seconds = time.monotonic() - self.time_started
		if not self.stream.isatty() or seconds < SECONDS_WAITING_SHOWN:
			return
		self.is_shown = True
		module_output.text_write("\r\033[K" + module_output.message_format("information", self.text_build(STATUS_MAP_PROGRESS, seconds), module_output.color_check(self.stream)), self.stream)

	def text_build(self, text_action: str, seconds: float) -> str:

		# use to word the line

		return f"{text_action} {self.root}{SEPARATOR_VALUES}{UNIT_FILES.format(self.count_files)}{SEPARATOR_VALUES}{UNIT_SECONDS_DECIMAL.format(seconds)}"

	def finish(self) -> None:

		# use to leave the final count and time once a line was shown

		if self.is_shown:
			module_output.text_write("\r\033[K" + module_output.message_format("information", self.text_build(STATUS_MAP_DONE, time.monotonic() - self.time_started),
																			  module_output.color_check(self.stream)) + "\n", self.stream)

def instructions_load(configuration: dict) -> tuple[str, str, list[str]]:

	# use to build the base instructions, the project context waits for a workspace call

	system, system_source = module_configuration.prompt_load(configuration)
	text, sources = module_memory.instructions_build(system, configuration, module_configuration.memory_locate())
	return text, system_source, sources

def workspace_context_load(configuration: dict, workspace: Workspace) -> tuple[str, list[str]]:

	# use to read the project instructions and map the repository from the symbol index, once a request works in the workspace

	progress = MapProgress(workspace.root)
	text_map = module_symbols.map_build(workspace, module_configuration.data_locate(), int(configuration.get("repository_map_characters") or 0),
										progress=progress, is_any=configuration.get("mode") == module_configuration.MODE_LENIENT)
	progress.finish()
	return module_memory.workspace_context_build(workspace.root, configuration, text_map)

TEMPLATE_TOPIC = "Write the rule or fact here.\n\n**Why:** the reason, in the user's list_words when there are some."

def memory_edit(name: str, interface) -> None:

	# use to edit or create a topic in the user's editor

	directory = module_configuration.memory_locate()
	try:
		module_memory.name_check(name)
	except module_memory.MemoryTopicError as error:
		interface.message_show("error", ERROR_TOPIC_OPEN.format(error))
		return
	command_editor = editor_find()
	if not command_editor:
		interface.message_show("error", ERROR_TOPIC_EDITOR)
		return
	path = os.path.join(directory, name + ".md")
	if os.path.isfile(path):
		editor_run(command_editor + [path])
		module_memory.index_sync(directory, name)
		interface.message_show("success", MESSAGE_TOPIC_SAVED.format(path), sys.stdout)
		return

	# draft a new topic in the cache

	directory_draft = os.path.join(module_configuration.data_locate(), "cache")
	path_draft = os.path.join(directory_draft, "memory-draft.md")
	text_template = module_memory.topic_format(name, DETAIL_TOPIC_DESCRIPTION, "feedback", "", TEMPLATE_TOPIC)
	os.makedirs(directory_draft, exist_ok=True)
	with open(path_draft, "w", encoding="utf-8") as handle:
		handle.write(text_template)
	editor_run(command_editor + [path_draft])
	with open(path_draft, encoding="utf-8") as handle:
		text = handle.read()
	if text == text_template or not text.strip():
		interface.information_show(MESSAGE_TOPIC_UNCHANGED)
		return
	os.makedirs(directory, exist_ok=True)
	os.replace(path_draft, path)
	module_memory.index_sync(directory, name)
	interface.message_show("success", MESSAGE_TOPIC_CREATED.format(path), sys.stdout)

def overrides_collect(arguments: argparse.Namespace) -> dict:

	# use to gather the settings given on the command line

	overrides = {name_setting: getattr(arguments, name_setting) for name_setting in module_configuration.PROFILE_OPTIONS}
	overrides["model"] = arguments.model
	overrides["verbosity"] = arguments.verbosity
	if arguments.think:
		overrides["think"] = arguments.think == "true"
	return {name_setting: value for name_setting, value in overrides.items() if value is not None}

def lists_collect(arguments: argparse.Namespace) -> dict:

	# use to gather the directories and patterns added

	lists = {}
	if arguments.root:
		lists["roots"] = [os.path.realpath(os.path.expanduser(path_root)) for path_root in arguments.root]
	if arguments.ignore:
		lists["ignore"] = list(arguments.ignore)
	return lists

def model_missing_text(name: str, names_installed: list[str]) -> str:

	# use to word a model that is not installed

	return ERROR_MODEL_MISSING.format(name, ", ".join(names_installed) or DETAIL_INSTALLED_NONE, name)

def error_report(message: str, code: int = 2) -> int:

	# use to print an error

	module_output.message_print("error", message)
	return code

def model_preload_wait(agent: Agent, configuration: dict, path_workspace: str) -> int:

	# use to preload once ollama answers

	time_deadline = time.monotonic() + SECONDS_OLLAMA_WAIT
	while True:
		try:
			seconds, _ = agent.preload()
		except OllamaError as error:

			# wait only for a missing service

			if not isinstance(error, OllamaUnreachableError) or time.monotonic() > time_deadline:
				return error_report(str(error), 1)
			time.sleep(SECONDS_OLLAMA_RETRY)
			continue
		module_output.message_print("information", MESSAGE_MODEL_LOADED.format(configuration["model"], path_workspace, seconds), sys.stdout)
		return 0

def main(argv: list[str] | None = None) -> int:

	# use to run the command line

	arguments = parser_build().parse_args(argv)
	overrides = overrides_collect(arguments)
	lists = lists_collect(arguments)

	# the whole system is never trusted

	if os.sep in lists.get("roots", []):
		return error_report(ERROR_ROOT_REFUSED)
	if arguments.save and not overrides and not lists:
		return error_report(ERROR_SAVE_EMPTY)

	# commands only run sandboxed, so no start without it

	is_available, text_reason = sandbox_check()
	if not is_available:
		return error_report(ERROR_SANDBOX_START.format(text_reason))

	store = SessionStore(module_configuration.data_locate())
	path_workspace = os.path.realpath(os.path.expanduser(arguments.workspace or os.getcwd()))

	is_interactive = arguments.prompt is None and not arguments.preload and sys.stdin.isatty()

	# record for resize repaints

	if is_interactive:
		screen_redraw_setup()

	errors_open = (module_configuration.ConfigurationError, PathError, module_permissions.PermissionsError)

	def configuration_open(path: str | None) -> tuple:

		# use to load the settings with the command line on top

		configuration, warnings = module_configuration.configuration_load(path, overrides)
		for name_setting, items_added in lists.items():
			configuration[name_setting] = configuration[name_setting] + [item_added for item_added in items_added if item_added not in configuration[name_setting]]
		return configuration, warnings

	def chat_open() -> tuple:

		# use to load everything for a chat

		configuration, warnings = configuration_open(None)
		for warning in warnings:
			module_output.message_print("warning", warning)

		# zero context reads the model

		module_ollama.context_resolve(configuration)
		interface = Terminal(configuration, interactive=is_interactive)
		agent = Agent(configuration, None, None, interface, "")
		return configuration, None, DETAIL_INSTRUCTIONS_CHAT, interface, agent

	def workspace_open(path: str) -> tuple:

		# use to load everything for one directory

		configuration, warnings = configuration_open(path if os.path.isdir(path) else None)
		try:

			# pass the protected paths

			workspace = Workspace(path, configuration["roots"], module_configuration.configuration_locate(), configuration["ignore"],
								  module_configuration.paths_protected_list(configuration))
		except OutsideRootsError as error:

			# the whole system is never trusted

			if not is_interactive or error.path == os.sep:
				raise
			answer_trust = trust_ask(error.path)
			if answer_trust == "no":
				raise

			# always keeps it for good, yes for this session

			if answer_trust == "always":
				module_configuration.root_add(error.path)
			configuration["roots"].append(error.path)
			lists.setdefault("roots", []).append(error.path)

			# retry with the new root

			workspace = Workspace(path, configuration["roots"], module_configuration.configuration_locate(), configuration["ignore"],
								  module_configuration.paths_protected_list(configuration))
		policy = module_permissions.Policy(module_permissions.permissions_load(module_configuration.configuration_locate(), workspace.root), workspace, module_configuration.configuration_locate(), configuration["approvals"])
		system, system_source, sources = instructions_load(configuration)
		for warning in warnings:
			module_output.message_print("warning", warning)

		# zero context reads the model

		module_ollama.context_resolve(configuration)
		interface = Terminal(configuration, interactive=is_interactive)
		agent = Agent(configuration, Tools(workspace, configuration, module_configuration.data_locate(), module_configuration.memory_locate()), policy, interface, system,
					  workspace_context=lambda: workspace_context_load(configuration, workspace))
		return configuration, workspace, SEPARATOR_VALUES.join([system_source] + sources), interface, agent

	# login preload follows the newest session, so a chat loads what the next chat shares

	if arguments.preload and not arguments.chat and not arguments.workspace:
		list_sessions = store.sessions_list()
		arguments.chat = bool(list_sessions) and list_sessions[0]["workspace"] == WORKSPACE_CHAT

	# preload picks a trusted directory

	list_candidates = [path_workspace]
	if arguments.chat:
		list_candidates = []
	elif arguments.preload and not arguments.workspace:
		try:
			list_roots = module_configuration.configuration_load()[0]["roots"]
		except module_configuration.ConfigurationError as error:
			return error_report(str(error))
		list_candidates = [entry_session["workspace"] for entry_session in store.sessions_list() if os.path.isdir(entry_session["workspace"])] + list_roots + [path_workspace]
	if arguments.chat:
		try:
			configuration, workspace, system_source, interface, agent = chat_open()
		except module_configuration.ConfigurationError as error:
			return error_report(str(error))
	for path_candidate in list_candidates:
		try:
			configuration, workspace, system_source, interface, agent = workspace_open(path_candidate)
			break
		except errors_open as error:
			error_last = error
	else:
		if list_candidates:
			return error_report(str(error_last))

	# a model given must be installed

	if arguments.model and not arguments.preload:
		names_installed = module_ollama.models_list(configuration)
		if names_installed is not None and module_ollama.model_find(arguments.model, names_installed) is None:
			return error_report(model_missing_text(arguments.model, names_installed))

	# save settings once they load

	if arguments.save:
		try:
			file_saved = module_configuration.configuration_save({**overrides, **lists})
		except module_configuration.ConfigurationError as error:
			return error_report(str(error))
		module_output.message_print("success", MESSAGE_SETTINGS_SAVED.format(file_saved))

	def session_key_find() -> str:

		# use to find the session key

		return workspace.root if workspace else WORKSPACE_CHAT

	text_place = DETAIL_PLACE_CHAT if arguments.chat else DETAIL_PLACE_DIRECTORY
	if arguments.preload:
		return model_preload_wait(agent, configuration, session_key_find())
	store.count_keep = configuration["sessions_keep"]
	session = store.session_create(session_key_find(), configuration["model"])

	# an unloaded model loads again with the next request

	state_model = {"is_unloaded": False}
	try:
		if arguments.resume:
			id_session = store.latest_find(session_key_find()) if arguments.resume == "latest" else arguments.resume
			if not id_session:
				return error_report(ERROR_SESSION_MISSING.format(text_place))
			session = store.session_load(id_session, session_key_find())
			agent.messages = session["messages"]
			agent.session_statistics = Statistics.dictionary_load(session.get("statistics", {}))
			if session.get("repairs"):
				interface.information_show(MESSAGE_STEPS_REPAIRED.format(session["repairs"]))
	except SessionError as error:
		return error_report(str(error))

	def session_persist() -> None:

		# use to save the session

		if arguments.no_session:
			return
		session["messages"] = agent.messages
		session["statistics"] = agent.session_statistics.dictionary_create()
		session["model"] = configuration["model"]
		try:
			store.session_save(session)
		except OSError as error:
			interface.message_show("error", ERROR_SESSION_SAVE.format(detail_format(error)))

	def model_preload(root: str, is_spaced: bool = True) -> None:

		# use to preload the model, its progress shown in the session line

		def header_show(text_status: str = "", is_final: bool = True) -> None:
			header_print(root, session["id"], interface.color, text_status, is_final)

		if not configuration["preload_seconds"] or not sys.stdin.isatty() or not sys.stderr.isatty() or not sys.stdout.isatty():
			header_show()
			return
		result_preload: dict = {}
		event_finished = threading.Event()
		event_shared = threading.Event()

		def preload_run() -> None:

			# use to preload in the background

			try:
				result_preload["seconds"], result_preload["timings"] = agent.preload(lambda busy: event_shared.set() if busy else event_shared.clear())
			except Exception as error:
				result_preload["error"] = error
			event_finished.set()

		text_ready = DETAIL_SETTINGS_READY if arguments.chat else DETAIL_WORKSPACE_READY
		settings_terminal = echo_set(False)
		try:
			header_show(f"{STATUS_PRELOAD_REQUESTED}{SEPARATOR_VALUES}{text_ready}", False)
			time_started = time.monotonic()
			threading.Thread(target=preload_run, daemon=True).start()
			index_ticker = 0
			while not event_finished.wait(SECONDS_TICKER):
				seconds_elapsed = int(time.monotonic() - time_started)
				text_elapsed = elapsed_build(seconds_elapsed)
				text_wait = STATUS_PRELOAD_PENDING if event_shared.is_set() else STATUS_PRELOAD_PROGRESS
				text_ticker = TICKER_ELAPSED[index_ticker % len(TICKER_ELAPSED)]
				index_ticker += 1
				header_show(f"{text_wait}{SEPARATOR_VALUES}{text_elapsed} {text_ticker}", False)
		except KeyboardInterrupt:
			header_show()
			interface.information_show(MESSAGE_PRELOAD_BACKGROUND)
			if is_spaced:
				interface.line_space()
			return
		finally:
			echo_restore(settings_terminal)
		header_show()
		if "error" in result_preload:

			# keep the first error sentence

			text_reason = detail_format(str(result_preload["error"]).split(". ")[0]).replace(": ", ", ", 1)
			interface.message_show("warning", WARNING_PRELOAD_FAILED.format(text_reason))
			if is_spaced:
				interface.line_space()
			return
		interface.information_show(MESSAGE_READY)
		timings = result_preload["timings"]
		parts_timing = [
			f"{label} {UNIT_SECONDS_DECIMAL.format(nanoseconds / 1_000_000_000)}"
			for key, label in (("load_duration", LABEL_TIMING_LOAD), ("prompt_eval_duration", LABEL_TIMING_PROMPT))
			if isinstance(nanoseconds := timings.get(key), (int, float))
		]
		label_preload = LABEL_PRELOAD_SHARED if timings.get("shared") else LABEL_PRELOAD
		interface.summary_show(SEPARATOR_VALUES.join([label_preload, UNIT_SECONDS_DECIMAL.format(result_preload["seconds"]), *parts_timing]))
		if is_spaced:
			interface.line_space()

	def workspace_switch(text_path: str) -> None:

		# use to move to another directory

		nonlocal configuration, workspace, system_source, interface, agent, session
		path_target = os.path.realpath(os.path.join(workspace.root, os.path.expanduser(text_path or "~")))
		try:
			result_open = workspace_open(path_target)
		except errors_open as error:
			interface.message_show("error", str(error))
			return
		agent_next = result_open[-1]
		preload_changed = agent.preload_profile() != agent_next.preload_profile()
		session_persist()
		configuration, workspace, system_source, interface, agent = result_open
		session = store.session_create(workspace.root, configuration["model"])

		# keep a folder change independent of ollama when the prompt prefix is the same

		if preload_changed:
			model_preload(workspace.root, is_spaced=False)
		else:
			header_print(workspace.root, session["id"], interface.color)

	def status_follow(event_stop: threading.Event, state_phase: dict) -> None:

		# use to show the current activity, its seconds and the ticker in the session line

		time_started = time.monotonic()
		index_ticker = 0
		while not event_stop.wait(SECONDS_TICKER):
			text_elapsed = elapsed_build(int(time.monotonic() - time_started))
			text_ticker = TICKER_ELAPSED[index_ticker % len(TICKER_ELAPSED)]
			index_ticker += 1
			header_print(session_key_find(), session["id"], interface.color, f"{state_phase['text']}{SEPARATOR_VALUES}{text_elapsed} {text_ticker}", False)

	state_request = {"is_interrupted": False, "code": CODE_DONE}

	def request_run(text: str) -> dict | None:

		# use to run one request, keys typed meanwhile wait unechoed for the next prompt

		settings_terminal = echo_set(False) if "readline" in sys.modules and sys.stdin.isatty() else None

		# the session line follows the request under the wrapper

		event_stop = threading.Event()
		thread_status = None
		if module_screen.screen_active():
			state_phase = {"text": STATUS_LOAD_PROGRESS if state_model["is_unloaded"] else STATUS_REQUEST_PROGRESS}
			interface.on_phase = lambda text_phase: state_phase.update(text=text_phase)
			thread_status = threading.Thread(target=status_follow, args=(event_stop, state_phase), daemon=True)
			thread_status.start()
		state_model["is_unloaded"] = False
		time_request = time.monotonic()
		result = None
		try:
			result = agent.turn_run(text)
			status, kind_message, detail, code = outcome_build(result)
		except KeyboardInterrupt:
			state_request["is_interrupted"] = True
			status, kind_message, detail, code = STATUS_INTERRUPTED, "warning", DETAIL_INTERRUPTED, CODE_INTERRUPTED
		except Exception as error:

			# keep history for retry

			agent.messages = list(agent.messages)
			text_error = str(error) if isinstance(error, OllamaError) else ERROR_UNEXPECTED.format(type(error).__name__, detail_format(error))
			status, kind_message, detail, code = STATUS_FAILED, "error", DETAIL_FAILED.format(text_error), CODE_FAILED
		finally:
			echo_restore(settings_terminal)

			# back to the folder once the request ends

			if thread_status is not None:
				event_stop.set()
				thread_status.join()
				interface.on_phase = None
				header_print(session_key_find(), session["id"], interface.color)
		interface.stream_end()
		state_request["code"] = code

		# the summary says how it ended, then its code and figures on the next line; quiet runs keep only stops and failures, without figures

		text_message = FORMAT_STATUS_MESSAGE.format(status, detail)
		text_status = FORMAT_STATUS_CODE.format(status, code)
		session_persist()
		if configuration["verbosity"] < 1 and kind_message != "information":
			interface.summary_show([text_message, text_status])
		if configuration["verbosity"] >= 1:
			list_items = [UNIT_SECONDS_DECIMAL.format(time.monotonic() - time_request)]
			if result is not None:
				statistics = result["statistics"]
				seconds_inference = statistics.load_seconds + statistics.prompt_evaluation_seconds + statistics.generation_seconds
				list_items = [UNIT_SECONDS_DECIMAL.format(statistics.elapsed_seconds)]
				if not arguments.chat:
					text_names = f" ({', '.join(statistics.tool_names)})" if statistics.tool_names else ""
					list_items += [count_build(statistics.passes, *UNIT_PASS), count_build(statistics.tool_calls, *UNIT_TOOL) + text_names]
				list_items += [LABEL_ITEM_GENERATED.format(statistics.generated_tokens), LABEL_ITEM_INFERENCE.format(seconds_inference)]
				if not arguments.chat:
					list_items += [LABEL_ITEM_TOOLS.format(statistics.tool_seconds), LABEL_ITEM_APPROVALS.format(statistics.approval_seconds)]

				# a busy model shows its wait

				seconds_waiting = statistics.waiting_compute()
				if seconds_waiting >= SECONDS_WAITING_SHOWN:
					list_items.append(LABEL_ITEM_WAITING.format(seconds_waiting))
				rate_bytes = statistics.bytes_compute()
				if rate_bytes is not None:
					list_items.append(LABEL_ITEM_BYTES.format(rate_bytes))
			interface.summary_show([text_message, text_status + "".join(SEPARATOR_VALUES + text_item for text_item in list_items)])
		return result

	if arguments.prompt is not None:
		result = request_run(arguments.prompt)

		# a stop by Ctrl+C tells callers it was not a failure

		if state_request["is_interrupted"]:
			return CODE_INTERRUPTED
		if arguments.json_statistics and result:
			module_output.machine_print(json.dumps({"stop": result["stop"], "checked": result["checked"], "text": result["text"], "statistics": result["statistics"].dictionary_create(),
							  "session_statistics": agent.session_statistics.dictionary_create()}))
		return state_request["code"]

	try:
		# line editing and history

		import readline  # noqa: F401
		is_readline = True
	except ImportError:
		is_readline = False
	completion_setup(COMMANDS_CHAT if arguments.chat else COMMANDS)

	# mark color codes for readline

	prompt_input = module_output.prompt_marker_build(interface.color, is_readline)
	if arguments.resume:
		header_print(session_key_find(), session["id"], interface.color)
	else:
		model_preload(session_key_find())
	while True:
		try:
			line_input = input_read(prompt_input).strip()
		except EOFError:
			module_output.text_write("\n")
			break
		except KeyboardInterrupt:
			module_output.text_write("\n")
			continue
		if not line_input:
			continue

		# blank lines around responses

		interface.line_space()
		try:
			# plain cd stays local

			try:
				list_words = shlex.split(line_input)
			except ValueError:
				list_words = []
			if list_words and list_words[0] == "cd" and len(list_words) <= 2 and not arguments.chat:
				workspace_switch(list_words[1] if len(list_words) == 2 else "")
				continue
			if line_input.startswith("/"):
				command, _, text_rest = line_input.partition(" ")
				text_rest = text_rest.strip()
				command = command_expand(command, COMMANDS_CHAT if arguments.chat else COMMANDS)
				if command in ("/exit", "/quit"):
					break
				elif command == "/help":
					interface.output_show((HELP_CHAT if arguments.chat else HELP).splitlines(), is_wrapped=False)
				elif command == "/cd" and not arguments.chat:
					workspace_switch(text_rest.strip("'\""))
				elif command == "/statistics":
					lines_statistics = []
					if agent.last_turn:
						lines_statistics += agent.last_turn.total_lines(configuration["context"], LABEL_STATISTICS_LAST, not arguments.chat)
					lines_statistics += agent.session_statistics.total_lines(configuration["context"], LABEL_STATISTICS_SESSION, not arguments.chat)
					lines_statistics += agent.session_statistics.detail_lines(not arguments.chat)
					interface.output_show(lines_statistics)
				elif command == "/context":
					count_estimate = agent.context.tokens_count(agent._messages_full())
					statistics = agent.last_turn
					items_context = [ITEM_CONTEXT_USE.format(count_estimate, configuration["context"]), ITEM_CONTEXT_PERCENT.format(100 * count_estimate / configuration["context"]),
									 ITEM_CONTEXT_TRIM.format(int(configuration["prune_at"] * 100)), count_build(len(agent.messages), *UNIT_MESSAGE)]
					if statistics and not statistics.context_estimated:
						items_context.append(ITEM_CONTEXT_MEASURED.format(statistics.latest_context_tokens))
					interface.output_show([items_join(LABEL_CONTEXT, items_context)])
				elif command == "/history":
					history_show()
				elif command == "/reset":
					session_persist()
					agent.state_reset()

					# memory and project file read again

					if workspace:
						try:
							agent.system, system_base, sources = instructions_load(configuration)
							system_source = SEPARATOR_VALUES.join([system_base] + sources)
						except module_configuration.ConfigurationError as error:
							interface.message_show("warning", WARNING_INSTRUCTIONS_KEPT.format(error))
					session = store.session_create(session_key_find(), configuration["model"])
					interface.message_show("success", MESSAGE_SESSION_STARTED.format(session["id"]), sys.stdout)
				elif command == "/save":
					session_persist()
					interface.message_show("success", MESSAGE_SESSION_SAVED.format(store.path_build(session["id"])), sys.stdout)
				elif command == "/sessions":
					list_sessions = store.sessions_list(session_key_find())
					lines_sessions = [items_join(LABEL_SESSIONS, [ITEM_SESSIONS_COUNT.format(len(list_sessions), text_place) if list_sessions else ITEM_SESSIONS_NONE.format(text_place)])]
					for entry_session in list_sessions[:20]:
						lines_sessions.append(session_line_build(entry_session))
					interface.output_show(lines_sessions)
				elif command == "/resume":
					try:
						id_session = text_rest or store.latest_find(session_key_find())
						if not id_session:
							raise SessionError(ERROR_SESSION_MISSING.format(text_place))
						session_persist()
						session = store.session_load(id_session, session_key_find())
						agent.messages = session["messages"]
						agent.session_statistics = Statistics.dictionary_load(session.get("statistics", {}))
						interface.message_show("success", MESSAGE_SESSION_RESUMED.format(id_session, len(agent.messages)), sys.stdout)
					except SessionError as error:
						interface.message_show("error", str(error))
				elif command == "/model":

					# installed models, none when unreachable

					names_installed = module_ollama.models_list(configuration)
					if text_rest and names_installed is not None and module_ollama.model_find(text_rest, names_installed) is None:
						interface.message_show("error", model_missing_text(text_rest, names_installed))
					elif text_rest:
						configuration["model"] = text_rest

						# zero context follows the model

						agent.context.limit = module_ollama.context_resolve(configuration)
						agent.context.calibration_reset()
						if names_installed is None:
							interface.message_show("warning", WARNING_MODEL_UNCHECKED.format(configuration["model"]))
						else:
							interface.message_show("success", MESSAGE_MODEL_SET.format(configuration["model"]), sys.stdout)
					else:
						lines_model = [items_join(LABEL_MODEL, [configuration["model"]])]
						if names_installed is not None:
							lines_model.append(items_join(LABEL_INSTALLED, names_installed or [DETAIL_INSTALLED_NONE]))
						interface.output_show(lines_model)
				elif command == "/unload":
					if module_screen.screen_active():
						header_print(session_key_find(), session["id"], interface.color, STATUS_UNLOAD_PROGRESS, False)
					is_unloaded = module_ollama.model_unload(configuration)
					if module_screen.screen_active():
						header_print(session_key_find(), session["id"], interface.color)
					if is_unloaded:
						state_model["is_unloaded"] = True

						# nothing stays cached once the model is gone

						with agent.lock_measure:
							agent.prompt_previous = 0
						interface.message_show("success", MESSAGE_MODEL_UNLOADED.format(configuration["model"]), sys.stdout)
					else:
						interface.message_show("error", ERROR_MODEL_UNLOAD.format(configuration["host"]))
				elif command == "/memory" and not arguments.chat:
					if text_rest:
						memory_edit(text_rest, interface)
					else:
						directory_memory = module_configuration.memory_locate()
						text_index, _ = module_memory.index_read(directory_memory, 0)
						text_state = LABEL_STATE_ON if configuration["memory"] else LABEL_STATE_OFF
						lines_memory = [items_join(LABEL_MEMORY, [text_state, directory_memory])]
						lines_memory += text_index.splitlines() if text_index else [items_join(LABEL_TOPICS, [ITEM_TOPICS_NONE, ITEM_TOPICS_HINT])]
						interface.output_show(lines_memory)
				elif command == "/configuration":
					interface.output_show([items_join(LABEL_SETTINGS_FOLDER, [module_configuration.configuration_locate()]), items_join(LABEL_DATA_FOLDER, [module_configuration.data_locate()]),
										   items_join(LABEL_INSTRUCTIONS, [system_source]),
										   items_join(LABEL_SETTINGS, [ITEM_SETTING.format(name_setting, setting_format(value)) for name_setting, value in configuration.items()
																		if name_setting not in SETTINGS_HIDDEN])])
				else:
					interface.message_show("error", ERROR_COMMAND_UNKNOWN.format(command))
				continue
			request_run(line_input)
		finally:
			interface.line_space()
	session_persist()
	return 0

if __name__ == "__main__":
	sys.exit(main())
