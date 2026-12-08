# trash tool

from __future__ import annotations

import os
import subprocess

from .messages import (DESCRIPTION_TOOL_TRASH, DETAIL_SUMMARY_UNKNOWN, ERROR_PROTECTED_CHANGE, ERROR_TRASH_FAILED, ERROR_TRASH_NO_GIO, ERROR_TRASH_PATHS, ERROR_TRASH_WORKSPACE,
	RESULT_TRASHED)
from .tools_shared import LENGTH_SUMMARY, PARAMETER_LIST, schema_function

NAME = "trash"

# trash command, its time limit and error length

COMMAND_TRASH = ["gio", "trash", "--"]
SECONDS_TRASH = 60
LENGTH_ERROR = 300

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_TRASH, {"paths": PARAMETER_LIST}, ["paths"])

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	paths = arguments.get("paths")
	result_preflight["summary"] = f"{NAME} " + (" ".join(map(str, paths))[:LENGTH_SUMMARY] if isinstance(paths, list) else DETAIL_SUMMARY_UNKNOWN)

def call_run(tools, arguments: dict) -> str:

	# use to move files to the trash

	paths = arguments.get("paths")
	if isinstance(paths, str):
		paths = [paths]
	if not (isinstance(paths, list) and paths and all(isinstance(path_item, str) for path_item in paths)):
		return ERROR_TRASH_PATHS
	list_targets = []
	for path_item in paths:
		path_real = tools.workspace.path_resolve(path_item)
		if path_real == tools.workspace.root:
			return ERROR_TRASH_WORKSPACE

		# refuse protected paths

		refusal = tools.workspace.change_check(path_item)
		if refusal:
			return ERROR_PROTECTED_CHANGE.format(refusal)

		# trash links, not their targets

		path_lexical = os.path.normpath(path_item if os.path.isabs(path_item) else os.path.join(tools.workspace.root, path_item))
		list_targets.append(path_lexical if os.path.islink(path_lexical) else path_real)
	try:
		result = subprocess.run(COMMAND_TRASH + list_targets, capture_output=True, text=True, timeout=SECONDS_TRASH)
	except FileNotFoundError:
		return ERROR_TRASH_NO_GIO
	if result.returncode != 0:
		return ERROR_TRASH_FAILED.format((result.stderr or result.stdout).strip()[:LENGTH_ERROR])
	return RESULT_TRASHED.format(", ".join(tools.workspace.path_relativize(target) for target in list_targets))
