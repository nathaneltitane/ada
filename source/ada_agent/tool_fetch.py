# fetch tool

from __future__ import annotations

from . import web as module_web
from .messages import DESCRIPTION_PARAMETER_FETCH_START, DESCRIPTION_TOOL_FETCH, ERROR_FETCH_URL, ERROR_RUN_FAILED, ERROR_WEB_OFF
from .tools_shared import LENGTH_SUMMARY, PARAMETER_STRING, integer_clamp, parameter, schema_function

NAME = "fetch"

# furthest character a page is read from

CHARACTER_LAST = 10**9

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_FETCH, {"url": PARAMETER_STRING, "start": parameter("integer", DESCRIPTION_PARAMETER_FETCH_START)}, ["url"])

def tool_available(tools) -> bool:

	# use to offer the tool only with web turned on

	return bool(tools.configuration.get("web"))

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = f"{NAME} {arguments.get('url') or arguments.get('query') or ''}"[:LENGTH_SUMMARY]

def call_run(tools, arguments: dict) -> str:

	# use to read a web page

	if not tools.configuration.get("web"):
		return ERROR_WEB_OFF
	url = arguments.get("url")
	if not isinstance(url, str) or not url.strip():
		return ERROR_FETCH_URL
	try:
		return module_web.page_fetch(url.strip(), integer_clamp(arguments.get("start"), 0, 0, CHARACTER_LAST))
	except module_web.WebError as error:
		return ERROR_RUN_FAILED.format(error)
