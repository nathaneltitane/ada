# project tool

from __future__ import annotations

from . import project as module_project
from .messages import DESCRIPTION_TOOL_PROJECT
from .tools_shared import schema_function

NAME = "project"

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_PROJECT, {})

def information_build(tools) -> dict:

	# use to identify the project with its checks

	information = dict(module_project.project_identify(tools.workspace, tools.directory_data))

	# configured checks come first

	names_configured = sorted(tools.configuration.get("verify", {}))
	information["verify"] = names_configured + [name for name in information["verify"] if name not in names_configured]
	information["verify_configured"] = names_configured
	return information

def call_run(tools, arguments: dict) -> str:

	# use to identify the project

	return module_project.summary_render(information_build(tools))
