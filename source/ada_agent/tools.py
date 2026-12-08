# agent tools: registry, shared state and dispatch

from __future__ import annotations

from functools import partial

from . import configuration as module_configuration
from . import (tool_ask, tool_diagnostics, tool_edit, tool_fetch, tool_git, tool_glob, tool_grep, tool_image, tool_job, tool_list, tool_memory, tool_plan, tool_project,
	tool_read, tool_search, tool_shell, tool_symbol, tool_task, tool_trash, tool_verify, tool_write)
from .filesystem import PathError, Workspace
from .messages import DETAIL_PREFLIGHT_ERROR, ERROR_RUN_ARGUMENTS, ERROR_RUN_EXCEPTION, ERROR_RUN_FAILED, ERROR_RUN_UNKNOWN
from .sandbox import Jobs
from .tools_shared import plan_key_build

# every tool module in schema order, kept stable for the prompt cache

MODULES_TOOL = (tool_project, tool_plan, tool_ask, tool_task, tool_list, tool_glob, tool_grep, tool_symbol, tool_read, tool_edit, tool_write, tool_trash, tool_git,
				tool_shell, tool_job, tool_verify, tool_diagnostics, tool_image, tool_fetch, tool_search, tool_memory)

# modules by tool name

MODULES_BY_NAME = {module.NAME: module for module in MODULES_TOOL}

# schemas offered to the model

TOOLS = [module.SCHEMA for module in MODULES_TOOL]
TOOL_NAMES = [module.NAME for module in MODULES_TOOL]

# tools the helper may use

TOOLS_HELPER = {tool_project.NAME, tool_list.NAME, tool_glob.NAME, tool_grep.NAME, tool_symbol.NAME, tool_read.NAME, tool_git.NAME, tool_diagnostics.NAME}

class Tools:
	def __init__(self, workspace: Workspace, configuration: dict, directory_data: str, directory_memory: str | None = None):

		# use to set up the tools

		self.workspace, self.configuration, self.directory_data = workspace, configuration, directory_data
		self.directory_memory = directory_memory if configuration.get("memory") else None
		self.identity_git = None

		# approved edit plans

		self.plans_pending: dict[str, dict] = {}

		# user's version of a proposed file

		self.contents_edited: dict[str, str] = {}

		# paths edit and write may change

		self.paths_read: set[str] = set()

		# the model's task list

		self.plan: list[dict] = []

		# shell folder and variables kept between calls

		self.shell_directory = ""
		self.shell_environment: dict[str, str] = {}
		self.jobs = Jobs()

		# one handler per tool, bound to this state

		self.handlers = {module.NAME: partial(module.call_run, self) for module in MODULES_TOOL}

	def definitions_available(self) -> list[dict]:

		# use to offer only usable tools

		return [module.SCHEMA for module in MODULES_TOOL if not hasattr(module, "tool_available") or module.tool_available(self)]

	def limits_build(self) -> dict:

		# use to gather sandbox limits, paths and caps

		return {"paths_readonly": self.workspace.protected_inside_list(), "memory_megabytes": int(self.configuration.get("sandbox_memory_megabytes") or 0),
				"processes": int(self.configuration.get("sandbox_processes") or 0), "paths_mounted": module_configuration.sandbox_paths_list(self.configuration)[0]}

	def verify_names(self) -> list[str]:

		# use to list check names, configured first

		try:
			return list(tool_project.information_build(self)["verify"])

		# fall back to configured checks

		except Exception:
			return sorted(self.configuration.get("verify", {}))

	def content_edited_set(self, arguments: dict, text: str) -> None:

		# use to take the user's version of a proposed file

		self.contents_edited = {plan_key_build(arguments): text}

	def call_preflight(self, name: str, arguments: dict) -> dict:

		# use to classify a call before running

		result_preflight = {"policy_tool": name, "policy_args": arguments, "destructive": False, "summary": name, "diff": ""}
		preflight = getattr(MODULES_BY_NAME.get(name), "call_preflight", None)
		try:
			if preflight:
				preflight(self, arguments, result_preflight)

		# preflight never crashes the loop

		except Exception as error:
			result_preflight["summary"] += DETAIL_PREFLIGHT_ERROR.format(error)
		return result_preflight

	def tool_run(self, name: str, arguments: dict) -> str:

		# use to run one tool safely

		handler = self.handlers.get(name)
		if handler is None:
			return ERROR_RUN_UNKNOWN.format(name)
		if not isinstance(arguments, dict):
			return ERROR_RUN_ARGUMENTS
		try:
			return handler(arguments)
		except PathError as error:
			return ERROR_RUN_FAILED.format(error)
		except OSError as error:
			return ERROR_RUN_FAILED.format(error.strerror or error)

		# report failures to the model

		except Exception as error:
			return ERROR_RUN_EXCEPTION.format(type(error).__name__, error)
