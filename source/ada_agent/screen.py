# conversation record for resize repaints

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import unicodedata
from contextlib import contextmanager
from typing import Callable

# names shared with the wrapper

NAME_ROW_SESSION = "ADA_ROW_SESSION"
NAME_PID_PANELS = "ADA_PID_PANELS"
SIGNAL_REPAINT = getattr(signal, "SIGUSR1", None)

# lines kept for a repaint

COUNT_LINES_KEPT = 2000

# pager over the record

COMMAND_PAGER = "less"
OPTIONS_PAGER = ["-R", "+G", "-PsConversation, q goes back"]
NUMBER_PRCTL_DEATH_SIGNAL = 1

# tab stops every eight columns

WIDTH_TAB = 8

# sequences the record follows

PATTERN_SEQUENCE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[78]|\r|\n")
PATTERN_CONTROL = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[78]|[\001\002]")

class Transcript:

	# use to keep the lines below the panels

	def __init__(self):

		# use to start with one empty line

		self.lines: list[list] = [[]]
		self.index_line = 0
		self.is_line_start = False

	def gap_open(self) -> None:

		# use to leave the blank line under the session line

		self.lines, self.index_line = [[], []], 1

	def write(self, text: str) -> None:

		# use to follow written text

		position = 0
		for match in PATTERN_SEQUENCE.finditer(text):
			self.text_add(text[position:match.start()])
			self.sequence_apply(match.group())
			position = match.end()
		self.text_add(text[position:])

	def text_add(self, text: str) -> None:

		# use to add text to the line

		if not text:
			return
		if self.is_line_start:
			self.lines[self.index_line] = []
			self.is_line_start = False
		self.lines[self.index_line].append(text)

	def sequence_apply(self, sequence: str) -> None:

		# use to follow one sequence

		if sequence == "\n":

			# next line

			self.is_line_start = False
			self.index_line += 1
			if self.index_line == len(self.lines):
				self.lines.append([])
			self.lines_trim()
		elif sequence == "\r":
			self.is_line_start = True
		elif sequence.endswith("m"):

			# styles kept

			self.text_add(sequence)
		elif sequence.endswith("K"):

			# line erase

			if self.is_line_start or sequence[2:-1] == "2":
				self.lines[self.index_line] = []
		elif sequence.endswith("A"):

			# cursor up

			text_count = sequence[2:-1]
			self.index_line = max(0, self.index_line - (int(text_count) if text_count.isdigit() else 1))
		elif sequence.endswith("J"):

			# erase below

			del self.lines[self.index_line + 1:]
			if self.is_line_start:
				self.lines[self.index_line] = []

	def line_build_set(self, builder: Callable[[int], str]) -> None:

		# use to set a line built per width

		self.lines[self.index_line] = [builder]
		self.is_line_start = False

	def lines_trim(self) -> None:

		# use to drop the oldest lines

		count_excess = len(self.lines) - COUNT_LINES_KEPT
		if count_excess > 0:
			del self.lines[:count_excess]
			self.index_line = max(0, self.index_line - count_excess)

	def lines_render(self, width: int) -> list[str]:

		# use to build the lines for a width

		list_lines = []
		for pieces in self.lines:
			list_lines.extend(line_render(pieces, width).split("\n"))
		return list_lines

class StreamRecorded:

	# use to record stream writes

	def __init__(self, stream, transcript: Transcript):

		# use to wrap a stream

		self._stream = stream
		self._transcript = transcript

	def write(self, text: str) -> int:

		# use to write, flush and record

		with LOCK_WRITE:
			count = self._stream.write(text)
			self._stream.flush()
			self._transcript.write(text)
		return count

	def flush(self) -> None:

		# use to flush the wrapped stream

		self._stream.flush()

	def __getattr__(self, name: str):

		# use to pass other attributes

		return getattr(self._stream, name)

def line_render(pieces: list, width: int) -> str:

	# use to join a line's pieces

	return "".join(piece if isinstance(piece, str) else piece(width) for piece in pieces)

def width_measure(text: str) -> int:

	# use to count visible columns

	width = 0
	for character in PATTERN_CONTROL.sub("", text):

		# tabs, hidden and wide characters

		if character == "\t":
			width += WIDTH_TAB - width % WIDTH_TAB
		elif unicodedata.combining(character) or unicodedata.category(character) in ("Cf", "Cc"):
			continue
		elif unicodedata.east_asian_width(character) in ("W", "F"):
			width += 2
		else:
			width += 1
	return width

def rows_count(text: str, width: int) -> int:

	# use to count wrapped rows

	return max(1, -(-width_measure(text) // max(1, width)))

def text_cut(text: str, count_columns: int) -> str:

	# use to drop leading columns

	list_parts = []
	width = 0
	position = 0
	for match in PATTERN_SEQUENCE.finditer(text + "\x1b[m"):

		# characters past the cut

		for character in text[position:match.start()]:
			width += width_measure(character) if character != "\t" else WIDTH_TAB - width % WIDTH_TAB
			if width > count_columns:
				list_parts.append(character)

		# styles kept

		if match.group().endswith("m"):
			list_parts.append(match.group())
		position = match.end()
	return "".join(list_parts)

def repaint_build(lines: list[str], text_input: str, column_input: int, row_top: int, count_rows: int, count_columns: int) -> str:

	# use to build the repaint

	count_available = count_rows - row_top + 1
	if count_available < 1 or count_columns < 1:
		return ""
	lines = list(lines) or [""]
	lines[-1] += text_input

	# tail that fits

	list_shown = []
	count_used = 0
	for text_line in reversed(lines):
		if count_used >= count_available:
			break
		list_shown.insert(0, text_line)
		count_used += rows_count(text_line, count_columns)

	# cut the first line

	count_excess = count_used - count_available
	if count_excess > 0:
		list_shown[0] = text_cut(list_shown[0], count_excess * count_columns)
		count_used = count_available

	# region, clear, lines

	text_output = f"\x1b[0m\x1b[{row_top};{count_rows}r\x1b[{row_top};1H\x1b[J" + "\r\n".join(list_shown)

	# cursor on the input

	if text_input:
		row_input = row_top + count_used - rows_count(list_shown[-1], count_columns)
		column_cursor = width_measure(lines[-1][:len(lines[-1]) - len(text_input)]) + column_input
		row_cursor = min(count_rows, row_input + column_cursor // count_columns)
		text_output += f"\x1b[{row_cursor};{column_cursor % count_columns + 1}H"
	return text_output

# record under the wrapper

state_screen = {"transcript": None, "row_top": 0, "row_session": 0, "pid_panels": 0, "header": None, "stream": None}

# one writer at a time, the session line is drawn from the status thread

LOCK_WRITE = threading.Lock()

def screen_setup() -> bool:

	# use to start the record

	text_row = os.environ.get(NAME_ROW_SESSION, "")
	if SIGNAL_REPAINT is None or not text_row.isdigit() or not sys.stdout.isatty() or not sys.stderr.isatty():
		return False
	transcript = Transcript()
	transcript.gap_open()

	# the session line keeps its own row above the conversation

	state_screen["transcript"], state_screen["row_session"], state_screen["row_top"] = transcript, int(text_row), int(text_row) + 1
	state_screen["header"], state_screen["stream"] = None, sys.stdout
	text_pid = os.environ.get(NAME_PID_PANELS, "")
	state_screen["pid_panels"] = int(text_pid) if text_pid.isdigit() else 0
	sys.stdout = StreamRecorded(sys.stdout, transcript)
	sys.stderr = StreamRecorded(sys.stderr, transcript)
	return True

def screen_active() -> bool:

	# use to check the record

	return state_screen["transcript"] is not None

def text_built(stream, builder: Callable[[int], str], width: int) -> None:

	# use to write and keep a builder

	if screen_active() and isinstance(stream, StreamRecorded):
		stream._stream.write(builder(width))
		stream._stream.flush()
		state_screen["transcript"].line_build_set(builder)
	else:
		stream.write(builder(width))

def header_sequence(builder: Callable[[int], str], width: int) -> str:

	# use to build the session line drawn on its row

	return f"\x1b7\x1b[{state_screen['row_session']};1H\x1b[2K{builder(width)}\x1b8"

def header_draw(builder: Callable[[int], str]) -> None:

	# use to draw the session line in place, kept for repaints

	state_screen["header"] = builder
	try:
		descriptor = sys.__stdout__.fileno()
		bytes_output = header_sequence(builder, os.get_terminal_size(descriptor).columns).encode("utf-8", "replace")
		with LOCK_WRITE:
			state_screen["stream"].flush()

			# short writes continue

			while bytes_output:
				bytes_output = bytes_output[os.write(descriptor, bytes_output):]
	except Exception:
		pass

def text_record(text: str) -> None:

	# use to record readline's text

	if screen_active():
		state_screen["transcript"].write(text)

def screen_repaint(input_state: Callable[[], tuple[str, int]]) -> None:

	# use to repaint in one write

	if not screen_active():
		return
	try:
		descriptor = sys.__stdout__.fileno()
		size = os.get_terminal_size(descriptor)
		text_input, column_input = input_state()
		text_output = repaint_build(state_screen["transcript"].lines_render(size.columns), text_input, column_input, state_screen["row_top"], size.lines, size.columns)

		# the session line comes back on its row

		if state_screen["header"] is not None:
			text_output = header_sequence(state_screen["header"], size.columns) + text_output
		bytes_output = text_output.encode("utf-8", "replace")

		# short writes continue

		while bytes_output:
			bytes_output = bytes_output[os.write(descriptor, bytes_output):]

	# record mid-update skips

	except Exception:
		pass

def panels_signal(number_signal: int) -> None:

	# use to stop or continue the wrapper's panels

	if state_screen["pid_panels"] > 0:
		try:
			os.kill(state_screen["pid_panels"], number_signal)
		except OSError:
			pass

@contextmanager
def screen_lent():

	# use to lend the whole screen to a pager or editor, panels held until it returns

	is_held = screen_active() and hasattr(signal, "SIGSTOP")
	if is_held:
		panels_signal(signal.SIGSTOP)
	try:
		yield
	finally:
		if is_held:
			panels_signal(signal.SIGCONT)

def parent_death_follow() -> None:

	# use in the child to end the pager when ADA dies, Linux only

	try:
		import ctypes
		ctypes.CDLL(None, use_errno=True).prctl(NUMBER_PRCTL_DEATH_SIGNAL, int(signal.SIGHUP))
	except (OSError, AttributeError):
		pass

def pager_show() -> str:

	# use to page through the record, returns the reason when it cannot

	if not screen_active():
		return "No pager needed: the conversation is in the terminal's own history. Scroll back with Shift+Page Up."
	path_pager = shutil.which(COMMAND_PAGER)
	if not path_pager:
		return f"No pager found: {COMMAND_PAGER} is not installed. Install it to read back."
	size = os.get_terminal_size(sys.__stdout__.fileno())
	lines = state_screen["transcript"].lines_render(size.columns)

	# trailing empty lines dropped

	while lines and not PATTERN_CONTROL.sub("", lines[-1]).strip():
		lines.pop()
	bytes_text = ("\n".join(lines) + "\n").encode("utf-8", "replace")

	# Ctrl+C belongs to the pager while it runs

	handler_interrupt = signal.signal(signal.SIGINT, signal.SIG_IGN)
	try:
		with screen_lent():
			subprocess.run([path_pager] + OPTIONS_PAGER, input=bytes_text, stdout=sys.__stdout__, stderr=sys.__stderr__, preexec_fn=parent_death_follow)
	except OSError as error:
		return f"Pager not started: {error.strerror or error}. Check that {COMMAND_PAGER} runs."
	finally:
		signal.signal(signal.SIGINT, handler_interrupt)
	return ""
