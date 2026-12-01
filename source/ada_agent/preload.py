# share an overlapping preload between local sessions

import fcntl
import hashlib
import json
import os
from contextlib import ExitStack
from typing import Callable

from .configuration import data_locate

def preload_share(profile: list, workspace_line: str, request: Callable, waiting: Callable[[bool], None]) -> dict:

	# a successful preload unlinks its file while holding the lock

	key = hashlib.sha256(json.dumps(profile, ensure_ascii=False).encode()).hexdigest()
	directory = os.path.join(data_locate(), "preload")
	path = os.path.join(directory, key)
	with ExitStack() as stack:
		try:
			os.makedirs(directory, mode=0o700, exist_ok=True)
			handle = stack.enter_context(open(path, "a+", encoding="utf-8"))
			try:
				fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
			except BlockingIOError:
				waiting(True)
				try:
					fcntl.flock(handle, fcntl.LOCK_EX)
				finally:
					waiting(False)
			if os.fstat(handle.fileno()).st_nlink == 0:

				# only overlapping callers can still open this result through their descriptor

				handle.seek(0)
				record = json.load(handle)
				timings = record["timings"]
				if record["workspace"] != workspace_line:
					timings.pop("prompt_eval_count", None)
				return {**timings, "shared": True}
		except (OSError, ValueError):

			# preload still works without a writable coordination directory

			return request()
		result = request()
		timings = {key: result[key] for key in ("load_duration", "prompt_eval_duration", "prompt_eval_count") if key in result}
		try:
			handle.seek(0)
			handle.truncate()
			json.dump({"workspace": workspace_line, "timings": timings}, handle)
			handle.flush()
			os.unlink(path)
		except OSError:
			pass
		return result
