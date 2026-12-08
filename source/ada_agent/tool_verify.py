# verify tool

from __future__ import annotations

import ast
import os
import time

from . import project as module_project
from .messages import (DESCRIPTION_TOOL_VERIFY, DETAIL_SUMMARY_BUILTIN, DETAIL_VERIFY_CLEAN, ERROR_VERIFY_NAME, RESULT_VERIFY, RESULT_VERIFY_DEFAULT, RESULT_VERIFY_DIFF,
	RESULT_VERIFY_NETWORK, RESULT_VERIFY_SKIP, RESULT_VERIFY_SYNTAX_FAIL, RESULT_VERIFY_SYNTAX_PASS, RESULT_VERIFY_UNRUNNABLE, STATUS_VERIFY_EXIT, STATUS_VERIFY_PASS,
	STATUS_VERIFY_TIMEOUT)
from .sandbox import sandboxed_run
from .tool_git import excludes_build, git_run
from .tool_shell import SWITCHES, network_note
from .tools_shared import PARAMETER_STRING, root_shorten, schema_function, tail_keep

NAME = "verify"

# checks every project has, internal ones run in ADA itself

CHECKS_BUILTIN = {
	"py_syntax": {"internal": True},
	"git_diff": {"internal": True},
	"pytest": {"argv": ["python3", "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], "write": False},
	"cargo_check": {"argv": ["cargo", "check", "--offline"], "write": True},
	"cargo_test": {"argv": ["cargo", "test", "--offline"], "write": True},
	"go_vet": {"argv": ["go", "vet", "./..."], "write": True},
	"go_test": {"argv": ["go", "test", "./..."], "write": True},
	"npm_test": {"argv": ["npm", "test", "--silent"], "write": True},
}

# shortest time a check gets and output kept

SECONDS_CHECK_MINIMUM = 120
CHARACTERS_OUTPUT_KEPT = 1500

# syntax check time, file size and errors shown

SECONDS_SYNTAX = 8
BYTES_FILE_MAXIMUM = 2_000_000
COUNT_ERRORS_SHOWN = 10

# file kinds the syntax check skips

KINDS_SKIPPED = ("vendored", "generated")

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_VERIFY, {"name": PARAMETER_STRING})

def check_find(tools, name) -> dict | None:

	# use to find a verify command

	if not name:
		return None
	return tools.configuration.get("verify", {}).get(name) or CHECKS_BUILTIN.get(name)

def syntax_check(tools) -> str:

	# use to parse every python file

	lines_invalid, count_checked = [], 0
	for path_relative, is_hidden in tools.workspace.files_iterate(deadline=time.monotonic() + SECONDS_SYNTAX):
		if is_hidden or not path_relative.endswith(".py") or module_project.path_classify(path_relative) in KINDS_SKIPPED:
			continue
		path = os.path.join(tools.workspace.root, path_relative)
		try:
			if os.path.getsize(path) > BYTES_FILE_MAXIMUM:
				continue
			with open(path, "rb") as handle:
				ast.parse(handle.read(), path_relative)
			count_checked += 1
		except SyntaxError as error:
			lines_invalid.append(f"{path_relative}:{error.lineno}: {error.msg}")
		except (OSError, ValueError):
			continue
	if lines_invalid:
		return RESULT_VERIFY_SYNTAX_FAIL.format(len(lines_invalid), "\n".join(lines_invalid[:COUNT_ERRORS_SHOWN]))
	return RESULT_VERIFY_SYNTAX_PASS.format(count_checked)

def internal_run(tools, name: str) -> str:

	# use to run a built in check

	if name == "git_diff":
		if not tools.workspace.is_git:
			return RESULT_VERIFY_SKIP
		result = git_run(tools, ["diff", "--stat", "--no-ext-diff", "--"] + ["."] + excludes_build())
		return RESULT_VERIFY_DIFF.format(result["output"].strip() or DETAIL_VERIFY_CLEAN)
	return syntax_check(tools)

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to classify the check like a shell call

	entry_check = check_find(tools, arguments.get("name"))
	if entry_check is None or entry_check.get("internal"):
		result_preflight["policy_args"] = {"internal": True}
		result_preflight["summary"] = f"{NAME} {arguments.get('name') or DETAIL_SUMMARY_BUILTIN}"
	else:
		flags = [flag for flag in SWITCHES if entry_check.get(flag) is True]
		result_preflight["policy_args"] = {"argv": entry_check["argv"], "write": bool(entry_check.get("write")), "network": entry_check.get("network") is True}
		result_preflight["summary"] = NAME + (f"[{' '.join(flags)}] " if flags else " ") + " ".join(entry_check["argv"])

def call_run(tools, arguments: dict) -> str:

	# use to run a verify check

	name = arguments.get("name")
	names = sorted(set(CHECKS_BUILTIN) | set(tools.configuration.get("verify", {})))
	if not name:
		return RESULT_VERIFY_DEFAULT.format(internal_run(tools, "py_syntax"), internal_run(tools, "git_diff"), ", ".join(names))
	entry = check_find(tools, name)
	if entry is None:
		return ERROR_VERIFY_NAME.format(name, ", ".join(names))
	if entry.get("internal"):
		return internal_run(tools, name)

	# run the check sandboxed

	result = sandboxed_run(tools.workspace.root, entry["argv"], bool(entry.get("write")), max(tools.configuration["shell_timeout"], SECONDS_CHECK_MINIMUM),
						   tools.configuration["shell_output_bytes"], tools.configuration["sandbox_mask_limit"], network=entry.get("network") is True, **tools.limits_build())
	if result["error"]:
		return RESULT_VERIFY_UNRUNNABLE.format(name, result['error'])
	is_passed = result["returncode"] == 0 and not result["timed_out"]
	status = STATUS_VERIFY_PASS if is_passed else (STATUS_VERIFY_TIMEOUT if result["timed_out"] else STATUS_VERIFY_EXIT.format(result['returncode']))
	note_network = "" if entry.get("network") is True or not network_note(entry["argv"], result) else RESULT_VERIFY_NETWORK.format(name)
	return RESULT_VERIFY.format(status, name, result['duration'], tail_keep(root_shorten(result['output'], tools.workspace.root), CHARACTERS_OUTPUT_KEPT), note_network)
