# instructions and project context for a workspace

from __future__ import annotations

import sys
import time

from . import configuration as module_configuration, memory as module_memory, output as module_output, symbols as module_symbols
from .filesystem import Workspace
from .messages import (SEPARATOR_VALUES, STATUS_MAP_DONE, STATUS_MAP_PROGRESS, UNIT_FILES, UNIT_SECONDS_DECIMAL)

# shortest wait worth showing, for the mapping line and the model's wait

SECONDS_WAITING_SHOWN = 1.0

# ADA's own files, so a question about its settings is answered from them and not from another tool's directory

PROMPT_DIRECTORIES_OWN = "Your own files as ADA: settings, instructions (system.md) and approvals in {configuration}, memory in {memory}, sessions, logs and library in {data}."

class MapProgress:

	# use to show the mapping as it happens, on one line overwritten in place

	def __init__(self, root: str, stream=None):
		self.root, self.stream = root, stream or sys.stdout
		self.time_started = time.monotonic()
		self.count_files, self.is_shown = 0, False

	def __call__(self, count_files: int) -> None:

		# use to redraw the line once the mapping takes long enough to notice

		self.count_files = count_files
		seconds = time.monotonic() - self.time_started
		if not self.stream.isatty() or seconds < SECONDS_WAITING_SHOWN:
			return
		self.is_shown = True
		module_output.text_write("\r\033[K" + module_output.message_format("information", self.text_build(STATUS_MAP_PROGRESS, seconds), module_output.color_check(self.stream)), self.stream)

	def text_build(self, text_action: str, seconds: float) -> str:

		# use to word the line

		return f"{text_action} {self.root}{SEPARATOR_VALUES}{UNIT_FILES.format(self.count_files)}{SEPARATOR_VALUES}{UNIT_SECONDS_DECIMAL.format(seconds)}"

	def finish(self) -> None:

		# use to leave the final count and time once a line was shown

		if self.is_shown:
			module_output.text_write("\r\033[K" + module_output.message_format("information", self.text_build(STATUS_MAP_DONE, time.monotonic() - self.time_started),
																			  module_output.color_check(self.stream)) + "\n", self.stream)

def instructions_load(configuration: dict) -> tuple[str, str, list[str]]:

	# use to build the base instructions, the project context waits for a workspace call

	system, system_source = module_configuration.prompt_load(configuration)
	directories = PROMPT_DIRECTORIES_OWN.format(configuration=module_configuration.configuration_locate(), memory=module_configuration.memory_locate(), data=module_configuration.data_locate())
	text, sources = module_memory.instructions_build("\n\n".join(part for part in (system, directories) if part), configuration, module_configuration.memory_locate())
	return text, system_source, sources

def workspace_context_load(configuration: dict, workspace: Workspace) -> tuple[str, list[str]]:

	# use to read the project instructions and map the repository from the symbol index, once a request works in the workspace

	progress = MapProgress(workspace.root)
	text_map = module_symbols.map_build(workspace, module_configuration.data_locate(), int(configuration.get("repository_map_characters") or 0),
										progress=progress, is_any=configuration.get("mode") == module_configuration.MODE_LENIENT)
	progress.finish()
	return module_memory.workspace_context_build(workspace.root, configuration, text_map)
