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
from .filesystem import PROTECTED_DIRS, PROTECTED_NAMES, PathError, Workspace, glob_match, binary_check, directory_open, file_open, git_environment_create
from .permissions import argv_destructive
from .sandbox import bounded_run, sandboxed_run

# stable schemas for prompt cache

def _schema_function(name, desc, props, req=()):

	# use to describe one tool

	return {"type": "function", "function": {"name": name, "description": desc,
			"parameters": {"type": "object", "properties": props, "required": list(req)}}}

_S, _I, _B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
TOOLS = [
	_schema_function("project", "Languages, build files, ranked entry points, verify names.", {}),
	_schema_function("list", "List a directory.", {"path": _S, "depth": _I, "limit": _I}),
	_schema_function("glob", "Find files by glob (**/*.cpp).", {"pattern": _S, "path": _S, "limit": _I, "all": _B}, ["pattern"]),
	_schema_function("grep", "Regex search: path:line:text.", {"pattern": _S, "path": _S, "include": _S, "limit": _I, "ignore_case": _B, "fixed": _B, "all": _B}, ["pattern"]),
	_schema_function("read", "Read numbered lines.", {"path": _S, "start": _I, "lines": _I}, ["path"]),
	_schema_function("edit", "Replace one exact occurrence.", {"path": _S, "old": _S, "new": _S}, ["path", "old", "new"]),
	_schema_function("write", "Create a new file.", {"path": _S, "content": _S}, ["path", "content"]),
	_schema_function("trash", "Move paths to the trash; the only removal.", {"paths": {"type": "array", "items": _S}}, ["paths"]),
	_schema_function("git", "Git status/diff/log/commit.", {"op": {"type": "string", "enum": ["status", "diff", "log", "commit"]}, "path": _S, "n": _I, "staged": _B, "message": _S, "paths": {"type": "array", "items": _S}}, ["op"]),
	_schema_function("shell", "Run argv in sandbox (no network).", {"argv": {"type": "array", "items": _S}, "write": _B, "timeout": _I}, ["argv"]),
	_schema_function("verify", "Run a named check; no name = built-ins.", {"name": _S}),
	_schema_function("memory", "User's saved rules: list, read, save, forget.",
					 {"op": {"type": "string", "enum": ["list", "read", "save", "forget"]}, "name": _S, "description": _S,
					  "kind": {"type": "string", "enum": ["user", "feedback", "project", "reference"]}, "keywords": _S, "content": _S}, ["op"]),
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

		# use to set up the tools - memory stays off without its directory

		self.workspace, self.configuration, self.directory_data = workspace, configuration, directory_data
		self.directory_memory = directory_memory if configuration.get("memory") else None
		self._identity = None

		# approved edit plans

		self._plans_pending: dict[str, dict] = {}

	def _limits_build(self) -> dict:

		# use to gather sandbox limits

		# return paths and caps

		return {"paths_readonly": self.workspace.protected_inside_list(), "memory_mb": int(self.configuration.get("sandbox_memory_mb") or 0),
				"processes": int(self.configuration.get("sandbox_processes") or 0)}

	# -- dispatch -----------------------------------------------------------

	def call_preflight(self, name: str, arguments: dict) -> dict:

		# use to classify a call before running

		out = {"policy_tool": name, "policy_args": arguments, "destructive": False, "summary": name, "diff": ""}
		try:
			if name in ("read", "list", "glob", "grep"):
				out["summary"] = f"{name} {arguments.get('path') or arguments.get('pattern') or '.'}"

				# hard links ask first

				if name == "read":

					# resolve the read path

					path_read = self.workspace.path_resolve(arguments.get("path"))

					# flag linked files

					if os.path.isfile(path_read) and os.stat(path_read).st_nlink > 1:

						# ask before reading

						out["caution"] = "the file is linked elsewhere and may expose another file"
			elif name == "edit":
				out["summary"] = f"edit {arguments.get('path')}"

				# plan the edit

				plan = self._edit_plan(arguments, preview=True)

				# share only public fields

				out.update({key: value for key, value in plan.items() if not key.startswith("_")})

				# remember the plan

				self._plans_pending = {self._plan_key(arguments): plan}
			elif name == "write":
				out["summary"] = f"write {arguments.get('path')} ({len(arguments.get('content') or '')} chars)"
			elif name == "trash":
				paths = arguments.get("paths")
				out["summary"] = "trash " + (" ".join(map(str, paths))[:200] if isinstance(paths, list) else "?")
			elif name == "git":
				out["summary"] = f"git {arguments.get('op')}" + (f" {arguments['message'][:50]!r}" if arguments.get("message") else "")
			elif name == "shell":
				out["summary"] = ("shell[write] " if _boolean_parse(arguments.get("write")) else "shell ") + " ".join(map(str, arguments.get("argv") or []))[:200]
				out["policy_args"] = {"argv": arguments.get("argv"), "write": _boolean_parse(arguments.get("write"))}

				# check for discarding commands

				reason_destructive = argv_destructive(arguments.get("argv"))

				# flag destructive commands

				if reason_destructive:
					out["destructive"], out["destructive_reason"] = True, reason_destructive
			elif name == "memory":
				out["summary"] = f"memory {arguments.get('op')} {arguments.get('name') or ''}".strip()
				out["policy_args"] = {"op": arguments.get("op")}
				if arguments.get("op") == "save" and self.directory_memory:
					out["diff"] = self._memory_diff(arguments)
			elif name == "verify":
				entry = self._verify_find(arguments.get("name"))
				if entry is None or entry.get("internal"):
					out["policy_args"] = {"internal": True}
					out["summary"] = f"verify {arguments.get('name') or '(built-in)'}"
				else:
					out["policy_args"] = {"argv": entry["argv"], "write": bool(entry.get("write"))}
					out["summary"] = ("verify[write] " if entry.get("write") else "verify ") + " ".join(entry["argv"])

		# preflight never crashes the loop

		except Exception as error:
			out["summary"] += f" (preflight error: {error})"
		return out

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

		return module_project.summary_render(module_project.project_identify(self.workspace, self.directory_data))

	# -- list ---------------------------------------------------------------

	def tool_list(self, arguments: dict) -> str:

		# use to list a directory

		path = self.workspace.path_resolve(arguments.get("path") or ".")
		if not os.path.isdir(path):
			return f"error: not a directory: {arguments.get('path')}"
		depth, limit = _integer_clamp(arguments.get("depth"), 1, 1, 4), _integer_clamp(arguments.get("limit"), 100, 1, 500)
		lines, count, queue = [], 0, [(path, 0)]
		more = False
		while queue and not more:
			current, level = queue.pop(0)
			try:
				with os.scandir(current) as iterator:
					entries = sorted(iterator, key=lambda directory_entry: (not directory_entry.is_dir(follow_symlinks=False), directory_entry.name))
			except OSError as error:
				lines.append(f"{self.workspace.path_relativize(current)}/ [unreadable: {error.strerror}]")
				continue
			for entry in entries:
				path_relative = self.workspace.path_relativize(os.path.join(current, entry.name))
				from .filesystem import protected_check
				if protected_check(path_relative):
					continue
				if count >= limit:
					more = True
					break
				count += 1
				is_dir = entry.is_dir(follow_symlinks=False)
				hidden = self.workspace.ignore.hidden_check(path_relative, is_dir)
				if entry.is_symlink():
					lines.append(f"{path_relative}@ -> link")
				elif is_dir:
					lines.append(f"{path_relative}/" + ("  [ignored]" if hidden else ""))
					if level + 1 < depth and not hidden:
						queue.append((os.path.join(current, entry.name), level + 1))
				else:
					try:
						size = entry.stat(follow_symlinks=False).st_size
					except OSError:
						size = 0
					lines.append(f"{path_relative}  {_size_format(size)}" + ("  [ignored]" if hidden else ""))
		if more:
			lines.append(f"[limit {limit} reached; narrow path or raise limit]")
		return "\n".join(lines) or "(empty)"

	# -- glob ---------------------------------------------------------------

	def tool_glob(self, arguments: dict) -> str:

		# use to find files by glob

		pattern = arguments.get("pattern")
		if not isinstance(pattern, str) or not pattern:
			return "error: pattern required"
		limit = _integer_clamp(arguments.get("limit"), 100, 1, 500)
		sub = self._subdirectory_resolve(arguments.get("path"))
		deadline = time.monotonic() + self.configuration["search_timeout"]
		hits, hidden, scanned = [], 0, 0
		for path_relative, is_hidden in self.workspace.files_iterate(sub, _boolean_parse(arguments.get("all")), deadline):
			scanned += 1
			if is_hidden:
				hidden += 1
				continue
			if glob_match(pattern, path_relative[len(sub) + 1:] if sub and path_relative.startswith(sub + "/") else path_relative):
				hits.append(path_relative)
				if len(hits) >= limit:
					break
		out = hits or ["(no matches)"]
		notes = []
		if len(hits) >= limit:
			notes.append(f"limit {limit} reached")
		if time.monotonic() > deadline:
			notes.append("time limit reached; results incomplete")
		if hidden:
			notes.append(f"{hidden} paths hidden by ignore rules (all=true to include)")
		return "\n".join(out + ([f"[{'; '.join(notes)}]"] if notes else []))

	# -- grep ---------------------------------------------------------------

	def tool_grep(self, arguments: dict) -> str:

		# use to search file contents

		pattern = arguments.get("pattern")
		if not isinstance(pattern, str) or not pattern:
			return "error: pattern required"
		flags = re.I if _boolean_parse(arguments.get("ignore_case")) else 0
		try:
			rx = re.compile(re.escape(pattern) if _boolean_parse(arguments.get("fixed")) else pattern, flags)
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
		results, files_hit, scanned, hidden, truncated = [], 0, 0, 0, False
		for path_relative, is_hidden in candidates:
			if is_hidden:
				hidden += 1
				continue
			if include and not glob_match(include, path_relative):
				continue
			if time.monotonic() > deadline:
				truncated = True
				break
			full = os.path.join(self.workspace.root, path_relative)
			try:
				if os.path.getsize(full) > 2_000_000 or binary_check(full):
					continue
				scanned += 1
				per_file = 0
				with open(full, encoding="utf-8", errors="replace") as handle:
					for lineno, line in enumerate(handle, 1):
						if rx.search(line):
							if per_file == 0:
								files_hit += 1
							per_file += 1
							results.append(f"{path_relative}:{lineno}: {line.strip()[:200]}")
							if per_file >= 10 or len(results) >= limit:
								break
			except OSError:
				continue
			if len(results) >= limit:
				truncated = True
				break
		head = f"{len(results)} matches in {files_hit} files (scanned {scanned})"
		notes = []
		if truncated:
			notes.append("limit/time reached; narrow path or include")
		if hidden:
			notes.append(f"{hidden} paths hidden by ignore rules (all=true to include)")
		return "\n".join([head] + results + ([f"[{'; '.join(notes)}]"] if notes else []))

	# -- read ---------------------------------------------------------------

	def tool_read(self, arguments: dict) -> str:

		# use to read a file range

		path = self.workspace.path_resolve(arguments.get("path"))
		if not os.path.isfile(path):
			return f"error: not a regular file: {arguments.get('path')}"
		size = os.path.getsize(path)
		if binary_check(path):
			return f"error: binary file not read ({_size_format(size)})"
		if size > 50_000_000:
			return f"error: file too large ({_size_format(size)}); use grep"
		start, count = _integer_clamp(arguments.get("start"), 1, 1, 10**9), _integer_clamp(arguments.get("lines"), 200, 1, 400)
		out, total = [], 0

		# open without following links

		with os.fdopen(file_open(self.workspace.root, path), encoding="utf-8", errors="replace") as handle:
			for total, line in enumerate(handle, 1):
				if start <= total < start + count:
					text = line.rstrip("\r\n")
					out.append(f"{total}\t{text[:500]}" + ("…[line cut]" if len(text) > 500 else ""))
		if total == 0:
			return "(empty file)"
		if start > total:
			return f"error: start {start} beyond end ({total} lines)"
		last = min(total, start + count - 1)
		footer = f"[lines {start}-{last} of {total}]" + (f" more: start={last + 1}" if last < total else "")
		return "\n".join(out + [footer])

	# -- edit ---------------------------------------------------------------

	def _edit_plan(self, arguments: dict, preview: bool = False) -> dict:

		# use to plan an exact replacement

		path = self.workspace.path_resolve(arguments.get("path"))
		old, new = arguments.get("old"), arguments.get("new")
		if not (isinstance(old, str) and isinstance(new, str)) or old == "":
			raise PathError("old and new must be strings; old must be non-empty")
		if not os.path.isfile(path) or binary_check(path):
			raise PathError("not an editable text file")

		# open without following links

		with os.fdopen(file_open(self.workspace.root, path), "rb") as handle:
			raw = handle.read()

		# decode errors become results

		text = raw.decode("utf-8")
		crlf = "\r\n" in text
		if crlf and "\r" not in old:
			old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
		count = text.count(old)
		if count != 1:
			hint = ""
			if count == 0:
				squeezed = re.sub(r"\s+", " ", old).strip()
				if squeezed and squeezed in re.sub(r"\s+", " ", text):
					hint = " (a match exists that differs only in whitespace; copy exact text from read)"
				raise PathError(f"old text not found{hint}")
			raise PathError(f"old text matches {count} places; include more surrounding lines")
		updated = text.replace(old, new, 1)
		before, after = text.splitlines(), updated.splitlines()
		removed = max(0, len(old.splitlines()) - len(new.splitlines()))
		destructive = new.strip() == "" or removed >= 20 or (len(before) >= 10 and removed * 2 > len(before))
		diff = "\n".join(list(difflib.unified_diff(before, after, "a", "b", lineterm="", n=1))[2:42])

		# include the content digest

		return {"destructive": destructive, "diff": diff, "_path": path, "_updated": updated, "_digest": hashlib.sha256(raw).hexdigest()}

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
			raw = handle.read()

			# keep the file mode

			mode = os.fstat(handle.fileno()).st_mode & 0o7777

		# compare against approved digest

		if hashlib.sha256(raw).hexdigest() != plan["_digest"]:

			# report the stale plan

			return f"error: {self.workspace.path_relativize(path)} changed while waiting for approval; read it again"

		# replace the file atomically

		_file_replace(self.workspace.root, path, plan["_updated"].encode("utf-8"), mode)
		added = sum(1 for diff_line in plan["diff"].splitlines() if diff_line.startswith("+") and not diff_line.startswith("+++"))
		dropped = sum(1 for diff_line in plan["diff"].splitlines() if diff_line.startswith("-") and not diff_line.startswith("---"))
		return f"edited {self.workspace.path_relativize(path)}: +{added} -{dropped} lines\n{plan['diff']}"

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
			return f"error: {self.workspace.path_relativize(path)} exists; use edit (write never overwrites)"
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
		return f"created {self.workspace.path_relativize(path)} ({len(content.splitlines())} lines)"

	# -- trash --------------------------------------------------------------

	def tool_trash(self, arguments: dict) -> str:

		# use to move files to the trash - recoverable, never a permanent deletion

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

			# a link goes to the trash itself, not what it points to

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

	def _git_run(self, argv: list[str], env_extra: dict | None = None) -> dict:

		# use to run git with safe settings

		env = git_environment_create()
		env.update(env_extra or {})
		base = ["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
				"-c", "core.pager=cat", "-c", "protocol.allow=never", "-c", "diff.external="]
		return bounded_run(base + argv, self.workspace.root, env, 30, self.configuration["tool_chars"] * 4)

	def _excludes_build(self) -> list[str]:

		# use to exclude protected paths

		excludes = [f":(exclude,glob)**/{pattern}" for pattern in PROTECTED_NAMES] + [f":(exclude)**/{directory_name}" for directory_name in sorted(PROTECTED_DIRS - {".git"})]
		return excludes

	def tool_git(self, arguments: dict) -> str:

		# use to run a git operation

		if not self.workspace.is_git:
			return "error: workspace is not a git repository"
		operation = arguments.get("op")
		spec = []
		if arguments.get("path"):
			spec = [self.workspace.path_relativize(self.workspace.path_resolve(arguments["path"]))]
		if operation == "status":
			argv = ["status", "--short", "--branch", "--untracked-files=normal", "--"] + (spec or ["."]) + self._excludes_build()
		elif operation == "diff":
			argv = ["diff", "--no-ext-diff", "--no-textconv", "--no-color"] + (["--staged"] if _boolean_parse(arguments.get("staged")) else []) + ["--"] + (spec or ["."]) + self._excludes_build()
		elif operation == "log":
			argv = ["log", "--oneline", "--no-color", "--decorate=no", f"-n{_integer_clamp(arguments.get('n'), 10, 1, 50)}", "--"] + spec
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
			return f"error: unsupported git op {operation}"
		return _run_format("git " + operation, self._git_run(argv), show_exit=False)

	def _identity_load(self) -> dict:

		# use to read the git identity

		if self._identity is None:
			ident = {}
			for key, variable in (("user.name", "NAME"), ("user.email", "EMAIL")):
				got = subprocess.run(["git", "config", "--global", key], capture_output=True, text=True)
				if got.returncode == 0 and got.stdout.strip():
					ident[f"GIT_AUTHOR_{variable}"] = ident[f"GIT_COMMITTER_{variable}"] = got.stdout.strip()
			self._identity = ident
		return self._identity

	# -- shell --------------------------------------------------------------

	def tool_shell(self, arguments: dict) -> str:

		# use to run a sandboxed command

		argv = arguments.get("argv")
		if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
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
		except module_memory.MemoryError_:
			before = ""
		after = module_memory.topic_format(str(name), " ".join(str(arguments.get("description") or "").split()), str(arguments.get("kind") or ""),
										   " ".join(str(arguments.get("keywords") or "").split()), str(arguments.get("content") or ""))
		return "\n".join(list(difflib.unified_diff(before.splitlines(), after.splitlines(), "a", "b", lineterm="", n=1))[2:42])

	def tool_memory(self, arguments: dict) -> str:

		# use to list, read, save or forget a memory topic

		if not self.directory_memory:
			return "error: memory is turned off in the settings"
		operation = arguments.get("op")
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
		except module_memory.MemoryError_ as error:
			return f"error: {error}"
		return f"error: unsupported memory op {operation}"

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
		entry = self.configuration.get("verify", {}).get(name) or self.BUILTIN_VERIFY.get(name)
		return entry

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
		ok = result["returncode"] == 0 and not result["timed_out"]
		status = "PASS" if ok else ("FAIL (timeout)" if result["timed_out"] else f"FAIL (exit {result['returncode']})")
		return f"{status} {name} in {result['duration']:.1f}s\n{_tail_keep(result['output'], 1500)}"

	def _verify_internal_run(self, name: str) -> str:

		# use to run a built in check

		if name == "git_diff":
			if not self.workspace.is_git:
				return "SKIP git_diff: not a git repository"
			result = self._git_run(["diff", "--stat", "--no-ext-diff", "--"] + ["."] + self._excludes_build())
			return "PASS git_diff (informational)\n" + (result["output"].strip() or "no unstaged changes")
		bad, checked = [], 0
		for path_relative, hidden in self.workspace.files_iterate(deadline=time.monotonic() + 8):
			if hidden or not path_relative.endswith(".py") or module_project.path_classify(path_relative) in ("vendored", "generated"):
				continue
			path = os.path.join(self.workspace.root, path_relative)
			try:
				if os.path.getsize(path) > 2_000_000:
					continue
				with open(path, "rb") as handle:
					ast.parse(handle.read(), path_relative)
				checked += 1
			except SyntaxError as error:
				bad.append(f"{path_relative}:{error.lineno}: {error.msg}")
			except (OSError, ValueError):
				continue
		if bad:
			return f"FAIL py_syntax: {len(bad)} file(s)\n" + "\n".join(bad[:10])
		return f"PASS py_syntax ({checked} files parsed)"

	def _subdirectory_resolve(self, path) -> str:

		# use to resolve an optional subfolder

		if not path or path in (".", "./"):
			return ""
		real = self.workspace.path_resolve(path)
		return "" if real == self.workspace.root else self.workspace.path_relativize(real)

def _size_format(n: int) -> str:

	# use to format a byte size

	for unit in ("B", "K", "M", "G"):
		if n < 1024 or unit == "G":
			return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
		n /= 1024.0
	return str(n)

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
	head = f"exit={result['returncode']} {result['duration']:.1f}s" if show_exit else ""
	if show_exit and notes:
		head += " [" + "; ".join(notes) + "]"
	elif notes:
		head = "[" + "; ".join(notes) + "]"
	body = result["output"].rstrip("\n")
	if not show_exit and result["returncode"] not in (0, None):
		head = f"exit={result['returncode']} " + head
	return (head + "\n" + body).strip() or "(no output)"

def _file_replace(root: str, path: str, data: bytes, mode: int) -> None:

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
			handle.write(data)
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
