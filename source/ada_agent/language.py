# language server diagnostics

from __future__ import annotations

import json
import os
import selectors
import shutil
import signal
import subprocess
import time
import urllib.parse
from .messages import DETAIL_SEVERITY_DEFAULT, ERROR_DIAGNOSTICS_FAILED, ERROR_DIAGNOSTICS_LATE, ERROR_DIAGNOSTICS_NONE, ERROR_DIAGNOSTICS_START, RESULT_DIAGNOSTICS_CLEAN, RESULT_DIAGNOSTICS_HIDDEN

# executable search path inside the sandbox

PATH_SANDBOX = "/usr/local/bin:/usr/bin:/bin"

# known servers by file extension, first found wins

SERVERS_KNOWN: list[tuple[tuple[str, ...], list[str]]] = [
	((".py", ".pyi"), ["pyright-langserver", "--stdio"]),
	((".py", ".pyi"), ["basedpyright-langserver", "--stdio"]),
	((".py", ".pyi"), ["pylsp"]),
	((".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh"), ["clangd"]),
	((".rs",), ["rust-analyzer"]),
	((".go",), ["gopls"]),
	((".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"), ["typescript-language-server", "--stdio"]),
	((".sh", ".bash"), ["bash-language-server", "start"]),
]

LANGUAGE_IDS = {".py": "python", ".pyi": "python", ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
				".rs": "rust", ".go": "go", ".ts": "typescript", ".tsx": "typescriptreact", ".js": "javascript", ".jsx": "javascriptreact",
				".mjs": "javascript", ".cjs": "javascript", ".sh": "shellscript", ".bash": "shellscript"}
SEVERITIES = {1: "error", 2: "warning", 3: "information", 4: "hint"}

def server_find(configured: dict, extension: str, path_search: str = PATH_SANDBOX) -> list[str] | None:

	# use to pick a server for a file type

	# configured servers come first

	for extensions, argv in configured.items():
		if extension in [item.strip() for item in extensions.split(",")] and isinstance(argv, list) and argv:
			return list(argv)

	# then installed known servers

	for extensions, argv in SERVERS_KNOWN:
		if extension in extensions and shutil.which(argv[0], path=path_search):
			return list(argv)
	return None

def servers_available(configured: dict, path_search: str = PATH_SANDBOX) -> bool:

	# use to tell whether any server exists

	return bool(configured) or any(shutil.which(argv[0], path=path_search) for _, argv in SERVERS_KNOWN)

# json rpc over standard input and output

class Connection:
	def __init__(self, process: subprocess.Popen):

		# use to wrap a server process

		self.process = process
		self.buffer = b""
		self.number_next = 1
		self.selector = selectors.DefaultSelector()
		self.selector.register(process.stdout, selectors.EVENT_READ)

	def send(self, message: dict) -> None:

		# use to send one framed message

		body = json.dumps({"jsonrpc": "2.0", **message}).encode("utf-8")
		self.process.stdin.write(b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
		self.process.stdin.flush()

	def request(self, method: str, parameters: dict) -> int:

		# use to send a numbered request

		number = self.number_next
		self.number_next += 1
		self.send({"id": number, "method": method, "params": parameters})
		return number

	def receive(self, deadline: float) -> dict | None:

		# use to read one message before the deadline

		while True:

			# a whole frame may already be buffered

			index_header = self.buffer.find(b"\r\n\r\n")
			if index_header >= 0:
				length = 0
				for line in self.buffer[:index_header].split(b"\r\n"):
					name, _, value = line.partition(b":")
					if name.strip().lower() == b"content-length":
						length = int(value.strip() or 0)
				if len(self.buffer) >= index_header + 4 + length:
					body = self.buffer[index_header + 4:index_header + 4 + length]
					self.buffer = self.buffer[index_header + 4 + length:]
					try:
						return json.loads(body.decode("utf-8", "replace"))
					except ValueError:
						continue

			# otherwise wait for more bytes

			seconds_remaining = deadline - time.monotonic()
			if seconds_remaining <= 0 or not self.selector.select(seconds_remaining):
				return None
			bytes_chunk = os.read(self.process.stdout.fileno(), 65536)
			if not bytes_chunk:
				return None
			self.buffer += bytes_chunk

	def close(self) -> None:

		# use to end the server

		self.selector.close()
		try:
			os.killpg(self.process.pid, signal.SIGKILL)
		except (ProcessLookupError, PermissionError):
			pass
		try:
			self.process.wait(timeout=5)
		except subprocess.TimeoutExpired:  # pragma: no cover
			pass
		for pipe in (self.process.stdin, self.process.stdout):
			try:
				pipe.close()
			except OSError:
				pass

def server_reply(connection: Connection, message: dict) -> None:

	# use to answer server requests

	method = message.get("method")

	# settings requests get empty answers

	if method == "workspace/configuration":
		items = (message.get("params") or {}).get("items") or []
		connection.send({"id": message["id"], "result": [None] * len(items)})
	else:
		connection.send({"id": message["id"], "result": None})

def diagnostics_collect(prepared: dict, root: str, path: str, text: str, timeout: float) -> tuple[list[dict], str]:

	# use to run a server and collect diagnostics

	try:
		process = subprocess.Popen(prepared["command"], cwd="/", env=prepared["environment"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
								stderr=subprocess.DEVNULL, start_new_session=True, preexec_fn=prepared["function_preexecute"])
	except OSError as error:
		return [], ERROR_DIAGNOSTICS_START.format(error)
	connection = Connection(process)
	uri_root, uri_file = "file://" + urllib.parse.quote(root), "file://" + urllib.parse.quote(path)
	deadline = time.monotonic() + timeout
	diagnostics, is_received, note = [], False, ""
	try:

		# open the session

		number_initialize = connection.request("initialize", {
			"processId": None, "rootUri": uri_root, "rootPath": root, "workspaceFolders": [{"uri": uri_root, "name": os.path.basename(root)}],
			"capabilities": {"textDocument": {"publishDiagnostics": {"relatedInformation": False}, "synchronization": {"didSave": False}},
							 "workspace": {"configuration": True, "workspaceFolders": True}},
		})
		while True:
			message = connection.receive(deadline)
			if message is None:
				return [], ERROR_DIAGNOSTICS_LATE
			if message.get("id") == number_initialize and "method" not in message:
				break
			if "id" in message and "method" in message:
				server_reply(connection, message)
		connection.send({"method": "initialized", "params": {}})

		# open the file

		extension = os.path.splitext(path)[1].lower()
		connection.send({"method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri_file, "languageId": LANGUAGE_IDS.get(extension, "plaintext"), "version": 1, "text": text}}})

		# keep the last report

		deadline_settle = deadline
		while True:
			message = connection.receive(min(deadline, deadline_settle))
			if message is None:
				break
			if "id" in message and "method" in message:
				server_reply(connection, message)
				continue
			if message.get("method") == "textDocument/publishDiagnostics" and (message.get("params") or {}).get("uri") == uri_file:
				diagnostics, is_received = message["params"].get("diagnostics") or [], True
				deadline_settle = time.monotonic() + 1.5
		if not is_received:
			note = ERROR_DIAGNOSTICS_NONE.format(timeout)
		else:

			# say goodbye politely

			try:
				connection.request("shutdown", {})
				connection.send({"method": "exit"})
			except OSError:
				pass
	except (OSError, ValueError) as error:
		note = ERROR_DIAGNOSTICS_FAILED.format(error)
	finally:
		connection.close()
	return diagnostics, note

def diagnostics_render(path_relative: str, diagnostics: list[dict], limit: int = 50) -> str:

	# use to format diagnostics

	if not diagnostics:
		return RESULT_DIAGNOSTICS_CLEAN.format(path_relative)
	lines = []
	for item in sorted(diagnostics, key=lambda entry: (entry.get("severity") or 9, ((entry.get("range") or {}).get("start") or {}).get("line", 0)))[:limit]:
		start = (item.get("range") or {}).get("start") or {}
		severity = SEVERITIES.get(item.get("severity"), DETAIL_SEVERITY_DEFAULT)
		source = f" [{item['source']}]" if item.get("source") else ""
		message = " ".join(str(item.get("message") or "").split())[:300]
		lines.append(f"{path_relative}:{start.get('line', 0) + 1}:{start.get('character', 0) + 1}: {severity}: {message}{source}")
	counts = {}
	for item in diagnostics:
		counts[SEVERITIES.get(item.get("severity"), DETAIL_SEVERITY_DEFAULT)] = counts.get(SEVERITIES.get(item.get("severity"), DETAIL_SEVERITY_DEFAULT), 0) + 1
	header = ", ".join(f"{count} {name}" for name, count in counts.items())
	return header + "\n" + "\n".join(lines) + ("\n" + RESULT_DIAGNOSTICS_HIDDEN.format(len(diagnostics) - limit) if len(diagnostics) > limit else "")
