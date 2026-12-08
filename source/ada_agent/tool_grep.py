# grep tool

from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import time

from . import symbols as module_symbols
from .filesystem import binary_check, glob_match, shebang_find
from .messages import (DESCRIPTION_PARAMETER_CONTEXT, DESCRIPTION_PARAMETER_FIXED, DESCRIPTION_PARAMETER_INCLUDE_GLOB, DESCRIPTION_PARAMETER_INCLUDE_IGNORED,
	DESCRIPTION_PARAMETER_LIMIT_50, DESCRIPTION_TOOL_GREP, DETAIL_GREP_INVALID, DETAIL_GREP_RETRIED, DETAIL_GREP_RIPGREP, DETAIL_GREP_SHOWN, DETAIL_GREP_TRUNCATED,
	DETAIL_HINT_DEFINITION, DETAIL_HINT_USES, DETAIL_SEARCH_HIDDEN, ERROR_GREP_MODE, ERROR_GREP_TYPE, ERROR_PATTERN_REQUIRED, MESSAGE_SYMBOL_HINT, RESULT_GREP_FILES,
	RESULT_GREP_MATCHES)
from .tools_shared import PARAMETER_BOOLEAN, PARAMETER_INTEGER, PARAMETER_STRING, boolean_parse, integer_clamp, parameter, schema_function, summary_path

NAME = "grep"

# result modes

MODES = ("lines", "files", "count")

# context, result and scan limits

CONTEXT_MAXIMUM = 10
LIMIT_DEFAULT, LIMIT_MAXIMUM = 50, 300
MATCHES_PER_FILE = 10
BYTES_FILE_MAXIMUM = 2_000_000
LENGTH_LINE = 200
NOTES_KEPT = 6

# ripgrep batch size and file size cap

COUNT_RIPGREP_BATCH = 500
SIZE_RIPGREP_MAXIMUM = "2M"

# group separator between context blocks

SEPARATOR_GROUP = "--"

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_GREP, {
		"pattern": PARAMETER_STRING, "path": PARAMETER_STRING, "include": parameter("string", DESCRIPTION_PARAMETER_INCLUDE_GLOB), "type": PARAMETER_STRING,
		"mode": {"type": "string", "enum": list(MODES)}, "context": parameter("integer", DESCRIPTION_PARAMETER_CONTEXT),
		"before": PARAMETER_INTEGER, "after": PARAMETER_INTEGER, "limit": parameter("integer", DESCRIPTION_PARAMETER_LIMIT_50),
		"ignore_case": PARAMETER_BOOLEAN, "fixed": parameter("boolean", DESCRIPTION_PARAMETER_FIXED), "all": parameter("boolean", DESCRIPTION_PARAMETER_INCLUDE_IGNORED),
	}, ["pattern"])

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

# other names for the file types

TYPES_ALIAS = {"python": "py", "javascript": "js", "typescript": "ts", "c++": "cpp", "cxx": "cpp", "rs": "rust", "bash": "sh", "shell": "sh",
			   "markdown": "md", "yml": "yaml", "htm": "html", "rb": "ruby", "golang": "go"}

# characters that make a pattern a regex, a search with none of them is plain text either way

PATTERN_REGEX_SPECIAL = re.compile(r"[\\^$.|?*+()\[\]{}]")

# a pattern that only names a symbol

PATTERN_NAME_PLAIN = re.compile(r"(?:(def|class|function|fn|func|struct|enum|interface|trait|type|sub)\s+)?([A-Za-z_][A-Za-z0-9_]{2,}(?:(?:\.|::)[A-Za-z_][A-Za-z0-9_]*)?)")

def symbol_hint(pattern: str) -> str:

	# use to point name searches at symbol

	text = re.sub(r"^(\^|\\s\*|\\b)+", "", pattern.strip())
	text = re.sub(r"(\\b|\\\(|\(|\\s\*|\$)+$", "", text).replace("\\s+", " ").replace("\\.", ".")
	match = PATTERN_NAME_PLAIN.fullmatch(text)
	if not match:
		return ""
	operation = "definition" if match.group(1) else "references"
	return MESSAGE_SYMBOL_HINT.format(operation, match.group(2), DETAIL_HINT_DEFINITION if match.group(1) else DETAIL_HINT_USES)

def context_render(path_relative: str, lines_file: list[str], numbers_shown: list[int], numbers_matching: set[int], count_before: int, count_after: int) -> list[str]:

	# use to render matches with context

	lines_output, number_last = [], 0
	for number_match in numbers_shown:
		number_first = max(1, number_match - count_before, number_last + 1)

		# mark gaps between groups

		if number_last and number_first > number_last + 1 and (count_before or count_after):
			lines_output.append(SEPARATOR_GROUP)
		for number_line in range(number_first, min(len(lines_file), number_match + count_after) + 1):
			separator = ":" if number_line in numbers_matching else "-"
			lines_output.append(f"{path_relative}{separator}{number_line}{separator} {lines_file[number_line - 1].strip()[:LENGTH_LINE]}")
			number_last = number_line
	return lines_output

def ripgrep_filter(root: str, paths: list[str], pattern: str, is_fixed: bool, is_ignore_case: bool, deadline: float) -> list[str] | None:

	# use to narrow files with ripgrep

	executable = shutil.which("rg")
	if not executable or len(paths) < 2:
		return None
	paths_found = set()

	# batches keep the command short

	for index in range(0, len(paths), COUNT_RIPGREP_BATCH):
		seconds_remaining = deadline - time.monotonic()
		if seconds_remaining <= 0:
			return None
		argv = [executable, "--no-config", "--files-with-matches", "--no-messages", "--no-ignore", "--hidden", "--null", "--max-filesize", SIZE_RIPGREP_MAXIMUM]
		argv += (["--fixed-strings"] if is_fixed else []) + (["--ignore-case"] if is_ignore_case else []) + ["--regexp", pattern, "--"]
		argv += [os.path.join(root, path) for path in paths[index:index + COUNT_RIPGREP_BATCH]]
		try:
			result = subprocess.run(argv, capture_output=True, timeout=seconds_remaining)
		except (OSError, subprocess.SubprocessError):
			return None

		# a pattern ripgrep cannot read falls back

		if result.returncode not in (0, 1):
			return None
		paths_found.update(item.decode("utf-8", "replace") for item in result.stdout.split(b"\x00") if item)
	return [path for path in paths if os.path.join(root, path) in paths_found]

def candidates_gather(tools, arguments: dict, globs_type: list[str], interpreters_type: list[str], deadline: float) -> tuple[list[str], int]:

	# use to gather the files to search and count the hidden ones

	workspace = tools.workspace
	target = workspace.path_resolve(arguments.get("path") or ".")
	include = arguments.get("include") if isinstance(arguments.get("include"), str) and arguments.get("include") else None
	count_hidden, paths_candidate = 0, []

	# a file searches only itself

	if os.path.isfile(target):
		return [workspace.path_relativize(target)], 0
	for path_relative, is_hidden in workspace.files_iterate(workspace.path_relativize(target) if target != workspace.root else "", boolean_parse(arguments.get("all")), deadline):
		if is_hidden:
			count_hidden += 1
			continue
		if include and not glob_match(include, path_relative):
			continue
		if globs_type and not any(fnmatch.fnmatch(os.path.basename(path_relative), glob_type) for glob_type in globs_type):

			# scripts without an extension go by their interpreter

			name_base = os.path.basename(path_relative)
			if not interpreters_type or "." in name_base or shebang_find(os.path.join(workspace.root, path_relative)) not in interpreters_type:
				continue
		paths_candidate.append(path_relative)
	return paths_candidate, count_hidden

def files_scan(tools, paths_candidate: list[str], pattern_regex: re.Pattern, mode: str, limit: int, counts_context: tuple[int, int], deadline: float,
			   lines_result: list[str], notes: list[str]) -> tuple[int, int, int, bool, bool]:

	# use to search the candidate files, filling the result lines and notes

	count_before, count_after = counts_context
	count_files_matching, count_scanned, count_matches, is_truncated, is_code_matched = 0, 0, 0, False, False
	for path_relative in paths_candidate:
		if time.monotonic() > deadline:
			is_truncated = True
			break
		path_full = os.path.join(tools.workspace.root, path_relative)
		try:
			if not os.path.isfile(path_full) or os.path.getsize(path_full) > BYTES_FILE_MAXIMUM or binary_check(path_full):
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

			# a few matches per file

			numbers_shown = numbers_matching[:MATCHES_PER_FILE]
			if len(numbers_matching) > MATCHES_PER_FILE:
				notes.append(DETAIL_GREP_SHOWN.format(path_relative, len(numbers_matching)))
			lines_result += context_render(path_relative, lines_file, numbers_shown, set(numbers_matching), count_before, count_after)
		if (count_files_matching if mode != "lines" else len([line for line in lines_result if line != SEPARATOR_GROUP])) >= limit:
			is_truncated = True
			break
	return count_files_matching, count_scanned, count_matches, is_truncated, is_code_matched

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_path(tools, NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use to search file contents

	pattern = arguments.get("pattern")
	if not isinstance(pattern, str) or not pattern:
		return ERROR_PATTERN_REQUIRED
	is_ignore_case, is_fixed = boolean_parse(arguments.get("ignore_case")), boolean_parse(arguments.get("fixed"))

	# a pattern that is no valid regex, or finds nothing as one, is searched again as plain text

	notes_pass = []
	is_literal_retried = not is_fixed and bool(PATTERN_REGEX_SPECIAL.search(pattern))
	try:
		pattern_regex = re.compile(re.escape(pattern) if is_fixed else pattern, re.I if is_ignore_case else 0)
	except re.error:
		is_fixed, is_literal_retried = True, False
		pattern_regex = re.compile(re.escape(pattern), re.I if is_ignore_case else 0)
		notes_pass.append(DETAIL_GREP_INVALID)
	mode = arguments.get("mode") or MODES[0]
	if mode not in MODES:
		return ERROR_GREP_MODE

	# context lines, specific sides win

	count_context = integer_clamp(arguments.get("context"), 0, 0, CONTEXT_MAXIMUM)
	count_before = integer_clamp(arguments.get("before"), count_context, 0, CONTEXT_MAXIMUM)
	count_after = integer_clamp(arguments.get("after"), count_context, 0, CONTEXT_MAXIMUM)
	limit = integer_clamp(arguments.get("limit"), LIMIT_DEFAULT, 1, LIMIT_MAXIMUM)

	# file types become globs

	globs_type, interpreters_type = [], []
	if isinstance(arguments.get("type"), str) and arguments["type"].strip():
		for name_type in arguments["type"].lower().replace(" ", "").split(","):
			name_type = TYPES_ALIAS.get(name_type.lstrip("."), name_type.lstrip("."))
			if name_type not in TYPES_FILE:
				return ERROR_GREP_TYPE.format(name_type, ", ".join(sorted(TYPES_FILE)))
			globs_type += TYPES_FILE[name_type]
			interpreters_type += TYPES_SHEBANG.get(name_type, ())
	deadline = time.monotonic() + tools.configuration["search_timeout"]

	# gather candidate files first

	paths_all, count_hidden = candidates_gather(tools, arguments, globs_type, interpreters_type, deadline)
	while True:

		# ripgrep narrows the files when installed

		is_ripgrep, paths_candidate = False, paths_all
		paths_matching = ripgrep_filter(tools.workspace.root, paths_candidate, pattern, is_fixed, is_ignore_case, deadline)
		if paths_matching is not None:
			paths_candidate, is_ripgrep = paths_matching, True
		lines_result, notes = [], list(notes_pass)
		count_files_matching, count_scanned, count_matches, is_truncated, is_code_matched = files_scan(tools, paths_candidate, pattern_regex, mode, limit,
																									   (count_before, count_after), deadline, lines_result, notes)
		if count_matches or not is_literal_retried:
			break

		# search again as plain text

		is_fixed, is_literal_retried = True, False
		pattern_regex = re.compile(re.escape(pattern), re.I if is_ignore_case else 0)
		notes_pass.append(DETAIL_GREP_RETRIED)
	if mode == "files":
		text_header = RESULT_GREP_FILES.format(count_files_matching, count_scanned)
	else:
		text_header = RESULT_GREP_MATCHES.format(count_matches, count_files_matching, count_scanned)
	if is_truncated:
		notes.append(DETAIL_GREP_TRUNCATED)
	if count_hidden:
		notes.append(DETAIL_SEARCH_HIDDEN.format(count_hidden))
	if is_ripgrep:
		notes.append(DETAIL_GREP_RIPGREP)
	hint_symbol = symbol_hint(pattern) if is_code_matched and mode == "lines" else ""
	if hint_symbol:
		notes.append(hint_symbol)
	return "\n".join([text_header] + lines_result + ([f"[{'; '.join(notes[-NOTES_KEPT:])}]"] if notes else []))
