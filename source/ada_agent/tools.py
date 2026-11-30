# agent tools

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import os
import re
import subprocess
import time

from . import memory as module_memory
from . import project as module_project
from .filesystem import PROTECTED_DIRECTORIES, PROTECTED_NAMES, PathError, Workspace, glob_match, binary_check, directory_open, file_open, git_environment_create
from .permissions import argv_destructive
from .sandbox import bounded_run, sandboxed_run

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

TOOLS = [
	_schema_function("project",
		"Workspace overview: languages, build files, entry points and the check names verify accepts. Call it first in an unfamiliar workspace.", {}),
	_schema_function("list",
		"List a folder with sizes. Use glob to find files by name.", {
			"path": PARAMETER_STRING, "depth": _parameter("integer", "levels, 1 to 4"), "limit": PARAMETER_INTEGER,
		}),
	_schema_function("glob",
		"Find files by name. Example: {\"pattern\": \"**/*_test.py\"}", {
			"pattern": PARAMETER_STRING, "path": PARAMETER_STRING, "limit": PARAMETER_INTEGER, "all": _parameter("boolean", "include ignored folders"),
		}, ["pattern"]),
	_schema_function("grep",
		"Search file contents with a Python regular expression; returns path:line: text. "
		"Example: {\"pattern\": \"def parse_\", \"include\": \"*.py\"}", {
			"pattern": PARAMETER_STRING, "path": PARAMETER_STRING, "include": _parameter("string", "file glob"), "limit": PARAMETER_INTEGER,
			"ignore_case": PARAMETER_BOOLEAN, "fixed": _parameter("boolean", "plain text pattern"), "all": _parameter("boolean", "include ignored folders"),
		}, ["pattern"]),
	_schema_function("read",
		"Read a text file with line numbers, at most 400 lines per call; the footer gives the next start. "
		"Read a file before editing or replacing it. Example: {\"path\": \"main.py\", \"start\": 120, \"lines\": 80}", {
			"path": PARAMETER_STRING, "start": PARAMETER_INTEGER, "lines": PARAMETER_INTEGER,
		}, ["path"]),
	_schema_function("edit",
		"Replace text in a file read first. old must match once, copied from read without line numbers; "
		"a match differing only in tabs or spaces is applied with the file's indentation. "
		"edits applies several replacements, all or none. Example: {\"path\": \"a.py\", \"old\": \"return x + 1\", \"new\": \"return x + 2\"}", {
			"path": PARAMETER_STRING, "old": _parameter("string", "exact text, enough lines to be unique"), "new": PARAMETER_STRING,
			"replace_all": _parameter("boolean", "replace every occurrence"),
			"edits": {"type": "array", "items": {"type": "object", "properties": {"old": PARAMETER_STRING, "new": PARAMETER_STRING, "replace_all": PARAMETER_BOOLEAN}, "required": ["old", "new"]}},
		}, ["path"]),
	_schema_function("write",
		"Create a file, or replace a whole file read first (asks). Prefer edit for partial changes.", {
			"path": PARAMETER_STRING, "content": _parameter("string", "complete file content"),
		}, ["path", "content"]),
	_schema_function("trash", "Move files or folders to the trash; the only way to remove anything. Asks first.", {"paths": PARAMETER_LIST}, ["paths"]),
	_schema_function("git", "Git status, diff, log, or commit of named paths. No push.", {
			"operation": {"type": "string", "enum": ["status", "diff", "log", "commit"]},
			"path": PARAMETER_STRING, "count": PARAMETER_INTEGER, "staged": PARAMETER_BOOLEAN, "message": PARAMETER_STRING, "paths": _parameter("array", "files to add before commit", items=PARAMETER_STRING),
		}, ["operation"]),
	_schema_function("shell",
		"Run one command in a sandbox without network; no pipes or redirects. The workspace is read only unless write is true (asks). "
		"Example: {\"argv\": [\"python3\", \"-m\", \"pytest\", \"-q\"]}", {
			"argv": PARAMETER_LIST, "write": PARAMETER_BOOLEAN, "timeout": _parameter("integer", "seconds, at most 600"),
		}, ["argv"]),
	_schema_function("verify",
		"Run a check by name, configured ones from project first. Run after every change, before the final answer; no name runs syntax and diff checks.", {
			"name": PARAMETER_STRING,
		}),
	_schema_function("memory", "The user's saved rules between sessions. Save when the user states a lasting rule or correction.", {
			"operation": {"type": "string", "enum": ["list", "read", "save", "forget"]},
			"name": _parameter("string", "lowercase-hyphenated topic"), "description": PARAMETER_STRING,
			"kind": {"type": "string", "enum": ["user", "feedback", "project", "reference"]},
			"keywords": PARAMETER_STRING, "content": PARAMETER_STRING,
		}, ["operation"]),
]

TOOL_NAMES = [tool["function"]["name"] for tool in TOOLS]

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

class Tools:
	def __init__(self, workspace: Workspace, configuration: dict, directory_data: str, directory_memory: str | None = None):

		# use to set up the tools

		self.workspace, self.configuration, self.directory_data = workspace, configuration, directory_data
		self.directory_memory = directory_memory if configuration.get("memory") else None
		self._identity = None

		# approved edit plans

		self._plans_pending: dict[str, dict] = {}

		# paths edit and write may change

		self._paths_read: set[str] = set()

	def _limits_build(self) -> dict:

		# use to gather sandbox limits

		# return paths and caps

		return {"paths_readonly": self.workspace.protected_inside_list(), "memory_megabytes": int(self.configuration.get("sandbox_memory_megabytes") or 0),
				"processes": int(self.configuration.get("sandbox_processes") or 0)}

	# -- dispatch -----------------------------------------------------------

	def call_preflight(self, name: str, arguments: dict) -> dict:

		# use to classify a call before running

		result_preflight = {"policy_tool": name, "policy_args": arguments, "destructive": False, "summary": name, "diff": ""}
		try:
			if name in ("read", "list", "glob", "grep"):
				result_preflight["summary"] = f"{name} {arguments.get('path') or arguments.get('pattern') or '.'}"

				# hard links ask first

				if name == "read":

					# resolve the read path

					path_read = self.workspace.path_resolve(arguments.get("path"))

					# flag linked files

					if os.path.isfile(path_read) and os.stat(path_read).st_nlink > 1:

						# ask before reading

						result_preflight["caution"] = "the file is linked elsewhere and may expose another file"
			elif name == "edit":
				result_preflight["summary"] = f"edit {arguments.get('path')}"

				# plan the edit

				plan = self._edit_plan(arguments, preview=True)

				# share only public fields

				result_preflight.update({name_key: value for name_key, value in plan.items() if not name_key.startswith("_")})

				# remember the plan

				self._plans_pending = {self._plan_key(arguments): plan}
			elif name == "write":
				result_preflight["summary"] = f"write {arguments.get('path')} ({len(arguments.get('content') or '')} chars)"

				# show the diff when replacing

				plan = self._write_plan(arguments)
				if plan:
					result_preflight["summary"] = f"write {arguments.get('path')}, replacing it ({len(arguments.get('content') or '')} chars)"
					result_preflight.update({name_key: value for name_key, value in plan.items() if not name_key.startswith("_")})
					result_preflight["caution"] = "this replaces the whole file"
					self._plans_pending = {self._plan_key(arguments): plan}
			elif name == "trash":
				paths = arguments.get("paths")
				result_preflight["summary"] = "trash " + (" ".join(map(str, paths))[:200] if isinstance(paths, list) else "?")
			elif name == "git":
				result_preflight["summary"] = f"git {arguments.get('operation')}" + (f" {arguments['message'][:50]!r}" if arguments.get("message") else "")
			elif name == "shell":
				result_preflight["summary"] = ("shell[write] " if _boolean_parse(arguments.get("write")) else "shell ") + " ".join(map(str, arguments.get("argv") or []))[:200]
				result_preflight["policy_args"] = {"argv": arguments.get("argv"), "write": _boolean_parse(arguments.get("write"))}

				# check for discarding commands

				reason_destructive = argv_destructive(arguments.get("argv"))

				# flag destructive commands

				if reason_destructive:
					result_preflight["destructive"], result_preflight["destructive_reason"] = True, reason_destructive
			elif name == "memory":
				result_preflight["summary"] = f"memory {arguments.get('operation')} {arguments.get('name') or ''}".strip()
				result_preflight["policy_args"] = {"operation": arguments.get("operation")}
				if arguments.get("operation") == "save" and self.directory_memory:
					result_preflight["diff"] = self._memory_diff(arguments)
			elif name == "verify":
				entry_verify = self._verify_find(arguments.get("name"))
				if entry_verify is None or entry_verify.get("internal"):
					result_preflight["policy_args"] = {"internal": True}
					result_preflight["summary"] = f"verify {arguments.get('name') or '(built-in)'}"
				else:
					result_preflight["policy_args"] = {"argv": entry_verify["argv"], "write": bool(entry_verify.get("write"))}
					result_preflight["summary"] = ("verify[write] " if entry_verify.get("write") else "verify ") + " ".join(entry_verify["argv"])

		# preflight never crashes the loop

		except Exception as error:
			result_preflight["summary"] += f" (preflight error: {error})"
		return result_preflight

	def tool_run(self, name: str, arguments: dict) -> str:

		# use to run one tool safely

		handler = getattr(self, "tool_" + name, None)
		if handler is None:
			return f"error: unknown tool {name}"
		if not isinstance(arguments, dict):
			return "error: arguments must be an object"
		try:
			return handler(arguments)
		except PathError as error:
			return f"error: {error}"
		except OSError as error:
			return f"error: {error.strerror or error}"

		# report failures to the model

		except Exception as error:
			return f"error: {type(error).__name__}: {error}"

	# -- project ------------------------------------------------------------

	def tool_project(self, arguments: dict) -> str:

		# use to identify the project

		information = dict(module_project.project_identify(self.workspace, self.directory_data))

		# configured checks come first

		names_configured = sorted(self.configuration.get("verify", {}))
		information["verify"] = names_configured + [name for name in information["verify"] if name not in names_configured]
		information["verify_configured"] = names_configured
		return module_project.summary_render(information)

	# -- list ---------------------------------------------------------------

	def tool_list(self, arguments: dict) -> str:

		# use to list a directory

		path = self.workspace.path_resolve(arguments.get("path") or ".")
		if not os.path.isdir(path):
			return f"error: not a directory: {arguments.get('path')}"
		depth, limit = _integer_clamp(arguments.get("depth"), 1, 1, 4), _integer_clamp(arguments.get("limit"), 100, 1, 500)
		lines, count_listed, queue_directories = [], 0, [(path, 0)]
		is_more = False
		while queue_directories and not is_more:
			path_current, level_depth = queue_directories.pop(0)
			try:
				with os.scandir(path_current) as iterator_entries:
					entries = sorted(iterator_entries, key=lambda directory_entry: (not directory_entry.is_dir(follow_symlinks=False), directory_entry.name))
			except OSError as error:
				lines.append(f"{self.workspace.path_relativize(path_current)}/ [unreadable: {error.strerror}]")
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
				hidden = self.workspace.ignore.hidden_check(path_relative, is_dir)
				if entry.is_symlink():
					lines.append(f"{path_relative}@ -> link")
				elif is_dir:
					lines.append(f"{path_relative}/" + ("  [ignored]" if hidden else ""))
					if level_depth + 1 < depth and not hidden:
						queue_directories.append((os.path.join(path_current, entry.name), level_depth + 1))
				else:
					try:
						size_bytes = entry.stat(follow_symlinks=False).st_size
					except OSError:
						size_bytes = 0
					lines.append(f"{path_relative}  {_size_format(size_bytes)}" + ("  [ignored]" if hidden else ""))
		if is_more:
			lines.append(f"[limit {limit} reached; narrow path or raise limit]")
		return "\n".join(lines) or "(empty)"

	# -- glob ---------------------------------------------------------------

	def tool_glob(self, arguments: dict) -> str:

		# use to find files by glob

		pattern = arguments.get("pattern")
		if not isinstance(pattern, str) or not pattern:
			return "error: pattern required"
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
		lines_output = paths_matching or ["(no matches)"]
		notes = []
		if len(paths_matching) >= limit:
			notes.append(f"limit {limit} reached")
		if time.monotonic() > deadline:
			notes.append("time limit reached; results incomplete")
		if count_hidden:
			notes.append(f"{count_hidden} paths hidden by ignore rules (all=true to include)")
		return "\n".join(lines_output + ([f"[{'; '.join(notes)}]"] if notes else []))

	# -- grep ---------------------------------------------------------------

	def tool_grep(self, arguments: dict) -> str:

		# use to search file contents

		pattern = arguments.get("pattern")
		if not isinstance(pattern, str) or not pattern:
			return "error: pattern required"
		flags = re.I if _boolean_parse(arguments.get("ignore_case")) else 0
		try:
			pattern_regex = re.compile(re.escape(pattern) if _boolean_parse(arguments.get("fixed")) else pattern, flags)
		except re.error as error:
			return f"error: bad regex: {error}"
		limit = _integer_clamp(arguments.get("limit"), 50, 1, 300)
		include = arguments.get("include") if isinstance(arguments.get("include"), str) else None
		target = self.workspace.path_resolve(arguments.get("path") or ".")
		if os.path.isfile(target):
			candidates = iter([(self.workspace.path_relativize(target), False)])
		else:
			candidates = self.workspace.files_iterate(self.workspace.path_relativize(target) if target != self.workspace.root else "", _boolean_parse(arguments.get("all")),
											time.monotonic() + self.configuration["search_timeout"])
		deadline = time.monotonic() + self.configuration["search_timeout"]
		lines_result, count_files_matching, count_scanned, count_hidden, is_truncated = [], 0, 0, 0, False
		for path_relative, is_hidden in candidates:
			if is_hidden:
				count_hidden += 1
				continue
			if include and not glob_match(include, path_relative):
				continue
			if time.monotonic() > deadline:
				is_truncated = True
				break
			path_full = os.path.join(self.workspace.root, path_relative)
			try:
				if os.path.getsize(path_full) > 2_000_000 or binary_check(path_full):
					continue
				count_scanned += 1
				count_per_file = 0
				with open(path_full, encoding="utf-8", errors="replace") as handle:
					for number_line, line in enumerate(handle, 1):
						if pattern_regex.search(line):
							if count_per_file == 0:
								count_files_matching += 1
							count_per_file += 1
							lines_result.append(f"{path_relative}:{number_line}: {line.strip()[:200]}")
							if count_per_file >= 10 or len(lines_result) >= limit:
								break
			except OSError:
				continue
			if len(lines_result) >= limit:
				is_truncated = True
				break
		text_header = f"{len(lines_result)} matches in {count_files_matching} files (scanned {count_scanned})"
		notes = []
		if is_truncated:
			notes.append("limit/time reached; narrow path or include")
		if count_hidden:
			notes.append(f"{count_hidden} paths hidden by ignore rules (all=true to include)")
		return "\n".join([text_header] + lines_result + ([f"[{'; '.join(notes)}]"] if notes else []))

	# -- read ---------------------------------------------------------------

	def tool_read(self, arguments: dict) -> str:

		# use to read a file range

		path = self.workspace.path_resolve(arguments.get("path"))
		if not os.path.isfile(path):
			return f"error: not a regular file: {arguments.get('path')}"
		size_bytes = os.path.getsize(path)
		if binary_check(path):
			return f"error: binary file not read ({_size_format(size_bytes)})"
		if size_bytes > 50_000_000:
			return f"error: file too large ({_size_format(size_bytes)}); use grep"
		start, count_lines = _integer_clamp(arguments.get("start"), 1, 1, 10**9), _integer_clamp(arguments.get("lines"), 200, 1, 400)
		lines_output, count_total = [], 0

		# open without following links

		with os.fdopen(file_open(self.workspace.root, path), encoding="utf-8", errors="replace") as handle:
			for count_total, line in enumerate(handle, 1):
				if start <= count_total < start + count_lines:
					text = line.rstrip("\r\n")
					lines_output.append(f"{count_total}\t{text[:500]}" + ("…[line cut]" if len(text) > 500 else ""))

		# edit and write may now change it

		self._paths_read.add(path)
		if count_total == 0:
			return "(empty file)"
		if start > count_total:
			return f"error: start {start} beyond end ({count_total} lines)"
		number_last = min(count_total, start + count_lines - 1)
		text_footer = f"[lines {start}-{number_last} of {count_total}]" + (f" more: start={number_last + 1}" if number_last < count_total else "")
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
			raise PathError("edits must be a non-empty list of objects with old and new")
		for entry_edit in edits:
			if not (isinstance(entry_edit.get("old"), str) and isinstance(entry_edit.get("new"), str)) or entry_edit["old"] == "":
				raise PathError("old and new must be strings; old must be non-empty")
		if not os.path.isfile(path) or binary_check(path):
			raise PathError("not an editable text file")

		# refuse protected paths before anything else

		refusal = self.workspace.change_check(path)
		if refusal:
			raise PathError(f"{refusal}; change it yourself outside ADA")

		# the old text must come from the file

		if path not in self._paths_read:
			raise PathError(f"read {self.workspace.path_relativize(path)} before editing it, then copy old from what read shows")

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

				raise PathError(f"edit {index} of {len(edits)}: {error}" if len(edits) > 1 else str(error))
			if note:
				notes.append(note)
		updated = working.replace("\n", "\r\n") if is_crlf else working
		before, after = text.splitlines(), updated.splitlines()
		removed = max(0, len(before) - len(after))
		destructive = any(entry_edit["new"].strip() == "" for entry_edit in edits) or removed >= 20 or (len(before) >= 10 and removed * 2 > len(before))
		diff = "\n".join(list(difflib.unified_diff(before, after, "a", "b", lineterm="", n=1))[2:42])

		# include the content digest

		return {"destructive": destructive, "diff": diff, "notes": notes, "_path": path, "_updated": updated, "_digest": hashlib.sha256(bytes_raw).hexdigest()}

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
			raise PathError(f"{refusal}; change it yourself outside ADA")
		if os.path.islink(path) or not os.path.isfile(path) or binary_check(path):
			raise PathError(f"{self.workspace.path_relativize(path)} is not a regular text file; write replaces only those")

		# the model must know what it replaces

		if path not in self._paths_read:
			raise PathError(f"{self.workspace.path_relativize(path)} exists; read it before replacing it, or use edit")

		# open without following links

		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			bytes_raw = handle.read()
		before, after = bytes_raw.decode("utf-8", "replace").splitlines(), content.splitlines()
		removed = max(0, len(before) - len(after))
		destructive = content.strip() == "" or removed >= 20 or (len(before) >= 10 and removed * 2 > len(before))
		diff = "\n".join(list(difflib.unified_diff(before, after, "a", "b", lineterm="", n=1))[2:42])
		return {"destructive": destructive, "diff": diff, "_path": path, "_digest": hashlib.sha256(bytes_raw).hexdigest()}

	@staticmethod
	def _plan_key(arguments: dict) -> str:

		# use to key an approved plan

		# key on sorted arguments

		return json.dumps(arguments, sort_keys=True, default=str)

	def tool_edit(self, arguments: dict) -> str:

		# use to apply an approved edit

		# reuse the approved plan

		plan = self._plans_pending.pop(self._plan_key(arguments), None) or self._edit_plan(arguments)

		# drop stale plans

		self._plans_pending = {}
		path = plan["_path"]

		# refuse protected paths

		refusal = self.workspace.change_check(path)
		if refusal:

			# report the refusal

			return f"error: {refusal}; change it yourself outside ADA"

		# reread the current file

		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			bytes_raw = handle.read()

			# keep the file mode

			mode = os.fstat(handle.fileno()).st_mode & 0o7777

		# compare against approved digest

		if hashlib.sha256(bytes_raw).hexdigest() != plan["_digest"]:

			# report the stale plan

			return f"error: {self.workspace.path_relativize(path)} changed while waiting for approval; read it again"

		# replace the file atomically

		_file_replace(self.workspace.root, path, plan["_updated"].encode("utf-8"), mode)
		added = sum(1 for diff_line in plan["diff"].splitlines() if diff_line.startswith("+") and not diff_line.startswith("+++"))
		dropped = sum(1 for diff_line in plan["diff"].splitlines() if diff_line.startswith("-") and not diff_line.startswith("---"))

		# say when indentation was adjusted

		notes = "".join(f" ({note})" for note in dict.fromkeys(plan.get("notes") or []))
		return f"edited {self.workspace.path_relativize(path)}: +{added} -{dropped} lines{notes}\n{plan['diff']}"

	# -- write --------------------------------------------------------------

	def tool_write(self, arguments: dict) -> str:

		# use to create a new file

		content = arguments.get("content")
		if not isinstance(content, str):
			return "error: content must be a string"
		if len(content.encode("utf-8")) > 1_000_000:
			return "error: content over 1 MB"
		path = self.workspace.path_resolve(arguments.get("path"), must_exist=False)

		# refuse protected paths

		refusal = self.workspace.change_check(path)
		if refusal:

			# report the refusal

			return f"error: {refusal}; change it yourself outside ADA"
		if os.path.lexists(path):
			return self._file_overwrite(arguments, path, content)
		parent = os.path.dirname(path)
		if not Workspace.inside_check(os.path.realpath(parent), self.workspace.root):
			return "error: path escapes workspace"
		os.makedirs(parent, exist_ok=True)
		if not Workspace.inside_check(os.path.realpath(parent), self.workspace.root):
			return "error: path escapes workspace"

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

				return f"error: {self.workspace.path_relativize(path)} appeared concurrently; not overwritten"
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
		return f"created {self.workspace.path_relativize(path)} ({len(content.splitlines())} lines)"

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
			return f"error: {self.workspace.path_relativize(path)} changed while waiting for approval; read it again"
		_file_replace(self.workspace.root, path, content.encode("utf-8"), mode)
		added = sum(1 for diff_line in plan["diff"].splitlines() if diff_line.startswith("+") and not diff_line.startswith("+++"))
		dropped = sum(1 for diff_line in plan["diff"].splitlines() if diff_line.startswith("-") and not diff_line.startswith("---"))
		return f"replaced {self.workspace.path_relativize(path)}: +{added} -{dropped} lines ({len(content.splitlines())} lines now)"

	# -- trash --------------------------------------------------------------

	def tool_trash(self, arguments: dict) -> str:

		# use to move files to the trash

		paths = arguments.get("paths")
		if isinstance(paths, str):
			paths = [paths]
		if not (isinstance(paths, list) and paths and all(isinstance(path_item, str) for path_item in paths)):
			return "error: paths must be a non-empty list of strings"
		list_targets = []
		for path_item in paths:
			path_real = self.workspace.path_resolve(path_item)
			if path_real == self.workspace.root:
				return "error: the workspace itself cannot be trashed"

			# refuse protected paths

			refusal = self.workspace.change_check(path_item)
			if refusal:

				# report the refusal

				return f"error: {refusal}; change it yourself outside ADA"

			# trash links, not their targets

			path_lexical = os.path.normpath(path_item if os.path.isabs(path_item) else os.path.join(self.workspace.root, path_item))
			list_targets.append(path_lexical if os.path.islink(path_lexical) else path_real)
		try:
			result = subprocess.run(["gio", "trash", "--"] + list_targets, capture_output=True, text=True, timeout=60)
		except FileNotFoundError:
			return "error: gio is not installed, so nothing can be trashed; ask the user to remove the files"
		if result.returncode != 0:
			return "error: trash failed: " + (result.stderr or result.stdout).strip()[:300]
		return "trashed " + ", ".join(self.workspace.path_relativize(target) for target in list_targets)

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
			return "error: workspace is not a git repository"
		operation = arguments.get("operation")
		paths_specified = []
		if arguments.get("path"):
			paths_specified = [self.workspace.path_relativize(self.workspace.path_resolve(arguments["path"]))]
		if operation == "status":
			argv = ["status", "--short", "--branch", "--untracked-files=normal", "--"] + (paths_specified or ["."]) + self._excludes_build()
		elif operation == "diff":
			argv = ["diff", "--no-ext-diff", "--no-textconv", "--no-color"] + (["--staged"] if _boolean_parse(arguments.get("staged")) else []) + ["--"] + (paths_specified or ["."]) + self._excludes_build()
		elif operation == "log":
			argv = ["log", "--oneline", "--no-color", "--decorate=no", f"-n{_integer_clamp(arguments.get('count'), 10, 1, 50)}", "--"] + paths_specified
		elif operation == "commit":
			message = arguments.get("message")
			if not isinstance(message, str) or not message.strip():
				return "error: commit needs a message"
			paths = arguments.get("paths") or []
			if not isinstance(paths, list) or not all(isinstance(path_item, str) for path_item in paths):
				return "error: paths must be a list of strings"
			paths_relative = [self.workspace.path_relativize(self.workspace.path_resolve(path_item)) for path_item in paths]
			if paths_relative:
				added = self._git_run(["add", "--"] + paths_relative)
				if added["returncode"] != 0:
					return "error: git add failed: " + added["output"][:300]
			result = self._git_run(["commit", "-m", message], self._identity_load())
			return _run_format("git commit", result)
		else:
			return f"error: unsupported git operation {operation}"
		return _run_format("git " + operation, self._git_run(argv), show_exit=False)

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

	def tool_shell(self, arguments: dict) -> str:

		# use to run a sandboxed command

		argv = arguments.get("argv")
		if not (isinstance(argv, list) and argv and all(isinstance(argument, str) for argument in argv)):
			return "error: argv must be a non-empty list of strings"
		timeout = _integer_clamp(arguments.get("timeout"), self.configuration["shell_timeout"], 1, 600)

		# run in the sandbox

		result = sandboxed_run(self.workspace.root, argv, _boolean_parse(arguments.get("write")), timeout, self.configuration["shell_output_bytes"], self.configuration["sandbox_mask_limit"],
							**self._limits_build())
		return _run_format(" ".join(argv)[:80], result)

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
			return "error: memory is turned off in the settings"
		operation = arguments.get("operation")
		try:
			if operation == "list":
				topics = module_memory.topics_list(self.directory_memory)
				return "\n".join(f"{topic['name']} [{topic['kind'] or '?'}]: {topic['description']}" for topic in topics) or "(no topics yet)"
			if operation == "read":
				return module_memory.topic_read(self.directory_memory, arguments.get("name"))
			if operation == "save":
				return module_memory.topic_save(self.directory_memory, arguments.get("name"), arguments.get("description"), arguments.get("kind"),
												arguments.get("content"), arguments.get("keywords") or "")
			if operation == "forget":
				return module_memory.topic_forget(self.directory_memory, arguments.get("name"))
		except module_memory.MemoryTopicError as error:
			return f"error: {error}"
		return f"error: unsupported memory operation {operation}"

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
			return self._verify_internal_run("py_syntax") + "\n" + self._verify_internal_run("git_diff") + "\navailable: " + ", ".join(names)
		entry = self._verify_find(name)
		if entry is None:
			return f"error: unknown verify name {name!r}; available: {', '.join(names)}"
		if entry.get("internal"):
			return self._verify_internal_run(name)

		# run the check sandboxed

		result = sandboxed_run(self.workspace.root, entry["argv"], bool(entry.get("write")), max(self.configuration["shell_timeout"], 120),
							self.configuration["shell_output_bytes"], self.configuration["sandbox_mask_limit"], **self._limits_build())
		if result["error"]:
			return f"FAIL {name}: could not run: {result['error']}"
		is_passed = result["returncode"] == 0 and not result["timed_out"]
		status = "PASS" if is_passed else ("FAIL (timeout)" if result["timed_out"] else f"FAIL (exit {result['returncode']})")
		return f"{status} {name} in {result['duration']:.1f}s\n{_tail_keep(result['output'], 1500)}"

	def _verify_internal_run(self, name: str) -> str:

		# use to run a built in check

		if name == "git_diff":
			if not self.workspace.is_git:
				return "SKIP git_diff: not a git repository"
			result = self._git_run(["diff", "--stat", "--no-ext-diff", "--"] + ["."] + self._excludes_build())
			return "PASS git_diff (informational)\n" + (result["output"].strip() or "no unstaged changes")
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
			return f"FAIL py_syntax: {len(lines_invalid)} file(s)\n" + "\n".join(lines_invalid[:10])
		return f"PASS py_syntax ({count_checked} files parsed)"

	def _subdirectory_resolve(self, path) -> str:

		# use to resolve an optional subfolder

		if not path or path in (".", "./"):
			return ""
		path_real = self.workspace.path_resolve(path)
		return "" if path_real == self.workspace.root else self.workspace.path_relativize(path_real)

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

	# shift from the first line with text

	first = next(offset for offset, key in enumerate(keys_old) if key)
	shift = _indent_width(block[first]) - _indent_width(lines_old[first])
	is_tabs = any(line.startswith("\t") for line in block)
	lines_output = []
	for line in lines_new:
		if not line.strip():
			lines_output.append("")
			continue

		# the file's own indentation style

		width = max(0, _indent_width(line) + shift)
		indentation = "\t" * (width // 4) + " " * (width % 4) if is_tabs else " " * width
		lines_output.append(indentation + line.lstrip(" \t"))
	return "\n".join(lines_text[:index] + lines_output + lines_text[index + count_old:])

def _replacement_apply(text: str, text_old: str, text_new: str, is_replace_all: bool) -> tuple[str, str]:

	# use to apply one replacement

	count = text.count(text_old)
	if count == 1 or (is_replace_all and count > 1):
		return text.replace(text_old, text_new) if is_replace_all else text.replace(text_old, text_new, 1), ""
	if count > 1:
		raise PathError(f"old text matches {count} places; include more surrounding lines, or set replace_all to change them all")

	# tabs against spaces still apply

	updated = _indentation_match(text, text_old, text_new)
	if updated is not None:
		return updated, "matched ignoring whitespace, indentation kept as in the file"
	squeezed = re.sub(r"\s+", " ", text_old).strip()
	if squeezed and squeezed in re.sub(r"\s+", " ", text):
		raise PathError("old text not found; a match differing only in whitespace spans several places or breaks lines differently, copy exact lines from read")
	raise PathError("old text not found; read the file again and copy the exact lines")

def _size_format(size_bytes: int) -> str:

	# use to format a byte size

	for unit in ("B", "K", "M", "G"):
		if size_bytes < 1024 or unit == "G":
			return f"{size_bytes:.0f}{unit}" if unit == "B" else f"{size_bytes:.1f}{unit}"
		size_bytes /= 1024.0
	return str(size_bytes)

def _tail_keep(text: str, limit: int) -> str:

	# use to keep the last lines

	return text if len(text) <= limit else "[... earlier output omitted ...]\n" + text[-limit:]

def _run_format(label: str, result: dict, show_exit: bool = True) -> str:

	# use to format a process result

	if result.get("error"):
		return f"error: {result['error']}"
	notes = []
	if result["timed_out"]:
		notes.append("TIMED OUT and killed")
	if result["omitted"]:
		notes.append(f"{result['omitted']} bytes of output omitted")
	text_header = f"exit={result['returncode']} {result['duration']:.1f}s" if show_exit else ""
	if show_exit and notes:
		text_header += " [" + "; ".join(notes) + "]"
	elif notes:
		text_header = "[" + "; ".join(notes) + "]"
	body = result["output"].rstrip("\n")
	if not show_exit and result["returncode"] not in (0, None):
		text_header = f"exit={result['returncode']} " + text_header
	return (text_header + "\n" + body).strip() or "(no output)"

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
