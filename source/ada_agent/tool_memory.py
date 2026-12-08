# memory tool

from __future__ import annotations

import difflib

from . import memory as module_memory
from .messages import (DESCRIPTION_PARAMETER_MEMORY_NAME, DESCRIPTION_TOOL_MEMORY, ERROR_MEMORY_OFF, ERROR_MEMORY_OPERATION, ERROR_RUN_FAILED, RESULT_MEMORY_NONE)
from .tools_shared import LINES_DIFF, PARAMETER_STRING, parameter, schema_function

NAME = "memory"

# operations and topic kinds

OPERATIONS = ("list", "read", "save", "forget")
KINDS_TOPIC = ("user", "feedback", "project", "reference")

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_MEMORY, {
		"operation": {"type": "string", "enum": list(OPERATIONS)},
		"name": parameter("string", DESCRIPTION_PARAMETER_MEMORY_NAME), "description": PARAMETER_STRING,
		"kind": {"type": "string", "enum": list(KINDS_TOPIC)}, "keywords": PARAMETER_STRING, "content": PARAMETER_STRING,
	}, ["operation"])

def tool_available(tools) -> bool:

	# use to offer the tool only with memory turned on

	return bool(tools.directory_memory)

def diff_build(tools, arguments: dict) -> str:

	# use to show what a save changes

	name = arguments.get("name")
	try:
		before = module_memory.topic_read(tools.directory_memory, name)
	except module_memory.MemoryTopicError:
		before = ""
	after = module_memory.topic_format(str(name), " ".join(str(arguments.get("description") or "").split()), str(arguments.get("kind") or ""),
									   " ".join(str(arguments.get("keywords") or "").split()), str(arguments.get("content") or ""))
	return "\n".join(list(difflib.unified_diff(before.splitlines(), after.splitlines(), "a", "b", lineterm="", n=1))[2:2 + LINES_DIFF])

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call and show a save

	result_preflight["summary"] = f"{NAME} {arguments.get('operation')} {arguments.get('name') or ''}".strip()
	result_preflight["policy_args"] = {"operation": arguments.get("operation")}
	if arguments.get("operation") == "save" and tools.directory_memory:
		result_preflight["diff"] = diff_build(tools, arguments)

def call_run(tools, arguments: dict) -> str:

	# use to list, read, save or forget a memory topic

	if not tools.directory_memory:
		return ERROR_MEMORY_OFF
	operation = arguments.get("operation")
	try:
		if operation == "list":
			topics = module_memory.topics_list(tools.directory_memory)
			return "\n".join(f"{topic['name']} [{topic['kind'] or '?'}]: {topic['description']}" for topic in topics) or RESULT_MEMORY_NONE
		if operation == "read":
			return module_memory.topic_read(tools.directory_memory, arguments.get("name"))
		if operation == "save":
			return module_memory.topic_save(tools.directory_memory, arguments.get("name"), arguments.get("description"), arguments.get("kind"),
											arguments.get("content"), arguments.get("keywords") or "")
		if operation == "forget":
			return module_memory.topic_forget(tools.directory_memory, arguments.get("name"))
	except module_memory.MemoryTopicError as error:
		return ERROR_RUN_FAILED.format(error)
	return ERROR_MEMORY_OPERATION.format(operation)
