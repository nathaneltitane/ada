# ollama chat requests

from __future__ import annotations

import http.client
import json
import re
import time
import urllib.parse
from typing import Callable

from .messages import detail_format

# ollama request failure

class OllamaError(Exception):
	pass

# ollama service not answering at all

class OllamaUnreachableError(OllamaError):
	pass

# passing failure worth another try

class OllamaRetryError(OllamaError):
	pass

# seconds to wait before each new try

RETRY_DELAYS = (1, 3, 8)

# answer codes worth another try

STATUS_RETRY = (500, 502, 503, 504)

# context used when the model sets none

CONTEXT_FALLBACK = 16384

PATTERN_CONTEXT = re.compile(r"^\s*num_ctx\s+(\d+)", re.M)

def messages_strip(messages: list[dict]) -> list[dict]:

	# use to drop private message keys

	return [{key: value for key, value in item.items() if not key.startswith("_")} for item in messages]

def chat_request(configuration: dict, messages: list[dict], tools: list[dict], on_content: Callable[[str], None] | None = None,
				 on_thinking: Callable[[str], None] | None = None) -> tuple[dict, dict]:

	# use to stream one chat request with retries

	for delay in RETRY_DELAYS + (None,):
		try:
			return _chat_attempt(configuration, messages, tools, on_content, on_thinking)
		except (OllamaRetryError, OllamaUnreachableError):

			# last try passes the failure on

			if delay is None:
				raise

			# wait before the next try

			time.sleep(delay)
	raise OllamaError("Ollama error: no attempt made.")

def _chat_attempt(configuration: dict, messages: list[dict], tools: list[dict], on_content: Callable[[str], None] | None = None,
				  on_thinking: Callable[[str], None] | None = None) -> tuple[dict, dict]:

	# use to stream one chat request once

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

	# nothing shown yet, so a new try repeats nothing

	is_started = False
	try:
		try:
			connection.request("POST", "/api/chat", body, {"Content-Type": "application/json"})
			response = connection.getresponse()
		except (ConnectionError, OSError) as error:

			# a full time limit is not tried again

			if isinstance(error, TimeoutError):
				raise OllamaError(f"Ollama took too long: no answer within {configuration['request_timeout']} seconds. Raise 'request_timeout' or narrow the request.")
			raise OllamaUnreachableError(f"Ollama not reachable at {configuration['host']}: {detail_format(error)}. Check the service with 'systemctl status ollama'.")
		if response.status != 200:
			detail = response.read(2000).decode("utf-8", "replace")
			try:
				detail = json.loads(detail).get("error", detail)
			except ValueError:
				pass
			if response.status == 404:
				raise OllamaError(f"Model not installed: {configuration['model']}. Install it with 'ollama pull {configuration['model']}'.")

			# loading or overloaded service gets another try

			if response.status in STATUS_RETRY:
				raise OllamaRetryError(f"Ollama error: {response.status}, {detail_format(detail)}.")
			raise OllamaError(f"Ollama error: {response.status}, {detail_format(detail)}.")
		while True:
			try:
				line = response.readline()
			except (OSError, http.client.HTTPException) as error:

				# a drop before any output gets another try

				error_class = OllamaError if is_started or isinstance(error, TimeoutError) else OllamaRetryError
				raise error_class(f"Connection to Ollama dropped: {detail_format(error)}.")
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

			# output reached the screen

			if message_chunk.get("content") or message_chunk.get("thinking") or message_chunk.get("tool_calls"):
				is_started = True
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

		# an empty cut answer gets another try

		error_class = OllamaError if is_started else OllamaRetryError
		raise error_class("Answer incomplete: it stopped before the end.")
	message = {"role": "assistant", "content": "".join(content)}
	if calls:
		message["tool_calls"] = calls
	return message, final

def context_resolve(configuration: dict) -> int:

	# use to read the context the model was built for

	# a set context stays

	if not configuration.get("context_auto"):
		return configuration["context"]
	configuration["context"] = CONTEXT_FALLBACK
	url = urllib.parse.urlparse(configuration["host"])
	connection_class = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
	connection = connection_class(url.hostname, url.port or (443 if url.scheme == "https" else 80), timeout=10)
	try:

		# ask ollama for the model file settings

		connection.request("POST", "/api/show", json.dumps({"model": configuration["model"]}).encode(), {"Content-Type": "application/json"})
		response = connection.getresponse()
		if response.status != 200:
			return configuration["context"]
		information = json.loads(response.read(2_000_000) or b"{}")

	# unreachable or unreadable keeps the fallback

	except (OSError, http.client.HTTPException, ValueError):
		return configuration["context"]
	finally:
		connection.close()

	# take num_ctx from the model file

	match = PATTERN_CONTEXT.search(str(information.get("parameters") or ""))
	if match and int(match.group(1)) >= 512:
		configuration["context"] = int(match.group(1))

	# answers keep half the context for the prompt

	configuration["output"] = min(configuration.get("output_set", configuration["output"]), configuration["context"] // 2)
	return configuration["context"]
