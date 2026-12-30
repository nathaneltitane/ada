# helpers shared by the tool modules

from __future__ import annotations

import difflib
import json
import os
import re
import time

from .filesystem import directory_open
from .messages import DETAIL_RUN_OMITTED, DETAIL_RUN_TIMEOUT, ERROR_RUN_FAILED, RESULT_OUTPUT_OMITTED, RESULT_RUN_EMPTY, RESULT_RUN_STANDARD_ERROR, UNIT_ITEMS

# plain parameter kinds

PARAMETER_STRING, PARAMETER_INTEGER, PARAMETER_BOOLEAN = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
PARAMETER_LIST = {"type": "array", "items": PARAMETER_STRING}

# diff lines a result or question shows

LINES_DIFF = 40

# removals that make a change destructive

LINES_REMOVED_MANY = 20
LINES_FILE_SHORT = 10

# characters a call summary keeps

LENGTH_SUMMARY = 200
LENGTH_SUMMARY_BRIEF = 160

# byte size units

UNITS_SIZE = ("B", "K", "M", "G")
BYTES_UNIT = 1024

# file mode bits kept on replace

MASK_MODE = 0o7777

def schema_function(name: str, description: str, properties: dict, required=()) -> dict:

	# use to describe one tool

	return {"type": "function", "function": {"name": name, "description": description,
			"parameters": {"type": "object", "properties": properties, "required": list(required)}}}

def parameter(kind: str, description: str, **extra) -> dict:

	# use to describe one parameter

	return {"type": kind, "description": description, **extra}

def integer_clamp(value, default, minimum, maximum):

	# use to read a bounded integer

	try:
		number = int(value)
	except (TypeError, ValueError):
		return default
	return max(minimum, min(maximum, number))

def boolean_parse(value) -> bool:

	# use to read a boolean argument

	return value is True or (isinstance(value, str) and value.lower() == "true")

def summary_path(tools, name: str, arguments: dict) -> str:

	# use to summarize a call on a path

	path_argument = arguments.get("path")

	# the workspace itself shows as its full directory

	if path_argument in (".", "./") or (not path_argument and (name == "list" or not arguments.get("pattern"))):
		path_argument = tools.workspace.root
	return f"{name} {path_argument or arguments.get('pattern')}"

def summary_brief(name: str, arguments: dict) -> str:

	# use to summarize a call by its main argument

	return f"{name} " + str(arguments.get("path") or arguments.get("question") or arguments.get("prompt") or UNIT_ITEMS.format(len(arguments.get('items') or [])))[:LENGTH_SUMMARY_BRIEF]

def plan_key_build(arguments: dict) -> str:

	# use to key an approved plan on sorted arguments

	return json.dumps(arguments, sort_keys=True, default=str)

def fields_public(plan: dict) -> dict:

	# use to keep the fields a preflight may share

	return {name_key: value for name_key, value in plan.items() if not name_key.startswith("_")}

def diff_build(before: list[str], after: list[str]) -> tuple[str, str]:

	# use to build the shown and the full diff

	lines_diff = list(difflib.unified_diff(before, after, "a", "b", lineterm="", n=1))[2:]
	return "\n".join(lines_diff[:LINES_DIFF]), "\n".join(lines_diff)

def removal_large(before: list[str], after: list[str]) -> bool:

	# use to tell whether a change drops many lines or most of a file

	removed = max(0, len(before) - len(after))
	return removed >= LINES_REMOVED_MANY or (len(before) >= LINES_FILE_SHORT and removed * 2 > len(before))

def lines_count(diff_full: str) -> tuple[int, int]:

	# use to count added and dropped lines of a diff

	lines_diff = diff_full.splitlines()
	added = sum(1 for diff_line in lines_diff if diff_line.startswith("+") and not diff_line.startswith("+++"))
	dropped = sum(1 for diff_line in lines_diff if diff_line.startswith("-") and not diff_line.startswith("---"))
	return added, dropped

def size_format(size_bytes: int) -> str:

	# use to format a byte size

	for unit in UNITS_SIZE:
		if size_bytes < BYTES_UNIT or unit == UNITS_SIZE[-1]:
			return f"{size_bytes:.0f}{unit}" if unit == UNITS_SIZE[0] else f"{size_bytes:.1f}{unit}"
		size_bytes /= float(BYTES_UNIT)
	return str(size_bytes)

def tail_keep(text: str, limit: int) -> str:

	# use to keep the last lines

	return text if len(text) <= limit else RESULT_OUTPUT_OMITTED.format(text[-limit:])

def root_shorten(text: str, root: str) -> str:

	# use to show workspace paths relative to it

	if not root or root == os.sep:
		return text

	# the root itself stays whole, so a pwd or an absolute path names the real directory

	return re.sub(re.escape(root.rstrip(os.sep)) + os.sep + r"(?=[\w.-])", "", text)

def run_format(label: str, result: dict, show_exit: bool = True) -> str:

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

def name_temporary_build() -> str:

	# use to name a temporary file beside its target

	return f".ada-{os.getpid()}-{int(time.time() * 1000)}.tmp"

def file_replace(root: str, path: str, bytes_content: bytes, mode: int) -> None:

	# use to replace a file atomically

	# hold the parent open

	descriptor_parent = directory_open(root, os.path.dirname(path))

	# name the temporary file

	name_temporary = name_temporary_build()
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
