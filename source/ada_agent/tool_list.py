# list tool

from __future__ import annotations

import os

from .filesystem import protected_check
from .messages import (DESCRIPTION_PARAMETER_DEPTH, DESCRIPTION_PARAMETER_LIMIT_100, DESCRIPTION_PARAMETER_PATH_DEFAULT, DESCRIPTION_TOOL_LIST, DETAIL_LIST_IGNORED, DETAIL_LIST_LINK_UNREADABLE,
	ERROR_LIST_NOT_DIRECTORY, RESULT_LIST_DIRECTORY, RESULT_LIST_EMPTY, RESULT_LIST_FILE, RESULT_LIST_LIMIT, RESULT_LIST_LINK, RESULT_LIST_PROTECTED, RESULT_LIST_UNREADABLE)
from .tools_shared import integer_clamp, parameter, schema_function, size_format, summary_path

NAME = "list"

# depth and entry limits

DEPTH_DEFAULT, DEPTH_MAXIMUM = 1, 4
LIMIT_DEFAULT, LIMIT_MAXIMUM = 100, 500

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_LIST, {
		"path": parameter("string", DESCRIPTION_PARAMETER_PATH_DEFAULT), "depth": parameter("integer", DESCRIPTION_PARAMETER_DEPTH), "limit": parameter("integer", DESCRIPTION_PARAMETER_LIMIT_100),
	})

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_path(tools, NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use to list a directory

	workspace = tools.workspace
	path = workspace.path_resolve(arguments.get("path") or ".")
	if not os.path.isdir(path):
		return ERROR_LIST_NOT_DIRECTORY.format(arguments.get('path'))
	depth, limit = integer_clamp(arguments.get("depth"), DEPTH_DEFAULT, 1, DEPTH_MAXIMUM), integer_clamp(arguments.get("limit"), LIMIT_DEFAULT, 1, LIMIT_MAXIMUM)
	lines, count_listed, count_protected, queue_directories = [], 0, 0, [(path, 0)]
	is_more = False

	# breadth first, directories before files

	while queue_directories and not is_more:
		path_current, level_depth = queue_directories.pop(0)
		try:
			with os.scandir(path_current) as iterator_entries:
				entries = sorted(iterator_entries, key=lambda directory_entry: (not directory_entry.is_dir(follow_symlinks=False), directory_entry.name))
		except OSError as error:
			lines.append(RESULT_LIST_UNREADABLE.format(workspace.path_relativize(path_current), error.strerror))
			continue
		for entry in entries:
			path_relative = workspace.path_relativize(os.path.join(path_current, entry.name))

			# protected paths stay unlisted, counted so the listing says some are hidden

			if protected_check(path_relative):
				count_protected += 1
				continue
			if count_listed >= limit:
				is_more = True
				break
			count_listed += 1
			is_dir = entry.is_dir(follow_symlinks=False)
			hidden = workspace.ignore_check(path_relative, is_dir)
			if entry.is_symlink():
				try:
					target_link = os.readlink(entry.path)
				except OSError:
					target_link = DETAIL_LIST_LINK_UNREADABLE
				lines.append(RESULT_LIST_LINK.format(path_relative, target_link))
			elif is_dir:
				lines.append(RESULT_LIST_DIRECTORY.format(path_relative, DETAIL_LIST_IGNORED if hidden else ""))
				if level_depth + 1 < depth and not hidden:
					queue_directories.append((os.path.join(path_current, entry.name), level_depth + 1))
			else:
				try:
					size_bytes = entry.stat(follow_symlinks=False).st_size
				except OSError:
					size_bytes = 0
				lines.append(RESULT_LIST_FILE.format(path_relative, size_format(size_bytes), DETAIL_LIST_IGNORED if hidden else ""))
	if count_protected:
		lines.append(RESULT_LIST_PROTECTED.format(count_protected))
	if is_more:
		lines.append(RESULT_LIST_LIMIT.format(limit))
	return "\n".join(lines) or RESULT_LIST_EMPTY
