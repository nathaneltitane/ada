# read tool

from __future__ import annotations

import os

from . import configuration as module_configuration
from .filesystem import PathError, binary_check, file_open
from .messages import (DESCRIPTION_PARAMETER_LINES, DESCRIPTION_PARAMETER_START, DESCRIPTION_TOOL_READ, DETAIL_READ_CUT, DETAIL_READ_MORE, ERROR_READ_BEYOND, ERROR_READ_BINARY,
	ERROR_READ_LARGE, ERROR_READ_NOT_FILE, PREFIX_PATH_NOT_FOUND, RESULT_READ_CORRECTED, RESULT_READ_EMPTY, RESULT_READ_RANGE, WARNING_FILE_LINKED)
from .tools_shared import PARAMETER_STRING, integer_clamp, parameter, schema_function, size_format, summary_path

NAME = "read"

# line number separator in read output, never whitespace

SEPARATOR_LINE = "→"

# size, range and line length limits

BYTES_FILE_MAXIMUM = 50_000_000
LINE_LAST = 10**9
LINES_DEFAULT, LINES_MAXIMUM = 200, 400
LENGTH_LINE = 500

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_READ, {
		"path": PARAMETER_STRING, "start": parameter("integer", DESCRIPTION_PARAMETER_START), "lines": parameter("integer", DESCRIPTION_PARAMETER_LINES),
	}, ["path"])

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call and flag linked files

	result_preflight["summary"] = summary_path(tools, NAME, arguments)
	path_read = tools.workspace.path_resolve(arguments.get("path"))

	# hard links ask first

	if os.path.isfile(path_read) and os.stat(path_read).st_nlink > 1:
		result_preflight["caution"] = WARNING_FILE_LINKED

def call_run(tools, arguments: dict) -> str:

	# use to read a file range

	try:
		path = tools.workspace.path_resolve(arguments.get("path"))
	except PathError as error:

		# lenient mode reads the one match of a path off by its leading directories or a dot

		is_lenient = tools.configuration.get("mode") == module_configuration.MODE_LENIENT
		path_corrected = tools.workspace.path_correct(arguments.get("path")) if is_lenient and str(error).startswith(PREFIX_PATH_NOT_FOUND) else None
		if not path_corrected:
			raise
		return call_run(tools, {**arguments, "path": path_corrected}) + RESULT_READ_CORRECTED.format(path_corrected, arguments.get('path'))
	if not os.path.isfile(path):
		return ERROR_READ_NOT_FILE.format(arguments.get('path'))
	size_bytes = os.path.getsize(path)
	if binary_check(path):
		return ERROR_READ_BINARY.format(size_format(size_bytes))
	if size_bytes > BYTES_FILE_MAXIMUM:
		return ERROR_READ_LARGE.format(size_format(size_bytes))
	start, count_lines = integer_clamp(arguments.get("start"), 1, 1, LINE_LAST), integer_clamp(arguments.get("lines"), LINES_DEFAULT, 1, LINES_MAXIMUM)
	lines_output, count_total = [], 0

	# open without following links

	with os.fdopen(file_open(tools.workspace.root, path), encoding="utf-8", errors="replace") as handle:
		for count_total, line in enumerate(handle, 1):
			if start <= count_total < start + count_lines:
				text = line.rstrip("\r\n")
				lines_output.append(f"{count_total}{SEPARATOR_LINE}{text[:LENGTH_LINE]}" + (DETAIL_READ_CUT if len(text) > LENGTH_LINE else ""))

	# edit and write may now change it

	tools.paths_read.add(path)
	if count_total == 0:
		return RESULT_READ_EMPTY
	if start > count_total:
		return ERROR_READ_BEYOND.format(start, count_total)
	number_last = min(count_total, start + count_lines - 1)
	text_footer = RESULT_READ_RANGE.format(start, number_last, count_total) + (DETAIL_READ_MORE.format(number_last + 1) if number_last < count_total else "")
	return "\n".join(lines_output + [text_footer])
