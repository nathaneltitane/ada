# slash commands of an interactive session

from __future__ import annotations

import os
import sys
import time

from . import configuration as module_configuration, memory as module_memory, ollama as module_ollama, screen as module_screen
from .instructions import instructions_load
from .session import SessionError
from .terminal import header_print
from .terminal_input import CHARACTER_PAGER, KEY_PAGE_UP, editor_find, editor_run, history_show
from .messages import (DETAIL_INSTALLED_NONE, DETAIL_TOPIC_DESCRIPTION, ERROR_COMMAND_UNKNOWN, ERROR_MODEL_MISSING, ERROR_MODEL_UNLOAD, ERROR_SESSION_MISSING,
	ERROR_TOPIC_EDITOR, ERROR_TOPIC_OPEN, FORMAT_SESSION_STORED, FORMAT_SESSION_TIME, ITEM_CONTEXT_MEASURED, ITEM_CONTEXT_PERCENT, ITEM_CONTEXT_TRIM,
	ITEM_CONTEXT_USE, ITEM_SESSIONS_COUNT, ITEM_SESSIONS_NONE, ITEM_SESSION_LINE, ITEM_SETTING, ITEM_TOPICS_HINT, ITEM_TOPICS_NONE, LABEL_CONTEXT,
	LABEL_DATA_DIRECTORY, LABEL_INSTALLED, LABEL_INSTRUCTIONS, LABEL_MEMORY, LABEL_MODEL, LABEL_SESSIONS, LABEL_SETTINGS, LABEL_SETTINGS_DIRECTORY,
	LABEL_STATE_OFF, LABEL_STATE_ON, LABEL_STATISTICS_LAST, LABEL_STATISTICS_SESSION, LABEL_TOPICS, LENGTH_SESSION_PREVIEW, MESSAGE_MODEL_SET,
	MESSAGE_MODEL_UNLOADED, MESSAGE_SESSION_RESUMED, MESSAGE_SESSION_SAVED, MESSAGE_SESSION_STARTED, MESSAGE_TOPIC_CREATED, MESSAGE_TOPIC_SAVED,
	MESSAGE_TOPIC_UNCHANGED, SEPARATOR_LISTED, SEPARATOR_VALUES, STATUS_UNLOAD_PROGRESS, UNIT_MESSAGE, VALUE_SETTING_NONE, WARNING_INSTRUCTIONS_KEPT,
	WARNING_MODEL_UNCHECKED, count_build, items_join)

HELP = """/help            show this help
/cd [directory]  switch directory and start a new session, a plain 'cd directory' works too
/statistics      statistics for the last request and the session, also /stats or /info
/context         context use, measured and estimated
/history         read back the conversation in a pager, also Page Up
/reset           start a fresh session in this directory
/save            save the session now, it also saves after every step
/sessions        list the sessions of this directory
/resume [id]     resume the latest or a given session
/model [model]   show or set the model for this session
/unload          free the model's memory, the next request loads it again
/configuration   settings and file locations, also /config
/memory [topic]  show the memory index, or edit a topic in your editor
/exit            end the session"""

# help for chat sessions

HELP_CHAT = "\n".join(line for line in HELP.splitlines() if not line.startswith(("/cd ", "/memory "))).replace(" in this directory", "").replace(" of this directory", "")

# commands for tab completion

COMMANDS = [line.split()[0] for line in HELP.splitlines()] + ["/quit"]

# short names people type

ALIASES = {"/stats": "/statistics", "/info": "/statistics", "/config": "/configuration"}
COMMANDS_CHAT = [line.split()[0] for line in HELP_CHAT.splitlines()] + ["/quit"]

# commands completion offers, set for the session

commands_active = COMMANDS

def command_complete(text, state):

	# use to complete slash commands

	import readline
	text_line = readline.get_line_buffer()
	if not text_line.startswith("/") or " " in text_line[:readline.get_begidx()]:
		return None
	list_matches = [command for command in commands_active if command.startswith(text)]
	return list_matches[state] if state < len(list_matches) else None

# readline setting for completion lists

CONFIGURATION_READLINE_AMBIGUOUS = "set show-all-if-ambiguous on"

def completion_setup(commands: list[str] = COMMANDS):

	# use to bind tab to slash command completion

	global commands_active
	commands_active = commands
	try:
		import readline
	except ImportError:
		return
	readline.set_completer(command_complete)

	# keep the slash inside the word

	readline.set_completer_delims(readline.get_completer_delims().replace("/", ""))
	readline.parse_and_bind("tab: complete")
	readline.parse_and_bind(CONFIGURATION_READLINE_AMBIGUOUS)

	# Page Up marks the draft and hands it back for the pager

	if module_screen.screen_active():
		readline.parse_and_bind(f'"{KEY_PAGE_UP}": "{CHARACTER_PAGER}\\n"')

def command_expand(command: str, commands: list[str]) -> str:

	# use to expand a unique short command, /stats runs /statistics

	command = ALIASES.get(command, command)
	if command in commands:
		return command
	matches = [name_command for name_command in commands if name_command.startswith(command)]
	return matches[0] if len(matches) == 1 else command

# settings the configuration command leaves out

SETTINGS_HIDDEN = ("system", "context_auto", "output_set")

def setting_format(value: object) -> str:

	# use to write a setting value as plain words

	if isinstance(value, bool):
		return LABEL_STATE_ON if value else LABEL_STATE_OFF
	if isinstance(value, (list, tuple)):
		return SEPARATOR_LISTED.join(str(item) for item in value) or VALUE_SETTING_NONE
	if isinstance(value, dict):
		return SEPARATOR_LISTED.join(ITEM_SETTING.format(name_item, setting_format(value_item)) for name_item, value_item in value.items()) or VALUE_SETTING_NONE
	if value is None or value == "":
		return VALUE_SETTING_NONE
	return str(value)

def session_line_build(entry_session: dict) -> str:

	# use to write one session as an item line

	text_updated = entry_session["updated"]
	try:
		text_updated = time.strftime(FORMAT_SESSION_TIME, time.strptime(text_updated, FORMAT_SESSION_STORED))
	except ValueError:
		pass
	items_session = [count_build(entry_session["messages"], *UNIT_MESSAGE), text_updated]
	if entry_session["preview"]:
		items_session.append(entry_session["preview"][:LENGTH_SESSION_PREVIEW])
	return items_join(ITEM_SESSION_LINE.format(entry_session["id"]), items_session)

TEMPLATE_TOPIC = "Write the rule or fact here.\n\n**Why:** the reason, in the user's list_words when there are some."

def memory_edit(name: str, interface) -> None:

	# use to edit or create a topic in the user's editor

	directory = module_configuration.memory_locate()
	try:
		module_memory.name_check(name)
	except module_memory.MemoryTopicError as error:
		interface.message_show("error", ERROR_TOPIC_OPEN.format(error))
		return
	command_editor = editor_find()
	if not command_editor:
		interface.message_show("error", ERROR_TOPIC_EDITOR)
		return
	path = os.path.join(directory, name + ".md")
	if os.path.isfile(path):
		editor_run(command_editor + [path])
		module_memory.index_sync(directory, name)
		interface.message_show("success", MESSAGE_TOPIC_SAVED.format(path), sys.stdout)
		return

	# draft a new topic in the cache

	directory_draft = os.path.join(module_configuration.data_locate(), "cache")
	path_draft = os.path.join(directory_draft, "memory-draft.md")
	text_template = module_memory.topic_format(name, DETAIL_TOPIC_DESCRIPTION, "feedback", "", TEMPLATE_TOPIC)
	os.makedirs(directory_draft, exist_ok=True)
	with open(path_draft, "w", encoding="utf-8") as handle:
		handle.write(text_template)
	editor_run(command_editor + [path_draft])
	with open(path_draft, encoding="utf-8") as handle:
		text = handle.read()
	if text == text_template or not text.strip():
		interface.information_show(MESSAGE_TOPIC_UNCHANGED)
		return
	os.makedirs(directory, exist_ok=True)
	os.replace(path_draft, path)
	module_memory.index_sync(directory, name)
	interface.message_show("success", MESSAGE_TOPIC_CREATED.format(path), sys.stdout)

def model_missing_text(name: str, names_installed: list[str]) -> str:

	# use to word a model that is not installed

	return ERROR_MODEL_MISSING.format(name, ", ".join(names_installed) or DETAIL_INSTALLED_NONE, module_ollama.command_model_install(name))

# one handler per slash command, given the session and the text after the command

def help_show(application, text_rest: str) -> None:

	# use to list the commands

	application.interface.output_show((HELP_CHAT if application.arguments.chat else HELP).splitlines(), is_wrapped=False)

def directory_change(application, text_rest: str) -> None:

	# use to move to another directory

	application.workspace_switch(text_rest.strip("'\""))

def statistics_lines_build(agent, context_limit: int, is_tools: bool) -> list[str]:

	# use to write the last request's and the session's statistics as lines

	lines_statistics = []
	if agent.last_turn:
		lines_statistics += agent.last_turn.total_lines(context_limit, LABEL_STATISTICS_LAST, is_tools)
	lines_statistics += agent.session_statistics.total_lines(context_limit, LABEL_STATISTICS_SESSION, is_tools)
	lines_statistics += agent.session_statistics.detail_lines(is_tools)
	return lines_statistics

def statistics_show(application, text_rest: str) -> None:

	# use to show the last request's and the session's statistics

	application.interface.output_show(statistics_lines_build(application.agent, application.configuration["context"], not application.arguments.chat))

def context_show(application, text_rest: str) -> None:

	# use to show how much of the context is used

	agent, configuration = application.agent, application.configuration
	count_estimate = agent.context.tokens_count(agent._messages_full())
	statistics = agent.last_turn
	items_context = [ITEM_CONTEXT_USE.format(count_estimate, configuration["context"]), ITEM_CONTEXT_PERCENT.format(100 * count_estimate / configuration["context"]),
					 ITEM_CONTEXT_TRIM.format(int(configuration["prune_at"] * 100)), count_build(len(agent.messages), *UNIT_MESSAGE)]
	if statistics and not statistics.context_estimated:
		items_context.append(ITEM_CONTEXT_MEASURED.format(statistics.latest_context_tokens))
	application.interface.output_show([items_join(LABEL_CONTEXT, items_context)])

def history_page(application, text_rest: str) -> None:

	# use to read back the conversation

	history_show()

def session_reset(application, text_rest: str) -> None:

	# use to start a fresh session, memory and project file read again

	application.session_persist()
	application.agent.state_reset()
	if application.workspace:
		try:
			application.agent.system, system_base, sources = instructions_load(application.configuration)
			application.system_source = SEPARATOR_VALUES.join([system_base] + sources)
		except module_configuration.ConfigurationError as error:
			application.interface.message_show("warning", WARNING_INSTRUCTIONS_KEPT.format(error))
	application.session = application.store.session_create(application.session_key_find(), application.configuration["model"])
	application.interface.message_show("success", MESSAGE_SESSION_STARTED.format(application.session["id"]), sys.stdout)

def session_save(application, text_rest: str) -> None:

	# use to save the session now

	application.session_persist()
	application.interface.message_show("success", MESSAGE_SESSION_SAVED.format(application.store.path_build(application.session["id"])), sys.stdout)

def sessions_lines_build(store, key_session: str, text_place: str) -> list[str]:

	# use to write the sessions of a place as lines

	list_sessions = store.sessions_list(key_session)
	lines_sessions = [items_join(LABEL_SESSIONS, [ITEM_SESSIONS_COUNT.format(len(list_sessions), text_place) if list_sessions else ITEM_SESSIONS_NONE.format(text_place)])]
	for entry_session in list_sessions[:COUNT_SESSIONS_SHOWN]:
		lines_sessions.append(session_line_build(entry_session))
	return lines_sessions

def sessions_show(application, text_rest: str) -> None:

	# use to list the sessions of this place

	application.interface.output_show(sessions_lines_build(application.store, application.session_key_find(), application.text_place))

def session_resume(application, text_rest: str) -> None:

	# use to resume the latest or a given session

	try:
		id_session = text_rest or application.store.latest_find(application.session_key_find())
		if not id_session:
			raise SessionError(ERROR_SESSION_MISSING.format(application.text_place))
		application.session_persist()
		application.session_load(id_session)
		application.interface.message_show("success", MESSAGE_SESSION_RESUMED.format(id_session, len(application.agent.messages)), sys.stdout)
	except SessionError as error:
		application.interface.message_show("error", str(error))

def model_set(application, text_rest: str) -> None:

	# use to show the model, or set it when it is installed

	configuration, interface = application.configuration, application.interface

	# installed models, none when unreachable

	names_installed = module_ollama.models_list(configuration)
	if text_rest and names_installed is not None and module_ollama.model_find(text_rest, names_installed) is None:
		interface.message_show("error", model_missing_text(text_rest, names_installed))
	elif text_rest:
		configuration["model"] = text_rest

		# zero context follows the model

		application.agent.context.limit = module_ollama.context_resolve(configuration)
		application.agent.context.calibration_reset()
		if names_installed is None:
			interface.message_show("warning", WARNING_MODEL_UNCHECKED.format(configuration["model"]))
		else:
			interface.message_show("success", MESSAGE_MODEL_SET.format(configuration["model"]), sys.stdout)
	else:
		lines_model = [items_join(LABEL_MODEL, [configuration["model"]])]
		if names_installed is not None:
			lines_model.append(items_join(LABEL_INSTALLED, names_installed or [DETAIL_INSTALLED_NONE]))
		interface.output_show(lines_model)

def model_unload(application, text_rest: str) -> None:

	# use to free the model's memory

	configuration, interface = application.configuration, application.interface
	if module_screen.screen_active():
		header_print(application.session_key_find(), application.session["id"], interface.color, STATUS_UNLOAD_PROGRESS, False)
	is_unloaded = module_ollama.model_unload(configuration)
	if module_screen.screen_active():
		header_print(application.session_key_find(), application.session["id"], interface.color)
	if is_unloaded:
		application.is_model_unloaded = True

		# nothing stays cached once the model is gone

		with application.agent.lock_measure:
			application.agent.prompt_previous = 0
		interface.message_show("success", MESSAGE_MODEL_UNLOADED.format(configuration["model"]), sys.stdout)
	else:
		interface.message_show("error", ERROR_MODEL_UNLOAD.format(configuration["host"]))

def memory_show(application, text_rest: str) -> None:

	# use to show the memory index, or edit a topic

	if text_rest:
		memory_edit(text_rest, application.interface)
		return
	directory_memory = module_configuration.memory_locate()
	text_index, _ = module_memory.index_read(directory_memory, 0)
	text_state = LABEL_STATE_ON if application.configuration["memory"] else LABEL_STATE_OFF
	lines_memory = [items_join(LABEL_MEMORY, [text_state, directory_memory])]
	lines_memory += text_index.splitlines() if text_index else [items_join(LABEL_TOPICS, [ITEM_TOPICS_NONE, ITEM_TOPICS_HINT])]
	application.interface.output_show(lines_memory)

def configuration_lines_build(configuration: dict, system_source: str) -> list[str]:

	# use to write the settings and file locations as lines

	return [items_join(LABEL_SETTINGS_DIRECTORY, [module_configuration.configuration_locate()]), items_join(LABEL_DATA_DIRECTORY, [module_configuration.data_locate()]),
			items_join(LABEL_INSTRUCTIONS, [system_source]),
			items_join(LABEL_SETTINGS, [ITEM_SETTING.format(name_setting, setting_format(value)) for name_setting, value in configuration.items() if name_setting not in SETTINGS_HIDDEN])]

def configuration_show(application, text_rest: str) -> None:

	# use to show settings and file locations

	application.interface.output_show(configuration_lines_build(application.configuration, application.system_source))

# commands that end the session

COMMANDS_EXIT = ("/exit", "/quit")

# sessions the sessions command lists

COUNT_SESSIONS_SHOWN = 20

# handler of each command, offered only where the session's command list has it

HANDLERS = {"/help": help_show, "/cd": directory_change, "/statistics": statistics_show, "/context": context_show, "/history": history_page, "/reset": session_reset,
			"/save": session_save, "/sessions": sessions_show, "/resume": session_resume, "/model": model_set, "/unload": model_unload, "/memory": memory_show,
			"/configuration": configuration_show}

def command_run(application, line_input: str, commands: list[str]) -> bool:

	# use to run a slash command, whether the session ends

	command, _, text_rest = line_input.partition(" ")
	text_rest = text_rest.strip()
	command = command_expand(command, commands)
	if command in COMMANDS_EXIT:
		return True
	handler = HANDLERS.get(command) if command in commands else None
	if handler is None:
		application.interface.message_show("error", ERROR_COMMAND_UNKNOWN.format(command))
		return False
	handler(application, text_rest)
	return False
