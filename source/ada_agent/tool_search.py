# search tool

from __future__ import annotations

from . import web as module_web
from .messages import DESCRIPTION_PARAMETER_SEARCH_COUNT, DESCRIPTION_TOOL_SEARCH, ERROR_RUN_FAILED, ERROR_SEARCH_QUERY, ERROR_WEB_OFF
from .tools_shared import LENGTH_SUMMARY, PARAMETER_STRING, integer_clamp, parameter, schema_function

NAME = "search"

# results asked for

COUNT_DEFAULT, COUNT_MAXIMUM = 5, 10

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_SEARCH, {"query": PARAMETER_STRING, "count": parameter("integer", DESCRIPTION_PARAMETER_SEARCH_COUNT)}, ["query"])

def tool_available(tools) -> bool:

	# use to offer the tool only with web turned on

	return bool(tools.configuration.get("web"))

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = f"{NAME} {arguments.get('url') or arguments.get('query') or ''}"[:LENGTH_SUMMARY]

def call_run(tools, arguments: dict) -> str:

	# use to search the web

	if not tools.configuration.get("web"):
		return ERROR_WEB_OFF
	query = arguments.get("query")
	if not isinstance(query, str) or not query.strip():
		return ERROR_SEARCH_QUERY
	try:
		return module_web.web_search(tools.configuration["search_url"], query.strip(), integer_clamp(arguments.get("count"), COUNT_DEFAULT, 1, COUNT_MAXIMUM))
	except module_web.WebError as error:
		return ERROR_RUN_FAILED.format(error)
