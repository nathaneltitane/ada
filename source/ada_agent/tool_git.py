# git tool

from __future__ import annotations

import os
import re
import subprocess

from .filesystem import PROTECTED_DIRECTORIES, PROTECTED_NAMES, git_environment_create
from .messages import (DESCRIPTION_PARAMETER_GIT_PATHS, DESCRIPTION_TOOL_GIT, ERROR_GIT_ADD, ERROR_GIT_BLAME, ERROR_GIT_MESSAGE, ERROR_GIT_OPERATION, ERROR_GIT_PATHS,
	ERROR_GIT_REFERENCE, ERROR_GIT_REPOSITORY, LABEL_GIT_COMMIT, LABEL_GIT_OPERATION)
from .sandbox import bounded_run
from .tools_shared import PARAMETER_BOOLEAN, PARAMETER_INTEGER, PARAMETER_STRING, boolean_parse, integer_clamp, parameter, run_format, schema_function

NAME = "git"

# operations that change nothing

OPERATIONS_READING = ["status", "diff", "log", "show", "blame", "branch"]

# references: no spaces, colons or leading dash

PATTERN_REFERENCE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./~^@{}+-]*")

# settings that keep git from running anything of the repository's

ARGV_GIT_SAFE = ["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
				 "-c", "core.pager=cat", "-c", "protocol.allow=never", "-c", "diff.external="]

# time limit, output share and summary length

SECONDS_GIT = 30
FACTOR_OUTPUT = 4
LENGTH_MESSAGE_SUMMARY = 50
LENGTH_ERROR = 300

# log, blame and line limits

COUNT_LOG_DEFAULT, COUNT_LOG_PATCH_DEFAULT, COUNT_LOG_MAXIMUM = 10, 3, 50
LINES_BLAME_DEFAULT, LINES_BLAME_MAXIMUM = 60, 400
LINE_LAST = 10**9

# identity settings and their variable names

SETTINGS_IDENTITY = (("user.name", "NAME"), ("user.email", "EMAIL"))

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_GIT, {
		"operation": {"type": "string", "enum": OPERATIONS_READING + ["commit"]}, "path": PARAMETER_STRING, "ref": PARAMETER_STRING,
		"count": PARAMETER_INTEGER, "patch": PARAMETER_BOOLEAN, "staged": PARAMETER_BOOLEAN, "start": PARAMETER_INTEGER, "lines": PARAMETER_INTEGER,
		"message": PARAMETER_STRING, "paths": parameter("array", DESCRIPTION_PARAMETER_GIT_PATHS, items=PARAMETER_STRING),
	}, ["operation"])

def git_run(tools, argv: list[str], environment_extra: dict | None = None) -> dict:

	# use to run git with safe settings

	environment = git_environment_create()
	environment.update(environment_extra or {})
	return bounded_run(ARGV_GIT_SAFE + argv, tools.workspace.root, environment, SECONDS_GIT, tools.configuration["tool_characters"] * FACTOR_OUTPUT)

def excludes_build() -> list[str]:

	# use to exclude protected paths

	return [f":(exclude,glob)**/{pattern}" for pattern in PROTECTED_NAMES] + [f":(exclude)**/{directory_name}" for directory_name in sorted(PROTECTED_DIRECTORIES - {".git"})]

def identity_load(tools) -> dict:

	# use to read the git identity once

	if tools.identity_git is None:
		identity = {}
		for name_setting, name_variable in SETTINGS_IDENTITY:
			result_process = subprocess.run(["git", "config", "--global", name_setting], capture_output=True, text=True)
			if result_process.returncode == 0 and result_process.stdout.strip():
				identity[f"GIT_AUTHOR_{name_variable}"] = identity[f"GIT_COMMITTER_{name_variable}"] = result_process.stdout.strip()
		tools.identity_git = identity
	return tools.identity_git

def commit_run(tools, arguments: dict) -> str:

	# use to stage the named paths and commit

	message = arguments.get("message")
	if not isinstance(message, str) or not message.strip():
		return ERROR_GIT_MESSAGE
	paths = arguments.get("paths") or []
	if not isinstance(paths, list) or not all(isinstance(path_item, str) for path_item in paths):
		return ERROR_GIT_PATHS
	paths_relative = [tools.workspace.path_relativize(tools.workspace.path_resolve(path_item)) for path_item in paths]
	if paths_relative:
		added = git_run(tools, ["add", "--"] + paths_relative)
		if added["returncode"] != 0:
			return ERROR_GIT_ADD.format(added["output"][:LENGTH_ERROR])
	result = git_run(tools, ["commit", "-m", message], identity_load(tools))
	return run_format(LABEL_GIT_COMMIT, result)

def argv_build(tools, operation, arguments: dict, paths_specified: list[str], reference: str) -> list[str] | str:

	# use to build a reading operation, an error text when it cannot

	if operation == "status":
		return ["status", "--short", "--branch", "--untracked-files=normal", "--"] + (paths_specified or ["."]) + excludes_build()
	if operation == "diff":
		return ["diff", "--no-ext-diff", "--no-textconv", "--no-color"] + (["--staged"] if boolean_parse(arguments.get("staged")) else []) + ([reference] if reference else []) + \
			["--"] + (paths_specified or ["."]) + excludes_build()
	if operation == "log":
		is_patch = boolean_parse(arguments.get("patch"))
		argv = ["log", "--no-color", "--decorate=short", f"-n{integer_clamp(arguments.get('count'), COUNT_LOG_PATCH_DEFAULT if is_patch else COUNT_LOG_DEFAULT, 1, COUNT_LOG_MAXIMUM)}"]
		argv += ["--patch", "--stat", "--no-ext-diff", "--no-textconv", "--date=short", "--format=commit %h %ad %an%n%n    %s%n"] if is_patch else ["--oneline"]
		return argv + ([reference] if reference else []) + ["--"] + (paths_specified or (["."] + excludes_build() if is_patch else []))
	if operation == "show":
		return ["show", "--no-color", "--stat", "--patch", "--no-ext-diff", "--no-textconv", "--date=short", reference or "HEAD", "--"] + (paths_specified or ["."]) + excludes_build()
	if operation == "blame":
		if not paths_specified or not os.path.isfile(os.path.join(tools.workspace.root, paths_specified[0])):
			return ERROR_GIT_BLAME
		start = integer_clamp(arguments.get("start"), 1, 1, LINE_LAST)
		return ["blame", "--date=short", "-L", f"{start},+{integer_clamp(arguments.get('lines'), LINES_BLAME_DEFAULT, 1, LINES_BLAME_MAXIMUM)}"] + ([reference] if reference else []) + \
			["--"] + paths_specified
	if operation == "branch":
		return ["branch", "--list", "--all", "--verbose", "--no-color"]
	return ERROR_GIT_OPERATION.format(operation, ", ".join(OPERATIONS_READING))

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = f"{NAME} {arguments.get('operation')}" + "".join(f" {arguments[key]}" for key in ("ref", "path") if isinstance(arguments.get(key), str) and arguments.get(key)) + \
		(f" {arguments['message'][:LENGTH_MESSAGE_SUMMARY]!r}" if arguments.get("message") else "")

def call_run(tools, arguments: dict) -> str:

	# use to run a git operation

	if not tools.workspace.is_git:
		return ERROR_GIT_REPOSITORY
	operation = arguments.get("operation")
	paths_specified = []
	if arguments.get("path"):
		paths_specified = [tools.workspace.path_relativize(tools.workspace.path_resolve(arguments["path"]))]

	# check the reference before use

	reference = arguments.get("ref")
	if reference is not None and reference != "":
		if not isinstance(reference, str) or not PATTERN_REFERENCE.fullmatch(reference):
			return ERROR_GIT_REFERENCE
	else:
		reference = ""
	if operation == "commit":
		return commit_run(tools, arguments)
	argv = argv_build(tools, operation, arguments, paths_specified, reference)
	if isinstance(argv, str):
		return argv
	return run_format(LABEL_GIT_OPERATION.format(operation), git_run(tools, argv), show_exit=False)
