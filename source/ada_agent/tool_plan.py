# plan tool

from __future__ import annotations

from .messages import DESCRIPTION_TOOL_PLAN, ERROR_PLAN_ITEMS, ERROR_PLAN_LONG, RESULT_PLAN_HEADER, RESULT_PLAN_NONE
from .tools_shared import PARAMETER_STRING, schema_function, summary_brief

NAME = "plan"

# item states and their marks

STATUSES_ITEM = ("pending", "active", "done")
MARKS_STATUS = {"done": "[x]", "active": "[>]", "pending": "[ ]"}

# plan size limits

COUNT_ITEMS_MAXIMUM = 30
LENGTH_ITEM = 200

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_PLAN, {
		"items": {"type": "array", "items": {"type": "object", "properties": {"text": PARAMETER_STRING, "status": {"type": "string", "enum": list(STATUSES_ITEM)}}, "required": ["text", "status"]}},
	})

def plan_render(plan: list[dict]) -> str:

	# use to show the task list

	if not plan:
		return RESULT_PLAN_NONE
	count_done = sum(1 for item in plan if item["status"] == "done")
	return RESULT_PLAN_HEADER.format(count_done, len(plan)) + "\n".join(f"{MARKS_STATUS[item['status']]} {item['text']}" for item in plan)

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_brief(NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use to keep the task list

	items = arguments.get("items")
	if items is not None:
		if not isinstance(items, list) or not all(isinstance(item, dict) and isinstance(item.get("text"), str) and item.get("text").strip() for item in items):
			return ERROR_PLAN_ITEMS
		if len(items) > COUNT_ITEMS_MAXIMUM:
			return ERROR_PLAN_LONG
		plan = []
		for item in items:

			# unknown states start pending

			status = item.get("status") if item.get("status") in STATUSES_ITEM else "pending"
			plan.append({"text": " ".join(item["text"].split())[:LENGTH_ITEM], "status": status})
		tools.plan = plan
	return plan_render(tools.plan)
