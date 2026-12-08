# edit tool

from __future__ import annotations

import hashlib
import os
import re

from .filesystem import PathError, binary_check, file_open
from .messages import (DESCRIPTION_TOOL_EDIT, DETAIL_EDIT_WHITESPACE, DETAIL_NOTE, ERROR_EDIT_LIST, ERROR_EDIT_MATCHES, ERROR_EDIT_NOT_FOUND, ERROR_EDIT_NOT_TEXT,
	ERROR_EDIT_NUMBERED, ERROR_EDIT_READ_FIRST, ERROR_EDIT_SAME, ERROR_EDIT_SPANS, ERROR_EDIT_STRINGS, ERROR_FILE_CHANGED, ERROR_PROTECTED_CHANGE, NOTE_EDITED,
	REASON_PROTECTED_CHANGE, RESULT_EDITED)
from .tools_shared import (MASK_MODE, PARAMETER_BOOLEAN, PARAMETER_STRING, boolean_parse, diff_build, fields_public, file_replace, lines_count, plan_key_build, removal_large,
	schema_function)

NAME = "edit"

# tab stops when matching indentation

WIDTH_TAB = 4

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_EDIT, {
		"path": PARAMETER_STRING, "old": PARAMETER_STRING, "new": PARAMETER_STRING, "replace_all": PARAMETER_BOOLEAN,
		"edits": {"type": "array", "items": {"type": "object", "properties": {"old": PARAMETER_STRING, "new": PARAMETER_STRING, "replace_all": PARAMETER_BOOLEAN}, "required": ["old", "new"]}},
	}, ["path"])

def indent_width(line: str) -> int:

	# use to measure leading whitespace

	width = 0
	for character in line:
		if character == "\t":
			width += WIDTH_TAB - width % WIDTH_TAB
		elif character == " ":
			width += 1
		else:
			break
	return width

def indentation_match(text: str, text_old: str, text_new: str) -> str | None:

	# use to apply a whitespace tolerant replacement

	lines_text, lines_old, lines_new = text.split("\n"), text_old.split("\n"), text_new.split("\n")

	# drop the shared final line end

	if len(lines_old) > 1 and lines_old[-1] == "":
		lines_old.pop()
		if len(lines_new) > 1 and lines_new[-1] == "":
			lines_new.pop()
	keys_old = [line.strip() for line in lines_old]
	if not any(keys_old):
		return None
	count_old = len(lines_old)
	matches = [index for index in range(len(lines_text) - count_old + 1)
			   if all(lines_text[index + offset].strip() == keys_old[offset] for offset in range(count_old))]
	if len(matches) != 1:
		return None
	index = matches[0]
	block = lines_text[index:index + count_old]

	# old width to file width, line by line

	widths_map: dict[int, int] = {}
	for line_old, line_file, key in zip(lines_old, block, keys_old):
		if key:
			widths_map.setdefault(indent_width(line_old), indent_width(line_file))
	widths_known = sorted(widths_map)
	is_tabs = any(line.startswith("\t") for line in block)
	lines_output = []
	for line in lines_new:
		if not line.strip():
			lines_output.append("")
			continue

		# nearest known width at or below, else the smallest

		width_new = indent_width(line)
		widths_below = [width_known for width_known in widths_known if width_known <= width_new]
		width_base = widths_below[-1] if widths_below else widths_known[0]
		width = max(0, widths_map[width_base] + width_new - width_base)

		# the file's own indentation style

		indentation = "\t" * (width // WIDTH_TAB) + " " * (width % WIDTH_TAB) if is_tabs else " " * width
		lines_output.append(indentation + line.lstrip(" \t"))
	return "\n".join(lines_text[:index] + lines_output + lines_text[index + count_old:])

def replacement_apply(text: str, text_old: str, text_new: str, is_replace_all: bool) -> tuple[str, str]:

	# use to apply one replacement

	count = text.count(text_old)
	if count == 1 or (is_replace_all and count > 1):
		return text.replace(text_old, text_new) if is_replace_all else text.replace(text_old, text_new, 1), ""
	if count > 1:
		raise PathError(ERROR_EDIT_MATCHES.format(count))

	# tabs against spaces still apply

	updated = indentation_match(text, text_old, text_new)
	if updated is not None:
		return updated, DETAIL_EDIT_WHITESPACE

	# old text broken over other line ends

	squeezed = re.sub(r"\s+", " ", text_old).strip()
	if squeezed and squeezed in re.sub(r"\s+", " ", text):
		raise PathError(ERROR_EDIT_SPANS)
	raise PathError(ERROR_EDIT_NOT_FOUND)

def plan_build(tools, arguments: dict) -> dict:

	# use to plan one or several replacements

	path = tools.workspace.path_resolve(arguments.get("path"))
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

	refusal = tools.workspace.change_check(path)
	if refusal:
		raise PathError(REASON_PROTECTED_CHANGE.format(refusal))

	# the old text must come from the file

	if path not in tools.paths_read:
		raise PathError(ERROR_EDIT_READ_FIRST.format(tools.workspace.path_relativize(path)))

	# open without following links

	with os.fdopen(file_open(tools.workspace.root, path), "rb") as handle:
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
			working, note = replacement_apply(working, text_old, text_new, boolean_parse(entry_edit.get("replace_all")))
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
	destructive = any(entry_edit["new"].strip() == "" for entry_edit in edits) or removal_large(before, after)
	diff, diff_full = diff_build(before, after)

	# include the original and its digest

	return {"destructive": destructive, "diff": diff, "diff_full": diff_full, "notes": notes, "_path": path, "_updated": updated, "_text": text,
			"_digest": hashlib.sha256(bytes_raw).hexdigest()}

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to plan the edit and show it for approval

	result_preflight["summary"] = f"{NAME} {arguments.get('path')}"
	plan = plan_build(tools, arguments)

	# share only public fields

	result_preflight.update(fields_public(plan))

	# the whole proposed file for editing

	result_preflight.update({"content": plan["_updated"], "path": str(arguments.get("path") or "")})

	# remember the plan

	tools.plans_pending = {plan_key_build(arguments): plan}

def call_run(tools, arguments: dict) -> str:

	# use to apply an approved edit

	# reuse the approved plan

	key_plan = plan_key_build(arguments)
	plan = tools.plans_pending.pop(key_plan, None) or plan_build(tools, arguments)
	text_edited = tools.contents_edited.pop(key_plan, None)

	# drop stale plans

	tools.plans_pending, tools.contents_edited = {}, {}
	path = plan["_path"]

	# the user's version replaces the proposal

	if text_edited is not None:
		diff, diff_full = diff_build(plan["_text"].splitlines(), text_edited.splitlines())
		plan = {**plan, "_updated": text_edited, "notes": [], "diff": diff, "diff_full": diff_full}

	# refuse protected paths

	refusal = tools.workspace.change_check(path)
	if refusal:
		return ERROR_PROTECTED_CHANGE.format(refusal)

	# reread the current file and keep its mode

	with os.fdopen(file_open(tools.workspace.root, path), "rb") as handle:
		bytes_raw = handle.read()
		mode = os.fstat(handle.fileno()).st_mode & MASK_MODE

	# compare against approved digest

	if hashlib.sha256(bytes_raw).hexdigest() != plan["_digest"]:
		return ERROR_FILE_CHANGED.format(tools.workspace.path_relativize(path))

	# replace the file atomically

	file_replace(tools.workspace.root, path, plan["_updated"].encode("utf-8"), mode)

	# count every changed line

	added, dropped = lines_count(plan.get("diff_full", plan["diff"]))

	# say when indentation was adjusted

	notes = "".join(DETAIL_NOTE.format(note) for note in dict.fromkeys(plan.get("notes") or []))
	if text_edited is not None:
		notes += DETAIL_NOTE.format(NOTE_EDITED)
	return RESULT_EDITED.format(tools.workspace.path_relativize(path), added, dropped, notes, plan['diff'])
