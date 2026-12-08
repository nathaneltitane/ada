# symbol tool

from __future__ import annotations

import os

from . import symbols as module_symbols
from .messages import (DESCRIPTION_PARAMETER_LIMIT_50, DESCRIPTION_PARAMETER_SYMBOL_NAME, DESCRIPTION_PARAMETER_SYMBOL_PATH, DESCRIPTION_TOOL_SYMBOL, DETAIL_SYMBOL_GREP,
	DETAIL_SYMBOL_SIMILAR, DETAIL_WORKSPACE_NAME, ERROR_SYMBOL_NAME, ERROR_SYMBOL_NOT_INDEXED, ERROR_SYMBOL_OPERATION, ERROR_SYMBOL_OUTLINE, ERROR_SYMBOL_SUPPORT,
	RESULT_SYMBOL_MAP_EMPTY, RESULT_SYMBOL_MORE_DEFINITIONS, RESULT_SYMBOL_MORE_USES, RESULT_SYMBOL_NO_DEFINITION, RESULT_SYMBOL_NO_USES)
from .tools_shared import integer_clamp, parameter, schema_function

NAME = "symbol"

# operations on the index

OPERATIONS = ("definition", "references", "outline", "map")

# result limits and how much one limit unit shows

LIMIT_DEFAULT, LIMIT_MAXIMUM = 50, 200
LINES_OUTLINE_PER_LIMIT = 4
CHARACTERS_MAP_PER_LIMIT = 120
LENGTH_SUMMARY = 160

SCHEMA = schema_function(NAME,
	DESCRIPTION_TOOL_SYMBOL, {
		"operation": {"type": "string", "enum": list(OPERATIONS)},
		"name": parameter("string", DESCRIPTION_PARAMETER_SYMBOL_NAME), "path": parameter("string", DESCRIPTION_PARAMETER_SYMBOL_PATH),
		"limit": parameter("integer", DESCRIPTION_PARAMETER_LIMIT_50),
	}, ["operation"])

def definition_find(index, name: str, limit: int, note: str) -> str:

	# use to show where a name is defined

	matches = index.definitions_find(name)
	if not matches:
		similar = index.names_similar(name)
		return RESULT_SYMBOL_NO_DEFINITION.format(name, len(index.files), (DETAIL_SYMBOL_SIMILAR.format(", ".join(similar)) if similar else DETAIL_SYMBOL_GREP) + note)
	lines = [f"{path_relative}:{symbol[2]}: {symbol[1]} {symbol[5]}" + (f"  (in {symbol[4]})" if symbol[4] else "") for path_relative, symbol in matches[:limit]]
	if len(matches) > limit:
		lines.append(RESULT_SYMBOL_MORE_DEFINITIONS.format(len(matches) - limit))
	return "\n".join(lines) + note

def references_find(index, name: str, limit: int, note: str) -> str:

	# use to show where a name is used

	hits, count_files, count_total = index.references_find(name, limit)
	if not hits:
		return RESULT_SYMBOL_NO_USES.format(name, len(index.files), note)
	if count_total > len(hits):
		hits.append(RESULT_SYMBOL_MORE_USES.format(count_total - len(hits), count_total, count_files))
	return "\n".join(hits) + note

def outline_render(tools, index, path_argument, limit: int, note: str) -> str:

	# use to show one file's symbols

	path = tools.workspace.path_resolve(path_argument)
	if os.path.isdir(path):
		return ERROR_SYMBOL_OUTLINE
	path_relative = tools.workspace.path_relativize(path)
	if not module_symbols.language_find(path_relative):
		return ERROR_SYMBOL_SUPPORT.format(path_relative)
	text_outline = index.outline_render(path_relative, limit * LINES_OUTLINE_PER_LIMIT)
	if not text_outline:
		return ERROR_SYMBOL_NOT_INDEXED.format(path_relative, note)
	return text_outline + note

def map_render(tools, index, path_argument, limit: int, note: str) -> str:

	# use to show files ranked by use

	prefix = ""
	if path_argument:
		path = tools.workspace.path_resolve(path_argument)
		prefix = "" if path == tools.workspace.root else tools.workspace.path_relativize(path)
	text_map = index.map_render(limit * CHARACTERS_MAP_PER_LIMIT, prefix)
	return (text_map or RESULT_SYMBOL_MAP_EMPTY.format(prefix or DETAIL_WORKSPACE_NAME)) + note

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = f"{NAME} {arguments.get('operation')} " + str(arguments.get("name") or arguments.get("path") or "")[:LENGTH_SUMMARY]

def call_run(tools, arguments: dict) -> str:

	# use to answer symbol questions

	operation = arguments.get("operation")
	limit = integer_clamp(arguments.get("limit"), LIMIT_DEFAULT, 1, LIMIT_MAXIMUM)
	index = module_symbols.index_get(tools.workspace, tools.directory_data)

	# refresh changed files first

	index.refresh(float(tools.configuration["search_timeout"]))
	note = index.status_note()
	name = arguments.get("name")
	if operation in ("definition", "references") and (not isinstance(name, str) or not name.strip()):
		return ERROR_SYMBOL_NAME.format(operation)
	if operation == "definition":
		return definition_find(index, name, limit, note)
	if operation == "references":
		return references_find(index, name, limit, note)
	if operation == "outline":
		return outline_render(tools, index, arguments.get("path"), limit, note)
	if operation == "map":
		return map_render(tools, index, arguments.get("path"), limit, note)
	return ERROR_SYMBOL_OPERATION
