# agent tools

from __future__ import annotations

import ast
import base64
import difflib
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import time

from . import configuration as module_configuration
from . import language as module_language
from . import memory as module_memory
from . import ollama as module_ollama
from . import project as module_project
from . import symbols as module_symbols
from . import web as module_web
from .filesystem import PROTECTED_DIRECTORIES, PROTECTED_NAMES, PathError, Workspace, glob_match, binary_check, shebang_find, directory_open, file_open, git_environment_create
from .messages import (DETAIL_SUMMARY_BACKGROUND, DETAIL_SUMMARY_BUILTIN, DETAIL_SUMMARY_JOB_LIST, DETAIL_SUMMARY_JOB_STOP, DETAIL_SUMMARY_UNKNOWN, UNIT_ITEMS,
	DESCRIPTION_PARAMETER_CONTEXT, DESCRIPTION_PARAMETER_DEPTH, DESCRIPTION_PARAMETER_FETCH_START, DESCRIPTION_PARAMETER_FIXED,
	DESCRIPTION_PARAMETER_GIT_PATHS, DESCRIPTION_PARAMETER_INCLUDE_GLOB, DESCRIPTION_PARAMETER_INCLUDE_IGNORED, DESCRIPTION_PARAMETER_LIMIT_100,
	DESCRIPTION_PARAMETER_LIMIT_50, DESCRIPTION_PARAMETER_LINES, DESCRIPTION_PARAMETER_MEMORY_NAME, DESCRIPTION_PARAMETER_PATH_DEFAULT,
	DESCRIPTION_PARAMETER_PATTERN_GLOB, DESCRIPTION_PARAMETER_QUESTION_OPTIONS, DESCRIPTION_PARAMETER_SEARCH_COUNT, DESCRIPTION_PARAMETER_SHELL_COMMAND,
	DESCRIPTION_PARAMETER_SHELL_ENVIRONMENT, DESCRIPTION_PARAMETER_SHELL_NETWORK, DESCRIPTION_PARAMETER_SHELL_TIMEOUT, DESCRIPTION_PARAMETER_START,
	DESCRIPTION_PARAMETER_SYMBOL_NAME, DESCRIPTION_PARAMETER_SYMBOL_PATH, DESCRIPTION_PARAMETER_TASK_PROMPT, DESCRIPTION_TOOL_ASK,
	DESCRIPTION_TOOL_DIAGNOSTICS, DESCRIPTION_TOOL_EDIT, DESCRIPTION_TOOL_FETCH, DESCRIPTION_TOOL_GIT, DESCRIPTION_TOOL_GLOB, DESCRIPTION_TOOL_GREP,
	DESCRIPTION_TOOL_IMAGE, DESCRIPTION_TOOL_JOB, DESCRIPTION_TOOL_LIST, DESCRIPTION_TOOL_MEMORY, DESCRIPTION_TOOL_PLAN, DESCRIPTION_TOOL_PROJECT,
	DESCRIPTION_TOOL_READ, DESCRIPTION_TOOL_SEARCH, DESCRIPTION_TOOL_SHELL, DESCRIPTION_TOOL_SYMBOL, DESCRIPTION_TOOL_TASK, DESCRIPTION_TOOL_TRASH,
	DESCRIPTION_TOOL_VERIFY, DESCRIPTION_TOOL_WRITE, DETAIL_EDIT_WHITESPACE, DETAIL_GREP_INVALID, DETAIL_GREP_RETRIED, DETAIL_GREP_RIPGREP,
	DETAIL_GREP_SHOWN, DETAIL_GREP_TRUNCATED, DETAIL_HINT_DEFINITION, DETAIL_HINT_USES, DETAIL_JOB_RUNNING, DETAIL_LIST_IGNORED, DETAIL_NEED_NETWORK,
	DETAIL_NEED_WRITE, DETAIL_NOTE, DETAIL_NO_EXTENSION, DETAIL_PREFLIGHT_ERROR, DETAIL_READ_CUT, DETAIL_READ_MORE, DETAIL_RUN_OMITTED,
	DETAIL_RUN_TIMEOUT, DETAIL_SEARCH_HIDDEN, DETAIL_SEARCH_LIMIT, DETAIL_SEARCH_TIME, DETAIL_SHELL_FOLDER, DETAIL_SWITCH_AND, DETAIL_SWITCH_TRUE,
	DETAIL_SWITCH_WAS, DETAIL_SWITCH_WERE, DETAIL_SYMBOL_GREP, DETAIL_SYMBOL_SIMILAR, DETAIL_VERIFY_CLEAN, DETAIL_WORKSPACE_NAME, ERROR_ASK_UNAVAILABLE,
	ERROR_DIAGNOSTICS_NOTE, ERROR_DIAGNOSTICS_NOT_TEXT, ERROR_DIAGNOSTICS_SERVER, ERROR_EDIT_LIST, ERROR_EDIT_MATCHES, ERROR_EDIT_NOT_FOUND,
	ERROR_EDIT_NOT_TEXT, ERROR_EDIT_NUMBERED, ERROR_EDIT_READ_FIRST, ERROR_EDIT_SAME, ERROR_EDIT_SPANS, ERROR_EDIT_STRINGS, ERROR_FETCH_URL,
	ERROR_FILE_CHANGED, ERROR_GIT_ADD, ERROR_GIT_BLAME, ERROR_GIT_MESSAGE, ERROR_GIT_OPERATION, ERROR_GIT_PATHS, ERROR_GIT_REFERENCE,
	ERROR_GIT_REPOSITORY, ERROR_GREP_MODE, ERROR_GREP_TYPE, ERROR_IMAGE_LARGE, ERROR_IMAGE_MODEL, ERROR_IMAGE_NOT_FILE, ERROR_IMAGE_TYPE,
	ERROR_JOB_LISTED, ERROR_LIST_NOT_DIRECTORY, ERROR_MEMORY_OFF, ERROR_MEMORY_OPERATION, ERROR_PATTERN_REQUIRED, ERROR_PLAN_ITEMS, ERROR_PLAN_LONG,
	ERROR_PROTECTED_CHANGE, ERROR_READ_BEYOND, ERROR_READ_BINARY, ERROR_READ_LARGE, ERROR_READ_NOT_FILE, ERROR_RUN_ARGUMENTS, ERROR_RUN_EXCEPTION,
	ERROR_RUN_FAILED, ERROR_RUN_UNKNOWN, ERROR_SEARCH_QUERY, ERROR_SHELL_ARGV, ERROR_SHELL_DIRECTORY, ERROR_SHELL_ENVIRONMENT, ERROR_SHELL_FOLDER,
	ERROR_SHELL_VARIABLE, ERROR_SYMBOL_NAME, ERROR_SYMBOL_NOT_INDEXED, ERROR_SYMBOL_OPERATION, ERROR_SYMBOL_OUTLINE, ERROR_SYMBOL_SUPPORT,
	ERROR_TASK_UNAVAILABLE, ERROR_TRASH_FAILED, ERROR_TRASH_NO_GIO, ERROR_TRASH_PATHS, ERROR_TRASH_WORKSPACE, ERROR_VERIFY_NAME, ERROR_WEB_OFF,
	ERROR_WRITE_CONCURRENT, ERROR_WRITE_CONTENT, ERROR_WRITE_ESCAPES, ERROR_WRITE_EXISTS, ERROR_WRITE_LARGE, ERROR_WRITE_NOT_TEXT, LABEL_GIT_COMMIT,
	LABEL_GIT_OPERATION, LABEL_SUMMARY_WRITE, LABEL_SUMMARY_WRITE_REPLACE, MESSAGE_SANDBOX_SWITCH, MESSAGE_SYMBOL_HINT, PREFIX_PATH_NOT_FOUND,
	PROMPT_IMAGE_DESCRIBE, REASON_PROTECTED_CHANGE, RESULT_CREATED, RESULT_DIAGNOSTICS, RESULT_EDITED, RESULT_GREP_FILES, RESULT_GREP_MATCHES,
	RESULT_IMAGE, RESULT_IMAGE_EMPTY, RESULT_JOB, RESULT_JOB_NO_OUTPUT, RESULT_JOB_STARTED, RESULT_LIST_DIRECTORY, RESULT_LIST_EMPTY, RESULT_LIST_FILE,
	RESULT_LIST_LIMIT, RESULT_LIST_LINK, RESULT_LIST_UNREADABLE, RESULT_MEMORY_NONE, RESULT_NO_MATCHES, RESULT_OUTPUT_OMITTED, RESULT_PLAN_NONE,
	RESULT_READ_CORRECTED, RESULT_READ_EMPTY, RESULT_REPLACED, RESULT_RUN_EMPTY, RESULT_RUN_STANDARD_ERROR, RESULT_SHELL_FOLDER, RESULT_STANDARD_ERROR,
	RESULT_SYMBOL_MAP_EMPTY, RESULT_SYMBOL_MORE_DEFINITIONS, RESULT_SYMBOL_MORE_USES, RESULT_SYMBOL_NO_DEFINITION, RESULT_SYMBOL_NO_USES, RESULT_TRASHED,
	RESULT_VERIFY, RESULT_VERIFY_DEFAULT, RESULT_VERIFY_DIFF, RESULT_VERIFY_NETWORK, RESULT_VERIFY_SKIP, RESULT_VERIFY_SYNTAX_FAIL,
	RESULT_VERIFY_SYNTAX_PASS, RESULT_VERIFY_UNRUNNABLE, WARNING_FILE_LINKED, WARNING_WRITE_REPLACES)
from .permissions import argv_destructive
from .sandbox import Jobs, bounded_run, sandbox_prepare, sandboxed_run, search_path_build

# stable schemas for prompt cache

def _schema_function(name, description, properties, required=()):

	# use to describe one tool

	return {"type": "function", "function": {"name": name, "description": description,
			"parameters": {"type": "object", "properties": properties, "required": list(required)}}}

def _parameter(kind: str, description: str, **extra) -> dict:

	# use to describe one parameter

	return {"type": kind, "description": description, **extra}

# plain parameter kinds

PARAMETER_STRING, PARAMETER_INTEGER, PARAMETER_BOOLEAN = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
PARAMETER_LIST = {"type": "array", "items": PARAMETER_STRING}

# git operations that change nothing

GIT_READING = ["status", "diff", "log", "show", "blame", "branch"]

TOOLS = [
	_schema_function("project", DESCRIPTION_TOOL_PROJECT, {}),
	_schema_function("plan", DESCRIPTION_TOOL_PLAN, {
			"items": {"type": "array", "items": {"type": "object", "properties": {"text": PARAMETER_STRING, "status": {"type": "string", "enum": ["pending", "active", "done"]}}, "required": ["text", "status"]}},
		}),
	_schema_function("ask", DESCRIPTION_TOOL_ASK, {
			"question": PARAMETER_STRING, "options": _parameter("array", DESCRIPTION_PARAMETER_QUESTION_OPTIONS, items=PARAMETER_STRING),
		}, ["question"]),
	_schema_function("task", DESCRIPTION_TOOL_TASK, {
			"prompt": _parameter("string", DESCRIPTION_PARAMETER_TASK_PROMPT),
		}, ["prompt"]),
	_schema_function("list", DESCRIPTION_TOOL_LIST, {
			"path": _parameter("string", DESCRIPTION_PARAMETER_PATH_DEFAULT), "depth": _parameter("integer", DESCRIPTION_PARAMETER_DEPTH), "limit": _parameter("integer", DESCRIPTION_PARAMETER_LIMIT_100),
		}),
	_schema_function("glob", DESCRIPTION_TOOL_GLOB, {
			"pattern": _parameter("string", DESCRIPTION_PARAMETER_PATTERN_GLOB), "path": PARAMETER_STRING, "limit": _parameter("integer", DESCRIPTION_PARAMETER_LIMIT_100), "all": _parameter("boolean", DESCRIPTION_PARAMETER_INCLUDE_IGNORED),
		}, ["pattern"]),
	_schema_function("grep", DESCRIPTION_TOOL_GREP, {
			"pattern": PARAMETER_STRING, "path": PARAMETER_STRING, "include": _parameter("string", DESCRIPTION_PARAMETER_INCLUDE_GLOB), "type": PARAMETER_STRING,
			"mode": {"type": "string", "enum": ["lines", "files", "count"]}, "context": _parameter("integer", DESCRIPTION_PARAMETER_CONTEXT),
			"before": PARAMETER_INTEGER, "after": PARAMETER_INTEGER, "limit": _parameter("integer", DESCRIPTION_PARAMETER_LIMIT_50),
			"ignore_case": PARAMETER_BOOLEAN, "fixed": _parameter("boolean", DESCRIPTION_PARAMETER_FIXED), "all": _parameter("boolean", DESCRIPTION_PARAMETER_INCLUDE_IGNORED),
		}, ["pattern"]),
	_schema_function("symbol",
		DESCRIPTION_TOOL_SYMBOL, {
			"operation": {"type": "string", "enum": ["definition", "references", "outline", "map"]},
			"name": _parameter("string", DESCRIPTION_PARAMETER_SYMBOL_NAME), "path": _parameter("string", DESCRIPTION_PARAMETER_SYMBOL_PATH),
			"limit": _parameter("integer", DESCRIPTION_PARAMETER_LIMIT_50),
		}, ["operation"]),
	_schema_function("read", DESCRIPTION_TOOL_READ, {
			"path": PARAMETER_STRING, "start": _parameter("integer", DESCRIPTION_PARAMETER_START), "lines": _parameter("integer", DESCRIPTION_PARAMETER_LINES),
		}, ["path"]),
	_schema_function("edit", DESCRIPTION_TOOL_EDIT, {
			"path": PARAMETER_STRING, "old": PARAMETER_STRING, "new": PARAMETER_STRING, "replace_all": PARAMETER_BOOLEAN,
			"edits": {"type": "array", "items": {"type": "object", "properties": {"old": PARAMETER_STRING, "new": PARAMETER_STRING, "replace_all": PARAMETER_BOOLEAN}, "required": ["old", "new"]}},
		}, ["path"]),
	_schema_function("write", DESCRIPTION_TOOL_WRITE, {"path": PARAMETER_STRING, "content": PARAMETER_STRING}, ["path", "content"]),
	_schema_function("trash", DESCRIPTION_TOOL_TRASH, {"paths": PARAMETER_LIST}, ["paths"]),
	_schema_function("git", DESCRIPTION_TOOL_GIT, {
			"operation": {"type": "string", "enum": GIT_READING + ["commit"]}, "path": PARAMETER_STRING, "ref": PARAMETER_STRING,
			"count": PARAMETER_INTEGER, "patch": PARAMETER_BOOLEAN, "staged": PARAMETER_BOOLEAN, "start": PARAMETER_INTEGER, "lines": PARAMETER_INTEGER,
			"message": PARAMETER_STRING, "paths": _parameter("array", DESCRIPTION_PARAMETER_GIT_PATHS, items=PARAMETER_STRING),
		}, ["operation"]),
	_schema_function("shell",
		DESCRIPTION_TOOL_SHELL, {
			"argv": PARAMETER_LIST, "command": _parameter("string", DESCRIPTION_PARAMETER_SHELL_COMMAND),
			"write": PARAMETER_BOOLEAN, "directory": PARAMETER_STRING, "environment": _parameter("object", DESCRIPTION_PARAMETER_SHELL_ENVIRONMENT),
			"background": PARAMETER_BOOLEAN, "timeout": _parameter("integer", DESCRIPTION_PARAMETER_SHELL_TIMEOUT),
			"network": _parameter("boolean", DESCRIPTION_PARAMETER_SHELL_NETWORK),
		}),
	_schema_function("job", DESCRIPTION_TOOL_JOB, {"number": PARAMETER_INTEGER, "stop": PARAMETER_BOOLEAN}),
	_schema_function("verify", DESCRIPTION_TOOL_VERIFY, {"name": PARAMETER_STRING}),
	_schema_function("diagnostics", DESCRIPTION_TOOL_DIAGNOSTICS, {"path": PARAMETER_STRING}, ["path"]),
	_schema_function("image", DESCRIPTION_TOOL_IMAGE, {"path": PARAMETER_STRING, "question": PARAMETER_STRING}, ["path"]),
	_schema_function("fetch", DESCRIPTION_TOOL_FETCH, {"url": PARAMETER_STRING, "start": _parameter("integer", DESCRIPTION_PARAMETER_FETCH_START)}, ["url"]),
	_schema_function("search", DESCRIPTION_TOOL_SEARCH, {"query": PARAMETER_STRING, "count": _parameter("integer", DESCRIPTION_PARAMETER_SEARCH_COUNT)}, ["query"]),
	_schema_function("memory", DESCRIPTION_TOOL_MEMORY, {
			"operation": {"type": "string", "enum": ["list", "read", "save", "forget"]},
			"name": _parameter("string", DESCRIPTION_PARAMETER_MEMORY_NAME), "description": PARAMETER_STRING,
			"kind": {"type": "string", "enum": ["user", "feedback", "project", "reference"]}, "keywords": PARAMETER_STRING, "content": PARAMETER_STRING,
		}, ["operation"]),
]

# references: no spaces, colons or leading dash

PATTERN_REFERENCE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./~^@{}+-]*")

# shell variable names

PATTERN_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# tools the helper may use

TOOLS_HELPER = {"project", "list", "glob", "grep", "symbol", "read", "git", "diagnostics"}

# file types for grep

TYPES_FILE = {
	"py": ("*.py", "*.pyi"), "js": ("*.js", "*.mjs", "*.cjs", "*.jsx"), "ts": ("*.ts", "*.tsx", "*.mts", "*.cts"), "c": ("*.c", "*.h"),
	"cpp": ("*.cpp", "*.cc", "*.cxx", "*.hpp", "*.hh", "*.hxx", "*.h", "*.inl"), "rust": ("*.rs",), "go": ("*.go",), "java": ("*.java",),
	"kotlin": ("*.kt", "*.kts"), "cs": ("*.cs",), "swift": ("*.swift",), "ruby": ("*.rb",), "php": ("*.php",), "lua": ("*.lua",),
	"sh": ("*.sh", "*.bash", "*.zsh"), "md": ("*.md", "*.markdown"), "json": ("*.json", "*.jsonc"), "yaml": ("*.yml", "*.yaml"),
	"toml": ("*.toml",), "xml": ("*.xml",), "html": ("*.html", "*.htm"), "css": ("*.css", "*.scss", "*.sass", "*.less"),
	"cmake": ("CMakeLists.txt", "*.cmake"), "make": ("Makefile", "makefile", "GNUmakefile", "*.mk"), "sql": ("*.sql",), "txt": ("*.txt",),
	"qml": ("*.qml",), "glsl": ("*.glsl", "*.vert", "*.frag", "*.comp"), "ldraw": ("*.ldr", "*.dat", "*.mpd"),
}
# interpreters that mark a script without an extension as a type

TYPES_SHEBANG = {"sh": ("sh", "bash", "zsh", "dash", "ksh"), "py": ("python", "python3"), "ruby": ("ruby",), "js": ("node",), "lua": ("lua",),
				 "php": ("php",)}

# characters that make a pattern a regex, a search with none of them is plain text either way

PATTERN_REGEX_SPECIAL = re.compile(r"[\\^$.|?*+()\[\]{}]")

TYPES_ALIAS = {"python": "py", "javascript": "js", "typescript": "ts", "c++": "cpp", "cxx": "cpp", "rs": "rust", "bash": "sh", "shell": "sh",
			   "markdown": "md", "yml": "yaml", "htm": "html", "rb": "ruby", "golang": "go"}

TOOL_NAMES = [tool["function"]["name"] for tool in TOOLS]

# diff lines a result or question shows

LINES_DIFF = 40

# result note after the user's own version

NOTE_EDITED = "the user changed your proposal before it was written, so the file differs from what you sent; read it again before changing it"

def _integer_clamp(value, default, minimum, maximum):

	# use to read a bounded integer

	try:
		number = int(value)
	except (TypeError, ValueError):
		return default
	return max(minimum, min(maximum, number))

def _boolean_parse(value) -> bool:

	# use to read a boolean argument

	return value is True or (isinstance(value, str) and value.lower() == "true")

# tool dispatcher

PATTERN_NAME_PLAIN = re.compile(r"(?:(def|class|function|fn|func|struct|enum|interface|trait|type|sub)\s+)?([A-Za-z_][A-Za-z0-9_]{2,}(?:(?:\.|::)[A-Za-z_][A-Za-z0-9_]*)?)")

def _symbol_hint(pattern: str) -> str:

	# use to point name searches at symbol

	text = re.sub(r"^(\^|\\s\*|\\b)+", "", pattern.strip())
	text = re.sub(r"(\\b|\\\(|\(|\\s\*|\$)+$", "", text).replace("\\s+", " ").replace("\\.", ".")
	match = PATTERN_NAME_PLAIN.fullmatch(text)
	if not match:
		return ""
	operation = "definition" if match.group(1) else "references"
	return MESSAGE_SYMBOL_HINT.format(operation, match.group(2), DETAIL_HINT_DEFINITION if match.group(1) else DETAIL_HINT_USES)

class Tools:
	def __init__(self, workspace: Workspace, configuration: dict, directory_data: str, directory_memory: str | None = None):

		# use to set up the tools

		self.workspace, self.configuration, self.directory_data = workspace, configuration, directory_data
		self.directory_memory = directory_memory if configuration.get("memory") else None
		self._identity = None

		# approved edit plans

		self._plans_pending: dict[str, dict] = {}

		# user's version of a proposed file

		self._contents_edited: dict[str, str] = {}

		# paths edit and write may change

		self._paths_read: set[str] = set()

		# the model's task list

		self.plan: list[dict] = []

		# shell folder and variables kept between calls

		self._shell_directory = ""
		self._shell_environment: dict[str, str] = {}
		self.jobs = Jobs()

	def definitions_available(self) -> list[dict]:

		# use to offer only usable tools

		names_off = set()
		if not self.directory_memory:
			names_off.add("memory")
		if not self.configuration.get("web"):
			names_off |= {"fetch", "search"}
		if not self.configuration.get("vision_model"):
			names_off.add("image")
		if not module_language.servers_available(self.configuration.get("language_servers") or {}, search_path_build(self._limits_build()["paths_mounted"])):
			names_off.add("diagnostics")
		return [tool for tool in TOOLS if tool["function"]["name"] not in names_off]

	def _limits_build(self) -> dict:

		# use to gather sandbox limits

		# return paths and caps

		return {"paths_readonly": self.workspace.protected_inside_list(), "memory_megabytes": int(self.configuration.get("sandbox_memory_megabytes") or 0),
				"processes": int(self.configuration.get("sandbox_processes") or 0), "paths_mounted": module_configuration.sandbox_paths_list(self.configuration)[0]}

	# -- dispatch -----------------------------------------------------------

	def call_preflight(self, name: str, arguments: dict) -> dict:

		# use to classify a call before running

		result_preflight = {"policy_tool": name, "policy_args": arguments, "destructive": False, "summary": name, "diff": ""}
		try:
			if name in ("read", "list", "glob", "grep"):
				path_argument = arguments.get("path")

				# the workspace itself shows as its full folder

				if path_argument in (".", "./") or (not path_argument and (name == "list" or not arguments.get("pattern"))):
					path_argument = self.workspace.root
				result_preflight["summary"] = f"{name} {path_argument or arguments.get('pattern')}"

				# hard links ask first

				if name == "read":

					# resolve the read path

					path_read = self.workspace.path_resolve(arguments.get("path"))

					# flag linked files

					if os.path.isfile(path_read) and os.stat(path_read).st_nlink > 1:

						# ask before reading

						result_preflight["caution"] = WARNING_FILE_LINKED
			elif name == "edit":
				result_preflight["summary"] = f"{name} {arguments.get('path')}"

				# plan the edit

				plan = self._edit_plan(arguments, preview=True)

				# share only public fields

				result_preflight.update({name_key: value for name_key, value in plan.items() if not name_key.startswith("_")})

				# the whole proposed file for editing

				result_preflight.update({"content": plan["_updated"], "path": str(arguments.get("path") or "")})

				# remember the plan

				self._plans_pending = {self._plan_key(arguments): plan}
			elif name == "write":
				result_preflight["summary"] = LABEL_SUMMARY_WRITE.format(arguments.get('path'), len(arguments.get('content') or ''))

				# show the diff when replacing

				plan = self._write_plan(arguments)

				# the proposed file for editing

				if isinstance(arguments.get("content"), str):
					result_preflight.update({"content": arguments["content"], "path": str(arguments.get("path") or "")})
				if plan:
					result_preflight["summary"] = LABEL_SUMMARY_WRITE_REPLACE.format(arguments.get('path'), len(arguments.get('content') or ''))
					result_preflight.update({name_key: value for name_key, value in plan.items() if not name_key.startswith("_")})
					result_preflight["caution"] = WARNING_WRITE_REPLACES
					self._plans_pending = {self._plan_key(arguments): plan}
			elif name == "trash":
				paths = arguments.get("paths")
				result_preflight["summary"] = f"{name} " + (" ".join(map(str, paths))[:200] if isinstance(paths, list) else DETAIL_SUMMARY_UNKNOWN)
			elif name == "shell":
				argv = _shell_argv(arguments)
				flags = [flag for flag in ("write", "network") if _boolean_parse(arguments.get(flag))]
				result_preflight["summary"] = "shell" + (f"[{' '.join(flags)}] " if flags else " ") + (DETAIL_SUMMARY_BACKGROUND if _boolean_parse(arguments.get("background")) else "") + \
					(arguments["command"] if isinstance(arguments.get("command"), str) and arguments.get("command") else " ".join(map(str, argv or [])))[:200]
				result_preflight["policy_args"] = {"argv": argv, "write": _boolean_parse(arguments.get("write")), "network": _boolean_parse(arguments.get("network"))}

				# check for discarding commands

				reason_destructive = argv_destructive(argv)

				# flag destructive commands

				if reason_destructive:
					result_preflight["destructive"], result_preflight["destructive_reason"] = True, reason_destructive
			elif name == "job":
				result_preflight["summary"] = f"{name} {arguments.get('number') or DETAIL_SUMMARY_JOB_LIST}" + (DETAIL_SUMMARY_JOB_STOP if _boolean_parse(arguments.get("stop")) else "")
			elif name == "git":
				result_preflight["summary"] = f"git {arguments.get('operation')}" + "".join(f" {arguments[key]}" for key in ("ref", "path") if isinstance(arguments.get(key), str) and arguments.get(key)) + \
					(f" {arguments['message'][:50]!r}" if arguments.get("message") else "")
			elif name in ("fetch", "search"):
				result_preflight["summary"] = f"{name} {arguments.get('url') or arguments.get('query') or ''}"[:200]
			elif name == "symbol":
				result_preflight["summary"] = f"symbol {arguments.get('operation')} " + str(arguments.get("name") or arguments.get("path") or "")[:160]
			elif name in ("plan", "ask", "task", "diagnostics", "image"):
				result_preflight["summary"] = f"{name} " + str(arguments.get("path") or arguments.get("question") or arguments.get("prompt") or UNIT_ITEMS.format(len(arguments.get('items') or [])))[:160]
			elif name == "memory":
				result_preflight["summary"] = f"memory {arguments.get('operation')} {arguments.get('name') or ''}".strip()
				result_preflight["policy_args"] = {"operation": arguments.get("operation")}
				if arguments.get("operation") == "save" and self.directory_memory:
					result_preflight["diff"] = self._memory_diff(arguments)
			elif name == "verify":
				entry_verify = self._verify_find(arguments.get("name"))
				if entry_verify is None or entry_verify.get("internal"):
					result_preflight["policy_args"] = {"internal": True}
					result_preflight["summary"] = f"{name} {arguments.get('name') or DETAIL_SUMMARY_BUILTIN}"
				else:
					flags = [flag for flag in ("write", "network") if entry_verify.get(flag) is True]
					result_preflight["policy_args"] = {"argv": entry_verify["argv"], "write": bool(entry_verify.get("write")), "network": entry_verify.get("network") is True}
					result_preflight["summary"] = "verify" + (f"[{' '.join(flags)}] " if flags else " ") + " ".join(entry_verify["argv"])

		# preflight never crashes the loop

		except Exception as error:
			result_preflight["summary"] += DETAIL_PREFLIGHT_ERROR.format(error)
		return result_preflight

	def tool_run(self, name: str, arguments: dict) -> str:

		# use to run one tool safely

		handler = getattr(self, "tool_" + name, None)
		if handler is None:
			return ERROR_RUN_UNKNOWN.format(name)
		if not isinstance(arguments, dict):
			return ERROR_RUN_ARGUMENTS
		try:
			return handler(arguments)
		except PathError as error:
			return ERROR_RUN_FAILED.format(error)
		except OSError as error:
			return ERROR_RUN_FAILED.format(error.strerror or error)

		# report failures to the model

		except Exception as error:
			return ERROR_RUN_EXCEPTION.format(type(error).__name__, error)

	# -- project ------------------------------------------------------------

	def _project_information(self) -> dict:

		# use to identify the project with its checks

		information = dict(module_project.project_identify(self.workspace, self.directory_data))

		# configured checks come first

		names_configured = sorted(self.configuration.get("verify", {}))
		information["verify"] = names_configured + [name for name in information["verify"] if name not in names_configured]
		information["verify_configured"] = names_configured
		return information

	def verify_names(self) -> list[str]:

		# use to list check names, configured first

		try:
			return list(self._project_information()["verify"])

		# fall back to configured checks

		except Exception:
			return sorted(self.configuration.get("verify", {}))

	def tool_project(self, arguments: dict) -> str:

		# use to identify the project

		return module_project.summary_render(self._project_information())

	# -- symbols ------------------------------------------------------------

	def tool_symbol(self, arguments: dict) -> str:

		# use to answer symbol questions

		operation = arguments.get("operation")
		limit = _integer_clamp(arguments.get("limit"), 50, 1, 200)
		index = module_symbols.index_get(self.workspace, self.directory_data)

		# refresh changed files first

		index.refresh(float(self.configuration["search_timeout"]))
		note = index.status_note()
		name = arguments.get("name")
		if operation in ("definition", "references") and (not isinstance(name, str) or not name.strip()):
			return ERROR_SYMBOL_NAME.format(operation)

		# where a name is defined

		if operation == "definition":
			matches = index.definitions_find(name)
			if not matches:
				similar = index.names_similar(name)
				return RESULT_SYMBOL_NO_DEFINITION.format(name, len(index.files), (DETAIL_SYMBOL_SIMILAR.format(", ".join(similar)) if similar else DETAIL_SYMBOL_GREP) + note)
			lines = [f"{path_relative}:{symbol[2]}: {symbol[1]} {symbol[5]}" + (f"  (in {symbol[4]})" if symbol[4] else "") for path_relative, symbol in matches[:limit]]
			if len(matches) > limit:
				lines.append(RESULT_SYMBOL_MORE_DEFINITIONS.format(len(matches) - limit))
			return "\n".join(lines) + note

		# where a name is used

		if operation == "references":
			hits, count_files, count_total = index.references_find(name, limit)
			if not hits:
				return RESULT_SYMBOL_NO_USES.format(name, len(index.files), note)
			if count_total > len(hits):
				hits.append(RESULT_SYMBOL_MORE_USES.format(count_total - len(hits), count_total, count_files))
			return "\n".join(hits) + note

		# one file's symbols

		if operation == "outline":
			path = self.workspace.path_resolve(arguments.get("path"))
			if os.path.isdir(path):
				return ERROR_SYMBOL_OUTLINE
			path_relative = self.workspace.path_relativize(path)
			if not module_symbols.language_find(path_relative):
				return ERROR_SYMBOL_SUPPORT.format(path_relative)
			text_outline = index.outline_render(path_relative, limit * 4)
			if not text_outline:
				return ERROR_SYMBOL_NOT_INDEXED.format(path_relative, note)
			return text_outline + note

		# files ranked by use

		if operation == "map":
			prefix = ""
			if arguments.get("path"):
				path = self.workspace.path_resolve(arguments.get("path"))
				prefix = "" if path == self.workspace.root else self.workspace.path_relativize(path)
			text_map = index.map_render(limit * 120, prefix)
			return (text_map or RESULT_SYMBOL_MAP_EMPTY.format(prefix or DETAIL_WORKSPACE_NAME)) + note
		return ERROR_SYMBOL_OPERATION

	# -- list ---------------------------------------------------------------

	def tool_list(self, arguments: dict) -> str:

		# use to list a directory

		path = self.workspace.path_resolve(arguments.get("path") or ".")
		if not os.path.isdir(path):
			return ERROR_LIST_NOT_DIRECTORY.format(arguments.get('path'))
		depth, limit = _integer_clamp(arguments.get("depth"), 1, 1, 4), _integer_clamp(arguments.get("limit"), 100, 1, 500)
		lines, count_listed, queue_directories = [], 0, [(path, 0)]
		is_more = False
		while queue_directories and not is_more:
			path_current, level_depth = queue_directories.pop(0)
			try:
				with os.scandir(path_current) as iterator_entries:
					entries = sorted(iterator_entries, key=lambda directory_entry: (not directory_entry.is_dir(follow_symlinks=False), directory_entry.name))
			except OSError as error:
				lines.append(RESULT_LIST_UNREADABLE.format(self.workspace.path_relativize(path_current), error.strerror))
				continue
			for entry in entries:
				path_relative = self.workspace.path_relativize(os.path.join(path_current, entry.name))
				from .filesystem import protected_check
				if protected_check(path_relative):
					continue
				if count_listed >= limit:
					is_more = True
					break
				count_listed += 1
				is_dir = entry.is_dir(follow_symlinks=False)
				hidden = self.workspace.ignore_check(path_relative, is_dir)
				if entry.is_symlink():
					lines.append(RESULT_LIST_LINK.format(path_relative))
				elif is_dir:
					lines.append(RESULT_LIST_DIRECTORY.format(path_relative, DETAIL_LIST_IGNORED if hidden else ""))
					if level_depth + 1 < depth and not hidden:
						queue_directories.append((os.path.join(path_current, entry.name), level_depth + 1))
				else:
					try:
						size_bytes = entry.stat(follow_symlinks=False).st_size
					except OSError:
						size_bytes = 0
					lines.append(RESULT_LIST_FILE.format(path_relative, _size_format(size_bytes), DETAIL_LIST_IGNORED if hidden else ""))
		if is_more:
			lines.append(RESULT_LIST_LIMIT.format(limit))
		return "\n".join(lines) or RESULT_LIST_EMPTY

	# -- glob ---------------------------------------------------------------

	def tool_glob(self, arguments: dict) -> str:

		# use to find files by glob

		pattern = arguments.get("pattern")
		if not isinstance(pattern, str) or not pattern:
			return ERROR_PATTERN_REQUIRED
		limit = _integer_clamp(arguments.get("limit"), 100, 1, 500)
		path_subdirectory = self._subdirectory_resolve(arguments.get("path"))
		deadline = time.monotonic() + self.configuration["search_timeout"]
		paths_matching, count_hidden, count_scanned = [], 0, 0
		for path_relative, is_hidden in self.workspace.files_iterate(path_subdirectory, _boolean_parse(arguments.get("all")), deadline):
			count_scanned += 1
			if is_hidden:
				count_hidden += 1
				continue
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

	# -- grep ---------------------------------------------------------------

	def tool_grep(self, arguments: dict) -> str:

		# use to search file contents

		pattern = arguments.get("pattern")
		if not isinstance(pattern, str) or not pattern:
			return ERROR_PATTERN_REQUIRED
		is_ignore_case, is_fixed = _boolean_parse(arguments.get("ignore_case")), _boolean_parse(arguments.get("fixed"))

		# a pattern that is no valid regex, or finds nothing as one, is searched again as plain text

		notes_pass = []
		is_literal_retried = not is_fixed and bool(PATTERN_REGEX_SPECIAL.search(pattern))
		try:
			pattern_regex = re.compile(re.escape(pattern) if is_fixed else pattern, re.I if is_ignore_case else 0)
		except re.error:
			is_fixed, is_literal_retried = True, False
			pattern_regex = re.compile(re.escape(pattern), re.I if is_ignore_case else 0)
			notes_pass.append(DETAIL_GREP_INVALID)
		mode = arguments.get("mode") or "lines"
		if mode not in ("lines", "files", "count"):
			return ERROR_GREP_MODE

		# context lines, specific sides win

		count_context = _integer_clamp(arguments.get("context"), 0, 0, 10)
		count_before = _integer_clamp(arguments.get("before"), count_context, 0, 10)
		count_after = _integer_clamp(arguments.get("after"), count_context, 0, 10)
		limit = _integer_clamp(arguments.get("limit"), 50, 1, 300)
		include = arguments.get("include") if isinstance(arguments.get("include"), str) and arguments.get("include") else None

		# file types become globs

		globs_type, interpreters_type = [], []
		if isinstance(arguments.get("type"), str) and arguments["type"].strip():
			for name_type in arguments["type"].lower().replace(" ", "").split(","):
				name_type = TYPES_ALIAS.get(name_type.lstrip("."), name_type.lstrip("."))
				if name_type not in TYPES_FILE:
					return ERROR_GREP_TYPE.format(name_type, ", ".join(sorted(TYPES_FILE)))
				globs_type += TYPES_FILE[name_type]
				interpreters_type += TYPES_SHEBANG.get(name_type, ())
		target = self.workspace.path_resolve(arguments.get("path") or ".")
		deadline = time.monotonic() + self.configuration["search_timeout"]

		# gather candidate files first

		count_hidden, paths_candidate = 0, []
		if os.path.isfile(target):
			paths_candidate = [self.workspace.path_relativize(target)]
		else:
			for path_relative, is_hidden in self.workspace.files_iterate(self.workspace.path_relativize(target) if target != self.workspace.root else "", _boolean_parse(arguments.get("all")), deadline):
				if is_hidden:
					count_hidden += 1
					continue
				if include and not glob_match(include, path_relative):
					continue
				if globs_type and not any(fnmatch.fnmatch(os.path.basename(path_relative), glob_type) for glob_type in globs_type):

					# scripts without an extension go by their interpreter

					name_base = os.path.basename(path_relative)
					if not interpreters_type or "." in name_base or shebang_find(os.path.join(self.workspace.root, path_relative)) not in interpreters_type:
						continue
				paths_candidate.append(path_relative)
		paths_all = paths_candidate
		while True:

			# ripgrep narrows the files when installed

			is_ripgrep, paths_candidate = False, paths_all
			paths_matching = _ripgrep_filter(self.workspace.root, paths_candidate, pattern, is_fixed, is_ignore_case, deadline)
			if paths_matching is not None:
				paths_candidate, is_ripgrep = paths_matching, True
			lines_result, count_files_matching, count_scanned, count_matches, is_truncated = [], 0, 0, 0, False
			notes, is_code_matched = list(notes_pass), False
			count_files_matching, count_scanned, count_matches, is_truncated, is_code_matched = self._grep_scan(paths_candidate, pattern_regex, mode, limit,
																												  (count_before, count_after), deadline, lines_result, notes)
			if count_matches or not is_literal_retried:
				break
			is_fixed, is_literal_retried = True, False
			pattern_regex = re.compile(re.escape(pattern), re.I if is_ignore_case else 0)
			notes_pass.append(DETAIL_GREP_RETRIED)
		if mode == "files":
			text_header = RESULT_GREP_FILES.format(count_files_matching, count_scanned)
		elif mode == "count":
			text_header = RESULT_GREP_MATCHES.format(count_matches, count_files_matching, count_scanned)
		else:
			text_header = RESULT_GREP_MATCHES.format(count_matches, count_files_matching, count_scanned)
		if is_truncated:
			notes.append(DETAIL_GREP_TRUNCATED)
		if count_hidden:
			notes.append(DETAIL_SEARCH_HIDDEN.format(count_hidden))
		if is_ripgrep:
			notes.append(DETAIL_GREP_RIPGREP)
		hint_symbol = _symbol_hint(pattern) if is_code_matched and mode == "lines" else ""
		if hint_symbol:
			notes.append(hint_symbol)
		return "\n".join([text_header] + lines_result + ([f"[{'; '.join(notes[-6:])}]"] if notes else []))

	def _grep_scan(self, paths_candidate: list[str], pattern_regex: re.Pattern, mode: str, limit: int, counts_context: tuple[int, int], deadline: float,
				   lines_result: list[str], notes: list[str]) -> tuple[int, int, int, bool, bool]:

		# use to search the candidate files, filling the result lines and notes

		count_before, count_after = counts_context
		count_files_matching, count_scanned, count_matches, is_truncated, is_code_matched = 0, 0, 0, False, False
		for path_relative in paths_candidate:
			if time.monotonic() > deadline:
				is_truncated = True
				break
			path_full = os.path.join(self.workspace.root, path_relative)
			try:
				if not os.path.isfile(path_full) or os.path.getsize(path_full) > 2_000_000 or binary_check(path_full):
					continue
				count_scanned += 1
				with open(path_full, encoding="utf-8", errors="replace") as handle:
					lines_file = handle.read().splitlines()
			except OSError:
				continue
			numbers_matching = [number_line for number_line, line in enumerate(lines_file, 1) if pattern_regex.search(line)]
			if not numbers_matching:
				continue
			count_files_matching += 1
			count_matches += len(numbers_matching)
			is_code_matched = is_code_matched or bool(module_symbols.language_find(path_relative))

			# files and counts need no lines

			if mode == "files":
				lines_result.append(path_relative)
			elif mode == "count":
				lines_result.append(f"{path_relative}: {len(numbers_matching)}")
			else:

				# ten matches per file

				numbers_shown = numbers_matching[:10]
				if len(numbers_matching) > 10:
					notes.append(DETAIL_GREP_SHOWN.format(path_relative, len(numbers_matching)))
				lines_result += _context_render(path_relative, lines_file, numbers_shown, set(numbers_matching), count_before, count_after)
			if (count_files_matching if mode != "lines" else len([line for line in lines_result if line != "--"])) >= limit:
				is_truncated = True
				break
		return count_files_matching, count_scanned, count_matches, is_truncated, is_code_matched

	# -- read ---------------------------------------------------------------

	def tool_read(self, arguments: dict) -> str:

		# use to read a file range

		try:
			path = self.workspace.path_resolve(arguments.get("path"))
		except PathError as error:

			# lenient mode reads the one match of a path off by its leading folders or a dot

			is_lenient = self.configuration.get("mode") == module_configuration.MODE_LENIENT
			path_corrected = self.workspace.path_correct(arguments.get("path")) if is_lenient and str(error).startswith(PREFIX_PATH_NOT_FOUND) else None
			if not path_corrected:
				raise
			return self.tool_read({**arguments, "path": path_corrected}) + RESULT_READ_CORRECTED.format(path_corrected, arguments.get('path'))
		if not os.path.isfile(path):
			return ERROR_READ_NOT_FILE.format(arguments.get('path'))
		size_bytes = os.path.getsize(path)
		if binary_check(path):
			return ERROR_READ_BINARY.format(_size_format(size_bytes))
		if size_bytes > 50_000_000:
			return ERROR_READ_LARGE.format(_size_format(size_bytes))
		start, count_lines = _integer_clamp(arguments.get("start"), 1, 1, 10**9), _integer_clamp(arguments.get("lines"), 200, 1, 400)
		lines_output, count_total = [], 0

		# open without following links

		with os.fdopen(file_open(self.workspace.root, path), encoding="utf-8", errors="replace") as handle:
			for count_total, line in enumerate(handle, 1):
				if start <= count_total < start + count_lines:
					text = line.rstrip("\r\n")
					lines_output.append(f"{count_total}{SEPARATOR_LINE}{text[:500]}" + (DETAIL_READ_CUT if len(text) > 500 else ""))

		# edit and write may now change it

		self._paths_read.add(path)
		if count_total == 0:
			return RESULT_READ_EMPTY
		if start > count_total:
			return ERROR_READ_BEYOND.format(start, count_total)
		number_last = min(count_total, start + count_lines - 1)
		text_footer = f"[lines {start}-{number_last} of {count_total}]" + (DETAIL_READ_MORE.format(number_last + 1) if number_last < count_total else "")
		return "\n".join(lines_output + [text_footer])

	# -- edit ---------------------------------------------------------------

	def _edit_plan(self, arguments: dict, preview: bool = False) -> dict:

		# use to plan one or several replacements

		path = self.workspace.path_resolve(arguments.get("path"))
		edits = arguments.get("edits")

		# a single replacement is a list of one

		if edits is None:
			edits = [{"old": arguments.get("old"), "new": arguments.get("new"), "replace_all": arguments.get("replace_all")}]
		if not isinstance(edits, list) or not edits or not all(isinstance(entry_edit, dict) for entry_edit in edits):
			raise PathError(ERROR_EDIT_LIST)
		for entry_edit in edits:
			if not (isinstance(entry_edit.get("old"), str) and isinstance(entry_edit.get("new"), str)) or entry_edit["old"] == "":
				raise PathError(ERROR_EDIT_STRINGS)
		if not os.path.isfile(path) or binary_check(path):
			raise PathError(ERROR_EDIT_NOT_TEXT)

		# refuse protected paths before anything else

		refusal = self.workspace.change_check(path)
		if refusal:
			raise PathError(REASON_PROTECTED_CHANGE.format(refusal))

		# the old text must come from the file

		if path not in self._paths_read:
			raise PathError(ERROR_EDIT_READ_FIRST.format(self.workspace.path_relativize(path)))

		# open without following links

		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			bytes_raw = handle.read()

		# decode errors become results

		text = bytes_raw.decode("utf-8")

		# treat windows line ends as plain

		is_crlf = "\r\n" in text and text.count("\n") == text.count("\r\n")
		working = text.replace("\r\n", "\n") if is_crlf else text
		notes = []
		for index, entry_edit in enumerate(edits, 1):
			text_old, text_new = (entry_edit["old"].replace("\r\n", "\n"), entry_edit["new"].replace("\r\n", "\n")) if is_crlf else (entry_edit["old"], entry_edit["new"])
			try:
				working, note = _replacement_apply(working, text_old, text_new, _boolean_parse(entry_edit.get("replace_all")))
			except PathError as error:

				# name the failing replacement of several

				raise PathError(ERROR_EDIT_NUMBERED.format(index, len(edits), error) if len(edits) > 1 else str(error))
			if note:
				notes.append(note)
		updated = working.replace("\n", "\r\n") if is_crlf else working

		# an edit that changes nothing is not a change

		if updated == text:
			raise PathError(ERROR_EDIT_SAME)
		before, after = text.splitlines(), updated.splitlines()
		removed = max(0, len(before) - len(after))
		destructive = any(entry_edit["new"].strip() == "" for entry_edit in edits) or removed >= 20 or (len(before) >= 10 and removed * 2 > len(before))
		diff, diff_full = _diff_build(before, after)

		# include the original and its digest

		return {"destructive": destructive, "diff": diff, "diff_full": diff_full, "notes": notes, "_path": path, "_updated": updated, "_text": text,
				"_digest": hashlib.sha256(bytes_raw).hexdigest()}

	def _write_plan(self, arguments: dict) -> dict | None:

		# use to plan replacing a whole file

		content = arguments.get("content")
		if not isinstance(content, str):
			return None
		path = self.workspace.path_resolve(arguments.get("path"), must_exist=False)
		if not os.path.lexists(path):
			return None

		# refuse protected paths before anything else

		refusal = self.workspace.change_check(path)
		if refusal:
			raise PathError(REASON_PROTECTED_CHANGE.format(refusal))
		if os.path.islink(path) or not os.path.isfile(path) or binary_check(path):
			raise PathError(ERROR_WRITE_NOT_TEXT.format(self.workspace.path_relativize(path)))

		# the model must know what it replaces

		if path not in self._paths_read:
			raise PathError(ERROR_WRITE_EXISTS.format(self.workspace.path_relativize(path)))

		# open without following links

		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			bytes_raw = handle.read()
		before, after = bytes_raw.decode("utf-8", "replace").splitlines(), content.splitlines()
		removed = max(0, len(before) - len(after))
		destructive = content.strip() == "" or removed >= 20 or (len(before) >= 10 and removed * 2 > len(before))
		diff, diff_full = _diff_build(before, after)
		return {"destructive": destructive, "diff": diff, "diff_full": diff_full, "_path": path, "_digest": hashlib.sha256(bytes_raw).hexdigest()}

	def content_edited_set(self, arguments: dict, text: str) -> None:

		# use to take the user's version of a proposed file

		self._contents_edited = {self._plan_key(arguments): text}

	@staticmethod
	def _plan_key(arguments: dict) -> str:

		# use to key an approved plan

		# key on sorted arguments

		return json.dumps(arguments, sort_keys=True, default=str)

	def tool_edit(self, arguments: dict) -> str:

		# use to apply an approved edit

		# reuse the approved plan

		plan = self._plans_pending.pop(self._plan_key(arguments), None) or self._edit_plan(arguments)
		text_edited = self._contents_edited.pop(self._plan_key(arguments), None)

		# drop stale plans

		self._plans_pending, self._contents_edited = {}, {}
		path = plan["_path"]

		# the user's version replaces the proposal

		if text_edited is not None:
			diff, diff_full = _diff_build(plan["_text"].splitlines(), text_edited.splitlines())
			plan = {**plan, "_updated": text_edited, "notes": [], "diff": diff, "diff_full": diff_full}

		# refuse protected paths

		refusal = self.workspace.change_check(path)
		if refusal:

			# report the refusal

			return ERROR_PROTECTED_CHANGE.format(refusal)

		# reread the current file

		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			bytes_raw = handle.read()

			# keep the file mode

			mode = os.fstat(handle.fileno()).st_mode & 0o7777

		# compare against approved digest

		if hashlib.sha256(bytes_raw).hexdigest() != plan["_digest"]:

			# report the stale plan

			return ERROR_FILE_CHANGED.format(self.workspace.path_relativize(path))

		# replace the file atomically

		_file_replace(self.workspace.root, path, plan["_updated"].encode("utf-8"), mode)

		# count every changed line

		lines_full = plan.get("diff_full", plan["diff"]).splitlines()
		added = sum(1 for diff_line in lines_full if diff_line.startswith("+") and not diff_line.startswith("+++"))
		dropped = sum(1 for diff_line in lines_full if diff_line.startswith("-") and not diff_line.startswith("---"))

		# say when indentation was adjusted

		notes = "".join(DETAIL_NOTE.format(note) for note in dict.fromkeys(plan.get("notes") or []))
		if text_edited is not None:
			notes += DETAIL_NOTE.format(NOTE_EDITED)
		return RESULT_EDITED.format(self.workspace.path_relativize(path), added, dropped, notes, plan['diff'])

	# -- write --------------------------------------------------------------

	def tool_write(self, arguments: dict) -> str:

		# use to create a new file

		content = arguments.get("content")
		if not isinstance(content, str):
			return ERROR_WRITE_CONTENT

		# the user's version replaces the proposal

		text_edited = self._contents_edited.pop(self._plan_key(arguments), None)
		self._contents_edited = {}
		text_note = DETAIL_NOTE.format(NOTE_EDITED) if text_edited is not None else ""
		content = text_edited if text_edited is not None else content
		if len(content.encode("utf-8")) > 1_000_000:
			return ERROR_WRITE_LARGE
		path = self.workspace.path_resolve(arguments.get("path"), must_exist=False)

		# refuse protected paths

		refusal = self.workspace.change_check(path)
		if refusal:

			# report the refusal

			return ERROR_PROTECTED_CHANGE.format(refusal)
		if os.path.lexists(path):
			return self._file_overwrite(arguments, path, content) + text_note
		parent = os.path.dirname(path)
		if not Workspace.inside_check(os.path.realpath(parent), self.workspace.root):
			return ERROR_WRITE_ESCAPES
		os.makedirs(parent, exist_ok=True)
		if not Workspace.inside_check(os.path.realpath(parent), self.workspace.root):
			return ERROR_WRITE_ESCAPES

		# write through the held parent

		descriptor_parent = directory_open(self.workspace.root, parent)

		# name the temporary file

		name_temporary = f".ada-{os.getpid()}-{int(time.time() * 1000)}.tmp"
		try:

			# create it beside the target

			descriptor = os.open(name_temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=descriptor_parent)

			# write and sync the content

			with os.fdopen(descriptor, "wb") as handle:
				handle.write(content.encode("utf-8"))
				handle.flush()
				os.fsync(handle.fileno())
			try:

				# link fails if target appeared

				os.link(name_temporary, os.path.basename(path), src_dir_fd=descriptor_parent, dst_dir_fd=descriptor_parent, follow_symlinks=False)
			except FileExistsError:

				# refuse to overwrite

				return ERROR_WRITE_CONCURRENT.format(self.workspace.path_relativize(path))
		finally:
			try:

				# drop the temporary file

				os.unlink(name_temporary, dir_fd=descriptor_parent)
			except OSError:
				pass

			# release the held parent

			os.close(descriptor_parent)

		# a new file may be changed again

		self._paths_read.add(path)
		return RESULT_CREATED.format(self.workspace.path_relativize(path), len(content.splitlines()), text_note)

	def _file_overwrite(self, arguments: dict, path: str, content: str) -> str:

		# use to replace a whole file that was read

		# reuse the approved plan

		plan = self._plans_pending.pop(self._plan_key(arguments), None) or self._write_plan(arguments)
		self._plans_pending = {}

		# keep the mode and compare digests

		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			bytes_raw = handle.read()
			mode = os.fstat(handle.fileno()).st_mode & 0o7777
		if hashlib.sha256(bytes_raw).hexdigest() != plan["_digest"]:
			return ERROR_FILE_CHANGED.format(self.workspace.path_relativize(path))
		_file_replace(self.workspace.root, path, content.encode("utf-8"), mode)

		# count from what was written

		diff_full = _diff_build(bytes_raw.decode("utf-8", "replace").splitlines(), content.splitlines())[1]
		added = sum(1 for diff_line in diff_full.splitlines() if diff_line.startswith("+") and not diff_line.startswith("+++"))
		dropped = sum(1 for diff_line in diff_full.splitlines() if diff_line.startswith("-") and not diff_line.startswith("---"))
		return RESULT_REPLACED.format(self.workspace.path_relativize(path), added, dropped, len(content.splitlines()))

	# -- trash --------------------------------------------------------------

	def tool_trash(self, arguments: dict) -> str:

		# use to move files to the trash

		paths = arguments.get("paths")
		if isinstance(paths, str):
			paths = [paths]
		if not (isinstance(paths, list) and paths and all(isinstance(path_item, str) for path_item in paths)):
			return ERROR_TRASH_PATHS
		list_targets = []
		for path_item in paths:
			path_real = self.workspace.path_resolve(path_item)
			if path_real == self.workspace.root:
				return ERROR_TRASH_WORKSPACE

			# refuse protected paths

			refusal = self.workspace.change_check(path_item)
			if refusal:

				# report the refusal

				return ERROR_PROTECTED_CHANGE.format(refusal)

			# trash links, not their targets

			path_lexical = os.path.normpath(path_item if os.path.isabs(path_item) else os.path.join(self.workspace.root, path_item))
			list_targets.append(path_lexical if os.path.islink(path_lexical) else path_real)
		try:
			result = subprocess.run(["gio", "trash", "--"] + list_targets, capture_output=True, text=True, timeout=60)
		except FileNotFoundError:
			return ERROR_TRASH_NO_GIO
		if result.returncode != 0:
			return ERROR_TRASH_FAILED.format((result.stderr or result.stdout).strip()[:300])
		return RESULT_TRASHED.format(", ".join(self.workspace.path_relativize(target) for target in list_targets))

	# -- git ----------------------------------------------------------------

	def _git_run(self, argv: list[str], environment_extra: dict | None = None) -> dict:

		# use to run git with safe settings

		environment = git_environment_create()
		environment.update(environment_extra or {})
		argv_base = ["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
				"-c", "core.pager=cat", "-c", "protocol.allow=never", "-c", "diff.external="]
		return bounded_run(argv_base + argv, self.workspace.root, environment, 30, self.configuration["tool_characters"] * 4)

	def _excludes_build(self) -> list[str]:

		# use to exclude protected paths

		excludes = [f":(exclude,glob)**/{pattern}" for pattern in PROTECTED_NAMES] + [f":(exclude)**/{directory_name}" for directory_name in sorted(PROTECTED_DIRECTORIES - {".git"})]
		return excludes

	def tool_git(self, arguments: dict) -> str:

		# use to run a git operation

		if not self.workspace.is_git:
			return ERROR_GIT_REPOSITORY
		operation = arguments.get("operation")
		paths_specified = []
		if arguments.get("path"):
			paths_specified = [self.workspace.path_relativize(self.workspace.path_resolve(arguments["path"]))]

		# check the reference before use

		reference = arguments.get("ref")
		if reference is not None and reference != "":
			if not isinstance(reference, str) or not PATTERN_REFERENCE.fullmatch(reference):
				return ERROR_GIT_REFERENCE
		else:
			reference = ""
		if operation == "status":
			argv = ["status", "--short", "--branch", "--untracked-files=normal", "--"] + (paths_specified or ["."]) + self._excludes_build()
		elif operation == "diff":
			argv = ["diff", "--no-ext-diff", "--no-textconv", "--no-color"] + (["--staged"] if _boolean_parse(arguments.get("staged")) else []) + ([reference] if reference else []) + \
				["--"] + (paths_specified or ["."]) + self._excludes_build()
		elif operation == "log":
			is_patch = _boolean_parse(arguments.get("patch"))
			argv = ["log", "--no-color", "--decorate=short", f"-n{_integer_clamp(arguments.get('count'), 3 if is_patch else 10, 1, 50)}"]
			argv += ["--patch", "--stat", "--no-ext-diff", "--no-textconv", "--date=short", "--format=commit %h %ad %an%n%n    %s%n"] if is_patch else ["--oneline"]
			argv += ([reference] if reference else []) + ["--"] + (paths_specified or (["."] + self._excludes_build() if is_patch else []))
		elif operation == "show":
			argv = ["show", "--no-color", "--stat", "--patch", "--no-ext-diff", "--no-textconv", "--date=short", reference or "HEAD", "--"] + (paths_specified or ["."]) + self._excludes_build()
		elif operation == "blame":
			if not paths_specified or not os.path.isfile(os.path.join(self.workspace.root, paths_specified[0])):
				return ERROR_GIT_BLAME
			start = _integer_clamp(arguments.get("start"), 1, 1, 10**9)
			argv = ["blame", "--date=short", "-L", f"{start},+{_integer_clamp(arguments.get('lines'), 60, 1, 400)}"] + ([reference] if reference else []) + ["--"] + paths_specified
		elif operation == "branch":
			argv = ["branch", "--list", "--all", "--verbose", "--no-color"]
		elif operation == "commit":
			message = arguments.get("message")
			if not isinstance(message, str) or not message.strip():
				return ERROR_GIT_MESSAGE
			paths = arguments.get("paths") or []
			if not isinstance(paths, list) or not all(isinstance(path_item, str) for path_item in paths):
				return ERROR_GIT_PATHS
			paths_relative = [self.workspace.path_relativize(self.workspace.path_resolve(path_item)) for path_item in paths]
			if paths_relative:
				added = self._git_run(["add", "--"] + paths_relative)
				if added["returncode"] != 0:
					return ERROR_GIT_ADD.format(added["output"][:300])
			result = self._git_run(["commit", "-m", message], self._identity_load())
			return _run_format(LABEL_GIT_COMMIT, result)
		else:
			return ERROR_GIT_OPERATION.format(operation, ", ".join(GIT_READING))
		return _run_format(LABEL_GIT_OPERATION.format(operation), self._git_run(argv), show_exit=False)

	def _identity_load(self) -> dict:

		# use to read the git identity

		if self._identity is None:
			identity = {}
			for name_setting, name_variable in (("user.name", "NAME"), ("user.email", "EMAIL")):
				result_process = subprocess.run(["git", "config", "--global", name_setting], capture_output=True, text=True)
				if result_process.returncode == 0 and result_process.stdout.strip():
					identity[f"GIT_AUTHOR_{name_variable}"] = identity[f"GIT_COMMITTER_{name_variable}"] = result_process.stdout.strip()
			self._identity = identity
		return self._identity

	# -- shell --------------------------------------------------------------

	def _shell_settings_update(self, arguments: dict) -> str | None:

		# use to keep folder and variables

		directory = arguments.get("directory")
		if directory is not None and directory != "":
			if not isinstance(directory, str):
				return ERROR_SHELL_DIRECTORY
			path_directory = self.workspace.path_resolve(directory)
			if not os.path.isdir(path_directory):
				return ERROR_SHELL_FOLDER.format(directory)
			self._shell_directory = "" if path_directory == self.workspace.root else self.workspace.path_relativize(path_directory)
		environment = arguments.get("environment")
		if environment is not None:
			if not isinstance(environment, dict):
				return ERROR_SHELL_ENVIRONMENT
			for name_variable, value_variable in environment.items():
				if not PATTERN_VARIABLE.fullmatch(str(name_variable)):
					return ERROR_SHELL_VARIABLE.format(name_variable)

				# null or empty removes a variable

				if value_variable is None or value_variable == "":
					self._shell_environment.pop(name_variable, None)
				else:
					self._shell_environment[name_variable] = str(value_variable)
		return None

	def tool_shell(self, arguments: dict) -> str:

		# use to run a sandboxed command

		argv = _shell_argv(arguments)
		if argv is None:
			return ERROR_SHELL_ARGV
		refusal = self._shell_settings_update(arguments)
		if refusal:
			return refusal
		directory_working = os.path.join(self.workspace.root, self._shell_directory) if self._shell_directory else None
		label = (arguments["command"] if isinstance(arguments.get("command"), str) and arguments.get("command") else " ".join(argv))[:80]
		note_place = DETAIL_SHELL_FOLDER.format(self._shell_directory) if self._shell_directory else ""

		# background commands return a job

		if _boolean_parse(arguments.get("background")):
			prepared = sandbox_prepare(self.workspace.root, argv, _boolean_parse(arguments.get("write")), self.configuration["sandbox_mask_limit"], directory_working=directory_working,
									environment=self._shell_environment, network=_boolean_parse(arguments.get("network")), **self._limits_build())
			if prepared["error"]:
				return ERROR_RUN_FAILED.format(prepared['error'])
			started = self.jobs.start(prepared, label, _integer_clamp(arguments.get("timeout"), 1800, 1, 3600))
			if started["error"]:
				return ERROR_RUN_FAILED.format(started['error'])
			return RESULT_JOB_STARTED.format(started['number'], note_place, label, started['number'])
		timeout = _integer_clamp(arguments.get("timeout"), self.configuration["shell_timeout"], 1, 600)

		# run in the sandbox

		result = sandboxed_run(self.workspace.root, argv, _boolean_parse(arguments.get("write")), timeout, self.configuration["shell_output_bytes"], self.configuration["sandbox_mask_limit"],
							directory_working=directory_working, environment=self._shell_environment, is_separated=True, network=_boolean_parse(arguments.get("network")), **self._limits_build())
		output = _root_shorten(_run_format(label, result), self.workspace.root)
		output += _sandbox_notes(argv, result, _boolean_parse(arguments.get("network")), _boolean_parse(arguments.get("write")))

		# say where it ran

		return RESULT_SHELL_FOLDER.format(self._shell_directory, output) if self._shell_directory else output

	def tool_job(self, arguments: dict) -> str:

		# use to read or stop a background command

		if arguments.get("number") in (None, ""):
			return self.jobs.list_render()
		number = _integer_clamp(arguments.get("number"), 0, 0, 10**6)
		if _boolean_parse(arguments.get("stop")):
			stopped = self.jobs.stop(number)
			if stopped["error"]:
				return ERROR_RUN_FAILED.format(stopped['error'])
		result = self.jobs.read(number, self.configuration["shell_output_bytes"])
		if result["error"]:
			return ERROR_JOB_LISTED.format(result['error'], self.jobs.list_render())
		status = DETAIL_JOB_RUNNING if result["returncode"] is None else (result["stopped"] or f"exit={result['returncode']}")
		body = result["output"].rstrip("\n") or RESULT_JOB_NO_OUTPUT
		if result["errors"].strip():
			body += RESULT_STANDARD_ERROR.format(result["errors"].rstrip("\n"))
		return RESULT_JOB.format(number, status, result['duration'], result['label'], _root_shorten(body, self.workspace.root))

	# -- plan ---------------------------------------------------------------

	def tool_plan(self, arguments: dict) -> str:

		# use to keep the task list

		items = arguments.get("items")
		if items is not None:
			if not isinstance(items, list) or not all(isinstance(item, dict) and isinstance(item.get("text"), str) and item.get("text").strip() for item in items):
				return ERROR_PLAN_ITEMS
			if len(items) > 30:
				return ERROR_PLAN_LONG
			plan = []
			for item in items:
				status = item.get("status") if item.get("status") in ("pending", "active", "done") else "pending"
				plan.append({"text": " ".join(item["text"].split())[:200], "status": status})
			self.plan = plan
		return plan_render(self.plan)

	# -- diagnostics --------------------------------------------------------

	def tool_diagnostics(self, arguments: dict) -> str:

		# use to ask a language server about a file

		path = self.workspace.path_resolve(arguments.get("path"))
		if not os.path.isfile(path) or binary_check(path):
			return ERROR_DIAGNOSTICS_NOT_TEXT.format(arguments.get('path'))
		extension = os.path.splitext(path)[1].lower()
		argv = module_language.server_find(self.configuration.get("language_servers") or {}, extension, search_path_build(self._limits_build()["paths_mounted"]))
		if not argv:
			return ERROR_DIAGNOSTICS_SERVER.format(extension or DETAIL_NO_EXTENSION)
		with os.fdopen(file_open(self.workspace.root, path), encoding="utf-8", errors="replace") as handle:
			text_file = handle.read()

		# servers run in the read only sandbox

		prepared = sandbox_prepare(self.workspace.root, argv, False, self.configuration["sandbox_mask_limit"], **self._limits_build())
		if prepared["error"]:
			return ERROR_RUN_FAILED.format(prepared['error'])
		diagnostics, note = module_language.diagnostics_collect(prepared, self.workspace.root, path, text_file, self.configuration["diagnostics_timeout"])
		if note and not diagnostics:
			return ERROR_DIAGNOSTICS_NOTE.format(argv[0], note)
		return RESULT_DIAGNOSTICS.format(argv[0], module_language.diagnostics_render(self.workspace.path_relativize(path), diagnostics))

	# -- image --------------------------------------------------------------

	def tool_image(self, arguments: dict) -> str:

		# use to describe an image

		model = self.configuration.get("vision_model")
		if not model:
			return ERROR_IMAGE_MODEL
		path = self.workspace.path_resolve(arguments.get("path"))
		if not os.path.isfile(path):
			return ERROR_IMAGE_NOT_FILE.format(arguments.get('path'))
		if os.path.splitext(path)[1].lower() not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"):
			return ERROR_IMAGE_TYPE
		if os.path.getsize(path) > 20_000_000:
			return ERROR_IMAGE_LARGE
		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			bytes_image = handle.read()
		question = arguments.get("question") if isinstance(arguments.get("question"), str) and arguments.get("question").strip() else PROMPT_IMAGE_DESCRIBE
		try:
			answer = module_ollama.image_describe(self.configuration, model, question, base64.b64encode(bytes_image).decode("ascii"))
		except module_ollama.OllamaError as error:
			return ERROR_RUN_FAILED.format(error)
		return RESULT_IMAGE.format(model, self.workspace.path_relativize(path), answer or RESULT_IMAGE_EMPTY)

	# -- web ----------------------------------------------------------------

	def tool_fetch(self, arguments: dict) -> str:

		# use to read a web page

		if not self.configuration.get("web"):
			return ERROR_WEB_OFF
		url = arguments.get("url")
		if not isinstance(url, str) or not url.strip():
			return ERROR_FETCH_URL
		try:
			return module_web.page_fetch(url.strip(), _integer_clamp(arguments.get("start"), 0, 0, 10**9))
		except module_web.WebError as error:
			return f"error: {error}"

	def tool_search(self, arguments: dict) -> str:

		# use to search the web

		if not self.configuration.get("web"):
			return ERROR_WEB_OFF
		query = arguments.get("query")
		if not isinstance(query, str) or not query.strip():
			return ERROR_SEARCH_QUERY
		try:
			return module_web.web_search(self.configuration["search_url"], query.strip(), _integer_clamp(arguments.get("count"), 5, 1, 10))
		except module_web.WebError as error:
			return f"error: {error}"

	def tool_ask(self, arguments: dict) -> str:

		# use when nobody can answer

		return ERROR_ASK_UNAVAILABLE

	def tool_task(self, arguments: dict) -> str:

		# use when helpers are unavailable

		return ERROR_TASK_UNAVAILABLE

	# -- memory -------------------------------------------------------------

	def _memory_diff(self, arguments: dict) -> str:

		# use to show what a save changes

		name = arguments.get("name")
		try:
			before = module_memory.topic_read(self.directory_memory, name)
		except module_memory.MemoryTopicError:
			before = ""
		after = module_memory.topic_format(str(name), " ".join(str(arguments.get("description") or "").split()), str(arguments.get("kind") or ""),
										   " ".join(str(arguments.get("keywords") or "").split()), str(arguments.get("content") or ""))
		return "\n".join(list(difflib.unified_diff(before.splitlines(), after.splitlines(), "a", "b", lineterm="", n=1))[2:42])

	def tool_memory(self, arguments: dict) -> str:

		# use to list, read, save or forget a memory topic

		if not self.directory_memory:
			return ERROR_MEMORY_OFF
		operation = arguments.get("operation")
		try:
			if operation == "list":
				topics = module_memory.topics_list(self.directory_memory)
				return "\n".join(f"{topic['name']} [{topic['kind'] or '?'}]: {topic['description']}" for topic in topics) or RESULT_MEMORY_NONE
			if operation == "read":
				return module_memory.topic_read(self.directory_memory, arguments.get("name"))
			if operation == "save":
				return module_memory.topic_save(self.directory_memory, arguments.get("name"), arguments.get("description"), arguments.get("kind"),
												arguments.get("content"), arguments.get("keywords") or "")
			if operation == "forget":
				return module_memory.topic_forget(self.directory_memory, arguments.get("name"))
		except module_memory.MemoryTopicError as error:
			return f"error: {error}"
		return ERROR_MEMORY_OPERATION.format(operation)

	# -- verify -------------------------------------------------------------

	BUILTIN_VERIFY = {
		"py_syntax": {"internal": True},
		"git_diff": {"internal": True},
		"pytest": {"argv": ["python3", "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], "write": False},
		"cargo_check": {"argv": ["cargo", "check", "--offline"], "write": True},
		"cargo_test": {"argv": ["cargo", "test", "--offline"], "write": True},
		"go_vet": {"argv": ["go", "vet", "./..."], "write": True},
		"go_test": {"argv": ["go", "test", "./..."], "write": True},
		"npm_test": {"argv": ["npm", "test", "--silent"], "write": True},
	}

	def _verify_find(self, name):

		# use to find a verify command

		if not name:
			return None
		entry_verify = self.configuration.get("verify", {}).get(name) or self.BUILTIN_VERIFY.get(name)
		return entry_verify

	def tool_verify(self, arguments: dict) -> str:

		# use to run a verify check

		name = arguments.get("name")
		names = sorted(set(self.BUILTIN_VERIFY) | set(self.configuration.get("verify", {})))
		if not name:
			return RESULT_VERIFY_DEFAULT.format(self._verify_internal_run("py_syntax"), self._verify_internal_run("git_diff"), ", ".join(names))
		entry = self._verify_find(name)
		if entry is None:
			return ERROR_VERIFY_NAME.format(name, ", ".join(names))
		if entry.get("internal"):
			return self._verify_internal_run(name)

		# run the check sandboxed

		result = sandboxed_run(self.workspace.root, entry["argv"], bool(entry.get("write")), max(self.configuration["shell_timeout"], 120),
							self.configuration["shell_output_bytes"], self.configuration["sandbox_mask_limit"], network=entry.get("network") is True, **self._limits_build())
		if result["error"]:
			return RESULT_VERIFY_UNRUNNABLE.format(name, result['error'])
		is_passed = result["returncode"] == 0 and not result["timed_out"]
		status = "PASS" if is_passed else ("FAIL (timeout)" if result["timed_out"] else f"FAIL (exit {result['returncode']})")
		note_network = "" if entry.get("network") is True or not _network_note(entry["argv"], result) else \
			RESULT_VERIFY_NETWORK.format(name)
		return RESULT_VERIFY.format(status, name, result['duration'], _tail_keep(_root_shorten(result['output'], self.workspace.root), 1500), note_network)

	def _verify_internal_run(self, name: str) -> str:

		# use to run a built in check

		if name == "git_diff":
			if not self.workspace.is_git:
				return RESULT_VERIFY_SKIP
			result = self._git_run(["diff", "--stat", "--no-ext-diff", "--"] + ["."] + self._excludes_build())
			return RESULT_VERIFY_DIFF.format(result["output"].strip() or DETAIL_VERIFY_CLEAN)
		lines_invalid, count_checked = [], 0
		for path_relative, is_hidden in self.workspace.files_iterate(deadline=time.monotonic() + 8):
			if is_hidden or not path_relative.endswith(".py") or module_project.path_classify(path_relative) in ("vendored", "generated"):
				continue
			path = os.path.join(self.workspace.root, path_relative)
			try:
				if os.path.getsize(path) > 2_000_000:
					continue
				with open(path, "rb") as handle:
					ast.parse(handle.read(), path_relative)
				count_checked += 1
			except SyntaxError as error:
				lines_invalid.append(f"{path_relative}:{error.lineno}: {error.msg}")
			except (OSError, ValueError):
				continue
		if lines_invalid:
			return RESULT_VERIFY_SYNTAX_FAIL.format(len(lines_invalid), "\n".join(lines_invalid[:10]))
		return RESULT_VERIFY_SYNTAX_PASS.format(count_checked)

	def _subdirectory_resolve(self, path) -> str:

		# use to resolve an optional subfolder

		if not path or path in (".", "./"):
			return ""
		path_real = self.workspace.path_resolve(path)
		return "" if path_real == self.workspace.root else self.workspace.path_relativize(path_real)

def _shell_argv(arguments: dict) -> list[str] | None:

	# use to build the command words

	command = arguments.get("command")
	if isinstance(command, str) and command.strip():
		return ["bash", "-c", command]
	argv = arguments.get("argv")
	if isinstance(argv, list) and argv and all(isinstance(argument, str) for argument in argv):
		return list(argv)
	return None

def _diff_build(before: list[str], after: list[str]) -> tuple[str, str]:

	# use to build the shown and the full diff

	lines_diff = list(difflib.unified_diff(before, after, "a", "b", lineterm="", n=1))[2:]
	return "\n".join(lines_diff[:LINES_DIFF]), "\n".join(lines_diff)

def plan_render(plan: list[dict]) -> str:

	# use to show the task list

	if not plan:
		return RESULT_PLAN_NONE
	marks = {"done": "[x]", "active": "[>]", "pending": "[ ]"}
	count_done = sum(1 for item in plan if item["status"] == "done")
	return f"plan, {count_done} of {len(plan)} done\n" + "\n".join(f"{marks[item['status']]} {item['text']}" for item in plan)

def _context_render(path_relative: str, lines_file: list[str], numbers_shown: list[int], numbers_matching: set[int], count_before: int, count_after: int) -> list[str]:

	# use to render matches with context

	lines_output, number_last = [], 0
	for number_match in numbers_shown:
		number_first = max(1, number_match - count_before, number_last + 1)

		# mark gaps between groups

		if number_last and number_first > number_last + 1 and (count_before or count_after):
			lines_output.append("--")
		for number_line in range(number_first, min(len(lines_file), number_match + count_after) + 1):
			separator = ":" if number_line in numbers_matching else "-"
			lines_output.append(f"{path_relative}{separator}{number_line}{separator} {lines_file[number_line - 1].strip()[:200]}")
			number_last = number_line
	return lines_output

def _ripgrep_filter(root: str, paths: list[str], pattern: str, is_fixed: bool, is_ignore_case: bool, deadline: float) -> list[str] | None:

	# use to narrow files with ripgrep

	executable = shutil.which("rg")
	if not executable or len(paths) < 2:
		return None
	paths_found = set()

	# batches keep the command short

	for index in range(0, len(paths), 500):
		seconds_remaining = deadline - time.monotonic()
		if seconds_remaining <= 0:
			return None
		argv = [executable, "--no-config", "--files-with-matches", "--no-messages", "--no-ignore", "--hidden", "--null", "--max-filesize", "2M"]
		argv += (["--fixed-strings"] if is_fixed else []) + (["--ignore-case"] if is_ignore_case else []) + ["--regexp", pattern, "--"]
		argv += [os.path.join(root, path) for path in paths[index:index + 500]]
		try:
			result = subprocess.run(argv, capture_output=True, timeout=seconds_remaining)
		except (OSError, subprocess.SubprocessError):
			return None

		# a pattern ripgrep cannot read falls back

		if result.returncode not in (0, 1):
			return None
		paths_found.update(item.decode("utf-8", "replace") for item in result.stdout.split(b"\x00") if item)
	return [path for path in paths if os.path.join(root, path) in paths_found]

# line number separator in read output, never whitespace

SEPARATOR_LINE = "→"

def _indent_width(line: str) -> int:

	# use to measure leading whitespace

	width = 0
	for character in line:
		if character == "\t":
			width += 4 - width % 4
		elif character == " ":
			width += 1
		else:
			break
	return width

def _line_key(line: str) -> str:

	# use to strip line whitespace

	return line.strip()

def _indentation_match(text: str, text_old: str, text_new: str) -> str | None:

	# use to apply a whitespace tolerant replacement

	lines_text, lines_old, lines_new = text.split("\n"), text_old.split("\n"), text_new.split("\n")

	# drop the shared final line end

	if len(lines_old) > 1 and lines_old[-1] == "":
		lines_old.pop()
		if len(lines_new) > 1 and lines_new[-1] == "":
			lines_new.pop()
	keys_old = [_line_key(line) for line in lines_old]
	if not any(keys_old):
		return None
	count_old = len(lines_old)
	matches = [index for index in range(len(lines_text) - count_old + 1)
			   if all(_line_key(lines_text[index + offset]) == keys_old[offset] for offset in range(count_old))]
	if len(matches) != 1:
		return None
	index = matches[0]
	block = lines_text[index:index + count_old]

	# old width to file width, line by line

	widths_map: dict[int, int] = {}
	for line_old, line_file, key in zip(lines_old, block, keys_old):
		if key:
			widths_map.setdefault(_indent_width(line_old), _indent_width(line_file))
	widths_known = sorted(widths_map)
	is_tabs = any(line.startswith("\t") for line in block)
	lines_output = []
	for line in lines_new:
		if not line.strip():
			lines_output.append("")
			continue

		# nearest known width at or below, else the smallest

		width_new = _indent_width(line)
		widths_below = [width_known for width_known in widths_known if width_known <= width_new]
		width_base = widths_below[-1] if widths_below else widths_known[0]
		width = max(0, widths_map[width_base] + width_new - width_base)

		# the file's own indentation style

		indentation = "\t" * (width // 4) + " " * (width % 4) if is_tabs else " " * width
		lines_output.append(indentation + line.lstrip(" \t"))
	return "\n".join(lines_text[:index] + lines_output + lines_text[index + count_old:])

def _replacement_apply(text: str, text_old: str, text_new: str, is_replace_all: bool) -> tuple[str, str]:

	# use to apply one replacement

	count = text.count(text_old)
	if count == 1 or (is_replace_all and count > 1):
		return text.replace(text_old, text_new) if is_replace_all else text.replace(text_old, text_new, 1), ""
	if count > 1:
		raise PathError(ERROR_EDIT_MATCHES.format(count))

	# tabs against spaces still apply

	updated = _indentation_match(text, text_old, text_new)
	if updated is not None:
		return updated, DETAIL_EDIT_WHITESPACE
	squeezed = re.sub(r"\s+", " ", text_old).strip()
	if squeezed and squeezed in re.sub(r"\s+", " ", text):
		raise PathError(ERROR_EDIT_SPANS)
	raise PathError(ERROR_EDIT_NOT_FOUND)

def _size_format(size_bytes: int) -> str:

	# use to format a byte size

	for unit in ("B", "K", "M", "G"):
		if size_bytes < 1024 or unit == "G":
			return f"{size_bytes:.0f}{unit}" if unit == "B" else f"{size_bytes:.1f}{unit}"
		size_bytes /= 1024.0
	return str(size_bytes)

def _tail_keep(text: str, limit: int) -> str:

	# use to keep the last lines

	return text if len(text) <= limit else RESULT_OUTPUT_OMITTED.format(text[-limit:])

def _root_shorten(text: str, root: str) -> str:

	# use to show workspace paths relative to it

	if not root or root == os.sep:
		return text

	# the root itself stays whole, so a pwd or an absolute path names the real folder

	return re.sub(re.escape(root.rstrip(os.sep)) + os.sep + r"(?=[\w.-])", "", text)

# signs that a command needed the internet

PATTERN_NETWORK_ERROR = re.compile(r"ENOTFOUND|EAI_AGAIN|getaddrinfo|Temporary failure in name resolution|Name or service not known|Could not resolve host|"
								   r"Network is unreachable|No address associated|failed to lookup address|dial tcp|NewConnectionError|network unreachable", re.IGNORECASE)
PATTERN_NETWORK_PROGRAM = re.compile(r"(?<![\w./-])(npm|npx|yarn|pnpm|pip3?|pipx|uv|poetry|cargo|rustup|go|gem|bundle|composer|mvn|gradle|conda|dotnet|git clone|git fetch|git pull)(?![\w-])")

# what each sandbox switch gives

NEEDS_SWITCH = {"network": DETAIL_NEED_NETWORK, "write": DETAIL_NEED_WRITE}

PATTERN_WRITE_ERROR = re.compile(r"Read-only file system|EROFS|syscall mkdir|cannot create|Permission denied|EACCES", re.IGNORECASE)

def _network_note(argv: list[str], result: dict) -> str:

	# use to tell whether the network being off explains a failure

	if result.get("error") or result.get("returncode") == 0 and not result.get("timed_out"):
		return ""
	return "network" if PATTERN_NETWORK_ERROR.search(result.get("output", "") + result.get("errors", "")) or \
		result.get("timed_out") and PATTERN_NETWORK_PROGRAM.search(" ".join(argv)) else ""

def _sandbox_notes(argv: list[str], result: dict, network: bool, write: bool) -> str:

	# use to say which sandbox switch explains a failure and how to turn it on

	if result.get("error") or result.get("returncode") == 0 and not result.get("timed_out"):
		return ""
	switches = []
	if not network and _network_note(argv, result):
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

def _run_format(label: str, result: dict, show_exit: bool = True) -> str:

	# use to format a process result

	if result.get("error"):
		return ERROR_RUN_FAILED.format(result['error'])
	notes = []
	if result["timed_out"]:
		notes.append(DETAIL_RUN_TIMEOUT)
	if result["omitted"]:
		notes.append(DETAIL_RUN_OMITTED.format(result['omitted']))
	text_header = f"exit={result['returncode']} {result['duration']:.1f}s" if show_exit else ""
	if show_exit and notes:
		text_header += " [" + "; ".join(notes) + "]"
	elif notes:
		text_header = "[" + "; ".join(notes) + "]"
	body = result["output"].rstrip("\n")

	# standard error comes apart

	if result.get("errors", "").strip():
		body += ("\n" if body else "") + RESULT_RUN_STANDARD_ERROR.format(result["errors"].rstrip("\n"))
	if not show_exit and result["returncode"] not in (0, None):
		text_header = f"exit={result['returncode']} " + text_header
	return (text_header + "\n" + body).strip() or RESULT_RUN_EMPTY

def _file_replace(root: str, path: str, bytes_content: bytes, mode: int) -> None:

	# use to replace a file atomically

	# hold the parent open

	descriptor_parent = directory_open(root, os.path.dirname(path))

	# name the temporary file

	name_temporary = f".ada-{os.getpid()}-{int(time.time() * 1000)}.tmp"
	try:

		# create it beside the target

		descriptor = os.open(name_temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=descriptor_parent)

		# write and sync the data

		with os.fdopen(descriptor, "wb") as handle:
			handle.write(bytes_content)
			handle.flush()
			os.fsync(handle.fileno())

			# set the final mode

			os.fchmod(handle.fileno(), mode)

		# swap it into place

		os.replace(name_temporary, os.path.basename(path), src_dir_fd=descriptor_parent, dst_dir_fd=descriptor_parent)
	except BaseException:
		try:

			# drop the temporary file

			os.unlink(name_temporary, dir_fd=descriptor_parent)
		except OSError:
			pass

		# pass the failure on

		raise
	finally:

		# release the held parent

		os.close(descriptor_parent)
