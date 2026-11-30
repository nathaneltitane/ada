# command line and terminal output

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time

from . import __version__, configuration as module_configuration, memory as module_memory, ollama as module_ollama, permissions as module_permissions
from .agent import Agent
from .filesystem import OutsideRootsError, PathError, Workspace
from .messages import COLOR_MARKER, INDENT, detail_format, marker_build
from .ollama import OllamaError, OllamaUnreachableError
from .session import SessionError, SessionStore
from .statistics import Statistics
from .tools import Tools

# login warm-up waits this long for ollama

SECONDS_OLLAMA_WAIT = 120
SECONDS_OLLAMA_RETRY = 5

HELP = """/help            show this help
/cd [directory]  switch directory and start a new session, a plain 'cd directory' works too
/statistics      statistics for the last request and the session
/context         context use, measured and estimated
/reset           start a fresh session in this directory
/save            save the session now, it also saves after every step
/sessions        list the sessions of this directory
/resume [id]     resume the latest or a given session
/model [model]   show or set the model for this session
/configuration   settings and file locations
/memory [topic]  show the memory index, or edit a topic in your editor
/exit            end the session"""

# chat sessions have no folder - the help leaves out the folder commands

HELP_CHAT = "\n".join(line for line in HELP.splitlines() if not line.startswith(("/cd ", "/memory "))).replace(" in this directory", "").replace(" of this directory", "")
WORKSPACE_CHAT = "chat"

# slash commands for tab completion, taken from the help

COMMANDS = [line.split()[0] for line in HELP.splitlines()] + ["/quit"]
COMMANDS_CHAT = [line.split()[0] for line in HELP_CHAT.splitlines()] + ["/quit"]
commands_active = COMMANDS

def command_complete(text, state):

	# use to complete slash commands at the start of the line

	import readline
	line = readline.get_line_buffer()
	if not line.startswith("/") or " " in line[:readline.get_begidx()]:
		return None
	matches = [command for command in commands_active if command.startswith(text)]
	return matches[state] if state < len(matches) else None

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
	readline.parse_and_bind("set show-all-if-ambiguous on")

# session line pieces

BRACKET_LEFT = "[ "
BRACKET_RIGHT = " ]"
GLYPH_RULE = "─"
MARKER_CUT = "…"
LENGTH_RULE_MINIMUM = 3

def message_format(kind: str, text: str, is_color: bool) -> str:

	# use to put a marker before a message - continuation lines line up with its text

	marker = marker_build(kind)
	if is_color:
		marker = f"\033[{COLOR_MARKER}m{marker}\033[0m"
	return f"{marker} " + text.replace("\n", "\n" + INDENT)

def header_build(text_information: str, text_path: str, text_session: str, width: int, is_color: bool) -> str:

	# use to build the session line - information left, session right, a rule between

	color_start, color_end = (f"\033[{COLOR_MARKER}m", "\033[0m") if is_color else ("", "")
	length_brackets = len(BRACKET_LEFT) + len(BRACKET_RIGHT)
	text_part_session = f"{color_start}{BRACKET_LEFT}{color_end}{text_session}{color_start}{BRACKET_RIGHT}{color_end}"
	room = width - 2 * length_brackets - len(text_session) - 2 - LENGTH_RULE_MINIMUM - len(text_information)

	# narrow terminal - the start of the path goes first, then the whole left part

	if len(text_path) > room:
		text_path = MARKER_CUT + text_path[len(text_path) - room + len(MARKER_CUT):] if room > len(MARKER_CUT) else ""
	if not text_path and room <= len(MARKER_CUT):
		count_rule = max(LENGTH_RULE_MINIMUM, width - length_brackets - len(text_session) - 1)
		return f"{color_start}{GLYPH_RULE * count_rule}{color_end} {text_part_session}"
	text_left = text_information + text_path
	count_rule = max(LENGTH_RULE_MINIMUM, width - 2 * length_brackets - len(text_left) - len(text_session) - 2)
	return (f"{color_start}{BRACKET_LEFT}{color_end}{text_left}{color_start}{BRACKET_RIGHT} {GLYPH_RULE * count_rule}{color_end} "
		f"{text_part_session}")

def header_print(model: str, root: str, id_session: str, is_color: bool) -> None:

	# use to print the session line across the terminal

	width = shutil.get_terminal_size().columns
	print(header_build(f"ADA {__version__} · {model} · ", root, id_session, width, is_color) + "\n")

def line_space() -> None:

	# use to put a blank line between a prompt and what answers it - on the message stream, so piped answers stay clean

	sys.stdout.flush()
	sys.stderr.write("\n")
	sys.stderr.flush()

def color_check(stream) -> bool:

	# use to check that a stream takes color

	return stream.isatty() and "NO_COLOR" not in os.environ

def message_print(kind: str, text: str, stream=None) -> None:

	# use to print a message outside the terminal interface

	stream = stream or sys.stderr
	print(message_format(kind, text, color_check(stream)), file=stream, flush=True)

def count_build(count: int, singular: str, plural: str) -> str:

	# use to write a count with its word

	return f"{count:,} {singular if count == 1 else plural}"

def sentence_build(text: str) -> str:

	# use to turn a lowercase detail into a sentence

	text = text.strip().rstrip(".")
	return f"{text[:1].upper()}{text[1:]}." if text else ""

# terminal interface

class Terminal:
	def __init__(self, configuration: dict, interactive: bool = True, approve: str = "ask"):

		# use to set up the terminal

		self.configuration, self.interactive, self.approve = configuration, interactive, approve
		color = configuration.get("color", "auto")
		self.color = color == "always" or (color == "auto" and sys.stdout.isatty() and "NO_COLOR" not in os.environ)
		self._streaming = False
		self._thinking = False

		# true while a blank line already sits above the next block

		self._is_spaced = True

		# answers line up with the message text on a terminal - piped answers stay as they are

		self.is_indented = sys.stdout.isatty()
		self._line_start = True
		self._column = 0
		self._word = ""
		self._spaces = ""

	def block_space(self) -> None:

		# use to part a block from the one above it with a blank line - on the message stream, so piped answers stay clean

		if not self._is_spaced:
			sys.stdout.flush()
			sys.stderr.write("\n")
			sys.stderr.flush()
		self._is_spaced = False

	def line_space(self) -> None:

		# use to write a blank line that the next block counts as its own

		line_space()
		self._is_spaced = True

	def _color(self, code: str, text: str) -> str:

		# use to color text when allowed

		return f"\033[{code}m{text}\033[0m" if self.color else text

	def stream(self, text: str) -> None:

		# use to print streamed text - a blank line parts it from the thinking before it

		if self._thinking:
			self.thinking_end()
			sys.stdout.write("\n\n")
			self._streaming, self._is_spaced = False, True
		if not self._streaming:
			self.block_space()
			self._streaming = True
			self._line_start, self._column, self._word, self._spaces = True, 0, "", ""
		if self.is_indented:
			text = self.text_indent(text)
		sys.stdout.write(text)
		sys.stdout.flush()

	def thinking_stream(self, text: str) -> None:

		# use to print streamed thinking, dimmed

		if not self._thinking:
			self.stream_end()
			self.block_space()
			self._thinking, self._streaming = True, True
			self._line_start, self._column, self._word, self._spaces = True, 0, "", ""
		if self.is_indented:
			text = self.text_indent(text)
		if text:
			sys.stdout.write(self._color("2", text))
		sys.stdout.flush()

	def thinking_end(self) -> None:

		# use to write the last thinking word

		if self.is_indented:
			text_word = self.word_flush()
			if text_word:
				sys.stdout.write(self._color("2", text_word))
		self._thinking = False

	def text_indent(self, text: str) -> str:

		# use to indent and word wrap answer lines - words wait until a space or line end shows they are whole

		list_parts = []
		for character in text:
			if character == "\n":
				list_parts.append(self.word_flush())
				list_parts.append("\n")
				self._line_start, self._column, self._spaces = True, 0, ""
			elif character == " ":
				list_parts.append(self.word_flush())
				self._spaces += " "
			else:
				self._word += character
		return "".join(list_parts)

	def line_begin(self) -> str:

		# use to put the indent at the start of an answer line

		if not self._line_start:
			return ""
		self._line_start, self._column = False, len(INDENT)
		return INDENT

	def word_flush(self) -> str:

		# use to write the waiting word - on a new indented line when it no longer fits, dropping the spaces before it

		word, self._word = self._word, ""
		if not word:
			return ""
		text = self.line_begin()
		spaces, self._spaces = self._spaces, ""
		if self._column > len(INDENT) and self._column + len(spaces) + len(word) > shutil.get_terminal_size().columns:
			text += "\n" + INDENT
			self._column = len(INDENT)
			spaces = ""
		self._column += len(spaces) + len(word)
		return text + spaces + word

	def stream_end(self) -> None:

		# use to finish the streamed line

		if self._thinking:
			self.thinking_end()
		elif self._streaming and self.is_indented:
			sys.stdout.write(self.word_flush())
		if self._streaming:
			sys.stdout.write("\n")
			sys.stdout.flush()
			self._streaming = False

	def message_show(self, kind: str, text: str, stream=None) -> None:

		# use to print a message with its marker

		self.stream_end()
		self.block_space()
		print(message_format(kind, text, self.color), file=stream or sys.stderr, flush=True)

	def information_show(self, text: str) -> None:

		# use to print a status note

		self.message_show("information", text)

	def tool_announce(self, summary: str) -> None:

		# use to announce a tool call

		if self.configuration["verbosity"] >= 1:
			self.message_show("action", summary)

	def result_show(self, raw: str, truncated: bool, seconds: float) -> None:

		# use to show a tool result

		value = self.configuration["verbosity"]
		if value >= 3:
			print(raw, file=sys.stderr)
		elif value == 2:
			first = raw.strip().replace("\n", " ⏎ ")
			limit = self.configuration["preview_characters"]
			more = f" … +{len(first) - limit:,} characters" if len(first) > limit else ""
			print(INDENT + self._color("2", f"{first[:limit]}{more}"), file=sys.stderr)
		if value >= 1 and truncated:
			self.message_show("information", f"Result shortened for the model: {len(raw):,} characters, limit {self.configuration['tool_characters']:,}.")

	def denial_show(self, summary: str, reason: str) -> None:

		# use to show a refused call

		self.message_show("error", f"Refused: {summary}, {detail_format(reason)}.")

	def approval_ask(self, summary: str, reason: str, diff: str) -> str:

		# use to ask for approval

		self.message_show("question", f"{summary}\n{sentence_build(reason)}")
		if diff:
			print("\n".join(INDENT + diff_line for diff_line in diff.splitlines()[:30]), file=sys.stderr)
		if not self.interactive:
			self.message_show("warning", "Declined: no one to ask in a non-interactive run.")
			return "no"
		try:
			answer = input(f"{INDENT}Allow? [y]es / [n]o / [a]lways for this exact call: ").strip().lower()
		except (EOFError, KeyboardInterrupt):
			return "no"
		return {"y": "yes", "yes": "yes", "a": "always", "always": "always"}.get(answer, "no")

PATTERN_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

def question_ask(lines: list[str], prompt: str) -> str:

	# use to ask a question whose lines come back after a terminal resize - before line editing loads, which keeps its own resize handler

	text_block = "".join(f"{line}\n" for line in lines)
	sys.stderr.write(text_block)
	sys.stderr.flush()

	def block_redraw(number: int, frame: object) -> None:

		# rows the block takes at the new width, wrapped lines included

		count_columns = max(1, shutil.get_terminal_size().columns)
		count_rows = sum(max(1, -(-len(PATTERN_ESCAPE.sub("", line)) // count_columns)) for line in lines)
		sequence_up = f"\x1b[{count_rows}A" if count_rows else ""
		sys.stderr.write(f"\r{sequence_up}\x1b[J{text_block}{prompt}")
		sys.stderr.flush()

	is_redrawn = sys.stdin.isatty() and hasattr(signal, "SIGWINCH") and "readline" not in sys.modules
	handler_previous = signal.signal(signal.SIGWINCH, block_redraw) if is_redrawn else None
	try:
		return input(prompt)
	finally:
		if is_redrawn:
			signal.signal(signal.SIGWINCH, handler_previous if handler_previous is not None else signal.SIG_DFL)

def trust_ask(path: str) -> bool:

	# use to ask before trusting a directory

	lines = [
		message_format("question", f"{path} is not in your trusted directories list.", color_check(sys.stderr)),
		f"{INDENT}By adding it, ADA can read, search and edit everything inside it.",
		"",
	]
	try:
		answer = question_ask(lines, f"{INDENT}Add directory? [y]es / [n]o: ").strip().lower()
	except (EOFError, KeyboardInterrupt):
		return False
	finally:

		# blank line between the question and what follows

		print(file=sys.stderr)
	return answer in ("y", "yes")

def parser_build() -> argparse.ArgumentParser:

	# use to define the options

	parser = argparse.ArgumentParser(prog="ada", description="ADA - Local Autonomous Development Agent")
	parser.add_argument("--workspace", "-w", help="workspace directory (default: current directory)")
	parser.add_argument("--model", "-m", help="Ollama model")
	parser.add_argument("--chat", "-c", action="store_true", help="chat without tools or a workspace")
	parser.add_argument("--think", "-t", nargs="?", const="true", choices=("true", "false"), help="let the model think before it answers, or turn thinking off")
	parser.add_argument("--resume", "-r", nargs="?", const="latest", metavar="ID", help="resume the latest (or given) session")
	parser.add_argument("--prompt", "-p", help="run one request non-interactively and exit")
	parser.add_argument("--verbosity", "-v", type=int, choices=range(0, 4), help="0 quiet .. 3 full tool results")
	parser.add_argument("--json-statistics", "-j", action="store_true", help="print request statistics as JSON on exit (with --prompt)")
	parser.add_argument("--no-session", "-n", action="store_true", help="do not persist this run")
	parser.add_argument("--warm-up", "-W", action="store_true", help="load the model for the latest session's directory and exit (login service)")
	parser.add_argument("--migrate", "-M", action="store_true", help="import legacy ADA 0.1 session.json and exit")
	parser.add_argument("--version", "-V", action="version", version=f"ada {__version__}")

	# one option per setting, this run only unless saved

	group_profile = parser.add_argument_group("profile", "settings for this run, on top of configuration.json; --save keeps them")
	for key, (kind, text_help) in module_configuration.PROFILE_OPTIONS.items():
		option = "--" + key.replace("_", "-")
		if kind in module_configuration.CHOICES:
			group_profile.add_argument(option, choices=module_configuration.CHOICES[kind], help=text_help)
		else:
			group_profile.add_argument(option, type=PROFILE_TYPES[kind], metavar=kind.upper(), help=text_help)
	group_profile.add_argument("--root", action="append", metavar="DIRECTORY", help="trust one more directory, repeatable")
	group_profile.add_argument("--ignore", action="append", metavar="PATTERN", help="ignore one more pattern, repeatable")
	group_profile.add_argument("--save", "-s", action="store_true", help="keep the model, thinking, verbosity and profile settings given in configuration.json")
	return parser

def keep_alive_type(text: str):

	# use to check a keep-alive value

	value = module_configuration.keep_alive_parse(text)
	if value is None:
		raise argparse.ArgumentTypeError(f"not seconds, a duration such as 10m, or -1: '{text}'")
	return value

def boolean_type(text: str) -> bool:

	# use to read true or false

	if text.lower() in ("true", "on", "yes"):
		return True
	if text.lower() in ("false", "off", "no"):
		return False
	raise argparse.ArgumentTypeError(f"not true or false: '{text}'")

PROFILE_TYPES = {"number": int, "decimal": float, "text": str, "duration": keep_alive_type, "boolean": boolean_type}

def instructions_load(configuration: dict, root: str) -> tuple[str, str, list[str]]:

	# use to build the instructions - rules, memory index, project file, workspace

	system, system_source = module_configuration.prompt_load(configuration)
	text, sources = module_memory.instructions_build(system, configuration, module_configuration.memory_locate(), root)
	return text, system_source, sources

TEMPLATE_TOPIC = "Write the rule or fact here.\n\n**Why:** the reason, in the user's words when there are some."

def memory_edit(name: str, interface) -> None:

	# use to edit or create a topic in the user's editor

	directory = module_configuration.memory_locate()
	try:
		module_memory.name_check(name)
	except module_memory.MemoryError_ as error:
		interface.message_show("error", f"Topic not opened: {error}.")
		return
	editor = shlex.split(os.environ.get("VISUAL") or os.environ.get("EDITOR") or "")
	if not editor or not shutil.which(editor[0]):
		interface.message_show("error", "Topic not opened: no editor set. Set VISUAL or EDITOR, or edit the file directly.")
		return
	path = os.path.join(directory, name + ".md")
	if os.path.isfile(path):
		subprocess.run(editor + [path])
		module_memory.index_sync(directory, name)
		interface.message_show("success", f"Topic saved: {path}. It counts from the next session or '/reset'.", sys.stdout)
		return

	# a new topic starts as a draft in the cache, moved in only once changed

	directory_draft = os.path.join(module_configuration.data_locate(), "cache")
	path_draft = os.path.join(directory_draft, "memory-draft.md")
	template = module_memory.topic_format(name, "one line saying what this topic covers", "feedback", "", TEMPLATE_TOPIC)
	os.makedirs(directory_draft, exist_ok=True)
	with open(path_draft, "w", encoding="utf-8") as handle:
		handle.write(template)
	subprocess.run(editor + [path_draft])
	with open(path_draft, encoding="utf-8") as handle:
		text = handle.read()
	if text == template or not text.strip():
		interface.information_show("Topic not created: the template was left unchanged.")
		return
	os.makedirs(directory, exist_ok=True)
	os.replace(path_draft, path)
	module_memory.index_sync(directory, name)
	interface.message_show("success", f"Topic created: {path}. It counts from the next session or '/reset'.", sys.stdout)

def overrides_collect(arguments: argparse.Namespace) -> dict:

	# use to gather the settings given on the command line

	overrides = {key: getattr(arguments, key) for key in module_configuration.PROFILE_OPTIONS}
	overrides["model"] = arguments.model
	overrides["verbosity"] = arguments.verbosity
	if arguments.think:
		overrides["think"] = arguments.think == "true"
	return {key: value for key, value in overrides.items() if value is not None}

def lists_collect(arguments: argparse.Namespace) -> dict:

	# use to gather the directories and patterns added

	lists = {}
	if arguments.root:
		lists["roots"] = [os.path.realpath(os.path.expanduser(root)) for root in arguments.root]
	if arguments.ignore:
		lists["ignore"] = list(arguments.ignore)
	return lists

def error_report(message: str, code: int = 2) -> "int":

	# use to print an error

	message_print("error", message)
	return code

def model_warm_wait(agent: Agent, configuration: dict, path_workspace: str) -> int:

	# use to warm up once ollama answers

	time_limit = time.monotonic() + SECONDS_OLLAMA_WAIT
	while True:
		try:
			seconds = agent.warm_up()
		except OllamaError as error:

			# only a missing service is worth waiting for

			if not isinstance(error, OllamaUnreachableError) or time.monotonic() > time_limit:
				return error_report(str(error), 1)
			time.sleep(SECONDS_OLLAMA_RETRY)
			continue
		message_print("information", f"Loaded {configuration['model']} for {path_workspace}: {seconds:.1f} seconds.", sys.stdout)
		return 0

def main(argv: list[str] | None = None) -> int:

	# use to run the command line

	arguments = parser_build().parse_args(argv)
	overrides = overrides_collect(arguments)
	lists = lists_collect(arguments)

	# the whole system is never trusted

	if os.sep in lists.get("roots", []):
		return error_report("Directory refused: the system root is never trusted.")
	if arguments.save and not overrides and not lists:
		return error_report("Nothing to save: give the settings to keep with --save.")

	store = SessionStore(module_configuration.data_locate())
	if arguments.migrate:
		try:
			id_session = store.legacy_migrate(os.getcwd())
		except OSError as error:
			return error_report(f"Old session not moved: {detail_format(error)}.")
		if id_session:
			message_print("success", f"Old session moved: {id_session}.", sys.stdout)
		else:
			message_print("information", "Old session: nothing to move.", sys.stdout)
		return 0
	path_workspace = os.path.realpath(os.path.expanduser(arguments.workspace or os.getcwd()))

	is_interactive = arguments.prompt is None and not arguments.warm_up and sys.stdin.isatty()
	errors_open = (module_configuration.ConfigError, PathError, module_permissions.PermissionError_)

	def configuration_open(path: str | None) -> tuple:

		# use to load the settings with the command line on top

		configuration, warnings = module_configuration.configuration_load(path, overrides)
		for key, items in lists.items():
			configuration[key] = configuration[key] + [item for item in items if item not in configuration[key]]
		return configuration, warnings

	def chat_open() -> tuple:

		# use to load everything for a chat - no folder, tools or instructions

		configuration, warnings = configuration_open(None)
		for warning in warnings:
			message_print("warning", warning)

		# context 0 takes the model's own

		module_ollama.context_resolve(configuration)
		interface = Terminal(configuration, interactive=is_interactive)
		agent = Agent(configuration, None, None, interface, "")
		return configuration, None, "none in a chat", interface, agent

	def workspace_open(path: str) -> tuple:

		# use to load everything for one directory

		configuration, warnings = configuration_open(path if os.path.isdir(path) else None)
		try:

			# pass the protected paths

			workspace = Workspace(path, configuration["roots"], module_configuration.configuration_locate(), configuration["ignore"],
								  module_configuration.paths_protected_list(configuration))
		except OutsideRootsError as error:

			# the whole system is never trusted

			if not is_interactive or error.path == os.sep or not trust_ask(error.path):
				raise
			module_configuration.root_add(error.path)
			configuration["roots"].append(error.path)

			# retry with the new root

			workspace = Workspace(path, configuration["roots"], module_configuration.configuration_locate(), configuration["ignore"],
								  module_configuration.paths_protected_list(configuration))
		policy = module_permissions.Policy(module_permissions.permissions_load(module_configuration.configuration_locate(), workspace.root), workspace, module_configuration.configuration_locate(), configuration["approvals"])
		system, system_source, sources = instructions_load(configuration, workspace.root)
		for warning in warnings:
			message_print("warning", warning)

		# context 0 takes the model's own

		module_ollama.context_resolve(configuration)
		interface = Terminal(configuration, interactive=is_interactive)
		agent = Agent(configuration, Tools(workspace, configuration, module_configuration.data_locate(), module_configuration.memory_locate()), policy, interface, system)
		return configuration, workspace, ", ".join([system_source] + sources), interface, agent

	# the login warm-up takes the latest trusted directory, then the first root

	list_candidates = [path_workspace]
	if arguments.chat:
		list_candidates = []
	elif arguments.warm_up and not arguments.workspace:
		try:
			list_roots = module_configuration.configuration_load()[0]["roots"]
		except module_configuration.ConfigError as error:
			return error_report(str(error))
		list_candidates = [item["workspace"] for item in store.sessions_list() if os.path.isdir(item["workspace"])] + list_roots + [path_workspace]
	if arguments.chat:
		try:
			configuration, workspace, system_source, interface, agent = chat_open()
		except module_configuration.ConfigError as error:
			return error_report(str(error))
	for path_candidate in list_candidates:
		try:
			configuration, workspace, system_source, interface, agent = workspace_open(path_candidate)
			break
		except errors_open as error:
			error_last = error
	else:
		if list_candidates:
			return error_report(str(error_last))

	# checked by the run above before it is kept

	if arguments.save:
		try:
			file_saved = module_configuration.configuration_save({**overrides, **lists})
		except module_configuration.ConfigError as error:
			return error_report(str(error))
		message_print("success", f"Settings saved: {file_saved}.")

	def key_session() -> str:

		# use to name what sessions belong to - the folder, or chats

		return workspace.root if workspace else WORKSPACE_CHAT

	text_place = "chat" if arguments.chat else "directory"
	if arguments.warm_up:
		return model_warm_wait(agent, configuration, key_session())
	session = store.session_create(key_session(), configuration["model"])
	try:
		if arguments.resume:
			id_session = store.latest_find(key_session()) if arguments.resume == "latest" else arguments.resume
			if not id_session:
				return error_report(f"Session not found: no earlier session in this {text_place}.")
			session = store.session_load(id_session, key_session())
			agent.messages = session["messages"]
			agent.session_statistics = Statistics.dictionary_load(session.get("statistics", {}))
			if session.get("repairs"):
				interface.information_show(f"Steps repaired: {session['repairs']} were cut off last time.")
	except SessionError as error:
		return error_report(str(error))

	def session_persist() -> None:

		# use to save the session

		if arguments.no_session:
			return
		session["messages"] = agent.messages
		session["statistics"] = agent.session_statistics.dictionary_create()
		session["model"] = configuration["model"]
		try:
			store.session_save(session)
		except OSError as error:
			interface.message_show("error", f"Session not saved: {detail_format(error)}.")

	def model_warm(is_spaced: bool = True) -> None:

		# use to make the first request fast - a blank line follows its message

		seconds_countdown = configuration["warm_up_seconds"]
		if not seconds_countdown or not sys.stdin.isatty() or not sys.stderr.isatty():
			return
		outcome: dict = {}
		finished = threading.Event()

		def warm_run() -> None:

			# use to warm up in the background

			try:
				outcome["seconds"] = agent.warm_up()
			except Exception as error:
				outcome["error"] = error
			finished.set()

		threading.Thread(target=warm_run, daemon=True).start()
		text_start = f"Loading {configuration['model']}" if arguments.chat else f"Loading {configuration['model']} and reading instructions"
		try:
			while not finished.wait(0 if seconds_countdown == configuration["warm_up_seconds"] else 1):
				text_left = count_build(seconds_countdown, "second", "seconds") if seconds_countdown > 0 else "any moment now"
				sys.stderr.write("\r\033[K" + message_format("information", f"{text_start}: {text_left}...", interface.color))
				sys.stderr.flush()
				seconds_countdown -= 1
		except KeyboardInterrupt:
			sys.stderr.write("\r\033[K")
			interface.information_show("Loading skipped: the first answer may take longer.")
			if is_spaced:
				interface.line_space()
			return
		sys.stderr.write("\r\033[K")
		if "error" in outcome:

			# the first sentence of the error is the reason - its own colon becomes a comma

			text_reason = detail_format(str(outcome["error"]).split(". ")[0]).replace(": ", ", ", 1)
			interface.message_show("warning", f"Model not loaded ahead of time: {text_reason}. The first request tries again.")
			if is_spaced:
				interface.line_space()
			return
		interface.information_show(f"Ready: {outcome['seconds']:.1f} seconds.")
		if is_spaced:
			interface.line_space()

	def workspace_switch(text_path: str) -> None:

		# use to move to another directory

		nonlocal configuration, workspace, system_source, interface, agent, session
		path = os.path.realpath(os.path.join(workspace.root, os.path.expanduser(text_path or "~")))
		try:
			opened = workspace_open(path)
		except errors_open as error:
			interface.message_show("error", str(error))
			return
		session_persist()
		configuration, workspace, system_source, interface, agent = opened
		session = store.session_create(workspace.root, configuration["model"])
		header_print(configuration["model"], workspace.root, session["id"], interface.color)

		# the blank line after the response follows instead

		model_warm(is_spaced=False)

	def request_run(text: str) -> dict | None:

		# use to run one request

		try:
			result = agent.turn_run(text)
		except KeyboardInterrupt:
			interface.stream_end()
			interface.message_show("warning", "Stopped: you pressed Ctrl+C. The conversation so far is kept.")
			session_persist()
			return None
		except Exception as error:
			interface.stream_end()

			# keep history for retry

			agent.messages = list(agent.messages)
			text_error = str(error) if isinstance(error, OllamaError) else f"Unexpected error: {type(error).__name__}, {detail_format(error)}."
			interface.message_show("error", f"{text_error} The conversation is kept, so you can try again.")
			session_persist()
			return None
		interface.stream_end()
		if result["stop"] != "done":
			interface.message_show("warning", f"Stopped: {result['stop']}")
		session_persist()
		if configuration["verbosity"] >= 1:
			statistics = result["statistics"]
			seconds_inference = statistics.load_seconds + statistics.prompt_evaluation_seconds + statistics.generation_seconds
			if arguments.chat:
				interface.information_show(f"Done: {statistics.elapsed_seconds:.1f} seconds, {statistics.generated_tokens:,} tokens out, inference {seconds_inference:.1f} seconds.")
			else:
				interface.information_show(f"Done: {statistics.elapsed_seconds:.1f} seconds, {count_build(statistics.passes, 'pass', 'passes')}, {count_build(statistics.tool_calls, 'tool', 'tools')}, {statistics.generated_tokens:,} tokens out,"
										   f" inference {seconds_inference:.1f} seconds, tools {statistics.tool_seconds:.1f} seconds, approvals {statistics.approval_seconds:.1f} seconds.")
		return result

	if arguments.prompt is not None:
		result = request_run(arguments.prompt)
		if arguments.json_statistics and result:
			print(json.dumps({"stop": result["stop"], "text": result["text"], "statistics": result["statistics"].dictionary_create(),
							  "session_statistics": agent.session_statistics.dictionary_create()}))
		return 0 if result and result["stop"] == "done" else 1

	try:
		# line editing and history

		import readline  # noqa: F401
		is_readline = True
	except ImportError:
		is_readline = False
	completion_setup(COMMANDS_CHAT if arguments.chat else COMMANDS)

	# readline counts the prompt width without the color codes when they sit between \001 and \002

	text_marker = marker_build("input")
	if interface.color:
		text_start, text_end = ("\001", "\002") if is_readline else ("", "")
		text_marker = f"{text_start}\033[{COLOR_MARKER}m{text_end}{text_marker}{text_start}\033[0m{text_end}"
	prompt_input = f"{text_marker} "
	header_print(configuration["model"], key_session(), session["id"], interface.color)
	if not arguments.resume:
		model_warm()
	while True:
		try:
			line = input(prompt_input).strip()
		except EOFError:
			print()
			break
		except KeyboardInterrupt:
			print()
			continue
		if not line:
			continue

		# a blank line before and after every response

		interface.line_space()
		try:
			# a plain cd never reaches the model

			try:
				words = shlex.split(line)
			except ValueError:
				words = []
			if words and words[0] == "cd" and len(words) <= 2 and not arguments.chat:
				workspace_switch(words[1] if len(words) == 2 else "")
				continue
			if line.startswith("/"):
				command, _, rest = line.partition(" ")
				rest = rest.strip()
				if command in ("/exit", "/quit"):
					break
				elif command == "/help":
					print(HELP_CHAT if arguments.chat else HELP)
				elif command == "/cd" and not arguments.chat:
					workspace_switch(rest.strip("'\""))
				elif command == "/statistics":
					if agent.last_turn:
						print(agent.last_turn.summary_render(configuration["context"], "Last request:", not arguments.chat))

					# session shown once it differs

					if not agent.last_turn or agent.session_statistics.passes != agent.last_turn.passes:
						print(agent.session_statistics.summary_render(configuration["context"], "Session:", not arguments.chat))
				elif command == "/context":
					estimate = agent.context.tokens_count(agent._messages_full())
					statistics = agent.last_turn
					measured = "" if not statistics or statistics.context_estimated else f", {statistics.latest_context_tokens:,} at the last measure"
					print(f"Context: about {estimate:,} of {configuration['context']:,} tokens used, {100 * estimate / configuration['context']:.0f}%{measured}.\n"
						  f"Older messages are trimmed at {int(configuration['prune_at'] * 100)}%. Messages so far: {len(agent.messages)}.")
				elif command == "/reset":
					session_persist()
					agent.state_reset()

					# memory and project file read again

					if workspace:
						try:
							agent.system, system_base, sources = instructions_load(configuration, workspace.root)
							system_source = ", ".join([system_base] + sources)
						except module_configuration.ConfigError as error:
							interface.message_show("warning", f"Instructions kept: {error}")
					session = store.session_create(key_session(), configuration["model"])
					interface.message_show("success", f"Session started: {session['id']}.", sys.stdout)
				elif command == "/save":
					session_persist()
					interface.message_show("success", f"Session saved: {store.path_build(session['id'])}.", sys.stdout)
				elif command == "/sessions":
					list_sessions = store.sessions_list(key_session())[:20]
					if not list_sessions:
						print(f"No saved sessions in this {text_place} yet.")
					for item in list_sessions:
						print(f"{item['id']}  {item['updated']}  {item['preview']}")
				elif command == "/resume":
					try:
						id_session = rest or store.latest_find(key_session())
						if not id_session:
							raise SessionError(f"Session not found: no earlier session in this {text_place}.")
						session_persist()
						session = store.session_load(id_session, key_session())
						agent.messages = session["messages"]
						agent.session_statistics = Statistics.dictionary_load(session.get("statistics", {}))
						interface.message_show("success", f"Session resumed: {id_session}, {len(agent.messages)} messages.", sys.stdout)
					except SessionError as error:
						interface.message_show("error", str(error))
				elif command == "/model":
					if rest:
						configuration["model"] = rest

						# context 0 follows the new model

						agent.context.limit = module_ollama.context_resolve(configuration)
						interface.message_show("success", f"Model set: {configuration['model']}.", sys.stdout)
					else:
						print(f"Model: {configuration['model']}")
				elif command == "/memory" and not arguments.chat:
					if rest:
						memory_edit(rest, interface)
					else:
						directory_memory = module_configuration.memory_locate()
						index, _ = module_memory.index_read(directory_memory, 0)
						state = "on" if configuration["memory"] else "off"
						print(f"Memory ({state}): {directory_memory}\n\n{index or '(empty: ADA saves topics as you correct it, or type /memory <topic>)'}")
				elif command == "/configuration":
					print(f"Settings folder: {module_configuration.configuration_locate()}\nData folder: {module_configuration.data_locate()}\nInstructions: {system_source}")

					# settings only, not what ADA worked out

					print(json.dumps({key: value for key, value in configuration.items() if key not in ("system", "context_auto", "output_set")}, indent=1))
				else:
					interface.message_show("error", f"Not a command: {command}. Type '/help' to see them all.")
				continue
			request_run(line)
		finally:
			interface.line_space()
	session_persist()
	return 0

if __name__ == "__main__":
	sys.exit(main())
