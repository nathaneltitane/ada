# diagnostics tool

from __future__ import annotations

import os

from . import language as module_language
from .filesystem import binary_check, file_open
from .messages import (DESCRIPTION_TOOL_DIAGNOSTICS, DETAIL_NO_EXTENSION, ERROR_DIAGNOSTICS_NOTE, ERROR_DIAGNOSTICS_NOT_TEXT, ERROR_DIAGNOSTICS_SERVER, ERROR_RUN_FAILED,
	RESULT_DIAGNOSTICS)
from .sandbox import sandbox_prepare, search_path_build
from .tools_shared import PARAMETER_STRING, schema_function, summary_brief

NAME = "diagnostics"

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_DIAGNOSTICS, {"path": PARAMETER_STRING}, ["path"])

def search_path(tools) -> str:

	# use to search the sandbox's own directories for servers

	return search_path_build(tools.limits_build()["paths_mounted"])

def tool_available(tools) -> bool:

	# use to offer the tool only with a language server

	return bool(module_language.servers_available(tools.configuration.get("language_servers") or {}, search_path(tools)))

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_brief(NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use to ask a language server about a file

	path = tools.workspace.path_resolve(arguments.get("path"))
	if not os.path.isfile(path) or binary_check(path):
		return ERROR_DIAGNOSTICS_NOT_TEXT.format(arguments.get('path'))
	extension = os.path.splitext(path)[1].lower()
	argv = module_language.server_find(tools.configuration.get("language_servers") or {}, extension, search_path(tools))
	if not argv:
		return ERROR_DIAGNOSTICS_SERVER.format(extension or DETAIL_NO_EXTENSION)
	with os.fdopen(file_open(tools.workspace.root, path), encoding="utf-8", errors="replace") as handle:
		text_file = handle.read()

	# servers run in the read only sandbox

	prepared = sandbox_prepare(tools.workspace.root, argv, False, tools.configuration["sandbox_mask_limit"], **tools.limits_build())
	if prepared["error"]:
		return ERROR_RUN_FAILED.format(prepared['error'])
	diagnostics, note = module_language.diagnostics_collect(prepared, tools.workspace.root, path, text_file, tools.configuration["diagnostics_timeout"])
	if note and not diagnostics:
		return ERROR_DIAGNOSTICS_NOTE.format(argv[0], note)
	return RESULT_DIAGNOSTICS.format(argv[0], module_language.diagnostics_render(tools.workspace.path_relativize(path), diagnostics))
