# shell tool

from __future__ import annotations

import os
import re
import shutil

from .messages import (DESCRIPTION_PARAMETER_SHELL_COMMAND, DESCRIPTION_PARAMETER_SHELL_ENVIRONMENT, DESCRIPTION_PARAMETER_SHELL_NETWORK, DESCRIPTION_PARAMETER_SHELL_TIMEOUT,
	DESCRIPTION_TOOL_SHELL, DETAIL_NEED_NETWORK, DETAIL_NEED_WRITE, DETAIL_SHELL_DIRECTORY, DETAIL_SUMMARY_BACKGROUND, DETAIL_SWITCH_AND, DETAIL_SWITCH_TRUE, DETAIL_SWITCH_WAS,
	DETAIL_SWITCH_WERE, ERROR_RUN_FAILED, ERROR_SHELL_ARGV, ERROR_SHELL_DIRECTORY, ERROR_SHELL_ENVIRONMENT, ERROR_SHELL_DIRECTORY_MISSING, ERROR_SHELL_VARIABLE, MESSAGE_SANDBOX_SWITCH,
	RESULT_JOB_STARTED, RESULT_SHELL_DIRECTORY)
from .permissions import argv_destructive
from .sandbox import sandbox_prepare, sandboxed_run
from .tools_shared import LENGTH_SUMMARY, PARAMETER_BOOLEAN, PARAMETER_LIST, PARAMETER_STRING, boolean_parse, integer_clamp, parameter, root_shorten, run_format, schema_function

NAME = "shell"

# sandbox switches a call may turn on

SWITCHES = ("write", "network")

# label length and time limits in seconds

LENGTH_LABEL = 80
SECONDS_BACKGROUND_DEFAULT, SECONDS_BACKGROUND_MAXIMUM = 1800, 3600
SECONDS_FOREGROUND_MAXIMUM = 600

# shell variable names

PATTERN_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# shell syntax that needs bash to read a command

PATTERN_SHELL_SYNTAX = re.compile(r"[|&;<>$`()*?\[\]{}~'\"\\#=\n]")

# signs that a command needed the internet

PATTERN_NETWORK_ERROR = re.compile(r"ENOTFOUND|EAI_AGAIN|getaddrinfo|Temporary failure in name resolution|Name or service not known|Could not resolve host|"
								   r"Network is unreachable|No address associated|failed to lookup address|dial tcp|NewConnectionError|network unreachable", re.IGNORECASE)
PATTERN_NETWORK_PROGRAM = re.compile(r"(?<![\w./-])(npm|npx|yarn|pnpm|pip3?|pipx|uv|poetry|cargo|rustup|go|gem|bundle|composer|mvn|gradle|conda|dotnet|git clone|git fetch|git pull)(?![\w-])")

# signs that a command needed to write

PATTERN_WRITE_ERROR = re.compile(r"Read-only file system|EROFS|syscall mkdir|cannot create|Permission denied|EACCES", re.IGNORECASE)

# what each sandbox switch gives

NEEDS_SWITCH = {"network": DETAIL_NEED_NETWORK, "write": DETAIL_NEED_WRITE}

SCHEMA = schema_function(NAME,
	DESCRIPTION_TOOL_SHELL, {
		"argv": PARAMETER_LIST, "command": parameter("string", DESCRIPTION_PARAMETER_SHELL_COMMAND),
		"write": PARAMETER_BOOLEAN, "directory": PARAMETER_STRING, "environment": parameter("object", DESCRIPTION_PARAMETER_SHELL_ENVIRONMENT),
		"background": PARAMETER_BOOLEAN, "timeout": parameter("integer", DESCRIPTION_PARAMETER_SHELL_TIMEOUT),
		"network": parameter("boolean", DESCRIPTION_PARAMETER_SHELL_NETWORK),
	})

def argv_build(arguments: dict) -> list[str] | None:

	# use to build the command words

	command = arguments.get("command")
	if isinstance(command, str) and command.strip():

		# plain words run as argv, so argv rules match

		words = command.split()
		if not PATTERN_SHELL_SYNTAX.search(command) and shutil.which(words[0]):
			return words
		return ["bash", "-c", command]
	argv = arguments.get("argv")
	if isinstance(argv, list) and argv and all(isinstance(argument, str) for argument in argv):
		return list(argv)
	return None

def text_command(arguments: dict, argv: list[str] | None) -> str:

	# use to show the command as the model gave it

	return arguments["command"] if isinstance(arguments.get("command"), str) and arguments.get("command") else " ".join(map(str, argv or []))

def network_note(argv: list[str], result: dict) -> str:

	# use to tell whether the network being off explains a failure

	if result.get("error") or result.get("returncode") == 0 and not result.get("timed_out"):
		return ""
	return "network" if PATTERN_NETWORK_ERROR.search(result.get("output", "") + result.get("errors", "")) or \
		result.get("timed_out") and PATTERN_NETWORK_PROGRAM.search(" ".join(argv)) else ""

def sandbox_notes(argv: list[str], result: dict, network: bool, write: bool) -> str:

	# use to say which sandbox switch explains a failure and how to turn it on

	if result.get("error") or result.get("returncode") == 0 and not result.get("timed_out"):
		return ""
	switches = []
	if not network and network_note(argv, result):
		switches.append("network")

	# package tools and git downloads save what they fetch

	is_fetching = "network" in switches and PATTERN_NETWORK_PROGRAM.search(" ".join(argv))
	if not write and (is_fetching or PATTERN_WRITE_ERROR.search(result.get("output", "") + result.get("errors", ""))):
		switches.append("write")
	if not switches:
		return ""
	return MESSAGE_SANDBOX_SWITCH.format(DETAIL_SWITCH_AND.join(switches), DETAIL_SWITCH_WAS if len(switches) == 1 else DETAIL_SWITCH_WERE,
										 DETAIL_SWITCH_AND.join(NEEDS_SWITCH[switch] for switch in switches),
										 DETAIL_SWITCH_AND.join(DETAIL_SWITCH_TRUE.format(switch) for switch in switches))

def settings_update(tools, arguments: dict) -> str | None:

	# use to keep directory and variables between calls

	directory = arguments.get("directory")
	if directory is not None and directory != "":
		if not isinstance(directory, str):
			return ERROR_SHELL_DIRECTORY
		path_directory = tools.workspace.path_resolve(directory)
		if not os.path.isdir(path_directory):
			return ERROR_SHELL_DIRECTORY_MISSING.format(directory)
		tools.shell_directory = "" if path_directory == tools.workspace.root else tools.workspace.path_relativize(path_directory)
	environment = arguments.get("environment")
	if environment is not None:
		if not isinstance(environment, dict):
			return ERROR_SHELL_ENVIRONMENT
		for name_variable, value_variable in environment.items():
			if not PATTERN_VARIABLE.fullmatch(str(name_variable)):
				return ERROR_SHELL_VARIABLE.format(name_variable)

			# null or empty removes a variable

			if value_variable is None or value_variable == "":
				tools.shell_environment.pop(name_variable, None)
			else:
				tools.shell_environment[name_variable] = str(value_variable)
	return None

def background_start(tools, arguments: dict, argv: list[str], directory_working: str | None, label: str, note_place: str) -> str:

	# use to start a command as a job

	prepared = sandbox_prepare(tools.workspace.root, argv, boolean_parse(arguments.get("write")), tools.configuration["sandbox_mask_limit"], directory_working=directory_working,
							   environment=tools.shell_environment, network=boolean_parse(arguments.get("network")), **tools.limits_build())
	if prepared["error"]:
		return ERROR_RUN_FAILED.format(prepared['error'])
	started = tools.jobs.start(prepared, label, integer_clamp(arguments.get("timeout"), SECONDS_BACKGROUND_DEFAULT, 1, SECONDS_BACKGROUND_MAXIMUM))
	if started["error"]:
		return ERROR_RUN_FAILED.format(started['error'])
	return RESULT_JOB_STARTED.format(started['number'], note_place, label, started['number'])

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call and flag discarding commands

	argv = argv_build(arguments)
	flags = [flag for flag in SWITCHES if boolean_parse(arguments.get(flag))]
	result_preflight["summary"] = NAME + (f"[{' '.join(flags)}] " if flags else " ") + (DETAIL_SUMMARY_BACKGROUND if boolean_parse(arguments.get("background")) else "") + \
		text_command(arguments, argv)[:LENGTH_SUMMARY]
	result_preflight["policy_args"] = {"argv": argv, "write": boolean_parse(arguments.get("write")), "network": boolean_parse(arguments.get("network"))}

	# flag destructive commands

	reason_destructive = argv_destructive(argv)
	if reason_destructive:
		result_preflight["destructive"], result_preflight["destructive_reason"] = True, reason_destructive

def call_run(tools, arguments: dict) -> str:

	# use to run a sandboxed command

	argv = argv_build(arguments)
	if argv is None:
		return ERROR_SHELL_ARGV
	refusal = settings_update(tools, arguments)
	if refusal:
		return refusal
	directory_working = os.path.join(tools.workspace.root, tools.shell_directory) if tools.shell_directory else None
	label = text_command(arguments, argv)[:LENGTH_LABEL]
	note_place = DETAIL_SHELL_DIRECTORY.format(tools.shell_directory) if tools.shell_directory else ""

	# background commands return a job

	if boolean_parse(arguments.get("background")):
		return background_start(tools, arguments, argv, directory_working, label, note_place)
	timeout = integer_clamp(arguments.get("timeout"), tools.configuration["shell_timeout"], 1, SECONDS_FOREGROUND_MAXIMUM)

	# run in the sandbox

	result = sandboxed_run(tools.workspace.root, argv, boolean_parse(arguments.get("write")), timeout, tools.configuration["shell_output_bytes"], tools.configuration["sandbox_mask_limit"],
						   directory_working=directory_working, environment=tools.shell_environment, is_separated=True, network=boolean_parse(arguments.get("network")), **tools.limits_build())
	output = root_shorten(run_format(label, result), tools.workspace.root)
	output += sandbox_notes(argv, result, boolean_parse(arguments.get("network")), boolean_parse(arguments.get("write")))

	# say where it ran

	return RESULT_SHELL_DIRECTORY.format(tools.shell_directory, output) if tools.shell_directory else output
