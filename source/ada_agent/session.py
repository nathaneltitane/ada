# saved sessions

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

from .context import messages_repair
from .messages import ERROR_SESSION_FOREIGN, ERROR_SESSION_NAME, ERROR_SESSION_NOT_FOUND, ERROR_SESSION_UNREADABLE, detail_format

PATTERN_ID_SAFE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")

# summary of every session file

NAME_INDEX = "index"

# sessions kept when none is set

COUNT_KEEP_DEFAULT = 100
LENGTH_PREVIEW = 60

# session failure

class SessionError(Exception):
	pass

def file_write(path: str, text: str, mode: int = 0o600) -> None:

	# use to write a file in one step

	directory = os.path.dirname(path)
	os.makedirs(directory, mode=0o700, exist_ok=True)
	descriptor, path_temporary = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
	try:
		with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
			handle.write(text)
			handle.flush()
			os.fsync(handle.fileno())
		os.chmod(path_temporary, mode)
		os.replace(path_temporary, path)
	except BaseException:
		try:
			os.unlink(path_temporary)
		except OSError:
			pass
		raise

def summary_build(session: dict, path_session: str) -> dict:

	# use to summarise a session for the index

	text_first_request = next((str(message.get("content") or "") for message in session.get("messages") or [] if isinstance(message, dict) and message.get("role") == "user"), "")
	try:
		status_file = os.stat(path_session)
		modified, size = status_file.st_mtime_ns, status_file.st_size
	except OSError:
		modified, size = 0, 0
	return {"updated": str(session.get("updated") or ""), "workspace": str(session.get("workspace") or ""),
			"preview": text_first_request.replace("\n", " ")[:LENGTH_PREVIEW], "messages": len(session.get("messages") or []), "modified": modified, "size": size}

def id_create(workspace: str) -> str:

	# use to create a session id

	text_slug = re.sub(r"[^A-Za-z0-9]+", "-", os.path.basename(workspace.rstrip("/")) or "root").strip("-")[:30] or "ws"
	text_digest = hashlib.sha1(workspace.encode()).hexdigest()[:6]
	return f"{time.strftime('%Y%m%d-%H%M%S')}-{text_slug}-{text_digest}"

# session files on disk

class SessionStore:
	def __init__(self, directory_data: str, count_keep: int = COUNT_KEEP_DEFAULT):

		# use to set up the session directory

		self.directory = os.path.join(directory_data, "sessions")
		self.directory_data = directory_data
		self.path_index = os.path.join(self.directory, NAME_INDEX + ".json")

		# most sessions kept, 0 keeps all

		self.count_keep = count_keep

	def path_build(self, id_session: str) -> str:

		# use to build a session file path

		if not PATTERN_ID_SAFE.match(id_session or "") or id_session == NAME_INDEX:
			raise SessionError(ERROR_SESSION_NAME.format(id_session))
		return os.path.join(self.directory, id_session + ".json")

	def session_save(self, session: dict) -> None:

		# use to save a session

		session["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
		path_session = self.path_build(session["id"])
		is_new = not os.path.exists(path_session)
		file_write(path_session, json.dumps(session, ensure_ascii=False))

		# keep the index current

		entries = self.index_load()
		entries[session["id"]] = summary_build(session, path_session)

		# a new session rotates the oldest out

		if is_new:
			self.sessions_rotate(entries, session["id"])
		self.index_save(entries)

	def index_load(self) -> dict:

		# use to read the session index

		try:
			with open(self.path_index, encoding="utf-8") as handle:
				entries = json.load(handle).get("sessions")
		except (OSError, ValueError, AttributeError):
			return {}
		return entries if isinstance(entries, dict) else {}

	def index_save(self, entries: dict) -> None:

		# use to write the session index

		try:
			file_write(self.path_index, json.dumps({"version": 1, "sessions": entries}, ensure_ascii=False))
		except OSError:

			# the index is rebuilt when missing

			pass

	def index_refresh(self) -> dict:

		# use to bring the index in line with the files

		entries = self.index_load()
		is_changed = False
		try:
			items_directory = list(os.scandir(self.directory))
		except OSError:
			return {}
		names_present = set()
		for item_directory in items_directory:
			name_file = item_directory.name
			if not name_file.endswith(".json") or name_file.startswith(".") or name_file == NAME_INDEX + ".json":
				continue
			id_session = name_file[:-5]
			names_present.add(id_session)
			try:
				status_file = item_directory.stat()
			except OSError:
				continue

			# read only new or changed files

			entry = entries.get(id_session)
			if isinstance(entry, dict) and entry.get("modified") == status_file.st_mtime_ns and entry.get("size") == status_file.st_size and "messages" in entry:
				continue
			try:
				with open(item_directory.path, encoding="utf-8") as handle:
					data_session = json.load(handle)
			except (OSError, ValueError):
				continue
			if not isinstance(data_session, dict):
				continue
			entries[id_session] = summary_build(data_session, item_directory.path)
			is_changed = True

		# forget files that are gone

		for id_session in [id_entry for id_entry in entries if id_entry not in names_present]:
			entries.pop(id_session)
			is_changed = True
		if is_changed:
			self.index_save(entries)
		return entries

	def sessions_rotate(self, entries: dict, id_current: str) -> None:

		# use to trash the oldest sessions past the limit

		path_gio = shutil.which("gio")

		# without gio every session stays

		if not path_gio or self.count_keep <= 0 or len(entries) <= self.count_keep:
			return
		ids_oldest = sorted((id_entry for id_entry in entries if id_entry != id_current), key=lambda id_entry: str(entries[id_entry].get("updated") or ""))
		ids_rotated = ids_oldest[:len(entries) - self.count_keep]
		try:
			subprocess.run([path_gio, "trash", "--force", "--"] + [os.path.join(self.directory, id_entry + ".json") for id_entry in ids_rotated],
						capture_output=True, timeout=60)
		except (OSError, subprocess.SubprocessError):
			return

		# forget only what really left

		for id_entry in ids_rotated:
			if not os.path.exists(os.path.join(self.directory, id_entry + ".json")):
				entries.pop(id_entry)

	def session_load(self, id_session: str, workspace: str) -> dict:

		# use to load a session

		try:
			with open(self.path_build(id_session), encoding="utf-8") as handle:
				session = json.load(handle)
		except FileNotFoundError:
			raise SessionError(ERROR_SESSION_NOT_FOUND.format(id_session))
		except (OSError, ValueError) as error:
			raise SessionError(ERROR_SESSION_UNREADABLE.format(id_session, detail_format(error)))
		if session.get("workspace") != workspace:
			raise SessionError(ERROR_SESSION_FOREIGN.format(session.get("workspace")))
		session.setdefault("messages", [])
		session["repairs"] = messages_repair(session["messages"])
		return session

	def sessions_list(self, workspace: str | None = None) -> list[dict]:

		# use to list sessions of a workspace

		list_summaries = []
		for id_session, entry in self.index_refresh().items():
			if workspace and entry.get("workspace") != workspace:
				continue
			list_summaries.append({"id": id_session, "updated": str(entry.get("updated") or ""), "workspace": str(entry.get("workspace") or ""),
						"preview": str(entry.get("preview") or ""), "messages": int(entry.get("messages") or 0)})
		return sorted(list_summaries, key=lambda summary_session: summary_session["updated"], reverse=True)

	def latest_find(self, workspace: str) -> str | None:

		# use to find the latest session

		list_sessions = self.sessions_list(workspace)
		return list_sessions[0]["id"] if list_sessions else None

	def session_create(self, workspace: str, model: str) -> dict:

		# use to start a new session

		return {"version": 2, "id": id_create(workspace), "workspace": workspace, "model": model,
				"created": time.strftime("%Y-%m-%dT%H:%M:%S"), "messages": [], "statistics": {}}
