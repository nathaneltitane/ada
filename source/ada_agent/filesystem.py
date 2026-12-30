# workspace paths and ignore rules

from __future__ import annotations

import errno
import fnmatch
import os
import re
import subprocess
import time
from typing import Iterator
from .messages import ERROR_PATH_CHANGED, ERROR_PATH_ESCAPES, ERROR_PATH_INVALID, ERROR_PATH_NOT_DIRECTORY, ERROR_PATH_NOT_FOUND, ERROR_PATH_PROTECTED, ERROR_PATH_SUGGEST, ERROR_PATH_UNTRUSTED

DEFAULT_EXCLUDES = [".git/", "build/", "dist/", "node_modules/", "__pycache__/", ".venv/", "venv/", ".cache/"]

PROTECTED_NAMES = [
	".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "id_ecdsa*",
	".netrc", ".npmrc", ".pypirc", ".pgpass", "credentials", "credentials.*", "*.kdbx",
	".git-credentials", "git-credentials", "git-token", ".credentials.json", "secrets.*",
]
# limits for path suggestions

COUNT_SUGGESTIONS = 3

# a path starting with this names the user's home directory

PREFIX_HOME = "~"
COUNT_ENTRIES_SCANNED = 20000

PROTECTED_DIRECTORIES = {".git", ".ssh", ".gnupg", ".aws", ".kube", ".ada"}
PROTECTED_EXCEPTIONS = {".env.example", ".env.sample", ".env.template"}

# mounted drives: real disks from the mount table, labels from the label links

FILE_MOUNTS = "/proc/mounts"
ENVIRONMENT_MOUNTS = "ADA_MOUNTS_FILE"
DIRECTORY_LABELS = "/dev/disk/by-label"
PREFIX_DEVICE = "/dev/"
PREFIXES_DEVICE_SKIPPED = ("/dev/loop", "/dev/zram", "/dev/ram")
PREFIXES_MOUNT_SKIPPED = ("/boot", "/snap", "/var/snap")
PATTERN_MOUNT_ESCAPE = re.compile(r"\\([0-7]{3})")
PATTERN_LABEL_ESCAPE = re.compile(r"\\x([0-9a-fA-F]{2})")

# path outside the workspace

class PathError(Exception):
	pass

# workspace outside the trusted directories

class OutsideRootsError(PathError):
	def __init__(self, path: str):

		# use to keep the refused directory

		super().__init__(ERROR_PATH_UNTRUSTED.format(path))
		self.path = path

def protected_check(path_relative: str) -> bool:

	# use to check for a protected path

	parts = [name_part for name_part in path_relative.replace("\\", "/").split("/") if name_part not in ("", ".")]
	for part in parts[:-1]:
		if part in PROTECTED_DIRECTORIES:
			return True
	if not parts:
		return False
	name = parts[-1]
	if name in PROTECTED_DIRECTORIES:
		return True
	if name in PROTECTED_EXCEPTIONS:
		return False
	return any(fnmatch.fnmatch(name, pattern) for pattern in PROTECTED_NAMES)

def drives_list() -> list[tuple[str, str]]:

	# use to list mounted drives as (mount point, label), one per device

	try:
		with open(os.environ.get(ENVIRONMENT_MOUNTS) or FILE_MOUNTS, encoding="utf-8", errors="replace") as file_mounts:
			lines = file_mounts.read().splitlines()
	except OSError:
		return []
	labels = {}
	try:
		for name in os.listdir(DIRECTORY_LABELS):
			labels[os.path.realpath(os.path.join(DIRECTORY_LABELS, name))] = PATTERN_LABEL_ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), name)
	except OSError:
		pass
	drives, devices_seen = [], set()
	for line in lines:
		fields = line.split()
		if len(fields) < 2 or not fields[0].startswith(PREFIX_DEVICE) or fields[0].startswith(PREFIXES_DEVICE_SKIPPED):
			continue
		mount = PATTERN_MOUNT_ESCAPE.sub(lambda match: chr(int(match.group(1), 8)), fields[1])
		if any(mount == prefix or mount.startswith(prefix + "/") for prefix in PREFIXES_MOUNT_SKIPPED) or fields[0] in devices_seen:
			continue
		devices_seen.add(fields[0])
		drives.append((mount, labels.get(os.path.realpath(fields[0]), "")))
	return drives


def _pattern_convert(pattern: str) -> re.Pattern:

	# use to convert a glob to regex

	text_regex, index = "", 0
	while index < len(pattern):
		character = pattern[index]
		if character == "*":
			if pattern[index:index + 3] == "**/":
				text_regex += "(?:.*/)?"
				index += 3
				continue
			if pattern[index:index + 2] == "**":
				text_regex += ".*"
				index += 2
				continue
			text_regex += "[^/]*"
		elif character == "?":
			text_regex += "[^/]"

		# a backslash keeps the next character literal

		elif character == "\\" and index + 1 < len(pattern):
			text_regex += re.escape(pattern[index + 1])
			index += 1
		elif character == "[":
			index_end = pattern.find("]", index + 1)
			if index_end == -1:
				text_regex += re.escape(character)
			else:

				# gitignore negates sets with !

				text_set = pattern[index + 1:index_end]
				if text_set.startswith("!"):
					text_set = "^" + text_set[1:]
				text_regex += "[" + text_set + "]"
				index = index_end
		else:
			text_regex += re.escape(character)
		index += 1
	return re.compile("^" + text_regex + "$")

def glob_match(pattern: str, path_relative: str) -> bool:

	# use to match a path against a glob

	if "/" not in pattern:
		return fnmatch.fnmatch(os.path.basename(path_relative), pattern)
	# drop a leading ./ or / only

	pattern = pattern[2:] if pattern.startswith("./") else pattern.lstrip("/")
	return bool(_pattern_convert(pattern).match(path_relative))

# one ignore pattern

class IgnoreRule:

	def __init__(self, pattern: str, base: str = ""):

		# use to parse one pattern line

		# negation and directory only marks

		self.is_negated = pattern.startswith("!")
		pattern = pattern[1:] if self.is_negated else pattern

		# escaped leading marks stay literal

		if pattern.startswith(("\\!", "\\#")):
			pattern = pattern[1:]
		self.is_directory_only = pattern.endswith("/")
		pattern = pattern.rstrip("/")

		# a slash before the end anchors the pattern

		self.is_anchored = "/" in pattern
		self.pattern = pattern.lstrip("/")
		self.base = base.strip("/")
		self.regex = _pattern_convert(self.pattern)

	def match_check(self, path_relative: str, is_directory: bool) -> bool:

		# use to test one path

		# directory patterns skip files

		if self.is_directory_only and not is_directory:
			return False

		# nested rules apply below their directory

		if self.base:
			if not path_relative.startswith(self.base + "/"):
				return False
			path_relative = path_relative[len(self.base) + 1:]

		# anchored patterns match the whole path

		if self.is_anchored:
			return bool(self.regex.match(path_relative))

		# plain patterns match the last name

		return bool(self.regex.match(path_relative.rsplit("/", 1)[-1]))

def ignore_lines_parse(lines: list[str], base: str = "") -> list[IgnoreRule]:

	# use to turn lines into rules

	rules = []
	for line_raw in lines:

		# trailing spaces are dropped unless escaped

		line = line_raw.rstrip("\n").rstrip("\r")
		if not line.endswith("\\ "):
			line = line.rstrip()
		line = line.lstrip()

		# skip blanks and comments

		if not line or line.startswith("#") or line in ("!", "/", "!/"):
			continue
		rules.append(IgnoreRule(line, base))
	return rules

# ignore patterns like gitignore

class IgnoreRules:

	def __init__(self, patterns: list[str]):

		# use to parse ignore patterns

		# later rules win over earlier ones

		self.rules: list[IgnoreRule] = ignore_lines_parse(patterns)

		# directory verdicts by path

		self._directories_seen: dict[str, bool] = {}

	def _rules_evaluate(self, path_relative: str, is_directory: bool, rules: list[IgnoreRule]) -> bool:

		# use to apply the last matching rule

		is_hidden = False
		for rule in rules:
			if rule.is_negated == is_hidden and rule.match_check(path_relative, is_directory):
				is_hidden = not rule.is_negated
		return is_hidden

	def hidden_check(self, path_relative: str, is_directory: bool = False, rules_git: list[IgnoreRule] | None = None) -> bool:

		# use to check if a path is ignored

		# gitignore first so ada settings win

		rules_nested = list(rules_git or [])
		rules = rules_nested + self.rules
		parts = [name_part for name_part in path_relative.split("/") if name_part]

		# an ignored directory hides everything inside

		for index_part in range(1, len(parts)):
			path_directory = "/".join(parts[:index_part])
			is_hidden = self._directories_seen.get(path_directory) if not rules_nested else None
			if is_hidden is None:
				is_hidden = self._rules_evaluate(path_directory, True, rules)

				# remember verdicts without nested rules

				if not rules_nested:
					self._directories_seen[path_directory] = is_hidden
			if is_hidden:
				return True

		# the path itself last

		return self._rules_evaluate("/".join(parts), is_directory, rules)

def ignore_load(directory_configuration: str, patterns_extra: list[str]) -> IgnoreRules:

	# use to collect the ignore patterns

	patterns = list(DEFAULT_EXCLUDES)
	path = os.path.join(directory_configuration, "ignore")
	if os.path.exists(path):

		# ignore file replaces defaults

		try:
			with open(path, encoding="utf-8") as handle:
				patterns = handle.read().splitlines()
		except OSError:
			pass
	patterns += list(patterns_extra)
	return IgnoreRules(patterns)

# workspace root and paths

class Workspace:
	def __init__(self, root: str, allowed_roots: list[str], directory_ignore: str, patterns_ignore_extra: list[str] | None = None,
				 paths_protected: list[str] | None = None):

		# use to open a workspace inside the roots

		path_real = os.path.realpath(os.path.expanduser(root))
		if not os.path.isdir(path_real):
			raise PathError(ERROR_PATH_NOT_DIRECTORY.format(root))
		if not any(self.inside_check(path_real, root_allowed) for root_allowed in allowed_roots):
			raise OutsideRootsError(path_real)
		self.root = path_real
		self.is_git = self._git_detect()
		self.ignore = ignore_load(directory_ignore, patterns_ignore_extra or [])

		# gitignore rules by directory

		self._gitignore_cache: dict[str, tuple[int, list[IgnoreRule]]] = {}

		# store protected paths

		self.paths_protected = list(paths_protected or [])

	def _gitignore_rules(self, directory_relative: str) -> list[IgnoreRule]:

		# use to read one directory's gitignore

		path_file = os.path.join(self.root, directory_relative, ".gitignore") if directory_relative else os.path.join(self.root, ".gitignore")

		# missing or linked files give nothing

		try:
			metadata = os.lstat(path_file)
		except OSError:
			self._gitignore_cache.pop(directory_relative, None)
			return []
		if not os.path.isfile(path_file) or os.path.islink(path_file):
			return []

		# reuse rules until the file changes

		entry_cached = self._gitignore_cache.get(directory_relative)
		if entry_cached and entry_cached[0] == metadata.st_mtime_ns:
			return entry_cached[1]
		try:
			with open(path_file, encoding="utf-8", errors="replace") as handle:
				rules = ignore_lines_parse(handle.read().splitlines(), directory_relative)
		except OSError:
			rules = []
		self._gitignore_cache[directory_relative] = (metadata.st_mtime_ns, rules)
		return rules

	def ignore_check(self, path_relative: str, is_directory: bool = False) -> bool:

		# use to check ignore rules with gitignore files

		# gather gitignore files from the root down

		parts = [name_part for name_part in path_relative.split("/") if name_part]
		rules_git = []
		for index_part in range(len(parts)):
			rules_git += self._gitignore_rules("/".join(parts[:index_part]))
		return self.ignore.hidden_check(path_relative, is_directory, rules_git)

	@staticmethod
	def inside_check(path: str, root: str) -> bool:

		# use to check a path is inside

		return path == root or path.startswith(root.rstrip("/") + "/")

	def _git_detect(self) -> bool:

		# use to check for a git repository

		return os.path.exists(os.path.join(self.root, ".git"))

	def path_relativize(self, path_absolute: str) -> str:

		# use to make a path workspace relative

		return os.path.relpath(path_absolute, self.root).replace(os.sep, "/")

	def path_resolve(self, path: str, *, must_exist: bool = True, allow_protected: bool = False) -> str:

		# use to resolve a path inside the workspace

		if not isinstance(path, str) or not path or "\x00" in path:
			raise PathError(ERROR_PATH_INVALID)

		# a home directory path names the user's home, as in a shell

		if path.startswith(PREFIX_HOME):
			path = os.path.expanduser(path)
		candidate = path if os.path.isabs(path) else os.path.join(self.root, path)
		candidate = os.path.normpath(candidate)
		if os.path.lexists(candidate):
			path_real = os.path.realpath(candidate)
		else:
			if must_exist:
				raise PathError(self.missing_text(path))
			parent = os.path.realpath(os.path.dirname(candidate))
			path_real = os.path.join(parent, os.path.basename(candidate))
		if not self.inside_check(path_real, self.root):
			raise PathError(ERROR_PATH_ESCAPES.format(self.root, path))
		path_relative = self.path_relativize(path_real)
		if not allow_protected and protected_check(path_relative):
			raise PathError(ERROR_PATH_PROTECTED.format(path_relative))

		# refuse links to protected files

		lexical = self.path_relativize(candidate) if self.inside_check(candidate, self.root) else path_relative
		if not allow_protected and protected_check(lexical):
			raise PathError(ERROR_PATH_PROTECTED.format(lexical))
		return path_real

	def missing_text(self, path: str) -> str:

		# use to name a missing path with the files it may have meant

		suggestions = self.paths_suggest(path)
		if not suggestions:
			return ERROR_PATH_NOT_FOUND.format(path)
		return ERROR_PATH_SUGGEST.format(path, " or ".join(suggestions))

	def path_correct(self, path: str) -> str | None:

		# use to find the path with leading directories dropped, longest first

		text_path = str(path).replace("\\", "/")
		parts = [name_part for name_part in text_path.split("/") if name_part and name_part != "."]

		# an absolute path may just lose its leading slash

		for index_part in range(0 if text_path.startswith("/") else 1, len(parts)):
			path_joined = "/".join(parts[index_part:])

			# a hidden directory may lose its dot, /local/share for .local/share

			for path_relative in (path_joined, "." + path_joined) if not path_joined.startswith(".") else (path_joined,):
				path_candidate = os.path.join(self.root, path_relative)
				if os.path.lexists(path_candidate) and self.inside_check(os.path.realpath(path_candidate), self.root) and not protected_check(path_relative):
					return path_relative
		return None

	def paths_suggest(self, path: str) -> list[str]:

		# use to find existing paths close to a missing one

		parts = [name_part for name_part in path.replace("\\", "/").split("/") if name_part and name_part != "."]
		if not parts:
			return []

		# the same path with leading directories dropped

		path_corrected = self.path_correct(path)
		if path_corrected:
			return [path_corrected]

		# the same name elsewhere in the workspace

		name_wanted = parts[-1]
		if protected_check(name_wanted):
			return []
		suggestions = []
		count_entries = 0
		for directory_current, names_directory, names_file in os.walk(self.root):
			directory_relative = self.path_relativize(directory_current)
			directory_relative = "" if directory_relative == "." else directory_relative
			names_directory[:] = sorted(name_directory for name_directory in names_directory if not self.ignore_check(f"{directory_relative}/{name_directory}".lstrip("/"), True))
			count_entries += len(names_directory) + len(names_file)
			for name_entry in sorted(names_file) + names_directory:
				if name_entry == name_wanted:
					suggestions.append(f"{directory_relative}/{name_entry}".lstrip("/"))
			if len(suggestions) >= COUNT_SUGGESTIONS or count_entries > COUNT_ENTRIES_SCANNED:
				break
		return suggestions[:COUNT_SUGGESTIONS]

	def change_check(self, path: str) -> str | None:

		# use to refuse protected changes

		# normalise against the root

		path_lexical = os.path.normpath(path if os.path.isabs(path) else os.path.join(self.root, path))

		# check lexical and real forms

		for path_item in (path_lexical, os.path.realpath(path_lexical)):

			# visit each protected path

			for path_protected in self.paths_protected:

				# refuse paths inside protected

				if self.inside_check(path_item, path_protected):

					# report the refusal

					return ERROR_PATH_PROTECTED.format(path_item)

		# allow unprotected paths

		return None

	def protected_inside_list(self) -> list[str]:

		# use to list protected paths here

		# collect matching paths

		list_inside = []

		# visit each protected path

		for path_protected in self.paths_protected:

			# resolve the real path

			path_real = os.path.realpath(path_protected)

			# keep existing paths inside

			if self.inside_check(path_real, self.root) and path_real != self.root and os.path.exists(path_real) and path_real not in list_inside:
				list_inside.append(path_real)

		# return the matches

		return list_inside

	# -- enumeration --------------------------------------------------------

	def files_iterate(self, path_subdirectory: str = "", include_ignored: bool = False, deadline: float | None = None, *, skip_hidden_directories: bool = False) -> Iterator[tuple[str, bool]]:

		# use to list workspace files

		prefix = path_subdirectory.strip("/")
		if self.is_git:
			names = self._git_files_list(prefix)
			if names is not None:
				for path_relative in names:
					if deadline and time.monotonic() > deadline:
						return
					if prefix and not (path_relative == prefix or path_relative.startswith(prefix + "/")):
						continue
					if protected_check(path_relative):
						continue
					hidden = self.ignore.hidden_check(path_relative)
					if hidden and not include_ignored:
						yield path_relative, True
						continue
					yield path_relative, False
				return
		yield from self._tree_walk(prefix, include_ignored, deadline, skip_hidden_directories)

	def _git_files_list(self, prefix: str) -> list[str] | None:

		# use to list files known to git

		try:
			result_process = subprocess.run(
				["git", "-c", "core.fsmonitor=false", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
				+ (["--", prefix] if prefix else []),
				cwd=self.root, capture_output=True, timeout=20,
				env=git_environment_create(),
			)
		except (OSError, subprocess.SubprocessError):
			return None
		if result_process.returncode != 0:
			return None
		names = sorted({entry_name for entry_name in result_process.stdout.decode("utf-8", "replace").split("\x00") if entry_name})
		return [entry_name for entry_name in names if os.path.lexists(os.path.join(self.root, entry_name))]

	def _tree_walk(self, prefix: str, include_ignored: bool, deadline: float | None, skip_hidden_directories: bool) -> Iterator[tuple[str, bool]]:

		# use to walk the tree without git

		stack = [prefix]
		while stack:
			directory_relative = stack.pop()
			try:
				with os.scandir(os.path.join(self.root, directory_relative) if directory_relative else self.root) as iterator_entries:
					entries = sorted(iterator_entries, key=lambda directory_entry: directory_entry.name)
			except OSError:
				continue
			subdirectories = []
			for entry in entries:
				if deadline and time.monotonic() > deadline:
					return
				path_relative = f"{directory_relative}/{entry.name}" if directory_relative else entry.name
				if protected_check(path_relative):
					continue
				try:
					is_directory = entry.is_dir(follow_symlinks=False)
					is_regular = entry.is_file(follow_symlinks=False)
				except OSError:
					continue
				if entry.is_symlink():
					# skip links

					continue
				hidden = self.ignore_check(path_relative, is_directory)
				if is_directory:
					if (hidden and not include_ignored) or (skip_hidden_directories and entry.name.startswith(".")):
						continue
					subdirectories.append(path_relative)
				elif is_regular:
					if hidden and not include_ignored:
						yield path_relative, True
						continue
					yield path_relative, False
			stack.extend(reversed(subdirectories))

def directory_open(root: str, path_directory: str) -> int:

	# use to open directories safely

	# find path below root

	path_relative = os.path.relpath(path_directory, root)

	# root needs no steps

	if path_relative == ".":
		parts = []
	elif path_relative.startswith(".."):

		# refuse paths outside root

		raise PathError(ERROR_PATH_ESCAPES.format(root, path_directory))
	else:

		# split into directory names

		parts = path_relative.split(os.sep)

	# open the root directory

	descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
	try:

		# step into each directory

		for part in parts:

			# open child without links

			descriptor_next = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)

			# release the parent

			os.close(descriptor)

			# advance to the child

			descriptor = descriptor_next
	except OSError as error:

		# release on failure

		os.close(descriptor)

		# refuse a changed path

		raise PathError(ERROR_PATH_CHANGED.format(path_directory)) from error

	# return the held directory

	return descriptor

def file_open(root: str, path: str, flags: int = os.O_RDONLY, mode: int = 0o644) -> int:

	# use to open a file without following links

	# hold the parent open

	descriptor_directory = directory_open(root, os.path.dirname(path))
	try:

		# open without following links

		return os.open(os.path.basename(path), flags | os.O_NOFOLLOW, mode, dir_fd=descriptor_directory)
	except OSError as error:

		# detect a swapped link

		if error.errno == errno.ELOOP:

			# refuse a changed path

			raise PathError(ERROR_PATH_CHANGED.format(path)) from error

		# pass other errors on

		raise
	finally:
		os.close(descriptor_directory)

def git_environment_create() -> dict:

	# use to build a clean git environment

	environment = {variable_name: variable_value for variable_name, variable_value in os.environ.items() if variable_name in ("PATH", "LANG", "LC_ALL", "HOME")}
	environment.update({
		"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_OPTIONAL_LOCKS": "0",
		"GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat", "PAGER": "cat", "GIT_EXTERNAL_DIFF": "",
		"GIT_ASKPASS": "/bin/false",
	})
	return environment

def shebang_find(path: str) -> str:

	# use to name the interpreter a script's first line asks for, env and versions dropped

	try:
		with open(path, "rb") as handle:
			line_first = handle.readline(200)
	except OSError:
		return ""
	if not line_first.startswith(b"#!"):
		return ""
	words = line_first[2:].decode("utf-8", "replace").split()
	if words and os.path.basename(words[0]) == "env":
		words = [word for word in words[1:] if not word.startswith("-")]
	return os.path.basename(words[0]).rstrip("0123456789.") if words else ""

def binary_check(path: str) -> bool:

	# use to check for binary content

	try:
		with open(path, "rb") as handle:
			return b"\x00" in handle.read(4096)
	except OSError:
		return True
