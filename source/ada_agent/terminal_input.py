# terminal input: line reading, paging, editor and questions

from __future__ import annotations

import os
import re
import shlex
import shutil
import signal
import subprocess
import sys

from . import output as module_output, screen as module_screen
from .messages import ANSWERS_APPROVAL, MESSAGE_TRUST_EFFECT, PROMPT_TRUST, QUESTION_TRUST

# Page Up and the mark it leaves in the line

KEY_PAGE_UP = "\\e[5~"
CHARACTER_PAGER = "\ue000"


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
	except ImportError:
		return None
	try:
		settings = termios.tcgetattr(sys.stdin)
		settings_new = list(settings)
		settings_new[3] = settings_new[3] | termios.ECHO if is_echo else settings_new[3] & ~termios.ECHO
		termios.tcsetattr(sys.stdin, termios.TCSANOW, settings_new)
		return settings
	except (OSError, ValueError, AttributeError, termios.error):
		return None

def echo_restore(settings: list | None) -> None:

	# use to put terminal settings back

	if settings is None:
		return
	try:
		import termios
	except ImportError:
		return
	try:
		termios.tcsetattr(sys.stdin, termios.TCSANOW, settings)
	except (OSError, ValueError, termios.error):
		pass

def input_discard() -> None:

	# use to drop keys typed before a question, so a stray Enter never answers it

	if not sys.stdin.isatty():
		return
	try:
		import termios
	except ImportError:
		return
	try:
		termios.tcflush(sys.stdin, termios.TCIFLUSH)
	except (OSError, ValueError, AttributeError, termios.error):
		pass

def question_read(prompt: str) -> str:

	# use to read the answer to a question: keys typed before it are dropped and the answer shows as it is typed, even during a request

	input_discard()
	settings = echo_set(True) if sys.stdin.isatty() else None
	try:
		return input_read(prompt)
	finally:
		echo_restore(settings)

def answer_match(answer: str, answers: dict) -> str | None:

	# use to turn a typed answer into its meaning, None when it means nothing and the question is asked again

	return next((meaning for meaning, words in answers.items() if answer.strip().lower() in words), None)

def editor_find() -> list[str]:

	# use to find the user's editor command

	command_editor = shlex.split(os.environ.get("VISUAL") or os.environ.get("EDITOR") or "")
	if not command_editor or not shutil.which(command_editor[0]):
		return []
	return command_editor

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
		return question_read(prompt)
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

		# an answer that means nothing asks again

		while (answer := answer_match(question_ask(lines_question, module_output.prompt_format(PROMPT_TRUST)), ANSWERS_APPROVAL)) is None:
			pass
	except (EOFError, KeyboardInterrupt):
		return "no"
	finally:

		# blank line after the question

		module_output.line_space()
	return answer
