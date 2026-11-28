# ollama chat requests

from __future__ import annotations

import http.client
import json
import urllib.parse
from typing import Callable

from .messages import detail_format

# ollama request failure

class OllamaError(Exception):
	pass

# ollama service not answering at all

class OllamaUnreachableError(OllamaError):
	pass

def messages_strip(messages: list[dict]) -> list[dict]:

	# use to drop private message keys

	return [{key: value for key, value in item.items() if not key.startswith("_")} for item in messages]

def chat_request(configuration: dict, messages: list[dict], tools: list[dict], on_content: Callable[[str], None] | None = None,
				 on_thinking: Callable[[str], None] | None = None) -> tuple[dict, dict]:

	# use to stream one chat request

	url = urllib.parse.urlparse(configuration["host"])
	request = {
		"model": configuration["model"], "messages": messages_strip(messages), "tools": tools, "stream": True,
		"keep_alive": configuration["keep_alive"],
		"options": {"num_ctx": configuration["context"], "num_predict": configuration["output"], "temperature": configuration["temperature"]},
	}

	# threads only when set - the model keeps its own otherwise

	if configuration.get("threads"):
		request["options"]["num_thread"] = configuration["threads"]

	# thinking asked for or turned off - the model decides when left out

	if configuration.get("think") is not None:
		request["think"] = bool(configuration["think"])
	body = json.dumps(request, separators=(",", ":")).encode()
	conn_cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
	connection = conn_cls(url.hostname, url.port or (443 if url.scheme == "https" else 80), timeout=configuration["request_timeout"])
	content, calls, final = [], [], {}
	try:
		try:
			connection.request("POST", "/api/chat", body, {"Content-Type": "application/json"})
			response = connection.getresponse()
		except (ConnectionError, OSError) as error:
			raise OllamaUnreachableError(f"Ollama not reachable at {configuration['host']}: {detail_format(error)}. Check the service with 'systemctl status ollama'.")
		if response.status != 200:
			detail = response.read(2000).decode("utf-8", "replace")
			try:
				detail = json.loads(detail).get("error", detail)
			except ValueError:
				pass
			if response.status == 404:
				raise OllamaError(f"Model not installed: {configuration['model']}. Install it with 'ollama pull {configuration['model']}'.")
			raise OllamaError(f"Ollama error: {response.status}, {detail_format(detail)}.")
		while True:
			try:
				line = response.readline()
			except (OSError, http.client.HTTPException) as error:
				raise OllamaError(f"Connection to Ollama dropped: {detail_format(error)}.")
			if not line:
				break
			line = line.strip()
			if not line:
				continue
			try:
				chunk = json.loads(line)
			except ValueError:
				raise OllamaError("Ollama answer unreadable: malformed data.")
			if chunk.get("error"):
				raise OllamaError(f"Ollama error: {detail_format(chunk['error'])}.")
			message_chunk = chunk.get("message") or {}
			if message_chunk.get("content"):
				content.append(message_chunk["content"])
				if on_content:
					on_content(message_chunk["content"])

			# thinking is shown when asked for, never kept

			if message_chunk.get("thinking") and on_thinking:
				on_thinking(message_chunk["thinking"])
			for call in message_chunk.get("tool_calls") or []:
				calls.append(call)
			if chunk.get("done"):
				final = chunk
				break
	finally:
		connection.close()
	if not final:
		raise OllamaError("Answer incomplete: it stopped before the end.")
	message = {"role": "assistant", "content": "".join(content)}
	if calls:
		message["tool_calls"] = calls
	return message, final
