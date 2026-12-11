# shared test helpers

import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ada_agent import configuration as module_configuration  # noqa: E402
from ada_agent import filesystem as module_filesystem  # noqa: E402
from ada_agent import ollama as module_ollama  # noqa: E402
from ada_agent import permissions as module_permissions  # noqa: E402
from ada_agent.filesystem import Workspace  # noqa: E402
from ada_agent.tools import Tools  # noqa: E402

# no waiting between tries in tests

module_ollama.RETRY_DELAYS = (0, 0, 0)

def tree_make(directory_root: str, files: dict) -> None:

	# use to create files from a mapping

	for path_relative, content in files.items():
		path = os.path.join(directory_root, path_relative)
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "w") as handle:
			handle.write(content)

def file_read(path: str) -> str:

	# use to read a whole file

	with open(path) as handle:
		return handle.read()

def git_initialize(directory_root: str, is_added: bool = True) -> None:

	# use to create a test repository

	environment_variables = {**os.environ, "GIT_AUTHOR_NAME": "tester", "GIT_AUTHOR_EMAIL": "tester@example.com", "GIT_COMMITTER_NAME": "tester", "GIT_COMMITTER_EMAIL": "tester@example.com",
							 "GIT_CONFIG_GLOBAL": "/dev/null"}
	subprocess.run(["git", "init", "-q"], cwd=directory_root, check=True, env=environment_variables)
	if is_added:
		subprocess.run(["git", "add", "-A"], cwd=directory_root, check=True, env=environment_variables)
		subprocess.run(["git", "commit", "-qm", "initial commit"], cwd=directory_root, check=True, env=environment_variables)

# temporary configuration and workspace

class Environment:

	def __init__(self, files=None, git=False, configuration_override=None, permissions_override=None):

		# use to build a temporary workspace

		self.directory_temporary = tempfile.TemporaryDirectory()
		directory_base = os.path.realpath(self.directory_temporary.name)
		self.directory_root = os.path.join(directory_base, "root")
		self.directory_workspace = os.path.join(self.directory_root, "workspace")
		os.makedirs(self.directory_workspace)
		self.directory_configuration = os.path.join(directory_base, "configuration")
		self.directory_data = os.path.join(directory_base, "data")
		os.makedirs(self.directory_configuration)
		os.environ["ADA_CONFIGURATION_DIRECTORY"], os.environ["ADA_DATA_DIRECTORY"] = self.directory_configuration, self.directory_data
		self.file_mounts = os.path.join(directory_base, "mounts")
		os.environ[module_filesystem.ENVIRONMENT_MOUNTS] = self.file_mounts
		tree_make(self.directory_workspace, files or {})
		if git:
			git_initialize(self.directory_workspace)
		self.configuration, _ = module_configuration.configuration_load(None, {"roots": [self.directory_root], **(configuration_override or {})})
		self.workspace = Workspace(self.directory_workspace, self.configuration["roots"], self.directory_configuration,
								   paths_protected=module_configuration.paths_protected_list(self.configuration))
		data_permissions = {"version": 1, "autonomy": "guided", "defaults": {}, "rules": []}
		data_permissions.update(permissions_override or {})
		self.policy = module_permissions.Policy(data_permissions, self.workspace)
		self.tools = Tools(self.workspace, self.configuration, self.directory_data)

	def __enter__(self):

		# use to enter the environment

		return self

	def __exit__(self, *exception_information):

		# use to remove the environment

		os.environ.pop(module_filesystem.ENVIRONMENT_MOUNTS, None)
		self.directory_temporary.cleanup()

	def path_join(self, path_relative):

		# use to join a workspace path

		return os.path.join(self.directory_workspace, path_relative)

def environment_protect(environment, paths_relative: list) -> None:

	# use to protect workspace paths

	environment.configuration["protected_paths"] = [environment.path_join(path_relative) for path_relative in paths_relative]
	environment.workspace.paths_protected = module_configuration.paths_protected_list(environment.configuration)

# scripted ollama chat server

class MockOllama:

	def __init__(self, script, parameters="", models=None, is_parallel=False, rendered=None, loaded=None):

		# use to script chat replies, models answer the tags list, parallel answers overlapping requests together, rendered answers render-only requests

		self.script, self.requests = list(script), []
		self.parameters, self.shows = parameters, []
		self.rendered, self.renders = rendered, []
		self.models, self.loaded = models, loaded
		mock_server = self

		# scripted chat handler

		class Handler(BaseHTTPRequestHandler):
			def log_message(self, *arguments):

				# use to keep requests quiet

				pass

			def do_GET(self):

				# use to list models when some are given

				if self.path == "/api/ps" and mock_server.loaded is not None:
					self.send_response(200)
					self.end_headers()
					self.wfile.write(json.dumps({"models": [{"name": name_model} for name_model in mock_server.loaded]}).encode())
					return
				if self.path != "/api/tags" or mock_server.models is None:
					self.send_response(404)
					self.end_headers()
					return
				self.send_response(200)
				self.end_headers()
				self.wfile.write(json.dumps({"models": [{"name": name_model} for name_model in mock_server.models]}).encode())

			def do_POST(self):

				# use to answer a scripted request

				body_request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))

				# model settings never use the script

				if self.path == "/api/show":
					mock_server.shows.append(body_request)
					self.send_response(200)
					self.end_headers()
					self.wfile.write(json.dumps({"parameters": mock_server.parameters}).encode())
					return

				# rendering never uses the script, and answers nothing to render unless given

				if body_request.get("_debug_render_only"):
					mock_server.renders.append(body_request)
					self.send_response(200)
					self.end_headers()
					self.wfile.write(json.dumps({"_debug_info": {"rendered_template": mock_server.rendered(body_request)}} if mock_server.rendered else {}).encode())
					return
				mock_server.requests.append(body_request)
				if not mock_server.script:
					self.send_response(500)
					self.end_headers()
					self.wfile.write(b'{"error":"script exhausted"}')
					return
				entry_script = mock_server.script.pop(0)

				# status and body pair

				if isinstance(entry_script, tuple):
					self.send_response(entry_script[0])
					self.end_headers()
					self.wfile.write(json.dumps(entry_script[1]).encode())
					return
				self.send_response(200)
				self.send_header("Content-Type", "application/x-ndjson")
				self.end_headers()
				for chunk in entry_script:
					self.wfile.write((json.dumps(chunk) + "\n").encode())
					self.wfile.flush()

		self.server = (ThreadingHTTPServer if is_parallel else HTTPServer)(("127.0.0.1", 0), Handler)
		self.url = f"http://127.0.0.1:{self.server.server_port}"
		threading.Thread(target=self.server.serve_forever, daemon=True).start()

	def close(self):

		# use to stop the scripted server

		self.server.shutdown()
		self.server.server_close()

def chunk_final(count_prompt=100, count_generated=5, reason_done="stop", **fields_extra):

	# use to build a final chunk

	return {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": reason_done,
			"prompt_eval_count": count_prompt, "eval_count": count_generated, "prompt_eval_duration": 2_000_000_000,
			"eval_duration": 500_000_000, "load_duration": 100_000_000, "total_duration": 3_000_000_000, **fields_extra}

def chunks_text(*parts, **options):

	# use to build text chunks

	return [{"message": {"role": "assistant", "content": piece}, "done": False} for piece in parts] + [chunk_final(**options)]

def chunks_call(*calls, text="", **options):

	# use to build tool call chunks, text beside them

	return [{"message": {"role": "assistant", "content": text, "tool_calls": [{"function": {"name": name_tool, "arguments": arguments_tool}} for name_tool, arguments_tool in calls]}, "done": False},
			chunk_final(**options)]

# recording test interface

class StubInterface:
	def __init__(self, answers=None, verbosity=1):

		# use to record interface events

		self.answers, self.events, self.asked = list(answers or []), [], []
		self.configuration = {"verbosity": verbosity}
		self.streamed = []

	def stream(self, text):

		# use to print streamed text

		self.streamed.append(text)

	def stream_end(self):

		# use to finish the streamed line

		pass

	def information_show(self, text):

		# use to record a status note

		self.events.append(("info", text))

	def tool_announce(self, summary):

		# use to announce a tool call

		self.events.append(("start", summary))

	def result_show(self, text_raw, is_truncated, seconds_elapsed):

		# use to show a tool result

		self.events.append(("result", is_truncated))

	def denial_show(self, summary, reason):

		# use to show a refused call

		self.events.append(("denied", reason))

	def approval_ask(self, summary, reason, text_diff, details=None):

		# use to ask for approval

		self.asked.append((summary, reason))
		return self.answers.pop(0) if self.answers else "no"

	def approval_confirm(self, summary, kind_risk):

		# use to confirm always for a risky call

		self.asked.append(("confirm", summary, kind_risk))
		return (self.answers.pop(0) if self.answers else "no") == "yes"
