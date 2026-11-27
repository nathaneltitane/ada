# ollama chat requests

from __future__ import annotations

import http.client
import json
import urllib.parse
from typing import Callable

# ollama request failure

class OllamaError(Exception):
	pass

def messages_strip(messages: list[dict]) -> list[dict]:

	# use to drop private message keys

	return [{key: value for key, value in item.items() if not key.startswith("_")} for item in messages]

def chat_request(configuration: dict, messages: list[dict], tools: list[dict], on_content: Callable[[str], None] | None = None) -> tuple[dict, dict]:

	# use to stream one chat request

	url = urllib.parse.urlparse(configuration["host"])
	body = json.dumps({
		"model": configuration["model"], "messages": messages_strip(messages), "tools": tools, "stream": True,
		"keep_alive": configuration["keep_alive"],
		"options": {"num_ctx": configuration["context"], "num_predict": configuration["output"], "temperature": configuration["temperature"]},
	}, separators=(",", ":")).encode()
	conn_cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
	connection = conn_cls(url.hostname, url.port or (443 if url.scheme == "https" else 80), timeout=configuration["request_timeout"])
	content, calls, final = [], [], {}
	try:
		try:
			connection.request("POST", "/api/chat", body, {"Content-Type": "application/json"})
			response = connection.getresponse()
		except (ConnectionError, OSError) as error:
			raise OllamaError(f"cannot reach Ollama at {configuration['host']} ({error}). Is the service running? (systemctl status ollama)")
		if response.status != 200:
			detail = response.read(2000).decode("utf-8", "replace")
			try:
				detail = json.loads(detail).get("error", detail)
			except ValueError:
				pass
			hint = f" Pull it with: ollama pull {configuration['model']}" if response.status == 404 else ""
			raise OllamaError(f"Ollama returned HTTP {response.status}: {detail}.{hint}")
		while True:
			try:
				line = response.readline()
			except (OSError, http.client.HTTPException) as error:
				raise OllamaError(f"connection to Ollama lost mid-response: {error}")
			if not line:
				break
			line = line.strip()
			if not line:
				continue
			try:
				chunk = json.loads(line)
			except ValueError:
				raise OllamaError("malformed streaming data from Ollama")
			if chunk.get("error"):
				raise OllamaError(f"Ollama error: {chunk['error']}")
			message_chunk = chunk.get("message") or {}
			if message_chunk.get("content"):
				content.append(message_chunk["content"])
				if on_content:
					on_content(message_chunk["content"])

			# discard thinking output

			for call in message_chunk.get("tool_calls") or []:
				calls.append(call)
			if chunk.get("done"):
				final = chunk
				break
	finally:
		connection.close()
	if not final:
		raise OllamaError("response ended before completion (no 'done' chunk)")
	message = {"role": "assistant", "content": "".join(content)}
	if calls:
		message["tool_calls"] = calls
	return message, final
