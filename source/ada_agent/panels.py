# panels: the status line, critter and panel block ADA draws above the conversation

from __future__ import annotations

import datetime
import glob
import os
import signal
import subprocess
import sys
import threading
import time
from typing import Callable, NamedTuple
from urllib.parse import urlparse

from . import ollama as module_ollama, screen as module_screen
from .messages import (COLOR_LAVENDER, COLOR_ORANGE, COLORS_BAR, COMMAND_JOURNAL, COMMAND_SERVICE_ACTIVE, COMMAND_SERVICE_PID, COUNT_BAR_COLUMNS, COUNT_BAR_FRAMES, COUNT_BYTES_KIBIBYTE,
	COUNT_BYTES_MEBIBYTE, COUNT_COLUMN_FIRST, COUNT_COLUMNS_MINIMUM, COUNT_DIVISOR_CARD, COUNT_DIVISOR_DEGREES, COUNT_DIVISOR_GIGABYTE, COUNT_DIVISOR_MEMORY,
	CODE_EXIT_REFUSED, COUNT_ELLIPSIS_TAIL, COUNT_EXPIRY_PERMANENT, COUNT_FACTOR_PERCENT, COUNT_FACTOR_TENTHS, COUNT_FRAMES_IDLE, COUNT_FRAMES_STATUS, COUNT_GAP_BAR, COUNT_GAP_CRITTER,
	COUNT_GAP_SHEET, COUNT_HEIGHT_PANEL, COUNT_LIMIT_CARD_OTHER, COUNT_PADDING_COMMAND, COUNT_PADDING_LABEL, COUNT_ROW_GAP, COUNT_ROW_GAP_PANEL, COUNT_ROW_OUTPUT, COUNT_ROW_PANEL,
	COUNT_ROW_REGION, COUNT_ROW_SESSION, COUNT_ROW_STATUS, COUNT_ROWS_MINIMUM, COUNT_SECONDS_AFTER, COUNT_SECONDS_BEFORE, COUNT_SECONDS_HOUR, COUNT_SECONDS_MINUTE, COUNT_STATUS_MARGIN,
	COUNT_STATUS_RULE_SPACE, COUNT_TICK_WIGGLE_LAST, COUNT_TICKS_ANTENNA, COUNT_TICKS_BLINK, COUNT_TICKS_VIEW, COUNT_TIME_WORKING, COUNT_WIDTH_CRITTER, COUNT_WIDTH_FRAME_INNER,
	COUNT_YEAR_PERMANENT, CRITTER_ANTENNA, CRITTER_EYES, CRITTER_HEAD_LOWER, CRITTER_HEAD_TOP, CRITTER_HEAD_UPPER, CRITTER_LEGS, CRITTER_MOUTHS, FORMAT_CLOCK, FORMAT_COLOR,
	FORMAT_ELAPSED, FORMAT_MARKER_PANEL, FORMAT_MODEL_BRACKETS, FORMAT_POSITION, FORMAT_REGION, FORMAT_SECONDS_REMAINING, FORMAT_TENTHS, FRAMES_PANEL, GLYPH_RULE_PANEL,
	GLYPHS_BAR, GREP_CACHE_BUFFER, GREP_CACHE_SIZE, GREP_CARD_FREE, GREP_LAYERS, GREP_TOKENS, KEY_ARCHITECTURE, KEY_BASENAME, KEY_SIZE_LABEL, LABEL_CARD, LABEL_LAYERS,
	LABEL_LOAD, LABEL_LOADED, LABEL_MEMORY_USED, LABEL_NOT_LOADED, LABEL_PANEL_CHATTING, LABEL_PANEL_CODING, LABEL_PANEL_LOADING, LABEL_PRELOADING, LABEL_RETENTION_AFTER,
	LABEL_RETENTION_DEFAULT, LABEL_RETENTION_EACH, LABEL_RETENTION_PERMANENT, LABEL_RETENTION_UNLOADS, LABEL_SERVER_DOWN, LABEL_THREADS, LABEL_THREADS_DEFAULT, LABEL_TOKENS,
	LABEL_UNLOADS_IN, LABELS_PANEL, MARKER_CACHE_LINE, MARKER_ELLIPSIS, NAME_BUFFER_PROCESSOR, NAME_CARD_PATTERN, NAME_CARD_TOTAL, NAME_CARD_USED, NAME_DIRECTORY_TASKS,
	NAME_FILE_CHILDREN, NAME_FILE_COMMAND_LINE, NAME_FILE_PROCESS_STATUS, NAME_FILE_STAT, NAME_GRAPHICS, NAME_PROCESSOR, NAME_SERVER, NAME_ZONE_PACKAGE, NAME_ZONE_PATTERN,
	NAME_ZONE_TEMPERATURE, NAME_ZONE_TYPE, NAMES_RUNNER, OPTION_RUNNER_MODEL, OPTIONS_JOURNAL_LAST, OPTION_JOURNAL_GREP, OPTION_JOURNAL_OUTPUT, OPTION_JOURNAL_SINCE, OPTION_JOURNAL_UNTIL, FORMAT_JOURNAL_TIME, DIRECTORY_PROCESSES, PATTERN_PANEL_ESCAPE, OUTPUT_JOURNAL_PLAIN,
	OUTPUT_JOURNAL_UNIX, PADDING_SHRINK, PADDING_SHRUNK, PATH_CARDS, PATH_MEMORY_INFORMATION, PATH_STAT, PATH_THERMAL, PATTERN_CACHE_BUFFER, PATTERN_CACHE_SIZE,
	PATTERN_CARD_FREE, PATTERN_FRACTION_LONG, PATTERN_LAYERS, PATTERN_MOUTH, PATTERN_RESIDENT, PATTERN_RETENTION_DURATION, PATTERN_SECONDS_ONLY, PATTERN_THREADS_MODEL,
	PATTERN_TOKENS_COUNT, PREFIX_BLOB, SECONDS_PANEL_COMMAND, SECONDS_PANEL_FRAME, SECONDS_PANEL_JOIN, SECONDS_PANEL_PS, SECONDS_PANEL_READY,
	SECONDS_PANEL_SETTLE, SECONDS_PANEL_SHOW, SEPARATOR_COMMAND_LINE, SEPARATOR_LAYERS, SEPARATOR_MEMORY, SEPARATOR_VALUES, SEQUENCE_COLOR_RESET, SEQUENCE_CURSOR_RESTORE,
	SEQUENCE_CURSOR_SAVE, SEQUENCE_CURSOR_SHOW, SEQUENCE_HISTORY_CLEAR, SEQUENCE_LINE_CLEAR, SEQUENCE_REGION_RESET, SEQUENCE_SCREEN_CLEAR, SEQUENCE_WRAP_OFF,
	SEQUENCE_WRAP_ON, SHEET_HINT, SHEET_VIEWS_CHAT, SHEET_VIEWS_CODE, STATE_ACTIVATING, SUFFIX_LATEST, TICKERS_WAIT, TICKERS_WORK, UNIT_GIGABYTE, UNIT_SHARE,
	UNIT_TEMPERATURE, UNITS_RETENTION)
from .optimize import source_read
from .terminal_input import echo_restore, echo_set

# colors of the panels

SEQUENCE_LAVENDER = FORMAT_COLOR.format(COLOR_LAVENDER)
SEQUENCE_ORANGE = FORMAT_COLOR.format(COLOR_ORANGE)

class Geometry(NamedTuple):

	# use to hold the columns of one panel row

	column_right: int
	column_frame: int
	column_text: int
	width_text: int
	is_bar: bool
	column_bar: int
	column_bar_text: int
	column_sheet: int
	column_sheet_text: int
	column_sheet_right: int

def position_build(row: int, column: int) -> str:

	# use to build a cursor position

	return FORMAT_POSITION.format(row, column)

def int_read(value: object) -> int:

	# use to read a whole number from any value, zero when it is none

	try:
		return int(value)
	except (TypeError, ValueError):
		return 0

def file_read(path: str) -> str:

	# use to read a text file, empty when it is unreadable

	try:
		with open(path, encoding="utf-8", errors="replace") as handle:
			return handle.read()
	except OSError:
		return ""

def retention_describe(value: object) -> str:

	# use to describe a keep alive value in words

	text_value = str(value)

	# a negative value keeps the model

	if text_value.startswith("-"):
		return LABEL_RETENTION_PERMANENT

	# seconds split into hours, minutes and seconds

	if PATTERN_SECONDS_ONLY.fullmatch(text_value):
		count_value = int(text_value)
		list_counts = [count_value // COUNT_SECONDS_HOUR, count_value % COUNT_SECONDS_HOUR // COUNT_SECONDS_MINUTE, count_value % COUNT_SECONDS_MINUTE]
	else:

		# a duration such as 1h30m

		match = PATTERN_RETENTION_DURATION.fullmatch(text_value)
		if match is None:
			return f"{LABEL_RETENTION_UNLOADS} {text_value} {LABEL_RETENTION_AFTER}"
		list_counts = [int((match.group(1) or "0h")[:-1]), int((match.group(2) or "0m")[:-1]), int(match.group(3) or 0)]

	# one part for each unit that is not zero

	text_parts = ""
	for count_unit, name_unit in zip(list_counts, UNITS_RETENTION):
		if count_unit == 1:
			text_parts += f" 1 {name_unit}"
		elif count_unit > 1:
			text_parts += f" {count_unit} {name_unit}s"
	if not text_parts:
		return LABEL_RETENTION_EACH
	return f"{LABEL_RETENTION_UNLOADS}{text_parts} {LABEL_RETENTION_AFTER}"

def status_label_pick(is_loaded: bool, is_chat: bool) -> str:

	# use to pick the status label

	if not is_loaded:
		return LABEL_PANEL_LOADING
	return LABEL_PANEL_CHATTING if is_chat else LABEL_PANEL_CODING

def status_line_build(text_label: str, name_model: str, count_columns: int) -> str:

	# use to build the status line, the rule fills the width

	count_width = max(COUNT_COLUMNS_MINIMUM, count_columns)
	text_marker = FORMAT_MARKER_PANEL.format(TICKERS_WAIT[0])
	text_begin = text_label + " "
	text_model = FORMAT_MODEL_BRACKETS.format(name_model)
	text_end = " " + text_model

	# a long model name is cut with an ellipsis

	count_span = count_width - COUNT_STATUS_MARGIN
	count_limit = count_span - len(text_begin) - COUNT_STATUS_RULE_SPACE
	if count_limit > 0 and len(text_end) > count_limit:
		text_end = text_end[:count_limit] + MARKER_ELLIPSIS + text_end[-COUNT_ELLIPSIS_TAIL:]

	# the rule takes what is left

	count_rule = max(0, count_span - len(text_begin) - len(text_end))
	text_line = SEQUENCE_LAVENDER + text_marker + " " + text_begin + GLYPH_RULE_PANEL * count_rule + text_end + SEQUENCE_COLOR_RESET

	# label and model name in the text color, brackets and rule stay lavender

	text_line = text_line.replace(text_label, SEQUENCE_COLOR_RESET + text_label + SEQUENCE_LAVENDER, 1)
	text_line = text_line.replace(text_model, FORMAT_MODEL_BRACKETS.format(SEQUENCE_COLOR_RESET + name_model + SEQUENCE_LAVENDER), 1)

	# a narrow terminal shortens the rule

	count_excess = len(PATTERN_PANEL_ESCAPE.sub("", text_line)) - count_columns
	text_pair = GLYPH_RULE_PANEL * 2
	while count_excess > 0 and text_pair in text_line:
		text_line = text_line.replace(text_pair, GLYPH_RULE_PANEL, 1)
		count_excess -= 1
	return text_line

def status_sequence_build(text_label: str, name_model: str, count_rows: int, count_columns: int) -> str:

	# use to build the write that draws the status line, clears the gaps and sets the scroll region

	return (SEQUENCE_CURSOR_SAVE + SEQUENCE_WRAP_OFF + position_build(COUNT_ROW_STATUS, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR + status_line_build(text_label, name_model, count_columns)
		+ position_build(COUNT_ROW_GAP, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR + position_build(COUNT_ROW_GAP_PANEL, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR
		+ FORMAT_REGION.format(COUNT_ROW_REGION, count_rows) + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_RESTORE)

def marker_sequence_build(text_frame: str) -> str:

	# use to build the write that draws the animation frame in the status line

	return (SEQUENCE_CURSOR_SAVE + position_build(COUNT_ROW_STATUS, COUNT_COLUMN_FIRST) + SEQUENCE_LAVENDER + FORMAT_MARKER_PANEL.format(text_frame) + SEQUENCE_COLOR_RESET
		+ SEQUENCE_CURSOR_RESTORE)

def critter_build(state_antenna: str, state_eyes: str, state_legs: str, index_mouth: int) -> list[str]:

	# use to build the seven lines of the critter

	return [CRITTER_ANTENNA[state_antenna], CRITTER_HEAD_TOP, CRITTER_HEAD_UPPER, CRITTER_EYES[state_eyes], CRITTER_MOUTHS[index_mouth], CRITTER_HEAD_LOWER, CRITTER_LEGS[state_legs]]

def sheet_views_pick(is_chat: bool) -> tuple:

	# use to pick the command sheet views of the mode

	return SHEET_VIEWS_CHAT if is_chat else SHEET_VIEWS_CODE

def sheet_widths_find(views: tuple) -> tuple[int, int]:

	# use to find the command and description columns, fixed across the views

	width_command = max(len(text_command) for view in views for text_command, _ in view) + COUNT_PADDING_COMMAND
	width_description = max(len(text_description) for view in views for _, text_description in view)
	return width_command, width_description

def sheet_lines_build(views: tuple, index_view: int, is_warning: bool) -> list[str]:

	# use to build the lines of one command sheet view, the hint replaces the first line while the card is busy

	width_command, width_description = sheet_widths_find(views)
	list_lines = [f"{text_command:<{width_command}}{text_description:>{width_description}}" for text_command, text_description in views[index_view % len(views)]]
	if is_warning:
		list_lines[0] = f"{SHEET_HINT[0]:<{width_command}}{SHEET_HINT[1]:>{width_description}}"
	return list_lines

def panel_lines_build(list_values: list[str], width_value_widest: int) -> list[str]:

	# use to build the panel lines, labels left and values right aligned

	width_label = max(len(text_label) for text_label in LABELS_PANEL) + COUNT_PADDING_LABEL
	return [f"{text_label:<{width_label}}{' ' * (width_value_widest - len(text_value))}{text_value}" for text_label, text_value in zip(LABELS_PANEL, list_values)]

def bar_build(list_sizes: list[int], count_total: int) -> list[str]:

	# use to build the memory bar rows, cells fill from the bottom left upwards

	count_cells = COUNT_BAR_COLUMNS * COUNT_HEIGHT_PANEL
	count_sum = 0
	list_limits = []
	for count_size in list_sizes:
		count_sum += count_size
		list_limits.append((count_sum * count_cells + count_total // 2) // count_total if count_total > 0 else 0)
	list_limits.append(count_cells)
	list_rows = []
	for index_row in range(COUNT_HEIGHT_PANEL):
		text_row = ""
		index_last = None
		for index_column in range(COUNT_BAR_COLUMNS):

			# the segment this cell belongs to

			index_cell = (COUNT_HEIGHT_PANEL - 1 - index_row) * COUNT_BAR_COLUMNS + index_column
			index_segment = 0
			while index_cell >= list_limits[index_segment]:
				index_segment += 1

			# the color changes only with the segment

			if index_segment != index_last:
				text_row += FORMAT_COLOR.format(COLORS_BAR[index_segment])
				index_last = index_segment
			text_row += GLYPHS_BAR[index_segment]
		list_rows.append(text_row + SEQUENCE_COLOR_RESET)
	return list_rows

def geometry_build(count_columns: int, width_panel_widest: int, width_sheet: int) -> Geometry:

	# use to place the sheet, the panel and the memory bar across the width

	column_frame_minimum = COUNT_WIDTH_CRITTER + COUNT_GAP_CRITTER + 1
	column_bar = count_columns - (COUNT_BAR_COLUMNS + COUNT_BAR_FRAMES) + 1
	column_right = count_columns

	# the bar shows when the panel keeps its room beside it

	is_bar = column_bar - COUNT_GAP_BAR - 1 - width_panel_widest - COUNT_WIDTH_FRAME_INNER >= column_frame_minimum
	if is_bar:
		column_right = column_bar - COUNT_GAP_BAR - 1
	column_frame = max(column_right - width_panel_widest - COUNT_WIDTH_FRAME_INNER, column_frame_minimum)
	column_sheet_right = column_frame - COUNT_GAP_SHEET - 1
	column_sheet = column_sheet_right - width_sheet - COUNT_WIDTH_FRAME_INNER
	return Geometry(column_right, column_frame, column_frame + 2, column_right - column_frame - COUNT_WIDTH_FRAME_INNER, is_bar, column_bar, column_bar + 2, column_sheet, column_sheet + 2,
		column_sheet_right)

def frame_build(count_row: int, column_left: int, column_text: int, text_shown: str, column_right: int, glyphs: tuple[str, str]) -> str:

	# use to build one bracketed part of a row

	return (position_build(count_row, column_left) + SEQUENCE_LAVENDER + glyphs[0] + SEQUENCE_COLOR_RESET + position_build(count_row, column_text) + text_shown
		+ position_build(count_row, column_right) + SEQUENCE_LAVENDER + glyphs[1] + SEQUENCE_COLOR_RESET)

def shrink_build(text_line: str, width_text: int) -> str:

	# use to fit a panel line in a narrow terminal, spaces first, then a cut with an ellipsis

	count_shrink = len(text_line) - width_text
	while count_shrink > 0 and PADDING_SHRINK in text_line:
		text_line = text_line.replace(PADDING_SHRINK, PADDING_SHRUNK, 1)
		count_shrink -= 1
	count_cut = width_text - len(MARKER_ELLIPSIS)
	if len(text_line) > width_text and count_cut > 0:
		text_line = text_line[:count_cut].removesuffix(" ") + MARKER_ELLIPSIS
	return text_line[:width_text]

def rows_build(count_columns: int, list_critter: list[str], list_panel: list[str], list_bar: list[str], list_sheet: list[str], width_panel_widest: int, list_warnings: list[str]) -> list[str]:

	# use to build the seven panel rows, each one a single write

	count_last = COUNT_HEIGHT_PANEL - 1
	geometry = geometry_build(count_columns, width_panel_widest, len(list_sheet[0]))
	column_frame_minimum = COUNT_WIDTH_CRITTER + COUNT_GAP_CRITTER + 1
	list_rows = []
	for index_line in range(COUNT_HEIGHT_PANEL):
		count_row = COUNT_ROW_PANEL + index_line

		# the critter is always there

		text_output = (SEQUENCE_CURSOR_SAVE + SEQUENCE_WRAP_OFF + position_build(count_row, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR + SEQUENCE_LAVENDER + list_critter[index_line]
			+ SEQUENCE_COLOR_RESET)

		# no room beside it, the critter stays alone

		if geometry.width_text < 1:
			list_rows.append(text_output + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_RESTORE)
			continue

		# the bracket pieces of this row

		glyphs = FRAMES_PANEL[0] if index_line == 0 else FRAMES_PANEL[2] if index_line == count_last else FRAMES_PANEL[1]

		# warnings are orange, after the cut so widths stay true

		text_shown = shrink_build(list_panel[index_line], geometry.width_text)
		for text_warning in list_warnings:
			if text_warning:
				text_shown = text_shown.replace(text_warning, SEQUENCE_ORANGE + text_warning + SEQUENCE_COLOR_RESET, 1)
		text_sheet = list_sheet[index_line]
		if index_line == 0 and list_warnings:
			text_sheet = SEQUENCE_ORANGE + text_sheet + SEQUENCE_COLOR_RESET

		# the sheet, the panel and the memory bar

		if geometry.column_sheet >= column_frame_minimum:
			text_output += frame_build(count_row, geometry.column_sheet, geometry.column_sheet_text, text_sheet, geometry.column_sheet_right, glyphs)
		text_output += frame_build(count_row, geometry.column_frame, geometry.column_text, text_shown, geometry.column_right, glyphs)
		if geometry.is_bar:
			text_output += frame_build(count_row, geometry.column_bar, geometry.column_bar_text, list_bar[index_line], count_columns, glyphs)
		list_rows.append(text_output + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_RESTORE)
	return list_rows

def tenths_format(count_tenths: int) -> str:

	# use to write tenths as a decimal

	return FORMAT_TENTHS.format(count_tenths // COUNT_FACTOR_TENTHS, count_tenths % COUNT_FACTOR_TENTHS)

def processor_read(path_stat: str) -> tuple[int, int]:

	# use to read the processor counters, the total and the idle ones

	list_fields = file_read(path_stat).split("\n", 1)[0].split()[1:9]
	list_counts = [int_read(text_field) for text_field in list_fields] + [0] * (8 - len(list_fields))
	return sum(list_counts), list_counts[3] + list_counts[4]

def load_compute(count_total: int, count_idle: int, count_total_last: int | None, count_idle_last: int | None) -> int:

	# use to compute the load share since the last read, zero the first time

	if count_total_last is None or count_idle_last is None:
		return 0
	delta_total = count_total - count_total_last
	if delta_total <= 0:
		return 0
	return (delta_total - (count_idle - count_idle_last)) * COUNT_FACTOR_PERCENT // delta_total

def memory_read(path_information: str) -> tuple[int, int]:

	# use to read the total and available system memory in kilobytes

	count_total = count_available = 0
	for text_line in file_read(path_information).splitlines():
		list_words = text_line.split()
		if len(list_words) >= 2 and list_words[0] == "MemTotal:":
			count_total = int_read(list_words[1])
		elif len(list_words) >= 2 and list_words[0] == "MemAvailable:":
			count_available = int_read(list_words[1])
	return count_total, count_available

def thermal_find(directory_thermal: str) -> str:

	# use to find the package temperature file, the last matching zone, empty when none

	text_found = ""
	for directory_zone in sorted(glob.glob(os.path.join(directory_thermal, NAME_ZONE_PATTERN))):
		if file_read(os.path.join(directory_zone, NAME_ZONE_TYPE)).strip() == NAME_ZONE_PACKAGE:
			text_found = os.path.join(directory_zone, NAME_ZONE_TEMPERATURE)
	return text_found

def card_find(directory_cards: str) -> tuple[str, str]:

	# use to find the graphics card memory files, the first readable one, empty when none

	for directory_card in sorted(glob.glob(os.path.join(directory_cards, NAME_CARD_PATTERN))):
		file_total = os.path.join(directory_card, NAME_CARD_TOTAL)
		if os.access(file_total, os.R_OK):
			return file_total, os.path.join(directory_card, NAME_CARD_USED)
	return "", ""

def server_time_read(pid_server: str, directory_processes: str) -> int:

	# use to sum the processor time of the server and its runners in clock ticks

	if not pid_server:
		return 0
	list_processes = [pid_server]

	# runners of every server thread

	for file_children in glob.glob(os.path.join(directory_processes, pid_server, NAME_DIRECTORY_TASKS, "*", NAME_FILE_CHILDREN)):
		list_processes += file_read(file_children).split()

	# user and system time of each

	count_time = 0
	for text_process in list_processes:
		text_stat = file_read(os.path.join(directory_processes, text_process, NAME_FILE_STAT))
		if not text_stat:
			continue
		list_fields = text_stat.rpartition(") ")[2].split()
		if len(list_fields) > 12:
			count_time += int_read(list_fields[11]) + int_read(list_fields[12])
	return count_time

def runner_find(directory_processes: str) -> str:

	# use to find the model runner, the first process of the server with a model argument

	for directory_process in sorted(glob.glob(os.path.join(directory_processes, "[0-9]*"))):
		try:
			with open(os.path.join(directory_process, NAME_FILE_COMMAND_LINE), "rb") as handle:
				text_command = " ".join(part for part in handle.read().decode("utf-8", "replace").split(SEPARATOR_COMMAND_LINE) if part)
		except OSError:
			continue
		if OPTION_RUNNER_MODEL in text_command and any(name_runner in text_command for name_runner in NAMES_RUNNER):
			return os.path.basename(directory_process)
	return ""

def resident_read(directory_processes: str, pid_runner: str) -> int:

	# use to read the memory a runner holds in bytes

	match = PATTERN_RESIDENT.search(file_read(os.path.join(directory_processes, pid_runner, NAME_FILE_PROCESS_STATUS)))
	return int(match.group(1)) * COUNT_BYTES_KIBIBYTE if match else 0

def expiry_read(text_expiry: object) -> int:

	# use to read when the model unloads, permanent when it never does, zero when unreadable

	try:
		text_time = PATTERN_FRACTION_LONG.sub(r"\1", text_expiry.replace("Z", "+00:00"))
		moment = datetime.datetime.fromisoformat(text_time)
		return COUNT_EXPIRY_PERMANENT if moment.year == COUNT_YEAR_PERMANENT else int(moment.timestamp())
	except (AttributeError, TypeError, ValueError, OverflowError, OSError):
		return 0

def running_parse(list_models: list[dict], name_model: str) -> tuple[int, int, int, int, int]:

	# use to read how many models run and the size, card share, context and expiry of the one named

	entry_model = next((entry for entry in list_models if entry.get("name") in (name_model, name_model + SUFFIX_LATEST)), None)
	if entry_model is None:
		return len(list_models), 0, 0, 0, 0
	return (len(list_models), int_read(entry_model.get("size")), int_read(entry_model.get("size_vram")), int_read(entry_model.get("context_length")),
		expiry_read(entry_model.get("expires_at")))

def command_run(command: list[str] | tuple[str, ...], seconds: float = SECONDS_PANEL_COMMAND) -> str:

	# use to run a system command and read its output, empty when it fails or takes too long

	try:
		result = subprocess.run(list(command), capture_output=True, text=True, errors="replace", timeout=seconds, stdin=subprocess.DEVNULL)
	except (OSError, subprocess.SubprocessError):
		return ""
	return result.stdout

def journal_last(function_run: Callable[[list[str]], str], text_pattern: str, name_output: str) -> str:

	# use to read the newest journal line of the server that matches

	command = [*COMMAND_JOURNAL, OPTION_JOURNAL_OUTPUT, name_output, *OPTIONS_JOURNAL_LAST, OPTION_JOURNAL_GREP, text_pattern]
	return function_run(command).rstrip("\n")

def cache_read(function_run: Callable[[list[str]], str], count_model_size: int) -> tuple[int, int, int]:

	# use to read the cache size, its share on the card and its cells from the server log

	count_bytes = count_card = count_cells = 0
	text_size = journal_last(function_run, GREP_CACHE_SIZE, OUTPUT_JOURNAL_UNIX)
	match = PATTERN_CACHE_SIZE.search(text_size)
	if match:
		count_bytes = int(match.group(1)) * COUNT_BYTES_MEBIBYTE
		count_cells = int(match.group(2))

		# the buffer lines of the same load say how much sits on the card

		text_time = text_size.split(".", 1)[0]
		if text_time.isdigit():
			command = [*COMMAND_JOURNAL, OPTION_JOURNAL_SINCE, FORMAT_JOURNAL_TIME.format(int(text_time) - COUNT_SECONDS_BEFORE), OPTION_JOURNAL_UNTIL,
				FORMAT_JOURNAL_TIME.format(int(text_time) + COUNT_SECONDS_AFTER), OPTION_JOURNAL_OUTPUT, OUTPUT_JOURNAL_PLAIN, OPTION_JOURNAL_GREP, GREP_CACHE_BUFFER]
			for text_line in function_run(command).splitlines():
				match_buffer = PATTERN_CACHE_BUFFER.match(text_line)
				if match_buffer and match_buffer.group(1) != NAME_BUFFER_PROCESSOR:
					count_card += int(match_buffer.group(2)) * COUNT_BYTES_MEBIBYTE

	# a cache bigger than the model belongs to another model

	if count_bytes > count_model_size:
		count_bytes = count_card = 0
	return count_bytes, count_card, count_cells

def layers_read(function_run: Callable[[list[str]], str]) -> tuple[str, str]:

	# use to read the layers on the card and the total from the server log, empty when unknown

	match = PATTERN_LAYERS.search(journal_last(function_run, GREP_LAYERS, OUTPUT_JOURNAL_PLAIN))
	return (match.group(1), match.group(2)) if match else ("", "")

def card_busy_read(function_run: Callable[[list[str]], str]) -> bool:

	# use to check that other programs held the card when the model loaded

	match = PATTERN_CARD_FREE.search(journal_last(function_run, GREP_CARD_FREE, OUTPUT_JOURNAL_PLAIN))
	return bool(match) and int(match.group(1)) - int(match.group(2)) > COUNT_LIMIT_CARD_OTHER

def tokens_read(function_run: Callable[[list[str]], str], count_cells: int) -> int:

	# use to read the tokens in the cache from the server log

	text_line = journal_last(function_run, GREP_TOKENS, OUTPUT_JOURNAL_PLAIN)
	match = PATTERN_TOKENS_COUNT.search(text_line)
	count_tokens = int(match.group(1)) if match and MARKER_CACHE_LINE not in text_line else 0
	return min(count_tokens, count_cells)

def model_base_read(configuration: dict, name_build: str, information_build: dict | None) -> str | None:

	# use to find the downloaded model behind a build: its name, empty for a downloaded model, none to keep the details

	source_build = source_read(information_build)
	if not source_build:
		return None
	parents = module_ollama.models_parents_list(configuration, SECONDS_PANEL_SHOW) or {}
	name_parent = parents[name_build] if name_build in parents else parents.get(name_build + SUFFIX_LATEST, "")

	# a downloaded model is its own base

	if not name_parent or (not name_parent.startswith(PREFIX_BLOB) and name_parent not in parents and name_parent + SUFFIX_LATEST not in parents):
		return ""

	# the other downloaded models that share the weights file

	list_candidates = []
	for name_other, name_parent_other in parents.items():
		if name_other in (name_build, name_build + SUFFIX_LATEST):
			continue
		if name_parent_other and (name_parent_other.startswith(PREFIX_BLOB) or name_parent_other in parents or name_parent_other + SUFFIX_LATEST in parents):
			continue
		if source_read(module_ollama.model_show(configuration, name_other, SECONDS_PANEL_SHOW)) == source_build:
			list_candidates.append(name_other)
	if not list_candidates:
		return None
	return min(list_candidates, key=lambda name_candidate: (len(name_candidate), name_candidate)).removesuffix(SUFFIX_LATEST)

def refresh_remainder(count_ticks: int, is_loaded: bool, count_delta: int) -> int:

	# use to find where the tick falls in the refresh cycle, zero refreshes the values: a loaded and idle model every 6 seconds, otherwise every 2

	if is_loaded and count_delta <= COUNT_TIME_WORKING:
		return count_ticks % COUNT_FRAMES_IDLE
	return count_ticks % COUNT_FRAMES_STATUS

def critter_state(count_ticks: int, is_loaded: bool, count_delta: int, index_talk: int) -> tuple[str, str, str, int, int]:

	# use to pick the critter's pose: walks while loading, talks while working, blinks and wiggles while waiting

	state_antenna, state_eyes, state_legs, index_mouth = "up", "open", "stand", 0
	if not is_loaded:
		state_legs = "left" if count_ticks % 2 == 0 else "right"
	elif count_delta > COUNT_TIME_WORKING:
		index_mouth = PATTERN_MOUTH[index_talk % len(PATTERN_MOUTH)]
		index_talk += 1
	else:
		if count_ticks % COUNT_TICKS_BLINK == 0:
			state_eyes = "shut"
		if count_ticks % COUNT_TICKS_ANTENNA in (0, COUNT_TICK_WIGGLE_LAST):
			state_antenna = "wiggle"
	return state_antenna, state_eyes, state_legs, index_mouth, index_talk

def size_read_default() -> tuple[int, int] | None:

	# use to read the rows and columns of the terminal, none when it cannot

	try:
		size = os.get_terminal_size(sys.__stdout__.fileno())
	except (OSError, ValueError, AttributeError):
		return None
	return size.lines, size.columns

def repaint_request_default() -> None:

	# use to ask ADA to repaint its conversation for the new size

	try:
		signal.pthread_kill(threading.main_thread().ident, module_screen.SIGNAL_REPAINT)
	except (OSError, AttributeError, ValueError, TypeError):
		pass

class Panels:

	# use to draw the screen around the conversation from a thread

	def __init__(self, configuration: dict, is_chat: bool, output: Callable[[str], None] | None = None, size_read: Callable[[], tuple[int, int] | None] | None = None,
				 function_run: Callable[[list[str]], str] | None = None, repaint_request: Callable[[], None] | None = None, directory_processes: str | None = None,
				 path_stat: str = PATH_STAT, path_information: str = PATH_MEMORY_INFORMATION, directory_thermal: str = PATH_THERMAL, directory_cards: str = PATH_CARDS):

		# use to keep what the screen draws and where it reads

		self.configuration, self.is_chat = configuration, is_chat
		self.output = output or module_screen.terminal_write
		self.size_read = size_read or size_read_default
		self.function_run = function_run or command_run
		self.repaint_request = repaint_request or repaint_request_default
		self.directory_processes = directory_processes or DIRECTORY_PROCESSES
		self.path_stat, self.path_information = path_stat, path_information
		self.directory_thermal, self.directory_cards = directory_thermal, directory_cards

		# threads and states

		self.event_stop = threading.Event()
		self.event_ready = threading.Event()
		self.thread: threading.Thread | None = None
		self.is_stopped = False
		self.is_held = False
		self.is_refresh_forced = False
		self.settings_terminal: list | None = None

		# values read once

		self.name_model = ""
		self.text_model = ""
		self.text_threads_model = LABEL_THREADS_DEFAULT
		self.text_version = ""
		self.address_server = ""
		self.file_temperature = ""
		self.file_card_total, self.file_card_used = "", ""
		self.pid_server = ""
		self.epoch_start = int(time.time())
		self.time_start = time.strftime(FORMAT_CLOCK)

		# values read at each update

		self.state_loaded = False
		self.state_loaded_last = False
		self.stat_total_last: int | None = None
		self.stat_idle_last: int | None = None
		self.width_value_widest = 0
		self.width_panel_widest = 0
		self.pid_runner = ""
		self.key_load_last = ""
		self.count_cache_bytes, self.count_cache_card, self.count_cache_cells = 0, 0, 0
		self.text_layers_card, self.text_layers_total = "", ""
		self.state_card_busy = False
		self.list_panel: list[str] = []
		self.list_bar: list[str] = []
		self.list_warnings: list[str] = []

		# animation

		self.count_ticks = 0
		self.index_frame = 0
		self.index_talk = 0
		self.time_last = 0
		self.size_last: tuple[int, int] = (COUNT_ROWS_MINIMUM, COUNT_COLUMNS_MINIMUM)
		self.state_critter = ("up", "open", "stand", 0)
		self.key_critter_last = self.state_critter
		self.list_frames = TICKERS_WAIT
		self.count_delta = 0

	def output_write(self, text: str) -> bool:

		# use to write one piece to the terminal under the shared lock, nothing once stopped or held

		with module_screen.LOCK_WRITE:
			if self.is_stopped or self.is_held:
				return False
			try:
				self.output(text)
			except OSError:
				return False
		return True

	def size_update(self) -> tuple[int, int]:

		# use to read the terminal size, the last one when it cannot

		size_current = self.size_read()
		return size_current if size_current is not None else self.size_last

	def status_draw(self) -> None:

		# use to draw the status line, clear the gaps and set the scroll region

		text_label = status_label_pick(self.state_loaded, self.is_chat)
		self.output_write(status_sequence_build(text_label, self.name_model, self.size_last[0], self.size_last[1]))

	def panel_draw(self) -> None:

		# use to draw the critter and the panel, one write per row

		if not self.list_panel:
			return
		count_columns = self.size_last[1]
		views = sheet_views_pick(self.is_chat)
		list_sheet = sheet_lines_build(views, self.count_ticks // COUNT_TICKS_VIEW, self.state_card_busy)
		self.width_panel_widest = max([self.width_panel_widest] + [len(text_line) for text_line in self.list_panel])
		for text_row in rows_build(count_columns, critter_build(*self.state_critter), self.list_panel, self.list_bar, list_sheet, self.width_panel_widest, self.list_warnings):
			self.output_write(text_row)

	def marker_draw(self) -> None:

		# use to draw the next animation frame of the status line

		text_frame = self.list_frames[self.index_frame % len(self.list_frames)]
		self.index_frame += 1
		self.output_write(marker_sequence_build(text_frame))

	def model_read(self) -> None:

		# use to read the model details, its base and the thread count the model sets

		configuration = self.configuration
		self.name_model = str(configuration["model"])
		information = module_ollama.model_show(configuration, self.name_model, SECONDS_PANEL_SHOW)
		details = (information or {}).get("details")
		details = details if isinstance(details, dict) else {}
		information_model = (information or {}).get("model_info")
		information_model = information_model if isinstance(information_model, dict) else {}
		text_architecture = str(information_model.get(KEY_ARCHITECTURE) or "")
		text_parameters = str(details.get("parameter_size") or "")
		text_quantization = str(details.get("quantization_level") or "")

		# the model's own name from its metadata

		if information_model.get(KEY_BASENAME):
			text_architecture = str(information_model[KEY_BASENAME])
			if information_model.get(KEY_SIZE_LABEL):
				text_parameters = str(information_model[KEY_SIZE_LABEL])

		# the downloaded model behind a build, else the model itself

		name_base = model_base_read(configuration, self.name_model, information)
		if name_base is not None:
			text_architecture = name_base or self.name_model.removesuffix(SUFFIX_LATEST)
			text_parameters = ""
		self.text_model = text_architecture + (SEPARATOR_VALUES + text_parameters if text_parameters else "") + (SEPARATOR_VALUES + text_quantization if text_quantization else "")

		# the thread count the model file sets

		match = PATTERN_THREADS_MODEL.search(str((information or {}).get("parameters") or ""))
		self.text_threads_model = match.group(1) if match else LABEL_THREADS_DEFAULT

	def setup(self) -> None:

		# use to read the values that stay and draw the first full screen

		configuration = self.configuration
		self.model_read()

		# server version and address

		self.text_version = module_ollama.version_read(configuration, SECONDS_PANEL_SHOW)
		self.address_server = urlparse(str(configuration["host"])).netloc

		# sensors and the server process

		self.file_temperature = thermal_find(self.directory_thermal)
		self.file_card_total, self.file_card_used = card_find(self.directory_cards)
		self.pid_server = self.function_run(COMMAND_SERVICE_PID).strip()
		self.time_last = server_time_read(self.pid_server, self.directory_processes)
		self.size_last = self.size_update()

		# first full draw

		self.update()
		self.status_draw()
		self.panel_draw()
		self.state_loaded_last = self.state_loaded
		self.key_critter_last = self.state_critter

	def update(self) -> None:

		# use to gather the panel values

		configuration = self.configuration
		if str(configuration["model"]) != self.name_model:
			self.model_read()
			self.status_draw()
		name_model = self.name_model
		text_retention = retention_describe(configuration["keep_alive"])
		text_until = text_retention

		# the model on the server, loaded or not

		self.state_loaded = False
		text_memory = LABEL_NOT_LOADED
		text_context = ""
		count_models_loaded = count_model_size = count_model_vram = count_context = epoch_expiry = 0
		state_login = self.function_run(COMMAND_SERVICE_ACTIVE).strip()
		list_models = module_ollama.models_running_read(configuration, SECONDS_PANEL_PS)
		if list_models is None:
			text_memory = LABEL_SERVER_DOWN
		else:
			count_models_loaded, count_model_size, count_model_vram, count_context, epoch_expiry = running_parse(list_models, name_model)
			if count_model_size > 0:
				self.state_loaded = True
				text_memory = LABEL_LOADED

				# the login preload is still warming the model

				if state_login == STATE_ACTIVATING:
					self.state_loaded = False
					text_memory = LABEL_PRELOADING
				text_context = f"{count_context} {LABEL_TOKENS}{SEPARATOR_VALUES}"

				# without a retention setting the server's own expiry shows

				if not text_retention and epoch_expiry == COUNT_EXPIRY_PERMANENT:
					text_until = LABEL_RETENTION_PERMANENT
				elif not text_retention and epoch_expiry > 0:
					text_until = FORMAT_SECONDS_REMAINING.format(LABEL_UNLOADS_IN, max(0, epoch_expiry - int(time.time())))
		if not text_until:
			text_until = LABEL_RETENTION_DEFAULT

		# processor load since the last update

		count_total, count_idle = processor_read(self.path_stat)
		count_load = load_compute(count_total, count_idle, self.stat_total_last, self.stat_idle_last)
		self.stat_total_last, self.stat_idle_last = count_total, count_idle
		text_processor = f"{count_load}{UNIT_SHARE} {LABEL_LOAD}"
		if self.file_temperature:
			text_degrees = file_read(self.file_temperature).strip()
			if text_degrees.lstrip("-").isdigit():
				text_processor += f"{SEPARATOR_VALUES}{int(text_degrees) // COUNT_DIVISOR_DEGREES}{UNIT_TEMPERATURE}"

		# system memory

		count_memory_total, count_memory_available = memory_read(self.path_information)
		count_memory_used = count_memory_total - count_memory_available
		text_used = tenths_format(count_memory_used * COUNT_FACTOR_TENTHS // COUNT_DIVISOR_MEMORY)
		text_total = tenths_format(count_memory_total * COUNT_FACTOR_TENTHS // COUNT_DIVISOR_MEMORY)

		# graphics card memory

		count_card_total = int_read(file_read(self.file_card_total).strip()) if self.file_card_total else 0
		count_card_used = int_read(file_read(self.file_card_used).strip()) if self.file_card_used else 0
		text_card = ""
		if count_card_total > 0:
			text_card = (f"{SEPARATOR_VALUES}{tenths_format(count_card_used * COUNT_FACTOR_TENTHS // COUNT_DIVISOR_CARD)}{SEPARATOR_MEMORY}"
				f"{tenths_format(count_card_total * COUNT_FACTOR_TENTHS // COUNT_DIVISOR_CARD)} {UNIT_GIGABYTE} {LABEL_CARD}")
		count_bytes_total = count_memory_total * COUNT_BYTES_KIBIBYTE + count_card_total

		# one loaded model owns the one runner, found once and kept while it lives

		if count_model_size > 0 and count_models_loaded == 1:
			if not self.pid_runner or not os.access(os.path.join(self.directory_processes, self.pid_runner, NAME_FILE_PROCESS_STATUS), os.R_OK):
				self.pid_runner = runner_find(self.directory_processes)
			count_resident = resident_read(self.directory_processes, self.pid_runner) if self.pid_runner else 0

			# the server leaves mapped weights out of its size

			if count_resident + count_model_vram > count_model_size:
				count_model_size = count_resident + count_model_vram
		if count_model_size > 0:
			count_size_tenths = (count_model_size * COUNT_FACTOR_TENTHS + COUNT_DIVISOR_GIGABYTE // 2) // COUNT_DIVISOR_GIGABYTE
			count_share_graphics = (count_model_vram * COUNT_FACTOR_PERCENT + count_model_size // 2) // count_model_size
			text_memory = (f"{text_memory.split(SEPARATOR_VALUES)[0]}{SEPARATOR_VALUES}{tenths_format(count_size_tenths)} {UNIT_GIGABYTE}{SEPARATOR_VALUES}"
				f"{COUNT_FACTOR_PERCENT - count_share_graphics}{UNIT_SHARE} {NAME_PROCESSOR}{SEPARATOR_VALUES}{count_share_graphics}{UNIT_SHARE} {NAME_GRAPHICS}")

		# cache and placement from the server log, once for each load

		text_key = f"{count_model_size} {count_model_vram}"
		if count_model_size > 0 and text_key != self.key_load_last:
			self.key_load_last = text_key
			self.count_cache_bytes, self.count_cache_card, self.count_cache_cells = cache_read(self.function_run, count_model_size)
			self.text_layers_card, self.text_layers_total = layers_read(self.function_run)
			self.state_card_busy = card_busy_read(self.function_run)
		if count_model_size == 0:
			self.key_load_last = ""
			self.text_layers_card, self.text_layers_total = "", ""
			self.state_card_busy = False
			self.count_cache_bytes = self.count_cache_card = 0
		text_layers = f"{SEPARATOR_VALUES}{self.text_layers_card}{SEPARATOR_LAYERS}{self.text_layers_total} {LABEL_LAYERS}" if self.text_layers_card else ""
		self.list_warnings = [text_layers.removeprefix(SEPARATOR_VALUES)] if self.state_card_busy else []

		# tokens in the cache

		count_tokens = tokens_read(self.function_run, self.count_cache_cells) if count_model_size > 0 and self.count_cache_cells > 0 else 0

		# memory bar segments

		count_weights_card = max(0, count_model_vram - self.count_cache_card)
		count_weights_memory = max(0, count_model_size - self.count_cache_bytes - count_weights_card)
		count_cache_filled = self.count_cache_bytes * count_tokens // self.count_cache_cells if self.count_cache_cells > 0 else 0
		count_cache_reserved = self.count_cache_bytes - count_cache_filled
		count_card_other = max(0, count_card_used - count_model_vram)
		self.list_bar = bar_build([count_weights_memory, count_weights_card, count_cache_filled, count_cache_reserved, count_card_other], count_bytes_total)

		# session time

		count_elapsed = int(time.time()) - self.epoch_start
		text_elapsed = FORMAT_ELAPSED.format(count_elapsed // COUNT_SECONDS_HOUR, count_elapsed % COUNT_SECONDS_HOUR // COUNT_SECONDS_MINUTE, count_elapsed % COUNT_SECONDS_MINUTE)

		# the thread count shown, the setting first, then the model's own

		count_threads = int_read(configuration.get("threads"))
		text_threads = str(count_threads) if count_threads > 0 else self.text_threads_model
		list_values = [
			self.text_model,
			f"{text_context}{text_threads} {LABEL_THREADS}{text_layers}",
			text_memory,
			text_processor,
			f"{text_used}{SEPARATOR_MEMORY}{text_total} {UNIT_GIGABYTE} {LABEL_MEMORY_USED}{text_card}",
			f"{NAME_SERVER} {self.text_version}{SEPARATOR_VALUES}{self.address_server}",
			f"{text_until}{SEPARATOR_VALUES}{self.time_start}{SEPARATOR_VALUES}{text_elapsed}",
		]

		# values right aligned to the widest one seen

		self.width_value_widest = max([self.width_value_widest] + [len(text_value) for text_value in list_values])
		self.list_panel = panel_lines_build(list_values, self.width_value_widest)

	def resize_handle(self) -> bool:

		# use to follow a new terminal size once it settles, true when the screen was cleared and drawn again

		size_current = self.size_update()
		if size_current == self.size_last:
			return False

		# wait until two reads in a row agree

		size_settled = None
		while size_settled != size_current:
			size_settled = size_current
			if self.event_stop.wait(SECONDS_PANEL_SETTLE):
				return False
			size_current = self.size_update()
		self.size_last = size_current

		# clear the rows above the conversation and what the resize left in the history

		text_clear = "".join(position_build(count_row, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR for count_row in range(COUNT_ROW_STATUS, COUNT_ROW_SESSION))
		self.output_write(SEQUENCE_CURSOR_SAVE + text_clear + SEQUENCE_HISTORY_CLEAR + SEQUENCE_CURSOR_RESTORE)
		self.status_draw()

		# the conversation repaints for the new size

		self.repaint_request()
		return True

	def tick(self) -> None:

		# use to run one frame: follow the server, the size and the values, then draw what changed

		if self.is_held:
			return
		self.count_ticks += 1
		is_redraw = False

		# the screen comes back after a pager or editor

		if self.is_refresh_forced:
			self.is_refresh_forced = False
			self.status_draw()
			is_redraw = True

		# working when the server time grows

		time_current = server_time_read(self.pid_server, self.directory_processes)
		self.count_delta = time_current - self.time_last
		self.time_last = time_current
		self.list_frames = TICKERS_WORK if self.count_delta > COUNT_TIME_WORKING else TICKERS_WAIT
		count_remainder = refresh_remainder(self.count_ticks, self.state_loaded, self.count_delta)

		# a new size clears the rows above the conversation

		if self.resize_handle():
			is_redraw = True

		# the values refresh, the status line changes with the model state

		if count_remainder == 0:
			self.update()
			is_redraw = True
			if self.state_loaded != self.state_loaded_last:
				self.state_loaded_last = self.state_loaded
				self.status_draw()

		# the critter's pose

		state_antenna, state_eyes, state_legs, index_mouth, self.index_talk = critter_state(self.count_ticks, self.state_loaded, self.count_delta, self.index_talk)
		self.state_critter = (state_antenna, state_eyes, state_legs, index_mouth)
		if self.state_critter != self.key_critter_last:
			self.key_critter_last = self.state_critter
			is_redraw = True
		if is_redraw:
			self.panel_draw()
		self.marker_draw()

	def run(self) -> None:

		# use in the thread to draw until it is stopped, no failure of the screen reaches the session

		try:
			self.setup()
		except Exception:
			pass
		finally:
			self.event_ready.set()
		while not self.event_stop.wait(SECONDS_PANEL_FRAME):
			try:
				self.tick()
			except Exception:
				pass

	def screen_open(self) -> None:

		# use to clear the screen, draw the first status line and put the cursor where the conversation starts

		if sys.stdin.isatty():
			self.settings_terminal = echo_set(True)
		self.size_last = self.size_update()
		self.status_draw_first()

	def status_draw_first(self) -> None:

		# use to draw the screen before the first panel

		text_label = status_label_pick(False, self.is_chat)
		self.name_model = str(self.configuration["model"])
		self.output_write(SEQUENCE_SCREEN_CLEAR + status_sequence_build(text_label, self.name_model, self.size_last[0], self.size_last[1]) + position_build(COUNT_ROW_OUTPUT, COUNT_COLUMN_FIRST))

	def start(self) -> None:

		# use to open the screen, start the thread and wait for its first draw

		self.screen_open()
		module_screen.state_screen["panels"] = self
		self.thread = threading.Thread(target=self.run, daemon=True)
		self.thread.start()
		self.event_ready.wait(SECONDS_PANEL_READY)

	def hold(self) -> None:

		# use to stop drawing while a pager or editor owns the screen

		with module_screen.LOCK_WRITE:
			self.is_held = True

	def release(self) -> None:

		# use to draw again, everything once, after a pager or editor

		with module_screen.LOCK_WRITE:
			self.is_held = False
			self.is_refresh_forced = True

	def stop(self, code_exit: int) -> None:

		# use to end the drawing, reset the scroll region and clear the screen unless a refusal is on it

		with module_screen.LOCK_WRITE:
			if self.is_stopped:
				return
			self.is_stopped = True
			self.event_stop.set()
			text_end = SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET + SEQUENCE_CURSOR_RESTORE + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_SHOW
			if code_exit != CODE_EXIT_REFUSED:
				text_end += SEQUENCE_SCREEN_CLEAR
			try:
				self.output(text_end)
			except OSError:
				pass

		# the thread ends with the stop, a slow read does not hold the exit

		if self.thread is not None and self.thread is not threading.current_thread():
			self.thread.join(SECONDS_PANEL_JOIN)
		echo_restore(self.settings_terminal)
		module_screen.state_screen["panels"] = None
