# job tool

from __future__ import annotations

from .messages import (DESCRIPTION_TOOL_JOB, DETAIL_JOB_RUNNING, DETAIL_SUMMARY_JOB_LIST, DETAIL_SUMMARY_JOB_STOP, ERROR_JOB_LISTED, ERROR_RUN_FAILED, RESULT_JOB,
	RESULT_JOB_NO_OUTPUT, RESULT_STANDARD_ERROR)
from .tools_shared import PARAMETER_BOOLEAN, PARAMETER_INTEGER, boolean_parse, integer_clamp, root_shorten, schema_function

NAME = "job"

# highest job number read

NUMBER_MAXIMUM = 10**6

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_JOB, {"number": PARAMETER_INTEGER, "stop": PARAMETER_BOOLEAN})

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = f"{NAME} {arguments.get('number') or DETAIL_SUMMARY_JOB_LIST}" + (DETAIL_SUMMARY_JOB_STOP if boolean_parse(arguments.get("stop")) else "")

def call_run(tools, arguments: dict) -> str:

	# use to read or stop a background command

	if arguments.get("number") in (None, ""):
		return tools.jobs.list_render()
	number = integer_clamp(arguments.get("number"), 0, 0, NUMBER_MAXIMUM)
	if boolean_parse(arguments.get("stop")):
		stopped = tools.jobs.stop(number)
		if stopped["error"]:
			return ERROR_RUN_FAILED.format(stopped['error'])
	result = tools.jobs.read(number, tools.configuration["shell_output_bytes"])
	if result["error"]:
		return ERROR_JOB_LISTED.format(result['error'], tools.jobs.list_render())
	status = DETAIL_JOB_RUNNING if result["returncode"] is None else (result["stopped"] or f"exit={result['returncode']}")
	body = result["output"].rstrip("\n") or RESULT_JOB_NO_OUTPUT
	if result["errors"].strip():
		body += RESULT_STANDARD_ERROR.format(result["errors"].rstrip("\n"))
	return RESULT_JOB.format(number, status, result['duration'], result['label'], root_shorten(body, tools.workspace.root))
