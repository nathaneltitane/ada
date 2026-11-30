# workspace paths and ignore rules

from __future__ import annotations

import errno
import fnmatch
import os
import re
import subprocess
import time
from typing import Iterator

DEFAULT_EXCLUDES = [".git/", "build/", "dist/", "node_modules/", "__pycache__/", ".venv/", "venv/", ".cache/"]

PROTECTED_NAMES = [
	".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "id_ecdsa*",
	".netrc", ".npmrc", ".pypirc", ".pgpass", "credentials", "credentials.*", "*.kdbx",
	".git-credentials", "git-credentials", "git-token", ".credentials.json", "secrets.*",
]
PROTECTED_DIRECTORIES = {".git", ".ssh", ".gnupg", ".aws", ".kube", ".ada"}
PROTECTED_EXCEPTIONS = {".env.example", ".env.sample", ".env.template"}

# path outside the workspace

class PathError(Exception):
	pass

# workspace outside the trusted directories

class OutsideRootsError(PathError):
	def __init__(self, path: str):

		# use to keep the refused directory

		super().__init__(f"Directory not trusted: {path}. Start ADA there and answer yes, or add it to 'roots' in configuration.json.")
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
		elif character == "[":
			index_end = pattern.find("]", index + 1)
			if index_end == -1:
				text_regex += re.escape(character)
			else:
				text_regex += pattern[index:index_end + 1]
				index = index_end
		else:
			text_regex += re.escape(character)
		index += 1
	return re.compile("^" + text_regex + "$")

def glob_match(pattern: str, path_relative: str) -> bool:

	# use to match a path against a glob

	if "/" not in pattern:
		return fnmatch.fnmatch(os.path.basename(path_relative), pattern)
	return bool(_pattern_convert(pattern.lstrip("./")).match(path_relative))

# ignore patterns like gitignore

class IgnoreRules:

	def __init__(self, patterns: list[str]):

		# use to parse ignore patterns

		self.directories: set[str] = set()
		self.globs: list[str] = []
		for pattern_raw in patterns:
			pattern = pattern_raw.strip()
			if not pattern or pattern.startswith("#") or pattern.startswith("!"):
				continue
			if pattern.endswith("/"):
				self.directories.add(pattern.strip("/"))
			else:
				self.globs.append(pattern)

	def hidden_check(self, path_relative: str, is_directory: bool = False) -> bool:

		# use to check if a path is ignored

		parts = path_relative.split("/")
		parts_check = parts if is_directory else parts[:-1]
		if any(name_part in self.directories for name_part in parts_check):
			return True
		if not is_directory and any(glob_match(glob_pattern, path_relative) for glob_pattern in self.globs):
			return True
		if is_directory and any(glob_match(glob_pattern, path_relative) for glob_pattern in self.globs):
			return True
		return False

def ignore_load(directory_configuration: str, patterns_extra: list[str], workspace: str | None = None, use_gitignore: bool = False) -> IgnoreRules:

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
	if use_gitignore and workspace:
		try:
			with open(os.path.join(workspace, ".gitignore"), encoding="utf-8") as handle:
				patterns += handle.read().splitlines()
		except OSError:
			pass
	return IgnoreRules(patterns)

# workspace root and paths

class Workspace:
	def __init__(self, root: str, allowed_roots: list[str], directory_ignore: str, patterns_ignore_extra: list[str] | None = None,
				 paths_protected: list[str] | None = None):

		# use to open a workspace inside the roots

		path_real = os.path.realpath(os.path.expanduser(root))
		if not os.path.isdir(path_real):
			raise PathError(f"Not a directory: {root}.")
		if not any(self.inside_check(path_real, root_allowed) for root_allowed in allowed_roots):
			raise OutsideRootsError(path_real)
		self.root = path_real
		self.is_git = self._git_detect()
		self.ignore = ignore_load(directory_ignore, patterns_ignore_extra or [], path_real, use_gitignore=not self.is_git)

		# store protected paths

		self.paths_protected = list(paths_protected or [])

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
			raise PathError("invalid path")
		candidate = path if os.path.isabs(path) else os.path.join(self.root, path)
		candidate = os.path.normpath(candidate)
		if os.path.lexists(candidate):
			path_real = os.path.realpath(candidate)
		else:
			if must_exist:
				raise PathError(f"not found: {path}")
			parent = os.path.realpath(os.path.dirname(candidate))
			path_real = os.path.join(parent, os.path.basename(candidate))
		if not self.inside_check(path_real, self.root):
			raise PathError(f"path escapes workspace: {path}")
		path_relative = self.path_relativize(path_real)
		if not allow_protected and protected_check(path_relative):
			raise PathError(f"protected path: {path_relative}")

		# refuse links to protected files

		lexical = self.path_relativize(candidate) if self.inside_check(candidate, self.root) else path_relative
		if not allow_protected and protected_check(lexical):
			raise PathError(f"protected path: {lexical}")
		return path_real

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

					return f"protected path: {path_item}"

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

	def files_iterate(self, path_subdirectory: str = "", include_ignored: bool = False, deadline: float | None = None) -> Iterator[tuple[str, bool]]:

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
		yield from self._tree_walk(prefix, include_ignored, deadline)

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

	def _tree_walk(self, prefix: str, include_ignored: bool, deadline: float | None) -> Iterator[tuple[str, bool]]:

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
				hidden = self.ignore.hidden_check(path_relative, is_directory)
				if is_directory:
					if hidden and not include_ignored:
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

		raise PathError(f"path escapes workspace: {path_directory}")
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

		raise PathError(f"path changed during the call: {path_directory}") from error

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

			raise PathError(f"path changed during the call: {path}") from error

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

def binary_check(path: str) -> bool:

	# use to check for binary content

	try:
		with open(path, "rb") as handle:
			return b"\x00" in handle.read(4096)
	except OSError:
		return True
