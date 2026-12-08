# task tool, run by the agent as a helper

from __future__ import annotations

from .messages import DESCRIPTION_PARAMETER_TASK_PROMPT, DESCRIPTION_TOOL_TASK, ERROR_TASK_UNAVAILABLE
from .tools_shared import parameter, schema_function, summary_brief

NAME = "task"

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_TASK, {
		"prompt": parameter("string", DESCRIPTION_PARAMETER_TASK_PROMPT),
	}, ["prompt"])

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_brief(NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use when helpers are unavailable

	return ERROR_TASK_UNAVAILABLE
