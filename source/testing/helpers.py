# shared test helpers

import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ada_agent import configuration as module_configuration  # noqa: E402
from ada_agent import ollama as module_ollama  # noqa: E402
from ada_agent import permissions as module_permissions  # noqa: E402
from ada_agent.filesystem import Workspace  # noqa: E402
from ada_agent.tools import Tools  # noqa: E402

# no waiting between tries in tests

module_ollama.RETRY_DELAYS = (0, 0, 0)

def tree_make(root: str, files: dict) -> None:

	# use to create files from a mapping

	for path_relative, content in files.items():
		path = os.path.join(root, path_relative)
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "w") as handle:
			handle.write(content)

def git_initialize(root: str, add: bool = True) -> None:

	# use to create a test repository

	env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
		   "GIT_CONFIG_GLOBAL": "/dev/null"}
	subprocess.run(["git", "init", "-q"], cwd=root, check=True, env=env)
	if add:
		subprocess.run(["git", "add", "-A"], cwd=root, check=True, env=env)
		subprocess.run(["git", "commit", "-qm", "init"], cwd=root, check=True, env=env)

# temporary configuration and workspace

class Environment:

	def __init__(self, files=None, git=False, configuration_override=None, permissions_override=None):

		# use to build a temporary workspace

		self.temporary = tempfile.TemporaryDirectory()
		base = os.path.realpath(self.temporary.name)
		self.root = os.path.join(base, "root")
		self.directory_workspace = os.path.join(self.root, "ws")
		os.makedirs(self.directory_workspace)
		self.directory_configuration = os.path.join(base, "cfg")
		self.datadir = os.path.join(base, "data")
		os.makedirs(self.directory_configuration)
		os.environ["ADA_CONFIGURATION_DIRECTORY"], os.environ["ADA_DATA_DIRECTORY"] = self.directory_configuration, self.datadir
		tree_make(self.directory_workspace, files or {})
		if git:
			git_initialize(self.directory_workspace)
		self.configuration, _ = module_configuration.configuration_load(None, {"roots": [self.root], **(configuration_override or {})})
		self.workspace = Workspace(self.directory_workspace, self.configuration["roots"], self.directory_configuration,
								   paths_protected=module_configuration.paths_protected_list(self.configuration))
		data = {"version": 1, "autonomy": "guided", "defaults": {}, "rules": []}
		data.update(permissions_override or {})
		self.policy = module_permissions.Policy(data, self.workspace)
		self.tools = Tools(self.workspace, self.configuration, self.datadir)

	def __enter__(self):

		# use to enter the test environment

		return self

	def __exit__(self, *exc):

		# use to remove the test environment

		self.temporary.cleanup()

	def path_join(self, path_relative):

		# use to join a workspace path

		return os.path.join(self.directory_workspace, path_relative)

def environment_protect(environment, paths_relative: list) -> None:

	# use to protect workspace paths

	environment.configuration["protected_paths"] = [environment.path_join(path_relative) for path_relative in paths_relative]
	environment.workspace.paths_protected = module_configuration.paths_protected_list(environment.configuration)

# scripted ollama chat server

class MockOllama:

	def __init__(self, script, parameters=""):

		# use to script chat replies - model settings answer separately

		self.script, self.requests = list(script), []
		self.parameters, self.shows = parameters, []
		outer = self

		# scripted chat handler

		class Handler(BaseHTTPRequestHandler):
			def log_message(self, *a):

				# use to log message

				pass

			def do_POST(self):

				# use to do post

				body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))

				# model settings never use the script

				if self.path == "/api/show":
					outer.shows.append(body)
					self.send_response(200)
					self.end_headers()
					self.wfile.write(json.dumps({"parameters": outer.parameters}).encode())
					return
				outer.requests.append(body)
				if not outer.script:
					self.send_response(500)
					self.end_headers()
					self.wfile.write(b'{"error":"script exhausted"}')
					return
				item = outer.script.pop(0)

				# status and body pair

				if isinstance(item, tuple):
					self.send_response(item[0])
					self.end_headers()
					self.wfile.write(json.dumps(item[1]).encode())
					return
				self.send_response(200)
				self.send_header("Content-Type", "application/x-ndjson")
				self.end_headers()
				for chunk in item:
					self.wfile.write((json.dumps(chunk) + "\n").encode())
					self.wfile.flush()

		self.server = HTTPServer(("127.0.0.1", 0), Handler)
		self.url = f"http://127.0.0.1:{self.server.server_port}"
		threading.Thread(target=self.server.serve_forever, daemon=True).start()

	def close(self):

		# use to stop the scripted server

		self.server.shutdown()
		self.server.server_close()

def chunk_final(pe=100, ev=5, reason="stop", **extra):

	# use to build a final chunk

	return {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": reason,
			"prompt_eval_count": pe, "eval_count": ev, "prompt_eval_duration": 2_000_000_000,
			"eval_duration": 500_000_000, "load_duration": 100_000_000, "total_duration": 3_000_000_000, **extra}

def chunks_text(*parts, **options):

	# use to build text chunks

	return [{"message": {"role": "assistant", "content": piece}, "done": False} for piece in parts] + [chunk_final(**options)]

def chunks_call(*calls, **options):

	# use to build tool call chunks

	return [{"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": call_list, "arguments": a}} for call_list, a in calls]}, "done": False},
			chunk_final(**options)]

# recording test interface

class StubInterface:
	def __init__(self, answers=None, verbosity=1):

		# use to record interface events

		self.answers, self.log, self.asked = list(answers or []), [], []
		self.configuration = {"verbosity": verbosity}
		self.streamed = []

	def stream(self, text):

		# use to print streamed text

		self.streamed.append(text)

	def stream_end(self):

		# use to finish the streamed line

		pass

	def information_show(self, text):

		# use to print a status note

		self.log.append(("info", text))

	def tool_announce(self, summary):

		# use to announce a tool call

		self.log.append(("start", summary))

	def result_show(self, raw, truncated, seconds):

		# use to show a tool result

		self.log.append(("result", truncated))

	def denial_show(self, summary, reason):

		# use to show a refused call

		self.log.append(("denied", reason))

	def approval_ask(self, summary, reason, diff):

		# use to ask for approval

		self.asked.append((summary, reason))
		return self.answers.pop(0) if self.answers else "no"
