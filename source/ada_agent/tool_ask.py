# ask tool, answered by the agent

from __future__ import annotations

from .messages import DESCRIPTION_PARAMETER_QUESTION_OPTIONS, DESCRIPTION_TOOL_ASK, ERROR_ASK_UNAVAILABLE
from .tools_shared import PARAMETER_STRING, parameter, schema_function, summary_brief

NAME = "ask"

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_ASK, {
		"question": PARAMETER_STRING, "options": parameter("array", DESCRIPTION_PARAMETER_QUESTION_OPTIONS, items=PARAMETER_STRING),
	}, ["question"])

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_brief(NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use when nobody can answer

	return ERROR_ASK_UNAVAILABLE
