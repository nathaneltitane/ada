# command line: options, opening the place, the session and its requests

from __future__ import annotations

import argparse
import atexit
import json
import os
import re
import shlex
import signal
import sys
import threading
import time

from . import __version__, configuration as module_configuration, ollama as module_ollama, output as module_output, permissions as module_permissions
from . import optimize as module_optimize, panels as module_panels, screen as module_screen
from .agent import KIND_APPROVAL, KIND_CONTEXT_FULL, KIND_DONE, KIND_LENGTH, KIND_STEP_LIMIT, Agent
from .commands import COMMANDS, COMMANDS_CHAT, command_run, completion_setup, configuration_lines_build, model_missing_text, sessions_lines_build, statistics_lines_build
from .filesystem import OutsideRootsError, PathError, Workspace
from .instructions import SECONDS_WAITING_SHOWN, instructions_load, workspace_context_load
from .messages import (DETAIL_DONE, DETAIL_FAILED, DETAIL_INSTRUCTIONS_CHAT, DETAIL_INTERRUPTED, DETAIL_PLACE_CHAT, DETAIL_PLACE_DIRECTORY, DETAIL_SETTINGS_READY,
	DETAIL_STOP_APPROVAL, DETAIL_STOP_CONTEXT_FULL, DETAIL_STOP_LENGTH, DETAIL_STOP_STEP_LIMIT, DETAIL_UNCHECKED, DETAIL_WORKSPACE_READY,
	COUNT_ROWS_MINIMUM, ERROR_EXIT_ONLY_CONFLICT, ERROR_ROOT_REFUSED, ERROR_SANDBOX_START, ERROR_SAVE_EMPTY, ERROR_SESSION_MISSING, ERROR_SESSION_SAVE, ERROR_TYPE_BOOLEAN, ERROR_TYPE_DURATION,
	ERROR_UNEXPECTED, ERROR_UNLOAD_FAILED, ERROR_UNLOAD_LIST, FORMAT_STATUS_CODE, FORMAT_STATUS_MESSAGE, HELP_DESCRIPTION, HELP_GROUP_PROFILE, HELP_OPTION_CHAT, HELP_OPTION_CODE, HELP_OPTION_CONFIGURATION, HELP_OPTION_IGNORE,
	HELP_OPTION_MODEL, HELP_OPTION_NO_SESSION, HELP_OPTION_OPTIMIZE, HELP_OPTION_PRELOAD, HELP_OPTION_PROMPT, HELP_OPTION_RESUME,
	HELP_OPTION_ROOT, HELP_OPTION_SAVE, HELP_OPTION_SESSIONS, HELP_OPTION_STATISTICS, HELP_OPTION_THINK, HELP_OPTION_UNLOAD, HELP_OPTION_VERBOSITY, HELP_OPTION_WORKSPACE, HELP_ARGUMENT_MODEL, LABEL_ITEM_APPROVALS, LABEL_ITEM_BYTES,
	LABEL_ITEM_GENERATED, LABEL_ITEM_INFERENCE, LABEL_ITEM_TOOLS, LABEL_ITEM_WAITING, LABEL_PRELOAD, LABEL_PRELOAD_SHARED, MODE_OPTIMIZE_MODEL, MODES_OPTIMIZE, LABEL_STOP_APPROVAL,
	LABEL_STOP_CONTEXT_FULL, LABEL_STOP_LENGTH, LABEL_STOP_STEP_LIMIT, LABEL_TIMING_LOAD, LABEL_TIMING_PROMPT, MESSAGE_MODEL_LOADED,
	MESSAGE_PRELOAD_BACKGROUND, MESSAGE_READY, MESSAGE_SETTINGS_SAVED, MESSAGE_STEPS_REPAIRED, MESSAGE_UNLOAD_DONE, MESSAGE_UNLOAD_NONE, SECONDS_TICKER, SEPARATOR_VALUES, STATUS_DONE,
	STATUS_FAILED, STATUS_INTERRUPTED, STATUS_LOAD_PROGRESS, STATUS_PRELOAD_PENDING, STATUS_PRELOAD_PROGRESS, STATUS_PRELOAD_REQUESTED,
	STATUS_REQUEST_PROGRESS, STATUS_STOPPED, STATUS_UNCHECKED, TICKER_ELAPSED, UNIT_PASS, UNIT_SECONDS_DECIMAL, UNIT_TOOL, WARNING_PRELOAD_FAILED,
	count_build, detail_format)
from .ollama import OllamaError, OllamaUnreachableError
from .sandbox import sandbox_check
from .session import SessionError, SessionStore
from .statistics import Statistics
from .terminal import WORKSPACE_CHAT, Terminal, elapsed_build, header_print
from .terminal_input import echo_restore, echo_set, input_read, screen_redraw_setup, trust_ask
from .tools import Tools

# preload wait for ollama

SECONDS_OLLAMA_WAIT = 120
SECONDS_OLLAMA_RETRY = 5

# exit codes of a request: done, stopped or failed, and stopped by Ctrl+C as shells report it

CODE_DONE = 0
CODE_STOPPED = 1
CODE_FAILED = 1
CODE_INTERRUPTED = 130

# signals that end ADA from outside, the terminal closing and a stop request, and the shells' exit code base for a signal

SIGNALS_END = (signal.SIGHUP, signal.SIGTERM)
CODE_SIGNAL_BASE = 128

# label and reason of each early stop

STOPS_SHOWN = {
	KIND_CONTEXT_FULL: (LABEL_STOP_CONTEXT_FULL, DETAIL_STOP_CONTEXT_FULL),
	KIND_LENGTH: (LABEL_STOP_LENGTH, DETAIL_STOP_LENGTH),
	KIND_APPROVAL: (LABEL_STOP_APPROVAL, DETAIL_STOP_APPROVAL),
	KIND_STEP_LIMIT: (LABEL_STOP_STEP_LIMIT, DETAIL_STOP_STEP_LIMIT),
}


def outcome_build(result: dict) -> tuple[str, str, str, int]:

	# use to find the status, message kind, message line and exit code of a finished request

	if result["kind"] == KIND_DONE and result["checked"]:
		return STATUS_DONE, "information", DETAIL_DONE, CODE_DONE
	if result["kind"] == KIND_DONE:
		return STATUS_UNCHECKED, "warning", DETAIL_UNCHECKED, CODE_DONE
	label_stop, detail_stop = STOPS_SHOWN[result["kind"]]
	return STATUS_STOPPED.format(label_stop), "warning", detail_stop.format(result["value"]), CODE_STOPPED


# the two modes, and the short option of a setting

MODE_CHAT = "chat"
MODE_CODE = "code"
FORMAT_STATISTICS_JSON = "json"
FORMAT_STATISTICS_TEXT = "text"
FORMATS_STATISTICS = (FORMAT_STATISTICS_JSON, FORMAT_STATISTICS_TEXT)
OPTIONS_SHORT_SETTINGS = {"threads": "-e"}

# options that stand on their own, one at a time

# latest session and the shape of a session id

RESUME_LATEST = "latest"
PATTERN_ID_SESSION = re.compile(r"^[0-9]{8}-[0-9]{6}-")

NAMES_EXIT_ONLY = ("preload", "unload", "sessions", "configuration", "optimize")

# errors that keep a place from opening

ERRORS_OPEN = (module_configuration.ConfigurationError, PathError, module_permissions.PermissionsError)

def parser_build() -> argparse.ArgumentParser:

	# use to define the options

	parser = argparse.ArgumentParser(prog="ada", description=HELP_DESCRIPTION)
	parser.add_argument("--workspace", "-w", help=HELP_OPTION_WORKSPACE)
	parser.add_argument("--model", "-m", help=HELP_OPTION_MODEL)
	parser.add_argument("--chat", "-a", dest="mode_agent", action="store_const", const=MODE_CHAT, help=HELP_OPTION_CHAT)
	parser.add_argument("--code", "-c", dest="mode_agent", action="store_const", const=MODE_CODE, help=HELP_OPTION_CODE)
	parser.add_argument("--think", "-t", nargs="?", const="true", choices=("true", "false"), help=HELP_OPTION_THINK)
	parser.add_argument("--resume", "-r", nargs="?", const=RESUME_LATEST, metavar="ID", help=HELP_OPTION_RESUME)
	parser.add_argument("--prompt", "-p", help=HELP_OPTION_PROMPT)
	parser.add_argument("--verbosity", "-v", type=int, choices=range(0, 4), help=HELP_OPTION_VERBOSITY)
	parser.add_argument("--statistics", "-i", choices=FORMATS_STATISTICS, metavar="FORMAT", help=HELP_OPTION_STATISTICS)
	parser.add_argument("--no-session", "-n", action="store_true", help=HELP_OPTION_NO_SESSION)
	parser.add_argument("--optimize", "-o", nargs="?", const=MODE_OPTIMIZE_MODEL, choices=MODES_OPTIMIZE, metavar="MODE", help=HELP_OPTION_OPTIMIZE)
	parser.add_argument("--preload", "-l", action="store_true", help=HELP_OPTION_PRELOAD)
	parser.add_argument("--unload", "-u", action="store_true", help=HELP_OPTION_UNLOAD)
	parser.add_argument("--sessions", action="store_true", help=HELP_OPTION_SESSIONS)
	parser.add_argument("--configuration", action="store_true", help=HELP_OPTION_CONFIGURATION)
	parser.add_argument("--version", "-V", action="version", version=f"ada {__version__}")
	parser.add_argument("name_model", nargs="?", metavar="MODEL", help=HELP_ARGUMENT_MODEL)

	# one option per setting

	group_profile = parser.add_argument_group("profile", HELP_GROUP_PROFILE)
	for name_setting, (kind, text_help) in module_configuration.PROFILE_OPTIONS.items():
		names_option = ["--" + name_setting.replace("_", "-"), *OPTIONS_SHORT_SETTINGS.get(name_setting, "").split()]
		if kind in module_configuration.CHOICES:
			group_profile.add_argument(*names_option, choices=module_configuration.CHOICES[kind], help=text_help)
		else:
			group_profile.add_argument(*names_option, type=PROFILE_TYPES[kind], metavar=kind.upper(), help=text_help)
	group_profile.add_argument("--root", action="append", metavar="DIRECTORY", help=HELP_OPTION_ROOT)
	group_profile.add_argument("--ignore", action="append", metavar="PATTERN", help=HELP_OPTION_IGNORE)
	group_profile.add_argument("--save", "-s", action="store_true", help=HELP_OPTION_SAVE)
	return parser

def arguments_parse(argv: list[str] | None = None) -> argparse.Namespace:

	# use to read the command line, the chat flag true only when chat was the last mode given

	arguments = parser_build().parse_args(argv)
	arguments.chat = arguments.mode_agent == MODE_CHAT

	# a word after --resume that is no session id names the model

	if arguments.resume not in (None, RESUME_LATEST) and not PATTERN_ID_SESSION.match(arguments.resume) and arguments.name_model is None:
		arguments.name_model, arguments.resume = arguments.resume, RESUME_LATEST

	# the model named last on the line, unless --model was given

	if arguments.name_model and not arguments.model:
		arguments.model = arguments.name_model
	return arguments

def keep_alive_type(text: str):

	# use to check a keep-alive value

	value = module_configuration.keep_alive_parse(text)
	if value is None:
		raise argparse.ArgumentTypeError(ERROR_TYPE_DURATION.format(text))
	return value

def boolean_type(text: str) -> bool:

	# use to read true or false

	if text.lower() in ("true", "on", "yes"):
		return True
	if text.lower() in ("false", "off", "no"):
		return False
	raise argparse.ArgumentTypeError(ERROR_TYPE_BOOLEAN.format(text))

PROFILE_TYPES = {"number": int, "decimal": float, "text": str, "duration": keep_alive_type, "boolean": boolean_type}

def overrides_collect(arguments: argparse.Namespace) -> dict:

	# use to gather the settings given on the command line

	overrides = {name_setting: getattr(arguments, name_setting) for name_setting in module_configuration.PROFILE_OPTIONS}
	overrides["model"] = arguments.model
	overrides["verbosity"] = arguments.verbosity
	if arguments.think:
		overrides["think"] = arguments.think == "true"
	return {name_setting: value for name_setting, value in overrides.items() if value is not None}

def lists_collect(arguments: argparse.Namespace) -> dict:

	# use to gather the directories and patterns added

	lists = {}
	if arguments.root:
		lists["roots"] = [os.path.realpath(os.path.expanduser(path_root)) for path_root in arguments.root]
	if arguments.ignore:
		lists["ignore"] = list(arguments.ignore)
	return lists

def error_report(message: str, code: int = 2) -> int:

	# use to print an error

	module_output.message_print("error", message)
	return code

def models_unload_run(overrides: dict) -> int:

	# use to unload every loaded model and report each

	try:
		configuration = module_configuration.configuration_load(None, overrides)[0]
	except module_configuration.ConfigurationError as error:
		return error_report(str(error))
	result_unload = module_ollama.models_unload(configuration)
	if result_unload is None:
		return error_report(ERROR_UNLOAD_LIST.format(configuration["host"]), 1)
	names_unloaded, names_failed = result_unload
	if not names_unloaded and not names_failed:
		module_output.message_print("information", MESSAGE_UNLOAD_NONE, sys.stdout)
	for name_unloaded in names_unloaded:
		module_output.message_print("success", MESSAGE_UNLOAD_DONE.format(name_unloaded), sys.stdout)
	for name_failed in names_failed:
		error_report(ERROR_UNLOAD_FAILED.format(name_failed), 1)
	return 1 if names_failed else 0

def sessions_print(arguments: argparse.Namespace, store: SessionStore, path_workspace: str) -> int:

	# use to list the sessions of the directory or the chats, then exit

	key_session, text_place = (WORKSPACE_CHAT, DETAIL_PLACE_CHAT) if arguments.chat else (path_workspace, DETAIL_PLACE_DIRECTORY)
	module_output.output_print(sessions_lines_build(store, key_session, text_place), sys.stdout)
	return 0

def configuration_print(application: CommandLine) -> int:

	# use to show the settings in effect and the file locations, then exit

	arguments = application.arguments
	try:
		configuration, warnings = application.configuration_open(application.path_workspace if not arguments.chat and os.path.isdir(application.path_workspace) else None)
		system_source = DETAIL_INSTRUCTIONS_CHAT if arguments.chat else instructions_load(configuration)[1]
	except module_configuration.ConfigurationError as error:
		return error_report(str(error))
	for warning in warnings:
		module_output.message_print("warning", warning)
	module_output.output_print(configuration_lines_build(configuration, system_source), sys.stdout)
	return 0

def model_preload_wait(agent: Agent, configuration: dict, path_workspace: str) -> int:

	# use to preload once ollama answers

	time_deadline = time.monotonic() + SECONDS_OLLAMA_WAIT
	while True:
		try:
			seconds, _ = agent.preload()
		except OllamaError as error:

			# wait only for a missing service

			if not isinstance(error, OllamaUnreachableError) or time.monotonic() > time_deadline:
				return error_report(str(error), 1)
			time.sleep(SECONDS_OLLAMA_RETRY)
			continue
		module_output.message_print("information", MESSAGE_MODEL_LOADED.format(configuration["model"], path_workspace, seconds), sys.stdout)
		return 0


# one run of ada: the place it works in, its session and its requests

class CommandLine:
	def __init__(self, arguments: argparse.Namespace, overrides: dict, lists: dict, store: SessionStore, path_workspace: str, is_interactive: bool):

		# use to keep what the run was started with

		self.arguments, self.overrides, self.lists, self.store = arguments, overrides, lists, store
		self.path_workspace, self.is_interactive = path_workspace, is_interactive

		# the place, its settings, interface and agent, set when one opens

		self.configuration: dict = {}
		self.workspace: Workspace | None = None
		self.system_source = ""
		self.interface: Terminal | None = None
		self.agent: Agent | None = None
		self.session: dict = {}
		self.text_place = DETAIL_PLACE_CHAT if arguments.chat else DETAIL_PLACE_DIRECTORY

		# an unloaded model loads again with the next request

		self.is_model_unloaded = False

		# how the last request ended

		self.is_interrupted = False
		self.code_request = CODE_DONE

	def configuration_open(self, path: str | None) -> tuple:

		# use to load the settings with the command line on top

		configuration, warnings = module_configuration.configuration_load(path, self.overrides)
		for name_setting, items_added in self.lists.items():
			configuration[name_setting] = configuration[name_setting] + [item_added for item_added in items_added if item_added not in configuration[name_setting]]
		return configuration, warnings

	def chat_open(self) -> tuple:

		# use to load everything for a chat

		configuration, warnings = self.configuration_open(None)
		for warning in warnings:
			module_output.message_print("warning", warning)

		# zero context reads the model

		module_ollama.context_resolve(configuration)
		interface = Terminal(configuration, interactive=self.is_interactive)
		agent = Agent(configuration, None, None, interface, "")
		return configuration, None, DETAIL_INSTRUCTIONS_CHAT, interface, agent

	def workspace_build(self, path: str, configuration: dict) -> Workspace:

		# use to open a directory, asking to trust one outside the roots

		def workspace_create() -> Workspace:

			# use to open the directory with the protected paths

			return Workspace(path, configuration["roots"], module_configuration.configuration_locate(), configuration["ignore"], module_configuration.paths_protected_list(configuration))

		try:
			return workspace_create()
		except OutsideRootsError as error:

			# the whole system is never trusted

			if not self.is_interactive or error.path == os.sep:
				raise
			answer_trust = trust_ask(error.path)
			if answer_trust == "no":
				raise

			# always keeps it for good, yes for this session

			if answer_trust == "always":
				module_configuration.root_add(error.path)
			configuration["roots"].append(error.path)
			self.lists.setdefault("roots", []).append(error.path)

			# retry with the new root

			return workspace_create()

	def workspace_open(self, path: str) -> tuple:

		# use to load everything for one directory

		configuration, warnings = self.configuration_open(path if os.path.isdir(path) else None)
		workspace = self.workspace_build(path, configuration)
		policy = module_permissions.Policy(module_permissions.permissions_load(module_configuration.configuration_locate(), workspace.root), workspace, module_configuration.configuration_locate(),
										   configuration["approvals"])
		system, system_source, sources = instructions_load(configuration)
		for warning in warnings:
			module_output.message_print("warning", warning)

		# zero context reads the model

		module_ollama.context_resolve(configuration)
		interface = Terminal(configuration, interactive=self.is_interactive)
		agent = Agent(configuration, Tools(workspace, configuration, module_configuration.data_locate(), module_configuration.memory_locate()), policy, interface, system,
					  workspace_context=lambda: workspace_context_load(configuration, workspace))
		return configuration, workspace, SEPARATOR_VALUES.join([system_source] + sources), interface, agent

	def place_open(self) -> int | None:

		# use to open the chat or the first directory that opens, an exit code when none does

		arguments = self.arguments

		# login preload follows the newest session, so a chat loads what the next chat shares

		if arguments.preload and arguments.mode_agent is None and not arguments.workspace:
			list_sessions = self.store.sessions_list()
			arguments.chat = bool(list_sessions) and list_sessions[0]["workspace"] == WORKSPACE_CHAT
			self.text_place = DETAIL_PLACE_CHAT if arguments.chat else DETAIL_PLACE_DIRECTORY

		# preload picks a trusted directory

		list_candidates = [self.path_workspace]
		if arguments.chat:
			list_candidates = []
		elif arguments.preload and not arguments.workspace:
			try:
				list_roots = module_configuration.configuration_load()[0]["roots"]
			except module_configuration.ConfigurationError as error:
				return error_report(str(error))
			list_candidates = [entry_session["workspace"] for entry_session in self.store.sessions_list() if os.path.isdir(entry_session["workspace"])] + list_roots + [self.path_workspace]
		if arguments.chat:
			try:
				self.place_set(self.chat_open())
			except module_configuration.ConfigurationError as error:
				return error_report(str(error))
		error_last = None
		for path_candidate in list_candidates:
			try:
				self.place_set(self.workspace_open(path_candidate))
				return None
			except ERRORS_OPEN as error:
				error_last = error
		if list_candidates:
			return error_report(str(error_last))
		return None

	def place_set(self, result_open: tuple) -> None:

		# use to make an opened place the current one

		self.configuration, self.workspace, self.system_source, self.interface, self.agent = result_open

		# the panels follow the settings of the current place

		if module_screen.state_screen["panels"] is not None:
			module_screen.state_screen["panels"].configuration = self.configuration

	def session_key_find(self) -> str:

		# use to find the session key

		return self.workspace.root if self.workspace else WORKSPACE_CHAT

	def session_load(self, id_session: str) -> None:

		# use to continue a saved session

		self.session = self.store.session_load(id_session, self.session_key_find())
		self.agent.messages = self.session["messages"]
		self.agent.session_statistics = Statistics.dictionary_load(self.session.get("statistics", {}))

	def session_persist(self) -> None:

		# use to save the session

		if self.arguments.no_session:
			return
		self.session["messages"] = self.agent.messages
		self.session["statistics"] = self.agent.session_statistics.dictionary_create()
		self.session["model"] = self.configuration["model"]
		try:
			self.store.session_save(self.session)
		except OSError as error:
			self.interface.message_show("error", ERROR_SESSION_SAVE.format(detail_format(error)))

	def header_show(self, root: str, text_status: str = "", is_final: bool = True) -> None:

		# use to draw the session line

		header_print(root, self.session["id"], self.interface.color, text_status, is_final)

	def model_preload(self, root: str, is_spaced: bool = True) -> None:

		# use to preload the model, its progress shown in the session line

		if not self.configuration["preload_seconds"] or not sys.stdin.isatty() or not sys.stderr.isatty() or not sys.stdout.isatty():
			self.header_show(root)
			return
		result_preload: dict = {}
		event_finished = threading.Event()
		event_shared = threading.Event()

		def preload_run() -> None:

			# use to preload in the background

			try:
				result_preload["seconds"], result_preload["timings"] = self.agent.preload(lambda busy: event_shared.set() if busy else event_shared.clear())
			except Exception as error:
				result_preload["error"] = error
			event_finished.set()

		text_ready = DETAIL_SETTINGS_READY if self.arguments.chat else DETAIL_WORKSPACE_READY
		settings_terminal = echo_set(False)
		try:
			self.header_show(root, f"{STATUS_PRELOAD_REQUESTED}{SEPARATOR_VALUES}{text_ready}", False)
			time_started = time.monotonic()
			threading.Thread(target=preload_run, daemon=True).start()
			index_ticker = 0
			while not event_finished.wait(SECONDS_TICKER):
				text_elapsed = elapsed_build(int(time.monotonic() - time_started))
				text_wait = STATUS_PRELOAD_PENDING if event_shared.is_set() else STATUS_PRELOAD_PROGRESS
				text_ticker = TICKER_ELAPSED[index_ticker % len(TICKER_ELAPSED)]
				index_ticker += 1
				self.header_show(root, f"{text_wait}{SEPARATOR_VALUES}{text_elapsed} {text_ticker}", False)
		except KeyboardInterrupt:
			self.header_show(root)
			self.interface.information_show(MESSAGE_PRELOAD_BACKGROUND)
			if is_spaced:
				self.interface.line_space()
			return
		finally:
			echo_restore(settings_terminal)
		self.header_show(root)
		self.preload_report(result_preload, is_spaced)

	def preload_report(self, result_preload: dict, is_spaced: bool) -> None:

		# use to say how the preload went

		if "error" in result_preload:

			# keep the first error sentence

			text_reason = detail_format(str(result_preload["error"]).split(". ")[0]).replace(": ", ", ", 1)
			self.interface.message_show("warning", WARNING_PRELOAD_FAILED.format(text_reason))
		else:
			self.interface.information_show(MESSAGE_READY)
			timings = result_preload["timings"]
			parts_timing = [
				f"{label} {UNIT_SECONDS_DECIMAL.format(nanoseconds / 1_000_000_000)}"
				for key, label in (("load_duration", LABEL_TIMING_LOAD), ("prompt_eval_duration", LABEL_TIMING_PROMPT))
				if isinstance(nanoseconds := timings.get(key), (int, float))
			]
			label_preload = LABEL_PRELOAD_SHARED if timings.get("shared") else LABEL_PRELOAD
			self.interface.summary_show(SEPARATOR_VALUES.join([label_preload, UNIT_SECONDS_DECIMAL.format(result_preload["seconds"]), *parts_timing]))
		if is_spaced:
			self.interface.line_space()

	def workspace_switch(self, text_path: str) -> None:

		# use to move to another directory

		path_target = os.path.realpath(os.path.join(self.workspace.root, os.path.expanduser(text_path or "~")))
		try:
			result_open = self.workspace_open(path_target)
		except ERRORS_OPEN as error:
			self.interface.message_show("error", str(error))
			return
		agent_next = result_open[-1]
		preload_changed = self.agent.preload_profile() != agent_next.preload_profile()
		self.session_persist()
		self.place_set(result_open)
		self.session = self.store.session_create(self.workspace.root, self.configuration["model"])

		# keep a directory change independent of ollama when the prompt prefix is the same

		if preload_changed:
			self.model_preload(self.workspace.root, is_spaced=False)
		else:
			header_print(self.workspace.root, self.session["id"], self.interface.color)

	def status_follow(self, event_stop: threading.Event, state_phase: dict) -> None:

		# use to show the current activity, its seconds and the ticker in the session line

		time_started = time.monotonic()
		index_ticker = 0
		while not event_stop.wait(SECONDS_TICKER):
			text_elapsed = elapsed_build(int(time.monotonic() - time_started))
			text_ticker = TICKER_ELAPSED[index_ticker % len(TICKER_ELAPSED)]
			index_ticker += 1
			self.header_show(self.session_key_find(), f"{state_phase['text']}{SEPARATOR_VALUES}{text_elapsed} {text_ticker}", False)

	def status_start(self, event_stop: threading.Event) -> threading.Thread | None:

		# use to follow the request in the session line under the wrapper

		if not module_screen.screen_active():
			return None
		state_phase = {"text": STATUS_LOAD_PROGRESS if self.is_model_unloaded else STATUS_REQUEST_PROGRESS}
		self.interface.on_phase = lambda text_phase: state_phase.update(text=text_phase)
		thread_status = threading.Thread(target=self.status_follow, args=(event_stop, state_phase), daemon=True)
		thread_status.start()
		return thread_status

	def status_stop(self, event_stop: threading.Event, thread_status: threading.Thread | None) -> None:

		# use to bring the session line back to the directory once the request ends

		if thread_status is None:
			return
		event_stop.set()
		thread_status.join()
		self.interface.on_phase = None
		header_print(self.session_key_find(), self.session["id"], self.interface.color)

	def request_run(self, text: str) -> dict | None:

		# use to run one request, keys typed meanwhile wait unechoed for the next prompt

		settings_terminal = echo_set(False) if "readline" in sys.modules and sys.stdin.isatty() else None
		event_stop = threading.Event()
		thread_status = self.status_start(event_stop)
		self.is_model_unloaded = False
		time_request = time.monotonic()
		result = None
		try:
			result = self.agent.turn_run(text)
			status, kind_message, detail, code = outcome_build(result)
		except KeyboardInterrupt:
			self.is_interrupted = True
			status, kind_message, detail, code = STATUS_INTERRUPTED, "warning", DETAIL_INTERRUPTED, CODE_INTERRUPTED
		except Exception as error:

			# keep history for retry

			self.agent.messages = list(self.agent.messages)
			text_error = str(error) if isinstance(error, OllamaError) else ERROR_UNEXPECTED.format(type(error).__name__, detail_format(error))
			status, kind_message, detail, code = STATUS_FAILED, "error", DETAIL_FAILED.format(text_error), CODE_FAILED
		finally:
			echo_restore(settings_terminal)
			self.status_stop(event_stop, thread_status)
		self.interface.stream_end()
		self.code_request = code
		self.session_persist()
		self.summary_report(result, status, kind_message, detail, code, time_request)
		return result

	def summary_report(self, result: dict | None, status: str, kind_message: str, detail: str, code: int, time_request: float) -> None:

		# use to say how a request ended, then its code and figures; quiet runs keep only stops and failures, without figures

		text_message = FORMAT_STATUS_MESSAGE.format(status, detail)
		text_status = FORMAT_STATUS_CODE.format(status, code)
		if self.configuration["verbosity"] < 1 and kind_message != "information":
			self.interface.summary_show([text_message, text_status])
		if self.configuration["verbosity"] < 1:
			return
		list_items = [UNIT_SECONDS_DECIMAL.format(time.monotonic() - time_request)] if result is None else self.figures_build(result["statistics"])
		self.interface.summary_show([text_message, text_status + "".join(SEPARATOR_VALUES + text_item for text_item in list_items)])

	def figures_build(self, statistics: Statistics) -> list[str]:

		# use to list a request's figures

		is_tools = not self.arguments.chat
		seconds_inference = statistics.load_seconds + statistics.prompt_evaluation_seconds + statistics.generation_seconds
		list_items = [UNIT_SECONDS_DECIMAL.format(statistics.elapsed_seconds)]
		if is_tools:
			text_names = f" ({', '.join(statistics.tool_names)})" if statistics.tool_names else ""
			list_items += [count_build(statistics.passes, *UNIT_PASS), count_build(statistics.tool_calls, *UNIT_TOOL) + text_names]
		list_items += [LABEL_ITEM_GENERATED.format(statistics.generated_tokens), LABEL_ITEM_INFERENCE.format(seconds_inference)]
		if is_tools:
			list_items += [LABEL_ITEM_TOOLS.format(statistics.tool_seconds), LABEL_ITEM_APPROVALS.format(statistics.approval_seconds)]

		# a busy model shows its wait

		seconds_waiting = statistics.waiting_compute()
		if seconds_waiting >= SECONDS_WAITING_SHOWN:
			list_items.append(LABEL_ITEM_WAITING.format(seconds_waiting))
		rate_bytes = statistics.bytes_compute()
		if rate_bytes is not None:
			list_items.append(LABEL_ITEM_BYTES.format(rate_bytes))
		return list_items

	def session_start(self) -> int | None:

		# use to check the model, save settings and start or resume the session, an exit code to stop with

		arguments = self.arguments

		# a model given must be installed

		if arguments.model and not arguments.preload:
			names_installed = module_ollama.models_list(self.configuration)
			if names_installed is not None and module_ollama.model_find(arguments.model, names_installed) is None:
				return error_report(model_missing_text(arguments.model, names_installed))

		# save settings once they load

		if arguments.save:
			try:
				file_saved = module_configuration.configuration_save({**self.overrides, **self.lists})
			except module_configuration.ConfigurationError as error:
				return error_report(str(error))
			module_output.message_print("success", MESSAGE_SETTINGS_SAVED.format(file_saved))
		if arguments.preload:
			return model_preload_wait(self.agent, self.configuration, self.session_key_find())
		self.store.count_keep = self.configuration["sessions_keep"]
		self.session = self.store.session_create(self.session_key_find(), self.configuration["model"])
		try:
			if arguments.resume:
				id_session = self.store.latest_find(self.session_key_find()) if arguments.resume == "latest" else arguments.resume
				if not id_session:
					return error_report(ERROR_SESSION_MISSING.format(self.text_place))
				self.session_load(id_session)
				if self.session.get("repairs"):
					self.interface.information_show(MESSAGE_STEPS_REPAIRED.format(self.session["repairs"]))
		except SessionError as error:
			return error_report(str(error))
		return None

	def prompt_run(self) -> int:

		# use to answer the one prompt given on the command line

		result = self.request_run(self.arguments.prompt)

		# a stop by Ctrl+C tells callers it was not a failure

		if self.is_interrupted:
			return CODE_INTERRUPTED
		if self.arguments.statistics == FORMAT_STATISTICS_JSON and result:
			module_output.machine_print(json.dumps({"stop": result["stop"], "checked": result["checked"], "text": result["text"], "statistics": result["statistics"].dictionary_create(),
							  "session_statistics": self.agent.session_statistics.dictionary_create()}))

		# text reuses the statistics command lines

		if self.arguments.statistics == FORMAT_STATISTICS_TEXT and result:
			module_output.output_print(statistics_lines_build(self.agent, self.configuration["context"], not self.arguments.chat), sys.stdout)
		return self.code_request

	def line_handle(self, line_input: str) -> bool:

		# use to run a typed line, whether the session ends

		commands = COMMANDS_CHAT if self.arguments.chat else COMMANDS

		# plain cd stays local

		try:
			list_words = shlex.split(line_input)
		except ValueError:
			list_words = []
		if list_words and list_words[0] == "cd" and len(list_words) <= 2 and not self.arguments.chat:
			self.workspace_switch(list_words[1] if len(list_words) == 2 else "")
			return False
		if line_input.startswith("/"):
			return command_run(self, line_input, commands)
		self.request_run(line_input)
		return False

	def loop_run(self) -> int:

		# use to read and run lines until the session ends

		try:

			# line editing and history

			import readline  # noqa: F401
			is_readline = True
		except ImportError:
			is_readline = False
		completion_setup(COMMANDS_CHAT if self.arguments.chat else COMMANDS)

		# mark color codes for readline

		prompt_input = module_output.prompt_marker_build(self.interface.color, is_readline)
		if self.arguments.resume:
			header_print(self.session_key_find(), self.session["id"], self.interface.color)
		else:
			self.model_preload(self.session_key_find())
		while True:
			try:
				line_input = input_read(prompt_input).strip()
			except EOFError:
				module_output.text_write("\n")
				break
			except KeyboardInterrupt:
				module_output.text_write("\n")
				continue
			if not line_input:
				continue

			# blank lines around responses

			self.interface.line_space()
			try:
				if self.line_handle(line_input):
					break
			finally:
				self.interface.line_space()
		self.session_persist()
		return 0

	def run(self) -> int:

		# use to open the place, start the session and answer the prompt or the typed lines

		code_exit = self.place_open()
		if code_exit is None:
			code_exit = self.session_start()
		if code_exit is not None:
			return code_exit
		if self.arguments.prompt is not None:
			return self.prompt_run()
		return self.loop_run()

def signals_end_follow() -> None:

	# use to run the normal cleanup when the terminal closes or a stop is asked, then end by that signal, so temporary directories and background jobs go

	state_received: dict[str, int] = {}

	def end_after_cleanup() -> None:

		# registered first, so it runs after every other exit function

		number = state_received.get("number")
		if number:
			signal.signal(number, signal.SIG_DFL)
			os.kill(os.getpid(), number)

	def received(number: int, frame) -> None:

		# a second signal must not cut the cleanup short

		state_received["number"] = number
		for number_end in SIGNALS_END:
			signal.signal(number_end, signal.SIG_IGN)
		raise SystemExit(CODE_SIGNAL_BASE + number)

	atexit.register(end_after_cleanup)
	for number in SIGNALS_END:
		signal.signal(number, received)

def panels_start(arguments: argparse.Namespace, overrides: dict) -> module_panels.Panels | None:

	# use to start the status line and panels for an interactive session on a terminal, none when they are off or cannot show

	if arguments.optimize or not sys.stdin.isatty() or not sys.stdout.isatty():
		return None

	# the panels setting decides, a broken configuration is reported by the session

	try:
		configuration = module_configuration.configuration_load(None, overrides)[0]
	except module_configuration.ConfigurationError:
		return None
	if not configuration["panels"]:
		return None

	# the screen needs its rows

	size = module_panels.size_read_default()
	if size is None or size[0] < COUNT_ROWS_MINIMUM or not screen_redraw_setup():
		return None
	panels = module_panels.Panels(configuration, arguments.chat)
	panels.start()
	return panels

def main(argv: list[str] | None = None) -> int:

	# use to run the command line

	arguments = arguments_parse(argv)
	overrides = overrides_collect(arguments)
	lists = lists_collect(arguments)

	# one exit-only option at a time

	if sum(bool(getattr(arguments, name_option)) for name_option in NAMES_EXIT_ONLY) > 1:
		return error_report(ERROR_EXIT_ONLY_CONFLICT)

	# the whole system is never trusted

	if os.sep in lists.get("roots", []):
		return error_report(ERROR_ROOT_REFUSED)
	if arguments.save and not overrides and not lists:
		return error_report(ERROR_SAVE_EMPTY)

	# unloading needs no place and no session

	if arguments.unload:
		return models_unload_run(overrides)

	# measuring offers settings for this run, or ends

	if arguments.optimize:
		code_optimize, settings_optimize = module_optimize.optimize_run(arguments.optimize, overrides)
		if code_optimize is not None:
			return code_optimize
		overrides.update(settings_optimize)

	store = SessionStore(module_configuration.data_locate())
	path_workspace = os.path.realpath(os.path.expanduser(arguments.workspace or os.getcwd()))

	# listing sessions and settings opens no screen and no session

	if arguments.sessions:
		return sessions_print(arguments, store, path_workspace)
	if arguments.configuration:
		return configuration_print(CommandLine(arguments, overrides, lists, store, path_workspace, False))

	# commands only run sandboxed, so no start without it

	is_available, text_reason = sandbox_check()
	if not is_available:
		return error_report(ERROR_SANDBOX_START.format(text_reason))

	is_interactive = arguments.prompt is None and not arguments.preload and sys.stdin.isatty()

	# the status line, panels and the record for resize repaints

	panels = panels_start(arguments, overrides) if is_interactive else None
	code_exit = CODE_FAILED
	try:
		code_exit = CommandLine(arguments, overrides, lists, store, path_workspace, is_interactive).run()
	finally:

		# the scroll region resets even when the session fails

		if panels is not None:
			panels.stop(code_exit)
	return code_exit

if __name__ == "__main__":
	sys.exit(main())
