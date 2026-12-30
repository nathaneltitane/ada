# configuration loading and defaults

from __future__ import annotations

import json
import os
import re
import urllib.parse
from typing import Any

from . import jsonc as module_jsonc
from .filesystem import protected_check
from .messages import (PROMPT_SYSTEM_BUILTIN, DETAIL_SOURCE_BUILTIN, DETAIL_SOURCE_SETTING, ERROR_INSTRUCTIONS_UNREADABLE, ERROR_SETTINGS_INVALID, ERROR_SETTINGS_OBJECT, ERROR_SETTINGS_SAVE,
	ERROR_SETTINGS_UNREADABLE, ERROR_SETTING_CHOICE, ERROR_SETTING_CONTEXT, ERROR_SETTING_HOST, ERROR_SETTING_INTEGER, ERROR_SETTING_KEEP_ALIVE,
	ERROR_SETTING_LANGUAGE_SERVERS, ERROR_SETTING_LIST, ERROR_SETTING_MEMORY, ERROR_SETTING_MINIMUM, ERROR_SETTING_PANELS, ERROR_SETTING_THREADS, ERROR_SETTING_MODEL, ERROR_SETTING_PROJECT_FILE,
	ERROR_SETTING_PROTECTED, ERROR_SETTING_PRUNE, ERROR_SETTING_ROOTS, ERROR_SETTING_SANDBOX_HOME, ERROR_SETTING_SANDBOX_LIST,
	ERROR_SETTING_SANDBOX_PRIVATE, ERROR_SETTING_SEARCH_URL, ERROR_SETTING_STEP_LIMIT, ERROR_SETTING_TEMPERATURE, ERROR_SETTING_THINK,
	ERROR_SETTING_VERIFY, ERROR_SETTING_VERIFY_ARGV, ERROR_SETTING_VERIFY_FLAGS, ERROR_SETTING_VISION, ERROR_SETTING_WEB, HELP_SETTING_APPROVALS,
	HELP_SETTING_COLOR, HELP_SETTING_CONTEXT, HELP_SETTING_DIAGNOSTICS_TIMEOUT, HELP_SETTING_HELPER_STEPS, HELP_SETTING_HOST, HELP_SETTING_KEEP_ALIVE,
	HELP_SETTING_MEMORY, HELP_SETTING_MEMORY_INDEX_CHARACTERS, HELP_SETTING_MODE, HELP_SETTING_OUTPUT, HELP_SETTING_PANELS, HELP_SETTING_PRELOAD_SECONDS,
	HELP_SETTING_PREVIEW_LINES, HELP_SETTING_PROJECT_FILE, HELP_SETTING_PROJECT_FILE_CHARACTERS, HELP_SETTING_PRUNE_AT, HELP_SETTING_PRUNE_TO,
	HELP_SETTING_REPOSITORY_MAP_CHARACTERS, HELP_SETTING_REQUEST_TIMEOUT, HELP_SETTING_SANDBOX_MASK_LIMIT, HELP_SETTING_SANDBOX_MEMORY_SIZE,
	HELP_SETTING_SANDBOX_PROCESSES, HELP_SETTING_SEARCH_TIMEOUT, HELP_SETTING_SEARCH_URL, HELP_SETTING_SESSIONS_KEEP, HELP_SETTING_SHELL_OUTPUT_BYTES,
	HELP_SETTING_SHELL_TIMEOUT, HELP_SETTING_STEP_LIMIT, HELP_SETTING_SYSTEM, HELP_SETTING_SYSTEM_FILE, HELP_SETTING_TEMPERATURE, HELP_SETTING_THREADS,
	HELP_SETTING_TOOL_CHARACTERS, HELP_SETTING_VISION_MODEL, HELP_SETTING_WEB, WARNING_SETTING_IGNORED, detail_format)
from .ollama import CONTEXT_FALLBACK, MODEL_ASSISTANT


DEFAULTS: dict[str, Any] = {
	"model": MODEL_ASSISTANT,
	"host": "http://127.0.0.1:11434",

	# context in tokens

	"context": 0,
	"output": 4096,
	"temperature": 0.1,
	"keep_alive": -1,

	# processor threads

	"threads": 0,

	# thinking on or off

	"think": False,
	"roots": [],
	"step_limit": 50,

	# interactive preload switch, positive values from older settings still enable it

	"preload_seconds": 1,

	# model limit per tool result

	"tool_characters": 3000,

	# lines of each tool result shown at verbosity 2

	"preview_lines": 20,

	# output level from 0 to 3

	"verbosity": 2,
	"color": "auto",

	# status line and panels above the conversation on a terminal

	"panels": True,

	# where always answers count

	"approvals": "general",

	# strict keeps tools for tasks, exact paths and projects; lenient lets the model roam

	"mode": "strict",

	# inline system prompt

	"system": "",

	# explicit system prompt file

	"system_file": "",
	"shell_timeout": 60,
	"shell_output_bytes": 200_000,
	"search_timeout": 8,
	"sandbox_mask_limit": 50_000,

	# sandbox memory cap

	"sandbox_memory_size": 4096,

	# sandbox process cap

	"sandbox_processes": 256,

	# home tool directories the sandbox mounts read only

	"sandbox_paths": ["~/.local/bin", "~/.local/lib", "~/.cargo", "~/.rustup", "~/.nvm", "~/go"],

	# paths tools never change

	"protected_paths": [
		"~/.bashrc", "~/.bash_profile", "~/.bash_aliases", "~/.bash_logout", "~/.profile", "~/.zshrc",
		"~/.config/autostart", "~/.config/systemd", "~/.config/claude", "~/.config/ollama", "~/.gitconfig",
	],

	# context share that starts pruning

	"prune_at": 0.80,

	# context share pruning aims for

	"prune_to": 0.55,
	"request_timeout": 600,

	# saved sessions kept, oldest trashed

	"sessions_keep": 100,

	# memory and project instructions

	"memory": True,
	"memory_index_characters": 2000,
	"project_file": "AGENTS.md",
	"project_file_characters": 4000,

	# repository map with the first workspace call

	"repository_map_characters": 2000,

	# named verify commands

	"verify": {},

	# extra ignore patterns

	"ignore": [],

	# web fetch and search tools

	"web": False,
	"search_url": "https://html.duckduckgo.com/html/?q={query}",

	# model that reads images

	"vision_model": "",

	# language servers by extension

	"language_servers": {},
	"diagnostics_timeout": 30,

	# most steps for a helper

	"helper_steps": 20,
}

# keys a project may set

KEYS_PROJECT = {"model", "context", "output", "step_limit", "tool_characters", "system", "verify", "ignore", "temperature", "mode"}
KEYS_INTEGER = ("context", "output", "step_limit", "tool_characters", "preview_lines", "verbosity", "threads",
			"shell_timeout", "shell_output_bytes", "search_timeout", "sandbox_mask_limit", "sandbox_memory_size", "sandbox_processes", "request_timeout", "preload_seconds", "sessions_keep",
			"memory_index_characters", "project_file_characters", "repository_map_characters", "diagnostics_timeout", "helper_steps")

# settings the command line sets, with their kind and help

PROFILE_OPTIONS: dict[str, tuple[str, str]] = {
	"context": ("number", HELP_SETTING_CONTEXT),
	"output": ("number", HELP_SETTING_OUTPUT),
	"temperature": ("decimal", HELP_SETTING_TEMPERATURE),
	"threads": ("number", HELP_SETTING_THREADS),
	"keep_alive": ("duration", HELP_SETTING_KEEP_ALIVE),
	"step_limit": ("number", HELP_SETTING_STEP_LIMIT),
	"tool_characters": ("number", HELP_SETTING_TOOL_CHARACTERS),
	"preview_lines": ("number", HELP_SETTING_PREVIEW_LINES),
	"preload_seconds": ("number", HELP_SETTING_PRELOAD_SECONDS),
	"host": ("text", HELP_SETTING_HOST),
	"color": ("color", HELP_SETTING_COLOR),
	"panels": ("boolean", HELP_SETTING_PANELS),
	"approvals": ("approvals", HELP_SETTING_APPROVALS),
	"mode": ("mode", HELP_SETTING_MODE),
	"system": ("text", HELP_SETTING_SYSTEM),
	"system_file": ("text", HELP_SETTING_SYSTEM_FILE),
	"memory": ("boolean", HELP_SETTING_MEMORY),
	"memory_index_characters": ("number", HELP_SETTING_MEMORY_INDEX_CHARACTERS),
	"project_file": ("text", HELP_SETTING_PROJECT_FILE),
	"project_file_characters": ("number", HELP_SETTING_PROJECT_FILE_CHARACTERS),
	"repository_map_characters": ("number", HELP_SETTING_REPOSITORY_MAP_CHARACTERS),
	"prune_at": ("decimal", HELP_SETTING_PRUNE_AT),
	"prune_to": ("decimal", HELP_SETTING_PRUNE_TO),
	"shell_timeout": ("number", HELP_SETTING_SHELL_TIMEOUT),
	"shell_output_bytes": ("number", HELP_SETTING_SHELL_OUTPUT_BYTES),
	"search_timeout": ("number", HELP_SETTING_SEARCH_TIMEOUT),
	"sandbox_mask_limit": ("number", HELP_SETTING_SANDBOX_MASK_LIMIT),
	"sandbox_memory_size": ("number", HELP_SETTING_SANDBOX_MEMORY_SIZE),
	"sandbox_processes": ("number", HELP_SETTING_SANDBOX_PROCESSES),
	"request_timeout": ("number", HELP_SETTING_REQUEST_TIMEOUT),
	"sessions_keep": ("number", HELP_SETTING_SESSIONS_KEEP),
	"web": ("boolean", HELP_SETTING_WEB),
	"search_url": ("text", HELP_SETTING_SEARCH_URL),
	"vision_model": ("text", HELP_SETTING_VISION_MODEL),
	"diagnostics_timeout": ("number", HELP_SETTING_DIAGNOSTICS_TIMEOUT),
	"helper_steps": ("number", HELP_SETTING_HELPER_STEPS),
}

# list settings the command line adds to

KEYS_LIST = ("roots", "ignore", "protected_paths")
COLORS = ("auto", "always", "never")
APPROVALS = ("general", "directory")
MODE_STRICT, MODE_LENIENT = "strict", "lenient"
MODES = (MODE_STRICT, MODE_LENIENT)

# server address schemes

SCHEMES_HOST = ("http", "https")

# settings that take one of a few words

CHOICES = {"color": COLORS, "approvals": APPROVALS, "mode": MODES}
PATTERN_SECONDS = re.compile(r"-?[0-9]+")
PATTERN_DURATION = re.compile(r"(?=[0-9])([0-9]+h)?([0-9]+m)?([0-9]+(\.[0-9]+)?s)?")

# configuration failure

class ConfigurationError(Exception):
	pass

def configuration_locate() -> str:

	# use to find the configuration directory

	return os.environ.get("ADA_CONFIGURATION_DIRECTORY") or os.path.join(os.path.expanduser("~"), ".config", "ada")

def data_locate() -> str:

	# use to find the data directory

	return os.environ.get("ADA_DATA_DIRECTORY") or os.path.join(os.path.expanduser("~"), ".local", "share", "ada")

def paths_protected_list(configuration: dict) -> list[str]:

	# use to list protected paths

	# gather configured paths

	list_paths = [configuration_locate(), data_locate()] + [path for path in configuration.get("protected_paths", []) if isinstance(path, str) and path]

	# collect expanded paths

	list_expanded = []

	# walk every path

	for path in list_paths:

		# resolve to absolute form

		path_expanded = os.path.normpath(os.path.abspath(os.path.expanduser(path)))

		# keep lexical and real forms

		for path_item in (path_expanded, os.path.realpath(path_expanded)):

			# skip duplicate paths

			if path_item not in list_expanded:
				list_expanded.append(path_item)

	# return the full list

	return list_expanded

def sandbox_paths_list(configuration: dict) -> tuple[list[str], list[str]]:

	# use to pick the directories the sandbox mounts read only, with refusals

	home = os.path.realpath(os.path.expanduser("~"))

	# mounts are read only, so only private directories matter, not protected_paths

	paths_private = [os.path.realpath(path) for path in (configuration_locate(), data_locate())]
	paths_mounted: list[str] = []
	problems: list[str] = []
	for entry in configuration.get("sandbox_paths") or []:
		if not isinstance(entry, str) or not entry:
			continue
		path = os.path.normpath(os.path.abspath(os.path.expanduser(entry)))
		path_real = os.path.realpath(path)

		# never the home directory, a directory above it or above a protected path

		if any(path_real == path_held or path_held.startswith(path_real.rstrip(os.sep) + os.sep) for path_held in [home] + paths_private):
			problems.append(ERROR_SETTING_SANDBOX_HOME.format(entry))
		elif any(path_real.startswith(path_private.rstrip(os.sep) + os.sep) for path_private in paths_private) or protected_check(path) or protected_check(path_real):
			problems.append(ERROR_SETTING_SANDBOX_PRIVATE.format(entry))

		# missing directories are skipped

		elif os.path.isdir(path_real) and path not in paths_mounted:
			paths_mounted.append(path)
	return paths_mounted, problems

def _json_load(path: str) -> dict:

	# use to read one json object

	try:
		with open(path, encoding="utf-8") as handle:
			value = module_jsonc.text_parse(handle.read())
	except FileNotFoundError:
		return {}
	except (OSError, ValueError) as error:
		raise ConfigurationError(ERROR_SETTINGS_UNREADABLE.format(path, detail_format(error)))
	if not isinstance(value, dict):
		raise ConfigurationError(ERROR_SETTINGS_OBJECT.format(path))
	return value

def keep_alive_parse(value: Any) -> int | str | None:

	# use to read a keep-alive value, none when invalid

	if isinstance(value, bool):
		return None
	if isinstance(value, int):
		return value
	if not isinstance(value, str):
		return None
	if PATTERN_SECONDS.fullmatch(value):
		return int(value)
	if PATTERN_DURATION.fullmatch(value) and value[-1] in "hms":
		return value
	return None

def threads_limit_read() -> int:

	# use to count the logical processors this run may use

	try:
		return len(os.sched_getaffinity(0))
	except (AttributeError, OSError):
		return os.cpu_count() or 1

def configuration_validate(configuration: dict) -> list[str]:

	# use to list configuration problems

	problems = []
	for key in KEYS_INTEGER:
		value = configuration.get(key)
		if isinstance(value, bool) or not isinstance(value, int) or value < 0:
			problems.append(ERROR_SETTING_INTEGER.format(key))
	if isinstance(configuration.get("context"), int) and 0 < configuration["context"] < 512:
		problems.append(ERROR_SETTING_CONTEXT)

	# threads beyond the logical processors only wait on each other

	count_limit = threads_limit_read()
	if isinstance(configuration.get("threads"), int) and not isinstance(configuration["threads"], bool) and configuration["threads"] > count_limit:
		problems.append(ERROR_SETTING_THREADS.format(count_limit))

	if isinstance(configuration.get("step_limit"), int) and configuration["step_limit"] < 1:
		problems.append(ERROR_SETTING_STEP_LIMIT)
	for key in ("output", "shell_timeout", "request_timeout", "search_timeout"):
		if isinstance(configuration.get(key), int) and not isinstance(configuration[key], bool) and configuration[key] < 1:
			problems.append(ERROR_SETTING_MINIMUM.format(key))
	if not isinstance(configuration.get("model"), str) or not configuration["model"]:
		problems.append(ERROR_SETTING_MODEL)
	roots = configuration.get("roots")
	if not isinstance(roots, list) or not all(isinstance(root, str) for root in roots):
		problems.append(ERROR_SETTING_ROOTS)

	# check protected path list

	protected = configuration.get("protected_paths")
	if not isinstance(protected, list) or not all(isinstance(path, str) and path for path in protected):
		problems.append(ERROR_SETTING_PROTECTED)
	if not isinstance(configuration.get("temperature"), (int, float)):
		problems.append(ERROR_SETTING_TEMPERATURE)
	if keep_alive_parse(configuration.get("keep_alive")) is None:
		problems.append(ERROR_SETTING_KEEP_ALIVE)
	if configuration.get("color") not in COLORS:
		problems.append(ERROR_SETTING_CHOICE.format("color", ", ".join(COLORS)))
	if configuration.get("approvals") not in APPROVALS:
		problems.append(ERROR_SETTING_CHOICE.format("approvals", ", ".join(APPROVALS)))
	if configuration.get("mode") not in MODES:
		problems.append(ERROR_SETTING_CHOICE.format("mode", ", ".join(MODES)))
	# the server address needs its scheme and host

	host = configuration.get("host")
	host_parsed = urllib.parse.urlparse(host) if isinstance(host, str) else None
	if not host_parsed or host_parsed.scheme not in SCHEMES_HOST or not host_parsed.hostname:
		problems.append(ERROR_SETTING_HOST)
	if configuration.get("think") is not None and not isinstance(configuration["think"], bool):
		problems.append(ERROR_SETTING_THINK)
	if not (0 < configuration.get("prune_to", 0) < configuration.get("prune_at", 0) <= 1):
		problems.append(ERROR_SETTING_PRUNE)
	if not isinstance(configuration.get("memory"), bool):
		problems.append(ERROR_SETTING_MEMORY)
	if not isinstance(configuration.get("panels"), bool):
		problems.append(ERROR_SETTING_PANELS)
	project_file = configuration.get("project_file")
	if not isinstance(project_file, str) or "/" in project_file or project_file in (".", ".."):
		problems.append(ERROR_SETTING_PROJECT_FILE)
	if not isinstance(configuration.get("web"), bool):
		problems.append(ERROR_SETTING_WEB)
	search_url = configuration.get("search_url")
	if not isinstance(search_url, str) or not search_url.startswith(("http://", "https://")) or "{query}" not in search_url:
		problems.append(ERROR_SETTING_SEARCH_URL)
	if not isinstance(configuration.get("vision_model"), str):
		problems.append(ERROR_SETTING_VISION)
	for key in ("diagnostics_timeout", "helper_steps"):
		if isinstance(configuration.get(key), int) and not isinstance(configuration[key], bool) and configuration[key] < 1:
			problems.append(ERROR_SETTING_MINIMUM.format(key))

	# check language server table

	servers = configuration.get("language_servers")
	if not isinstance(servers, dict) or not all(isinstance(extensions, str) and all(item.strip().startswith(".") for item in extensions.split(","))
												and isinstance(argv, list) and argv and all(isinstance(word, str) for word in argv) for extensions, argv in servers.items()):
		problems.append(ERROR_SETTING_LANGUAGE_SERVERS)
	if not isinstance(configuration.get("verify"), dict):
		problems.append(ERROR_SETTING_VERIFY)
	else:
		for name, entry in configuration["verify"].items():
			argv = entry.get("argv") if isinstance(entry, dict) else None
			if not (isinstance(argv, list) and argv and all(isinstance(word, str) for word in argv)):
				problems.append(ERROR_SETTING_VERIFY_ARGV.format(name))
			elif not isinstance(entry.get("network", False), bool) or not isinstance(entry.get("write", False), bool):
				problems.append(ERROR_SETTING_VERIFY_FLAGS.format(name))
	paths_sandbox = configuration.get("sandbox_paths")
	if not isinstance(paths_sandbox, list) or not all(isinstance(path, str) and path for path in paths_sandbox):
		problems.append(ERROR_SETTING_SANDBOX_LIST)
	else:
		problems += sandbox_paths_list(configuration)[1]
	return problems

def configuration_load(workspace: str | None = None, overrides: dict | None = None) -> tuple[dict, list[str]]:

	# use to merge the configuration layers

	configuration = json.loads(json.dumps(DEFAULTS))
	warnings: list[str] = []
	configuration.update(_json_load(os.path.join(configuration_locate(), "configuration.json")))
	if workspace:
		project = _json_load(os.path.join(workspace, ".ada", "configuration.json"))
		for key, value in project.items():
			if key in KEYS_PROJECT:
				if key == "ignore":
					configuration["ignore"] = list(configuration.get("ignore", [])) + list(value)
				elif key == "verify" and isinstance(value, dict):
					configuration["verify"] = {**configuration.get("verify", {}), **value}
				else:
					configuration[key] = value
			else:
				warnings.append(WARNING_SETTING_IGNORED.format(key))
	for key, value in (overrides or {}).items():
		if value is not None:
			configuration[key] = value
	configuration["roots"] = [os.path.realpath(os.path.expanduser(root)) for root in configuration["roots"]]
	problems = configuration_validate(configuration)
	if problems:
		raise ConfigurationError(ERROR_SETTINGS_INVALID.format(", ".join(problems)))

	# zero means read the model value

	configuration["context_auto"] = configuration["context"] == 0
	if configuration["context_auto"]:
		configuration["context"] = CONTEXT_FALLBACK

	# answers take half the context

	configuration["output_set"] = configuration["output"]
	configuration["output"] = min(configuration["output"], configuration["context"] // 2)
	return configuration, warnings

def configuration_save(values: dict) -> str:

	# use to save settings in the user file

	file_configuration = os.path.join(configuration_locate(), "configuration.json")
	file_temporary = file_configuration + ".tmp"
	configuration = _json_load(file_configuration)
	try:
		with open(file_configuration, encoding="utf-8") as handle:
			text = handle.read()
	except FileNotFoundError:
		text = "{\n}\n"
	except OSError as error:
		raise ConfigurationError(ERROR_SETTINGS_UNREADABLE.format(file_configuration, detail_format(error)))
	for key, value in values.items():

		# list settings grow

		if key in KEYS_LIST:
			items = configuration.get(key, list(DEFAULTS[key]))
			if not isinstance(items, list):
				raise ConfigurationError(ERROR_SETTING_LIST.format(key))
			for item in value:
				if item not in items:
					items.append(item)
			value = items

		# rewrite only the changed value

		text = module_jsonc.value_set(text, key, value)
	os.makedirs(configuration_locate(), exist_ok=True)

	# write the file whole

	try:
		with open(file_temporary, "w", encoding="utf-8") as handle:
			handle.write(text)
		os.replace(file_temporary, file_configuration)
	except OSError as error:
		raise ConfigurationError(ERROR_SETTINGS_SAVE.format(file_configuration, detail_format(error)))
	return file_configuration

def root_add(path: str) -> str:

	# use to trust a directory for good

	return configuration_save({"roots": [path]})

def memory_locate() -> str:

	# use to find the memory directory

	return os.path.join(configuration_locate(), "memory")

def prompt_load(configuration: dict) -> tuple[str, str]:

	# use to pick the system prompt

	path = configuration.get("system_file") or ""
	if path:
		path = os.path.expanduser(path)
		try:
			with open(path, encoding="utf-8") as handle:
				return handle.read().strip(), path
		except OSError as error:
			raise ConfigurationError(ERROR_INSTRUCTIONS_UNREADABLE.format(path, detail_format(error)))
	if isinstance(configuration.get("system"), str) and configuration["system"].strip():
		return configuration["system"].strip(), DETAIL_SOURCE_SETTING
	path_default = os.path.join(configuration_locate(), "system.md")
	try:
		with open(path_default, encoding="utf-8") as handle:
			text = handle.read().strip()
		if text:
			return text, path_default
	except OSError:
		pass
	return PROMPT_SYSTEM_BUILTIN, DETAIL_SOURCE_BUILTIN

