# ollama chat requests

from __future__ import annotations

import http.client
import json
import re
import time
import urllib.parse
from typing import Callable

from .messages import (DETAIL_NO_DETAIL, ERROR_MODEL_NOT_INSTALLED, ERROR_SERVER_DETAIL, ERROR_SERVER_DROPPED, ERROR_SERVER_INCOMPLETE, ERROR_SERVER_NO_ATTEMPT,
	ERROR_SERVER_STATUS, ERROR_SERVER_TIMEOUT, ERROR_SERVER_UNREACHABLE, ERROR_SERVER_UNREACHABLE_SHORT, ERROR_SERVER_UNREADABLE,
	ERROR_VISION_NOT_INSTALLED, detail_format)

# request failure

class OllamaError(Exception):
	pass

# service not reachable

class OllamaUnreachableError(OllamaError):
	pass

# failure worth another try

class OllamaRetryError(OllamaError):
	pass

# seconds before each retry

RETRY_DELAYS = (1, 3, 8)

# status codes worth a retry

STATUS_RETRY = (500, 502, 503, 504)

# context when the model sets none

CONTEXT_FALLBACK = 16384

# the installer builds the assistant model from the base, without its vision part unless asked

MODEL_BASE = "qwen3.6:35b-a3b-coding"
MODEL_ASSISTANT = "ada"
SUFFIX_MODEL_VISION = "-vision"
COMMAND_MODEL_BUILD = "ada-install --model"
COMMAND_MODEL_BUILD_VISION = "ada-install --model --vision"
COMMAND_MODEL_PULL = "ollama pull {}"

PATTERN_CONTEXT = re.compile(r"^\s*num_ctx\s+(\d+)", re.M)

# shared start of every request: the server renders the prompt with a marker message, the text before that message is read alone

MARKER_PREFIX = "\u2063ada shared start\u2063"
PATTERN_SPECIAL = re.compile(r"<\|[^|<>\s]+\|>")
KEY_RENDER_ONLY = "_debug_render_only"
KEY_RENDER_INFO = "_debug_info"
KEY_RENDERED = "rendered_template"
PATH_CHAT = "/api/chat"
PATH_GENERATE = "/api/generate"
PATH_RUNNING = "/api/ps"
PATH_VERSION = "/api/version"
BYTES_ANSWER_LIMIT = 4_000_000

def messages_strip(messages: list[dict]) -> list[dict]:

	# use to drop private message fields

	return [{name_field: value_field for name_field, value_field in message.items() if not name_field.startswith("_")} for message in messages]

def chat_request(configuration: dict, messages: list[dict], tools: list[dict], on_content: Callable[[str], None] | None = None,
				 on_thinking: Callable[[str], None] | None = None) -> tuple[dict, dict]:

	# use to stream one chat request with retries

	for seconds_delay in RETRY_DELAYS + (None,):
		try:
			return _chat_attempt(configuration, messages, tools, on_content, on_thinking)
		except (OllamaRetryError, OllamaUnreachableError):

			# raise on the last try

			if seconds_delay is None:
				raise

			# wait before retrying

			time.sleep(seconds_delay)
	raise OllamaError(ERROR_SERVER_NO_ATTEMPT)

def command_model_install(name: str) -> str:

	# use to name the command that installs a model

	if name == MODEL_ASSISTANT:
		return COMMAND_MODEL_BUILD
	if name == MODEL_ASSISTANT + SUFFIX_MODEL_VISION:
		return COMMAND_MODEL_BUILD_VISION
	return COMMAND_MODEL_PULL.format(name)

def request_settings(configuration: dict) -> dict:

	# use to build the settings every request to the model shares, so none reloads it

	request = {
		"model": configuration["model"], "keep_alive": configuration["keep_alive"],
		"options": {"num_ctx": configuration["context"], "num_predict": configuration["output"], "temperature": configuration["temperature"]},
	}

	# set threads when configured

	if configuration.get("threads"):
		request["options"]["num_thread"] = configuration["threads"]

	# set thinking when configured

	if configuration.get("think") is not None:
		request["think"] = bool(configuration["think"])
	return request

def _request_send(configuration: dict, path: str, request: dict) -> dict:

	# use to send one request and read its whole answer

	url_parsed = urllib.parse.urlparse(configuration["host"])
	class_connection = http.client.HTTPSConnection if url_parsed.scheme == "https" else http.client.HTTPConnection
	connection = class_connection(url_parsed.hostname, url_parsed.port or (443 if url_parsed.scheme == "https" else 80), timeout=configuration["request_timeout"])
	try:
		try:
			connection.request("POST", path, json.dumps(request, separators=(",", ":")).encode(), {"Content-Type": "application/json"})
			response = connection.getresponse()
			body = response.read(BYTES_ANSWER_LIMIT)
		except (OSError, http.client.HTTPException) as error:
			raise OllamaError(ERROR_SERVER_UNREACHABLE_SHORT.format(configuration["host"], detail_format(error)))
	finally:
		connection.close()
	try:
		answer = json.loads(body or b"{}")
	except ValueError:
		raise OllamaError(ERROR_SERVER_UNREADABLE)
	if response.status != 200 or not isinstance(answer, dict) or answer.get("error"):
		raise OllamaError(ERROR_SERVER_STATUS.format(response.status, detail_format((answer.get("error") if isinstance(answer, dict) else None) or DETAIL_NO_DETAIL)))
	return answer

def prefix_render(configuration: dict, messages: list[dict], tools: list[dict]) -> str | None:

	# use to get the prompt text every request starts with, up to the special token before the first message that changes; None when the server cannot render

	request = {**request_settings(configuration), "messages": messages_strip(messages) + [{"role": "user", "content": MARKER_PREFIX}], "tools": tools,
			   "stream": False, KEY_RENDER_ONLY: True}
	answer = _request_send(configuration, PATH_CHAT, request)
	text_rendered = (answer.get(KEY_RENDER_INFO) or {}).get(KEY_RENDERED) if isinstance(answer.get(KEY_RENDER_INFO), dict) else None
	if not isinstance(text_rendered, str) or text_rendered.count(MARKER_PREFIX) != 1:
		return None

	# special tokens never merge with their neighbours, so the cut text reads as the same tokens as inside a full prompt

	index_marker = text_rendered.index(MARKER_PREFIX)
	ends_special = [match.end() for match in PATTERN_SPECIAL.finditer(text_rendered, 0, index_marker)]
	return text_rendered[:ends_special[-1]] if ends_special else None

def prompt_read(configuration: dict, prompt: str) -> dict:

	# use to read raw prompt text into the model's cache, with one token out, and return the timings

	request = request_settings({**configuration, "output": 1})
	request.pop("think", None)
	return _request_send(configuration, PATH_GENERATE, {**request, "prompt": prompt, "raw": True, "stream": False})

def _chat_attempt(configuration: dict, messages: list[dict], tools: list[dict], on_content: Callable[[str], None] | None = None,
				  on_thinking: Callable[[str], None] | None = None) -> tuple[dict, dict]:

	# use to stream one chat request once

	url_parsed = urllib.parse.urlparse(configuration["host"])
	request = {**request_settings(configuration), "messages": messages_strip(messages), "tools": tools, "stream": True}
	body_request = json.dumps(request, separators=(",", ":")).encode()
	class_connection = http.client.HTTPSConnection if url_parsed.scheme == "https" else http.client.HTTPConnection
	connection = class_connection(url_parsed.hostname, url_parsed.port or (443 if url_parsed.scheme == "https" else 80), timeout=configuration["request_timeout"])
	list_content, list_thinking, calls_tool, chunk_final = [], [], [], {}

	# track whether output started

	is_started = False
	try:
		try:
			connection.request("POST", "/api/chat", body_request, {"Content-Type": "application/json"})
			response = connection.getresponse()
		except (ConnectionError, OSError) as error:

			# do not retry a timeout

			if isinstance(error, TimeoutError):
				raise OllamaError(ERROR_SERVER_TIMEOUT.format(configuration["request_timeout"]))
			raise OllamaUnreachableError(ERROR_SERVER_UNREACHABLE.format(configuration["host"], detail_format(error)))
		if response.status != 200:
			text_detail = response.read(2000).decode("utf-8", "replace")
			try:
				text_detail = json.loads(text_detail).get("error", text_detail)
			except ValueError:
				pass
			if response.status == 404:
				raise OllamaError(ERROR_MODEL_NOT_INSTALLED.format(configuration["model"], command_model_install(configuration["model"])))

			# retry a busy service

			if response.status in STATUS_RETRY:
				raise OllamaRetryError(ERROR_SERVER_STATUS.format(response.status, detail_format(text_detail)))
			raise OllamaError(ERROR_SERVER_STATUS.format(response.status, detail_format(text_detail)))
		while True:
			try:
				line_response = response.readline()
			except (OSError, http.client.HTTPException) as error:

				# retry a drop before output

				class_error = OllamaError if is_started or isinstance(error, TimeoutError) else OllamaRetryError
				raise class_error(ERROR_SERVER_DROPPED.format(detail_format(error)))
			if not line_response:
				break
			line_response = line_response.strip()
			if not line_response:
				continue
			try:
				chunk_response = json.loads(line_response)
			except ValueError:
				raise OllamaError(ERROR_SERVER_UNREADABLE)
			if chunk_response.get("error"):
				raise OllamaError(ERROR_SERVER_DETAIL.format(detail_format(chunk_response["error"])))
			message_chunk = chunk_response.get("message") or {}

			# mark output as started

			if message_chunk.get("content") or message_chunk.get("thinking") or message_chunk.get("tool_calls"):
				is_started = True
			if message_chunk.get("content"):
				list_content.append(message_chunk["content"])
				if on_content:
					on_content(message_chunk["content"])

			# keep and show thinking

			if message_chunk.get("thinking"):
				list_thinking.append(message_chunk["thinking"])
				if on_thinking:
					on_thinking(message_chunk["thinking"])
			for call in message_chunk.get("tool_calls") or []:
				calls_tool.append(call)
			if chunk_response.get("done"):
				chunk_final = chunk_response
				break
	finally:
		connection.close()
	if not chunk_final:

		# retry an empty answer

		class_error = OllamaError if is_started else OllamaRetryError
		raise class_error(ERROR_SERVER_INCOMPLETE)
	message = {"role": "assistant", "content": "".join(list_content)}

	# reasoning goes back with the message

	if list_thinking:
		message["thinking"] = "".join(list_thinking)
	if calls_tool:
		message["tool_calls"] = calls_tool
	return message, chunk_final

def models_list(configuration: dict) -> list[str] | None:

	# use to list the installed models, none when unreachable

	url_parsed = urllib.parse.urlparse(configuration["host"])
	class_connection = http.client.HTTPSConnection if url_parsed.scheme == "https" else http.client.HTTPConnection
	connection = class_connection(url_parsed.hostname, url_parsed.port or (443 if url_parsed.scheme == "https" else 80), timeout=10)
	try:
		connection.request("GET", "/api/tags")
		response = connection.getresponse()
		if response.status != 200:
			return None
		information_tags = json.loads(response.read(5_000_000) or b"{}")
	except (OSError, http.client.HTTPException, ValueError):
		return None
	finally:
		connection.close()
	return sorted(str(entry_model.get("name") or "") for entry_model in information_tags.get("models") or [] if isinstance(entry_model, dict))

def connection_open(configuration: dict, seconds: int):

	# use to open a connection to the server

	url_parsed = urllib.parse.urlparse(configuration["host"])
	class_connection = http.client.HTTPSConnection if url_parsed.scheme == "https" else http.client.HTTPConnection
	return class_connection(url_parsed.hostname, url_parsed.port or (443 if url_parsed.scheme == "https" else 80), timeout=seconds)

def model_unload(configuration: dict) -> bool:

	# use to free the model's memory, false when Ollama did not answer

	return model_unload_named(configuration, configuration["model"])

def model_unload_named(configuration: dict, name: str) -> bool:

	# use to free one named model, false when Ollama did not confirm it

	connection = connection_open(configuration, 60)
	try:
		connection.request("POST", "/api/generate", json.dumps({"model": name, "keep_alive": 0}), {"Content-Type": "application/json"})
		response = connection.getresponse()
		response.read(1_000_000)
		return response.status == 200
	except (OSError, http.client.HTTPException):
		return False
	finally:
		connection.close()

def models_loaded_list(configuration: dict) -> list[str] | None:

	# use to list the models loaded now, none when unreachable

	connection = connection_open(configuration, 10)
	try:
		connection.request("GET", "/api/ps")
		response = connection.getresponse()
		if response.status != 200:
			return None
		information_loaded = json.loads(response.read(5_000_000) or b"{}")
	except (OSError, http.client.HTTPException, ValueError):
		return None
	finally:
		connection.close()
	if not isinstance(information_loaded, dict):
		return None
	return [str(entry_model.get("name") or entry_model.get("model") or "") for entry_model in information_loaded.get("models") or [] if isinstance(entry_model, dict)]

def models_unload(configuration: dict) -> tuple[list[str], list[str]] | None:

	# use to free every loaded model, the names unloaded and failed, none when the list is unreachable

	names_loaded = models_loaded_list(configuration)
	if names_loaded is None:
		return None
	names_unloaded, names_failed = [], []
	for name_loaded in names_loaded:
		(names_unloaded if model_unload_named(configuration, name_loaded) else names_failed).append(name_loaded)
	return names_unloaded, names_failed

def model_show(configuration: dict, name: str, seconds: int = 10) -> dict | None:

	# use to read what the server knows of one model, none when unreachable

	connection = connection_open(configuration, seconds)
	try:
		connection.request("POST", "/api/show", json.dumps({"model": name}).encode(), {"Content-Type": "application/json"})
		response = connection.getresponse()
		if response.status != 200:
			return None
		information_model = json.loads(response.read(2_000_000) or b"{}")
	except (OSError, http.client.HTTPException, ValueError):
		return None
	finally:
		connection.close()
	return information_model if isinstance(information_model, dict) else None

def json_read(configuration: dict, path: str, seconds: float) -> dict | None:

	# use to read one json answer from the server, none when unreachable or not an object

	connection = connection_open(configuration, seconds)
	try:
		connection.request("GET", path)
		response = connection.getresponse()
		if response.status != 200:
			return None
		information = json.loads(response.read(5_000_000) or b"{}")
	except (OSError, http.client.HTTPException, ValueError):
		return None
	finally:
		connection.close()
	return information if isinstance(information, dict) else None

def models_running_read(configuration: dict, seconds: float) -> list[dict] | None:

	# use to list the models loaded now with their sizes, none when unreachable

	information = json_read(configuration, PATH_RUNNING, seconds)
	if information is None:
		return None
	return [entry_model for entry_model in information.get("models") or [] if isinstance(entry_model, dict)]

def version_read(configuration: dict, seconds: float) -> str:

	# use to read the server version, empty when unreachable

	information = json_read(configuration, PATH_VERSION, seconds)
	return str((information or {}).get("version") or "")

def models_parents_list(configuration: dict, seconds: int = 10) -> dict[str, str] | None:

	# use to map each installed model to its parent, none when unreachable

	connection = connection_open(configuration, seconds)
	try:
		connection.request("GET", "/api/tags")
		response = connection.getresponse()
		if response.status != 200:
			return None
		information_tags = json.loads(response.read(5_000_000) or b"{}")
	except (OSError, http.client.HTTPException, ValueError):
		return None
	finally:
		connection.close()
	if not isinstance(information_tags, dict):
		return None
	parents = {}
	for entry_model in information_tags.get("models") or []:
		if isinstance(entry_model, dict):
			parents[str(entry_model.get("name") or "")] = str((entry_model.get("details") or {}).get("parent_model") or "")
	return parents

def model_find(name: str, names_installed: list[str]) -> str | None:

	# use to match a model name, a missing tag means latest

	if name in names_installed:
		return name
	name_tagged = name if ":" in name else name + ":latest"
	return name_tagged if name_tagged in names_installed else None

def context_resolve(configuration: dict) -> int:

	# use to read the context of the model

	# keep a configured context

	if not configuration.get("context_auto"):
		return configuration["context"]
	configuration["context"] = CONTEXT_FALLBACK
	url_parsed = urllib.parse.urlparse(configuration["host"])
	class_connection = http.client.HTTPSConnection if url_parsed.scheme == "https" else http.client.HTTPConnection
	connection = class_connection(url_parsed.hostname, url_parsed.port or (443 if url_parsed.scheme == "https" else 80), timeout=10)
	try:

		# ask for the model settings

		connection.request("POST", "/api/show", json.dumps({"model": configuration["model"]}).encode(), {"Content-Type": "application/json"})
		response = connection.getresponse()
		if response.status != 200:
			return configuration["context"]
		information_model = json.loads(response.read(2_000_000) or b"{}")
	except (OSError, http.client.HTTPException, ValueError):

		# keep the fallback on failure

		return configuration["context"]
	finally:
		connection.close()

	# read the context setting

	match_context = PATTERN_CONTEXT.search(str(information_model.get("parameters") or ""))
	if match_context and int(match_context.group(1)) >= 512:
		configuration["context"] = int(match_context.group(1))

	# limit the output to half the context

	configuration["output"] = min(configuration.get("output_set", configuration["output"]), configuration["context"] // 2)
	return configuration["context"]

def image_describe(configuration: dict, model: str, question: str, text_image: str) -> str:

	# use to ask a vision model about one image

	url_parsed = urllib.parse.urlparse(configuration["host"])
	class_connection = http.client.HTTPSConnection if url_parsed.scheme == "https" else http.client.HTTPConnection
	connection = class_connection(url_parsed.hostname, url_parsed.port or (443 if url_parsed.scheme == "https" else 80), timeout=configuration["request_timeout"])

	# unload the vision model right after

	request = {"model": model, "stream": False, "keep_alive": 0, "think": False,
			   "messages": [{"role": "user", "content": question, "images": [text_image]}],
			   "options": {"temperature": 0.1, "num_predict": 1024}}
	try:
		try:
			connection.request("POST", "/api/chat", json.dumps(request).encode(), {"Content-Type": "application/json"})
			response = connection.getresponse()
			body = response.read(2_000_000)
		except (OSError, http.client.HTTPException) as error:
			raise OllamaError(ERROR_SERVER_UNREACHABLE_SHORT.format(configuration["host"], detail_format(error)))
	finally:
		connection.close()
	try:
		answer = json.loads(body or b"{}")
	except ValueError:
		raise OllamaError(ERROR_SERVER_UNREADABLE)

	# report missing models plainly

	if response.status == 404:
		raise OllamaError(ERROR_VISION_NOT_INSTALLED.format(model, command_model_install(model)))
	if response.status != 200 or answer.get("error"):
		raise OllamaError(ERROR_SERVER_STATUS.format(response.status, detail_format(answer.get("error") or DETAIL_NO_DETAIL)))
	return ((answer.get("message") or {}).get("content") or "").strip()
