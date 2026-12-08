# write tool

from __future__ import annotations

import hashlib
import os

from .filesystem import PathError, Workspace, binary_check, directory_open, file_open
from .messages import (DESCRIPTION_TOOL_WRITE, DETAIL_NOTE, ERROR_FILE_CHANGED, ERROR_PROTECTED_CHANGE, ERROR_WRITE_CONCURRENT, ERROR_WRITE_CONTENT, ERROR_WRITE_ESCAPES,
	ERROR_WRITE_EXISTS, ERROR_WRITE_LARGE, ERROR_WRITE_NOT_TEXT, LABEL_SUMMARY_WRITE, LABEL_SUMMARY_WRITE_REPLACE, NOTE_EDITED, REASON_PROTECTED_CHANGE, RESULT_CREATED,
	RESULT_REPLACED, WARNING_WRITE_REPLACES)
from .tools_shared import (MASK_MODE, PARAMETER_STRING, diff_build, fields_public, file_replace, lines_count, name_temporary_build, plan_key_build, removal_large,
	schema_function)

NAME = "write"

# largest content written at once

BYTES_CONTENT_MAXIMUM = 1_000_000

# mode of a new file

MODE_FILE_NEW = 0o644

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_WRITE, {"path": PARAMETER_STRING, "content": PARAMETER_STRING}, ["path", "content"])

def plan_build(tools, arguments: dict) -> dict | None:

	# use to plan replacing a whole file, none for a new one

	content = arguments.get("content")
	if not isinstance(content, str):
		return None
	path = tools.workspace.path_resolve(arguments.get("path"), must_exist=False)
	if not os.path.lexists(path):
		return None

	# refuse protected paths before anything else

	refusal = tools.workspace.change_check(path)
	if refusal:
		raise PathError(REASON_PROTECTED_CHANGE.format(refusal))
	if os.path.islink(path) or not os.path.isfile(path) or binary_check(path):
		raise PathError(ERROR_WRITE_NOT_TEXT.format(tools.workspace.path_relativize(path)))

	# the model must know what it replaces

	if path not in tools.paths_read:
		raise PathError(ERROR_WRITE_EXISTS.format(tools.workspace.path_relativize(path)))

	# open without following links

	with os.fdopen(file_open(tools.workspace.root, path), "rb") as handle:
		bytes_raw = handle.read()
	before, after = bytes_raw.decode("utf-8", "replace").splitlines(), content.splitlines()
	destructive = content.strip() == "" or removal_large(before, after)
	diff, diff_full = diff_build(before, after)
	return {"destructive": destructive, "diff": diff, "diff_full": diff_full, "_path": path, "_digest": hashlib.sha256(bytes_raw).hexdigest()}

def file_overwrite(tools, arguments: dict, path: str, content: str) -> str:

	# use to replace a whole file that was read

	# reuse the approved plan

	plan = tools.plans_pending.pop(plan_key_build(arguments), None) or plan_build(tools, arguments)
	tools.plans_pending = {}

	# keep the mode and compare digests

	with os.fdopen(file_open(tools.workspace.root, path), "rb") as handle:
		bytes_raw = handle.read()
		mode = os.fstat(handle.fileno()).st_mode & MASK_MODE
	if hashlib.sha256(bytes_raw).hexdigest() != plan["_digest"]:
		return ERROR_FILE_CHANGED.format(tools.workspace.path_relativize(path))
	file_replace(tools.workspace.root, path, content.encode("utf-8"), mode)

	# count from what was written

	added, dropped = lines_count(diff_build(bytes_raw.decode("utf-8", "replace").splitlines(), content.splitlines())[1])
	return RESULT_REPLACED.format(tools.workspace.path_relativize(path), added, dropped, len(content.splitlines()))

def file_create(tools, path: str, content: str) -> str | None:

	# use to create a new file, an error when it cannot

	parent = os.path.dirname(path)
	if not Workspace.inside_check(os.path.realpath(parent), tools.workspace.root):
		return ERROR_WRITE_ESCAPES
	os.makedirs(parent, exist_ok=True)
	if not Workspace.inside_check(os.path.realpath(parent), tools.workspace.root):
		return ERROR_WRITE_ESCAPES

	# write through the held parent

	descriptor_parent = directory_open(tools.workspace.root, parent)

	# name the temporary file

	name_temporary = name_temporary_build()
	try:

		# create it beside the target

		descriptor = os.open(name_temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, MODE_FILE_NEW, dir_fd=descriptor_parent)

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

			return ERROR_WRITE_CONCURRENT.format(tools.workspace.path_relativize(path))
	finally:
		try:

			# drop the temporary file

			os.unlink(name_temporary, dir_fd=descriptor_parent)
		except OSError:
			pass

		# release the held parent

		os.close(descriptor_parent)
	return None

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to show a new file, or the diff when replacing one

	result_preflight["summary"] = LABEL_SUMMARY_WRITE.format(arguments.get('path'), len(arguments.get('content') or ''))
	plan = plan_build(tools, arguments)

	# the proposed file for editing

	if isinstance(arguments.get("content"), str):
		result_preflight.update({"content": arguments["content"], "path": str(arguments.get("path") or "")})
	if plan:
		result_preflight["summary"] = LABEL_SUMMARY_WRITE_REPLACE.format(arguments.get('path'), len(arguments.get('content') or ''))
		result_preflight.update(fields_public(plan))
		result_preflight["caution"] = WARNING_WRITE_REPLACES
		tools.plans_pending = {plan_key_build(arguments): plan}

def call_run(tools, arguments: dict) -> str:

	# use to create a file or replace one that was read

	content = arguments.get("content")
	if not isinstance(content, str):
		return ERROR_WRITE_CONTENT

	# the user's version replaces the proposal

	text_edited = tools.contents_edited.pop(plan_key_build(arguments), None)
	tools.contents_edited = {}
	text_note = DETAIL_NOTE.format(NOTE_EDITED) if text_edited is not None else ""
	content = text_edited if text_edited is not None else content
	if len(content.encode("utf-8")) > BYTES_CONTENT_MAXIMUM:
		return ERROR_WRITE_LARGE
	path = tools.workspace.path_resolve(arguments.get("path"), must_exist=False)

	# refuse protected paths

	refusal = tools.workspace.change_check(path)
	if refusal:
		return ERROR_PROTECTED_CHANGE.format(refusal)
	if os.path.lexists(path):
		return file_overwrite(tools, arguments, path, content) + text_note
	error = file_create(tools, path, content)
	if error:
		return error

	# a new file may be changed again

	tools.paths_read.add(path)
	return RESULT_CREATED.format(tools.workspace.path_relativize(path), len(content.splitlines()), text_note)
