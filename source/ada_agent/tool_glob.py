# glob tool

from __future__ import annotations

import time

from .filesystem import glob_match
from .messages import (DESCRIPTION_PARAMETER_INCLUDE_IGNORED, DESCRIPTION_PARAMETER_LIMIT_100, DESCRIPTION_PARAMETER_PATTERN_GLOB, DESCRIPTION_TOOL_GLOB,
	DETAIL_SEARCH_HIDDEN, DETAIL_SEARCH_LIMIT, DETAIL_SEARCH_TIME, ERROR_PATTERN_REQUIRED, RESULT_NO_MATCHES)
from .tools_shared import PARAMETER_STRING, boolean_parse, integer_clamp, parameter, schema_function, summary_path

NAME = "glob"

# match limits

LIMIT_DEFAULT, LIMIT_MAXIMUM = 100, 500

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_GLOB, {
		"pattern": parameter("string", DESCRIPTION_PARAMETER_PATTERN_GLOB), "path": PARAMETER_STRING, "limit": parameter("integer", DESCRIPTION_PARAMETER_LIMIT_100), "all": parameter("boolean", DESCRIPTION_PARAMETER_INCLUDE_IGNORED),
	}, ["pattern"])

def subdirectory_resolve(tools, path) -> str:

	# use to resolve an optional subdirectory

	if not path or path in (".", "./"):
		return ""
	path_real = tools.workspace.path_resolve(path)
	return "" if path_real == tools.workspace.root else tools.workspace.path_relativize(path_real)

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_path(tools, NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use to find files by glob

	pattern = arguments.get("pattern")
	if not isinstance(pattern, str) or not pattern:
		return ERROR_PATTERN_REQUIRED
	limit = integer_clamp(arguments.get("limit"), LIMIT_DEFAULT, 1, LIMIT_MAXIMUM)
	path_subdirectory = subdirectory_resolve(tools, arguments.get("path"))
	deadline = time.monotonic() + tools.configuration["search_timeout"]
	paths_matching, count_hidden = [], 0
	for path_relative, is_hidden in tools.workspace.files_iterate(path_subdirectory, boolean_parse(arguments.get("all")), deadline):
		if is_hidden:
			count_hidden += 1
			continue

		# patterns match inside the subdirectory

		if glob_match(pattern, path_relative[len(path_subdirectory) + 1:] if path_subdirectory and path_relative.startswith(path_subdirectory + "/") else path_relative):
			paths_matching.append(path_relative)
			if len(paths_matching) >= limit:
				break
	lines_output = paths_matching or [RESULT_NO_MATCHES]
	notes = []
	if len(paths_matching) >= limit:
		notes.append(DETAIL_SEARCH_LIMIT.format(limit))
	if time.monotonic() > deadline:
		notes.append(DETAIL_SEARCH_TIME)
	if count_hidden:
		notes.append(DETAIL_SEARCH_HIDDEN.format(count_hidden))
	return "\n".join(lines_output + ([f"[{'; '.join(notes)}]"] if notes else []))
