# saved sessions

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time

from .context import messages_repair
from .messages import detail_format

PATTERN_ID_SAFE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")

# session failure

class SessionError(Exception):
	pass

def file_write(path: str, text: str, mode: int = 0o600) -> None:

	# use to write a file atomically

	directory = os.path.dirname(path)
	os.makedirs(directory, mode=0o700, exist_ok=True)
	descriptor, temporary = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
	try:
		with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
			handle.write(text)
			handle.flush()
			os.fsync(handle.fileno())
		os.chmod(temporary, mode)
		os.replace(temporary, path)
	except BaseException:
		try:
			os.unlink(temporary)
		except OSError:
			pass
		raise

def id_create(workspace: str) -> str:

	# use to create a session id

	slug = re.sub(r"[^A-Za-z0-9]+", "-", os.path.basename(workspace.rstrip("/")) or "root").strip("-")[:30] or "ws"
	digest = hashlib.sha1(workspace.encode()).hexdigest()[:6]
	return f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}-{digest}"

# session files on disk

class SessionStore:
	def __init__(self, directory_data: str):

		# use to set up the session directory

		self.directory = os.path.join(directory_data, "sessions")
		self.directory_data = directory_data

	def path_build(self, id_session: str) -> str:

		# use to build a session file path

		if not PATTERN_ID_SAFE.match(id_session or ""):
			raise SessionError(f"Session name invalid: {id_session}.")
		return os.path.join(self.directory, id_session + ".json")

	def session_save(self, session: dict) -> None:

		# use to save a session

		session["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
		file_write(self.path_build(session["id"]), json.dumps(session, ensure_ascii=False))

	def session_load(self, id_session: str, workspace: str) -> dict:

		# use to load a session

		try:
			with open(self.path_build(id_session), encoding="utf-8") as handle:
				session = json.load(handle)
		except FileNotFoundError:
			raise SessionError(f"Session not found: {id_session}.")
		except (OSError, ValueError) as error:
			raise SessionError(f"Session unreadable: {id_session}, {detail_format(error)}.")
		if session.get("workspace") != workspace:
			raise SessionError(f"Session belongs elsewhere: {session.get('workspace')}.")
		session.setdefault("messages", [])

		# read statistics saved before 0.3

		if "stats" in session:
			session.setdefault("statistics", session.pop("stats"))
		session["repairs"] = messages_repair(session["messages"])
		return session

	def sessions_list(self, workspace: str | None = None) -> list[dict]:

		# use to list sessions for the workspace

		out = []
		try:
			names = os.listdir(self.directory)
		except OSError:
			return out
		for name in names:
			if not name.endswith(".json") or name.startswith("."):
				continue
			try:
				with open(os.path.join(self.directory, name), encoding="utf-8") as handle:
					data = json.load(handle)
			except (OSError, ValueError):
				continue
			if workspace and data.get("workspace") != workspace:
				continue
			first = next((item.get("content", "") for item in data.get("messages", []) if item.get("role") == "user"), "")
			out.append({"id": data.get("id", name[:-5]), "updated": data.get("updated", ""),
						"workspace": data.get("workspace", ""), "preview": first.replace("\n", " ")[:60]})
		return sorted(out, key=lambda summary: summary["updated"], reverse=True)

	def latest_find(self, workspace: str) -> str | None:

		# use to find the latest session

		items = self.sessions_list(workspace)
		return items[0]["id"] if items else None

	def session_create(self, workspace: str, model: str) -> dict:

		# use to start a new session

		return {"version": 2, "id": id_create(workspace), "workspace": workspace, "model": model,
				"created": time.strftime("%Y-%m-%dT%H:%M:%S"), "messages": [], "statistics": {}}

	def legacy_migrate(self, workspace_default: str) -> str | None:

		# use to copy the old session file

		legacy = os.path.join(self.directory_data, "session.json")
		if not os.path.exists(legacy):
			return None
		try:
			with open(legacy, encoding="utf-8") as handle:
				data = json.load(handle)
		except (OSError, ValueError):
			return None
		messages = data if isinstance(data, list) else data.get("messages") if isinstance(data, dict) else None
		if not isinstance(messages, list):
			return None
		messages = [item for item in messages if isinstance(item, dict) and item.get("role") in ("user", "assistant", "tool")]
		workspace = (data.get("workspace") if isinstance(data, dict) else None) or workspace_default
		session = self.session_create(os.path.realpath(workspace), (data.get("model") if isinstance(data, dict) else "") or "")
		session["id"] = "legacy-" + session["id"]
		session["messages"] = messages
		messages_repair(session["messages"])
		self.session_save(session)
		return session["id"]
