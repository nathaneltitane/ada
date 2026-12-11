# optimize: measure thread counts and context windows, then offer the fastest

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from . import configuration as module_configuration, ollama as module_ollama, output as module_output
from .commands import model_missing_text
from .messages import (ANSWERS_ALWAYS, ANSWERS_YES, ARGUMENT_MODEL, ARGUMENT_MODEL_PREFIX, CAPABILITY_THINKING, CHARACTER_GAUGE, CHARACTER_GAUGE_POINTER, CODE_COLOR_GAUGE_EMPTY,
	CODE_COLOR_GAUGE_REST, CODE_COLOR_ORANGE, CODE_OPTIMIZE_INTERRUPTED, CODE_SIGNAL_OFFSET, CODE_TRIAL_TIMEOUT, COMMAND_LSCPU, COMMAND_PRELOAD_ACTIVE, COMMAND_PRELOAD_LOADED,
	COMMAND_PRELOAD_START, COMMAND_PRELOAD_STOP, COMMAND_TRASH, COUNT_COLUMNS_MINIMUM, COUNT_FRACTION_DIGITS, COUNT_GAUGE_FRAME, COUNT_GAUGE_MINIMUM, COUNT_MILLISECONDS,
	COUNT_RATE_FACTOR, COUNT_ROUNDS, COUNT_TENTHS, COUNT_TENTHS_SECOND_DIVIDER, COUNTS_CONTEXT_CANDIDATES, DIRECTORY_OPTIMIZE_CACHE, DIRECTORY_PROCESSES, ERROR_OPTIMIZE_DIRECTORY,
	ERROR_OPTIMIZE_UNREACHABLE, ERROR_UNLOAD_FAILED, ERROR_UNLOAD_LIST, FORMAT_FOUND_PROCESS, FORMAT_OPTIMIZE_APPLY, FORMAT_OPTIMIZE_APPLY_CONTEXT, FORMAT_OPTIMIZE_CLOCK,
	FORMAT_OPTIMIZE_HEADER, FORMAT_OPTIMIZE_HEADER_HINT, FORMAT_OPTIMIZE_HINT, FORMAT_OPTIMIZE_OVER_LIMIT, FORMAT_OPTIMIZE_STOPPED, FORMAT_OPTIMIZE_TENTHS, FORMAT_TABLE_ROW,
	FORMAT_TICKER_LIMIT, FORMAT_TICKER_LINE, FORMAT_TICKER_NORMAL, FORMAT_TRIAL_CONTEXT, FORMAT_TRIAL_FAILED_VALUE, FORMAT_TRIAL_NUMBER, FORMAT_TRIAL_SETUP,
	FORMAT_TRIAL_SLOW_VALUE, FORMAT_TRIAL_THREADS, FORMAT_TRIAL_WRITING, FOUND_BUILD, FOUND_DOWNLOAD, FOUND_INSTANCE, FOUND_MODEL, FOUND_SERVICE, KEY_CAPABILITIES,
	KEY_STATISTICS_GENERATED_TOKENS, KEY_STATISTICS_GENERATION_SECONDS, KEY_STATISTICS_LOAD, KEY_STATISTICS_PROMPT_SECONDS, KEY_STATISTICS_PROMPT_TOKENS, LABEL_LSCPU_CORES,
	LABEL_LSCPU_SOCKETS, LABEL_OPTIMIZE_CELL_EMPTY, LABEL_OPTIMIZE_CONTEXT, LABEL_OPTIMIZE_MINUTES, LABEL_OPTIMIZE_OVER, LABEL_OPTIMIZE_SECONDS_ZERO, LABEL_OPTIMIZE_THREADS,
	LABEL_TABLE_CONTEXT, LABEL_TABLE_FIRST, LABEL_TABLE_READING, LABEL_TABLE_SETUP, LABEL_TABLE_THREADS, LABEL_TABLE_WHOLE, LABEL_TABLE_WRITING, MARKER_BEST,
	MESSAGE_NONE_FINISHED, MESSAGE_OPTIMIZE_INTERRUPTED, MESSAGE_OPTIMIZE_KEPT, MESSAGE_OPTIMIZE_NOTHING, MESSAGE_OPTIMIZE_NOTICE_CONTEXT, MESSAGE_OPTIMIZE_NOTICES,
	MESSAGE_OPTIMIZE_STOPPED, MESSAGE_SETTINGS_SAVED, MESSAGE_TABLE_NOTE, MESSAGE_TRIAL_FAILED, MESSAGE_TRIAL_SLOW, MESSAGE_TRIAL_SLOW_NOTICE, MODE_OPTIMIZE_CONTEXT,
	MODULE_AGENT_ENTRY, NAME_FILE_COMMAND_LINE, NAME_FILE_STATUS, NAME_MODEL_DEFAULT_INSTANCE, NAME_PROGRAM_AGENT, NAME_PROGRAM_OLLAMA, PATTERN_STATISTICS_VALUE,
	PATTERN_TRIAL_REASON, PREFIX_BLOB, PREFIX_MODEL_SOURCE, PREFIX_OPTIMIZE_TEMPORARY, PROMPT_OPTIMIZE_CLOSE, PROMPT_OPTIMIZE_RESTART, SECONDS_CLOSE_STEP, SECONDS_CLOSE_WAIT,
	SECONDS_LIMIT_WARNING, SECONDS_PER_MINUTE, SECONDS_TRIAL_ESTIMATE, SECONDS_TRIAL_GRACE, SECONDS_TRIAL_LIMIT, SECONDS_TRIAL_TICKER, SEQUENCE_CURSOR_HIDE,
	SEQUENCE_CURSOR_SAVE, SEQUENCE_CURSOR_SHOW, SEQUENCE_LINE_RESTORE, STATE_PRELOAD_ACTIVATING, STATE_PRELOAD_LOADED, SUFFIX_LATEST, SUFFIX_TRIAL_ERRORS, SUFFIX_TRIAL_JSON,
	TEXT_TRIAL_PROMPT, UNIT_PRELOAD, WORD_OLLAMA_CREATE, WORD_OLLAMA_PULL)
from .terminal_input import echo_restore, echo_set

# names of the measured figures

NAMES_FIGURE = ("setup", "reading", "writing", "first", "whole")

# how a finished trial ended

OUTCOME_DONE = "done"
OUTCOME_SLOW = "slow"
OUTCOME_RESTART = "restart"

class TrialFailedError(Exception):
	pass

class NoneFinishedError(Exception):
	pass

def seconds_now() -> int:

	# use to read whole seconds from a steady clock

	return int(time.monotonic())

def seconds_wait(seconds: int) -> None:

	# use to wait whole seconds

	time.sleep(seconds)

def command_run(arguments: list | tuple, environment: dict | None = None) -> tuple[int, str]:

	# use to run a program quietly, its status and output

	try:
		result = subprocess.run(list(arguments), capture_output=True, text=True, env=environment, timeout=60)
	except (OSError, subprocess.SubprocessError):
		return 1, ""
	return result.returncode, result.stdout

def process_signal(number_process: int, number_signal: int) -> None:

	# use to send a signal to one process

	try:
		os.kill(number_process, number_signal)
	except OSError:
		pass

def count_logical_read() -> int:

	# use to count the processors this run may use

	try:
		return len(os.sched_getaffinity(0))
	except (AttributeError, OSError):
		return os.cpu_count() or 1

def time_format(seconds: int) -> str:

	# use to write seconds as minutes and seconds

	return FORMAT_OPTIMIZE_CLOCK.format(seconds // SECONDS_PER_MINUTE, seconds % SECONDS_PER_MINUTE)

def tenths_format(count: int) -> str:

	# use to write tenths as a decimal

	return FORMAT_OPTIMIZE_TENTHS.format(count // COUNT_TENTHS, count % COUNT_TENTHS)

def hint_build(text: str, hint: str) -> str:

	# use to put a hint after a text

	return FORMAT_OPTIMIZE_HINT.format(text, hint)

def threads_candidates_build(text_lscpu: str, count_logical: int) -> list[int]:

	# use to list thread counts: cores, logical processors, half the cores

	count_cores_socket, count_sockets = 1, 1
	for line_lscpu in text_lscpu.splitlines():
		for label, name_count in ((LABEL_LSCPU_CORES, "cores"), (LABEL_LSCPU_SOCKETS, "sockets")):
			if line_lscpu.startswith(label):
				text_count = line_lscpu[len(label):].strip()
				if text_count.isdigit():
					if name_count == "cores":
						count_cores_socket = int(text_count)
					else:
						count_sockets = int(text_count)
	count_cores = count_cores_socket * count_sockets
	candidates = []
	for count_candidate in (count_cores, count_logical, count_cores // 2):
		if count_candidate > 0 and count_candidate not in candidates:
			candidates.append(count_candidate)
	return candidates

def statistics_text_read(line_json: str, key: str) -> str:

	# use to find the first number written after a key

	match_value = re.search(PATTERN_STATISTICS_VALUE.format(key), line_json)
	return match_value.group(1) if match_value else ""

def statistics_count_read(line_json: str, key: str) -> int:

	# use to read a whole count, an exponent counts as nothing

	text_value = statistics_text_read(line_json, key)
	if not text_value or "e" in text_value.lower():
		return 0
	try:
		return int(text_value.split(".")[0] or 0)
	except ValueError:
		return 0

def statistics_milliseconds_read(line_json: str, key: str) -> int:

	# use to read seconds as whole milliseconds, never rounded

	text_value = statistics_text_read(line_json, key)
	if not text_value or "e" in text_value.lower():
		return 0
	text_whole, _, text_fraction = text_value.partition(".")
	try:
		return int(text_whole or 0) * COUNT_MILLISECONDS + int((text_fraction + "0" * COUNT_FRACTION_DIGITS)[:COUNT_FRACTION_DIGITS] or 0)
	except ValueError:
		return 0

def figures_build(line_json: str) -> dict[str, int]:

	# use to turn the statistics line of one trial into the figures kept

	milliseconds_load = statistics_milliseconds_read(line_json, KEY_STATISTICS_LOAD)
	milliseconds_prompt = statistics_milliseconds_read(line_json, KEY_STATISTICS_PROMPT_SECONDS)
	milliseconds_generation = statistics_milliseconds_read(line_json, KEY_STATISTICS_GENERATION_SECONDS)
	count_prompt = statistics_count_read(line_json, KEY_STATISTICS_PROMPT_TOKENS)
	count_generated = statistics_count_read(line_json, KEY_STATISTICS_GENERATED_TOKENS)
	return {
		"setup": milliseconds_load,
		"reading": count_prompt * COUNT_RATE_FACTOR // milliseconds_prompt if milliseconds_prompt else 0,
		"writing": count_generated * COUNT_RATE_FACTOR // milliseconds_generation if milliseconds_generation else 0,
		"first": milliseconds_load + milliseconds_prompt,
		"whole": milliseconds_load + milliseconds_prompt + milliseconds_generation,
	}

def json_line_find(file_json: str) -> str:

	# use to read the last line that starts a json object

	try:
		with open(file_json, encoding="utf-8", errors="replace") as handle:
			lines = handle.read().splitlines()
	except OSError:
		return ""
	for line in reversed(lines):
		if line.startswith("{"):
			return line
	return ""

def reason_read(file_errors: str) -> str:

	# use to join the last marked message of a trial and the lines after it

	try:
		with open(file_errors, encoding="utf-8", errors="replace") as handle:
			lines = handle.read().splitlines()
	except OSError:
		return ""
	index_last = -1
	text_first = ""
	for index_line, line in enumerate(lines):
		match_marker = re.match(PATTERN_TRIAL_REASON, line)
		if match_marker:
			index_last, text_first = index_line, match_marker.group(1)
	if index_last < 0:
		return ""
	parts = [text_first.strip()] + [line.strip() for line in lines[index_last + 1:]]
	return " ".join(part for part in parts if part)

def best_find(values: list[int], whole: dict, timed_out: dict) -> int | None:

	# use to find the shortest whole answer, the earliest wins a tie

	best = None
	for value in values:
		if timed_out.get(value) or value not in whole:
			continue
		if best is None or whole[value] < whole[best]:
			best = value
	return best

def table_lines_build(values: list[int], label: str, results: dict, timed_out: dict, best: int | None) -> list[str]:

	# use to build the table of one phase in candidate order

	lines = [FORMAT_TABLE_ROW.format(label, LABEL_TABLE_SETUP, LABEL_TABLE_READING, LABEL_TABLE_WRITING, LABEL_TABLE_FIRST, LABEL_TABLE_WHOLE, "")]
	for value in values:
		if timed_out.get(value) or value not in results["whole"]:
			text_over = FORMAT_OPTIMIZE_OVER_LIMIT.format(LABEL_OPTIMIZE_OVER, time_format(SECONDS_TRIAL_LIMIT))
			lines.append(FORMAT_TABLE_ROW.format(value, *[LABEL_OPTIMIZE_CELL_EMPTY] * 4, text_over, ""))
			continue
		lines.append(FORMAT_TABLE_ROW.format(
			value,
			tenths_format(results["setup"][value] // COUNT_ROUNDS // COUNT_TENTHS_SECOND_DIVIDER),
			tenths_format(results["reading"][value] // COUNT_ROUNDS),
			tenths_format(results["writing"][value] // COUNT_ROUNDS),
			tenths_format(results["first"][value] // COUNT_ROUNDS // COUNT_TENTHS_SECOND_DIVIDER),
			tenths_format(results["whole"][value] // COUNT_ROUNDS // COUNT_TENTHS_SECOND_DIVIDER),
			MARKER_BEST if value == best else ""))
	return lines

def gauge_build(width: int, seconds_elapsed: int, seconds_estimate: int, is_color: bool) -> str:

	# use to draw the bar: filled blocks, a pointer, then the grey rest

	if seconds_estimate <= 0:
		return module_output.color_apply(CODE_COLOR_GAUGE_EMPTY, CHARACTER_GAUGE * width, is_color)
	count_filled = min(width, -(-width * seconds_elapsed // seconds_estimate))
	text_before = CHARACTER_GAUGE * max(0, count_filled - 1)
	text_pointer = CHARACTER_GAUGE_POINTER if count_filled > 0 else ""
	text_rest = module_output.color_apply(CODE_COLOR_GAUGE_REST, CHARACTER_GAUGE * (width - count_filled), is_color)
	return text_before + text_pointer + text_rest

def ticker_line_build(seconds_elapsed: int, seconds_estimate: int, seconds_done: int, count_trials: int, count_done: int, columns: int, is_color: bool) -> str:

	# use to build the progress line of a running trial

	seconds_run = seconds_done + seconds_elapsed
	seconds_run_estimate = seconds_done + seconds_estimate * max(0, count_trials - count_done)
	text_elapsed = time_format(seconds_elapsed) if seconds_elapsed else LABEL_OPTIMIZE_SECONDS_ZERO
	code_color = ""
	if seconds_elapsed >= SECONDS_TRIAL_LIMIT - SECONDS_LIMIT_WARNING:
		code_color = CODE_COLOR_ORANGE
		text_line = FORMAT_TICKER_LIMIT.format(text_elapsed, time_format(seconds_estimate), LABEL_OPTIMIZE_MINUTES, time_format(SECONDS_TRIAL_LIMIT), LABEL_OPTIMIZE_MINUTES)
	else:
		text_line = FORMAT_TICKER_NORMAL.format(text_elapsed, time_format(seconds_estimate), LABEL_OPTIMIZE_MINUTES, time_format(seconds_run), time_format(seconds_run_estimate), LABEL_OPTIMIZE_MINUTES)
	width_gauge = max(COUNT_GAUGE_MINIMUM, columns - len(module_output.INDENT) - len(text_line) - COUNT_GAUGE_FRAME)
	text_color = f"\033[{code_color}m" if is_color and code_color else ""
	text_reset = module_output.TEXT_RESET if text_color else ""
	text_gauge = gauge_build(width_gauge, seconds_elapsed, seconds_estimate, is_color)
	return FORMAT_TICKER_LINE.format(SEQUENCE_LINE_RESTORE, module_output.INDENT, text_color, text_line, text_gauge, text_color, text_reset)

def trial_command_build(name_model: str, directory_trial: str, count_threads: int, count_context: int | None, list_think: list[str]) -> list[str]:

	# use to build the command that runs one trial through ADA itself

	command = [sys.executable, "-m", MODULE_AGENT_ENTRY, "-w", directory_trial, "--root", directory_trial, ARGUMENT_MODEL, name_model, *list_think, "--threads", str(count_threads)]
	if count_context:
		command += ["--context", str(count_context)]
	return command + ["-p", TEXT_TRIAL_PROMPT, "--no-session", "--statistics", "json"]

def trial_environment_build() -> dict:

	# use to let the trial find this ADA package

	directory_library = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	directories = [directory_library] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])
	return {**os.environ, "PYTHONPATH": os.pathsep.join(directories)}

def process_stop(process) -> None:

	# use to ask a trial to stop, then force it after the grace

	try:
		process.send_signal(signal.SIGINT)
	except OSError:
		pass
	try:
		process.wait(timeout=SECONDS_TRIAL_GRACE)
	except subprocess.TimeoutExpired:
		process.kill()
		process.wait()

def status_code(code_return: int) -> int:

	# use to give a signal ending the status a shell reports

	return CODE_SIGNAL_OFFSET - code_return if code_return < 0 else code_return

def process_wait(process, on_tick) -> int:

	# use to wait for a trial, draw the progress, and stop it at the limit

	seconds_begin = seconds_now()
	is_timed_out = False
	try:
		while True:

			# draw first, then wait

			if on_tick:
				on_tick()
			seconds_elapsed = seconds_now() - seconds_begin
			if seconds_elapsed >= SECONDS_TRIAL_LIMIT:
				is_timed_out = True
				process_stop(process)
				break
			try:
				process.wait(timeout=min(SECONDS_TRIAL_TICKER, SECONDS_TRIAL_LIMIT - seconds_elapsed))
				break
			except subprocess.TimeoutExpired:
				continue
	finally:

		# nothing outlives the trial

		if process.poll() is None:
			process_stop(process)
	return CODE_TRIAL_TIMEOUT if is_timed_out else status_code(process.returncode)

def trial_process_run(command: list[str], environment: dict, file_json: str, file_errors: str, on_tick) -> int:

	# use to run one trial, its output in two files, and give its status

	try:
		with open(file_json, "w", encoding="utf-8") as handle_json, open(file_errors, "w", encoding="utf-8") as handle_errors:
			process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=handle_json, stderr=handle_errors, env=environment)
			return process_wait(process, on_tick)
	except OSError:
		return 1

def answer_read(text: str) -> str:

	# use to ask one question on the line and read the answer

	module_output.block_space()
	module_output.text_write(module_output.message_format("question", text, module_output.color_check(sys.stdout)) + " ", sys.stdout)
	try:
		answer = input().strip()
	except EOFError:
		answer = ""

	# a piped answer leaves the line open

	if not sys.stdin.isatty():
		module_output.text_write("\n", sys.stdout)
	module_output.space_set(False)
	return answer

def input_discard() -> None:

	# use to drop keys typed while the trials ran

	if not sys.stdin.isatty():
		return
	try:
		import termios
		termios.tcflush(sys.stdin, termios.TCIFLUSH)
	except Exception:
		pass

def block_print(kind: str, text: str, details: list[str] | tuple = (), stream=None) -> None:

	# use to print a message and the detail lines under it as one block

	stream = stream or sys.stdout
	is_color = module_output.color_check(stream)
	module_output.block_space()

	def block_build(width: int) -> str:

		# use to build the block for one width

		text_block = module_output.message_format(kind, text, is_color, width)
		if details:
			text_block += "\n" + module_output.detail_build(list(details), width, is_color)
		return text_block

	module_output.block_print(stream, block_build)

def processes_ancestors_read(directory_processes: str) -> set[int]:

	# use to list this process and the processes that started it

	numbers = set()
	number_process = os.getpid()
	for _ in range(64):
		if number_process <= 0 or number_process in numbers:
			break
		numbers.add(number_process)
		try:
			with open(os.path.join(directory_processes, str(number_process), NAME_FILE_STATUS), encoding="utf-8", errors="replace") as handle:
				text_status = handle.read()
			number_process = int(text_status.rsplit(")", 1)[1].split()[1])
		except (OSError, IndexError, ValueError):
			break
	return numbers

def agent_paths_find() -> set[str]:

	# use to list where the ada program lives

	paths = set()
	for path_candidate in (sys.argv[0], shutil.which(NAME_PROGRAM_AGENT)):
		if path_candidate:
			paths.add(os.path.realpath(path_candidate))
	return paths

def argument_agent_check(argument: str, paths_agent: set[str]) -> bool:

	# use to check that an argument is the path of the ada program

	return os.path.isabs(argument) and os.path.realpath(argument) in paths_agent

def instance_model_read(arguments: list[str]) -> str:

	# use to read the model an ada run was given, the last one wins

	name_model = NAME_MODEL_DEFAULT_INSTANCE
	for index_argument, argument in enumerate(arguments):
		if argument == ARGUMENT_MODEL and index_argument + 1 < len(arguments):
			name_model = arguments[index_argument + 1]
		elif argument.startswith(ARGUMENT_MODEL_PREFIX):
			name_model = argument[len(ARGUMENT_MODEL_PREFIX):]
	return name_model

def processes_scan(directory_processes: str, paths_agent: set[str], numbers_excluded: set[int]) -> list[dict]:

	# use to find ada runs, downloads and model builds

	entries = []
	try:
		names_entry = sorted(name for name in os.listdir(directory_processes) if name.isdigit())
	except OSError:
		return entries
	for name_entry in names_entry:
		number_process = int(name_entry)
		if number_process in numbers_excluded:
			continue

		# a vanished or unreadable entry is skipped

		try:
			with open(os.path.join(directory_processes, name_entry, NAME_FILE_COMMAND_LINE), "rb") as handle:
				data_arguments = handle.read()
		except OSError:
			continue
		arguments = [part.decode("utf-8", "replace") for part in data_arguments.split(b"\0") if part]
		if not arguments:
			continue
		if argument_agent_check(arguments[0], paths_agent) or (len(arguments) > 1 and argument_agent_check(arguments[1], paths_agent)):
			entries.append({"found": FOUND_INSTANCE, "hint": FORMAT_FOUND_PROCESS.format(instance_model_read(arguments), number_process), "pid": number_process})
		elif os.path.basename(arguments[0]) == NAME_PROGRAM_OLLAMA and len(arguments) > 2 and arguments[1] in (WORD_OLLAMA_PULL, WORD_OLLAMA_CREATE):
			is_download = arguments[1] == WORD_OLLAMA_PULL
			entries.append({"found": FOUND_DOWNLOAD if is_download else FOUND_BUILD, "hint": FORMAT_FOUND_PROCESS.format(arguments[2], number_process), "pid": number_process})
	return entries

def source_read(information_model: dict | None) -> str:

	# use to read the weights file a model is built from

	for line in str((information_model or {}).get("modelfile") or "").splitlines():
		if line.startswith(PREFIX_MODEL_SOURCE):
			return line[len(PREFIX_MODEL_SOURCE):].strip()
	return ""

def model_base_find(configuration: dict, name: str, names_installed: list[str]) -> str:

	# use to find the downloaded model a build was made from, empty when none

	source_build = source_read(module_ollama.model_show(configuration, name))
	if not source_build:
		return ""
	parents = module_ollama.models_parents_list(configuration)
	if parents is None:
		return ""
	names_all = set(names_installed) | {name_installed.removesuffix(SUFFIX_LATEST) for name_installed in names_installed}
	parent = parents.get(name) or parents.get(name + SUFFIX_LATEST) or ""

	# a downloaded model is its own base

	if not parent or (not parent.startswith(PREFIX_BLOB) and parent not in names_all):
		return ""
	candidates = []
	for name_other in names_installed:
		if name_other in (name, name + SUFFIX_LATEST) or name_other.removesuffix(SUFFIX_LATEST) == name:
			continue
		parent_other = parents.get(name_other, "")
		if parent_other and (parent_other.startswith(PREFIX_BLOB) or parent_other in names_all):
			continue
		if source_read(module_ollama.model_show(configuration, name_other)) == source_build:
			candidates.append(name_other)
	if not candidates:
		return ""
	return min(candidates, key=lambda name_candidate: (len(name_candidate), name_candidate.encode())).removesuffix(SUFFIX_LATEST)

def preload_start() -> None:

	# use to start the login preload service again when it exists

	_, text_state = command_run(COMMAND_PRELOAD_LOADED)
	if text_state.strip() == STATE_PRELOAD_LOADED:
		command_run(COMMAND_PRELOAD_START)

class Optimization:
	def __init__(self, configuration: dict, mode: str, list_think: list[str], directory_processes: str | None = None):

		# use to keep what one optimization measures

		self.configuration, self.name_model = configuration, configuration["model"]
		self.is_context = mode == MODE_OPTIMIZE_CONTEXT
		self.word_measured = mode
		self.list_think = list_think
		self.directory_processes = directory_processes or DIRECTORY_PROCESSES
		self.candidates: list[int] = []

		# counters of one attempt

		self.count_trials = 0
		self.index_trial = 0
		self.seconds_trials_done = 0
		self.count_trials_done = 0
		self.seconds_trial_start = 0

		# what to put back at the end

		self.directory_trial = ""
		self.file_json = ""
		self.file_errors = ""
		self.settings_terminal = None
		self.is_restored = True
		self.is_preload_stopped = False

	def entries_scan(self) -> list[dict]:

		# use to find what shares the model: runs, preload service, loaded models

		entries = processes_scan(self.directory_processes, agent_paths_find(), processes_ancestors_read(self.directory_processes))

		# the login service

		self.is_preload_stopped = False
		_, text_state = command_run(COMMAND_PRELOAD_ACTIVE)
		if text_state.strip() == STATE_PRELOAD_ACTIVATING:
			self.is_preload_stopped = True
			entries.append({"found": FOUND_SERVICE, "hint": UNIT_PRELOAD, "pid": 0})

		# the loaded models

		names_loaded = module_ollama.models_loaded_list(self.configuration) or []
		if names_loaded:
			names_installed = module_ollama.models_list(self.configuration) or []
			for name_loaded in names_loaded:
				name_base = model_base_find(self.configuration, name_loaded, names_installed)
				entries.append({"found": FOUND_MODEL, "hint": FORMAT_FOUND_PROCESS.format(name_loaded, name_base) if name_base else name_loaded, "pid": 0})
		return entries

	def processes_close(self, entries: list[dict]) -> None:

		# use to stop the service and the runs, then unload the models

		if self.is_preload_stopped:
			command_run(COMMAND_PRELOAD_STOP)

		# ask first, force after the wait

		numbers = [entry["pid"] for entry in entries if entry["pid"]]
		for number_process in numbers:
			process_signal(number_process, signal.SIGTERM)
		for _ in range(SECONDS_CLOSE_WAIT):
			if not any(os.path.exists(os.path.join(self.directory_processes, str(number_process))) for number_process in numbers):
				break
			seconds_wait(SECONDS_CLOSE_STEP)
		for number_process in numbers:
			if os.path.exists(os.path.join(self.directory_processes, str(number_process))):
				process_signal(number_process, signal.SIGKILL)
		for entry in entries:
			module_output.message_print("success", hint_build(entry["found"][1], entry["hint"]), sys.stdout)
		self.models_unload()

	def models_unload(self) -> None:

		# use to free every loaded model

		result_unload = module_ollama.models_unload(self.configuration)
		if result_unload is None:
			module_output.message_print("error", ERROR_UNLOAD_LIST.format(self.configuration["host"]))
			return
		for name_failed in result_unload[1]:
			module_output.message_print("error", ERROR_UNLOAD_FAILED.format(name_failed))

	def stopped_print(self) -> None:

		# use to say nothing was changed

		block_print("warning", hint_build(MESSAGE_OPTIMIZE_STOPPED, self.name_model), [FORMAT_OPTIMIZE_STOPPED.format(self.word_measured)])

	def restore(self, is_preload: bool) -> None:

		# use to put the screen and the models back, trash the trial files

		if self.is_restored:
			return
		self.is_restored = True

		# the cursor and the typing

		if sys.stdout.isatty():
			module_output.text_write(SEQUENCE_CURSOR_SHOW, sys.stdout)
		if sys.stdin.isatty():
			echo_restore(self.settings_terminal)

		# models out of memory

		module_ollama.models_unload(self.configuration)

		# temporary files to the trash

		for path_trial in (self.directory_trial, self.file_json, self.file_errors):
			if path_trial and os.path.exists(path_trial):
				command_run([*COMMAND_TRASH, path_trial])
		if is_preload:
			preload_start()

	def directory_prepare(self) -> bool:

		# use to make the empty folder the trials work in

		try:
			directory_base = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"), DIRECTORY_OPTIMIZE_CACHE)
			os.makedirs(directory_base, exist_ok=True)
			self.directory_trial = tempfile.mkdtemp(prefix=PREFIX_OPTIMIZE_TEMPORARY, dir=directory_base)
		except OSError as error:
			module_output.message_print("error", ERROR_OPTIMIZE_DIRECTORY.format(error))
			return False
		self.file_json = self.directory_trial + SUFFIX_TRIAL_JSON
		self.file_errors = self.directory_trial + SUFFIX_TRIAL_ERRORS
		return True

	def ticker_draw(self) -> None:

		# use to draw the progress line of the running trial

		seconds_estimate = self.seconds_trials_done // self.count_trials_done if self.count_trials_done else SECONDS_TRIAL_ESTIMATE
		columns = max(COUNT_COLUMNS_MINIMUM, module_output.width_get())
		module_output.text_write(ticker_line_build(seconds_now() - self.seconds_trial_start, seconds_estimate, self.seconds_trials_done, self.count_trials, self.count_trials_done,
				columns, module_output.color_check(sys.stdout)), sys.stdout)

	def trial_run(self, count_threads: int, count_context: int | None) -> tuple[str, dict]:

		# use to run one cold trial, its outcome and figures

		result_unload = module_ollama.models_unload(self.configuration)
		if result_unload is None:
			module_output.message_print("error", ERROR_UNLOAD_LIST.format(self.configuration["host"]))
		self.seconds_trial_start = seconds_now()
		is_terminal = sys.stdout.isatty()

		# hide the cursor and keep the line for the ticker

		if is_terminal:
			module_output.text_write(SEQUENCE_CURSOR_HIDE + SEQUENCE_CURSOR_SAVE, sys.stdout)
		command = trial_command_build(self.name_model, self.directory_trial, count_threads, count_context, self.list_think)
		try:
			status = trial_process_run(command, trial_environment_build(), self.file_json, self.file_errors, self.ticker_draw if is_terminal else None)
		finally:
			if is_terminal:
				module_output.text_write(SEQUENCE_LINE_RESTORE, sys.stdout)

		# a stop from the keyboard reached the trial

		if status == CODE_OPTIMIZE_INTERRUPTED:
			raise KeyboardInterrupt
		self.seconds_trials_done += seconds_now() - self.seconds_trial_start
		self.count_trials_done += 1
		line_json = json_line_find(self.file_json)
		if status == CODE_TRIAL_TIMEOUT:
			return OUTCOME_SLOW, {}
		if status != 0 or not line_json:
			raise TrialFailedError(status)
		return OUTCOME_DONE, figures_build(line_json)

	def trial_failed_print(self, status: int, count_threads: int, count_context: int | None) -> None:

		# use to report a failed trial with the reason its output gave

		text_value = FORMAT_TRIAL_CONTEXT.format(count_threads, count_context) if count_context else FORMAT_TRIAL_THREADS.format(count_threads)
		reason = reason_read(self.file_errors)
		block_print("error", hint_build(MESSAGE_TRIAL_FAILED, FORMAT_TRIAL_FAILED_VALUE.format(text_value, status)), [reason] if reason else [], sys.stderr)
		self.stopped_print()

	def phase_run(self, values: list[int], count_threads: int | None) -> int:

		# use to run every round of one phase, print its table, and give the best value

		results: dict[str, dict] = {name_figure: {} for name_figure in NAMES_FIGURE}
		timed_out: dict[int, bool] = {}
		is_context = count_threads is not None
		for index_round in range(COUNT_ROUNDS):

			# the order turns every round

			for value in (values if index_round % 2 == 0 else list(reversed(values))):
				if timed_out.get(value):
					continue
				self.index_trial += 1
				text_value = FORMAT_TRIAL_CONTEXT.format(count_threads, value) if is_context else FORMAT_TRIAL_THREADS.format(value)
				module_output.message_print("action", hint_build(FORMAT_TRIAL_NUMBER.format(self.index_trial, self.count_trials), text_value), sys.stdout)
				module_output.line_space()
				try:
					outcome, figures = self.trial_run(count_threads if is_context else value, value if is_context else None)
				except TrialFailedError as error:
					self.trial_failed_print(error.args[0], count_threads if is_context else value, value if is_context else None)
					raise
				if outcome == OUTCOME_SLOW:
					text_unit = LABEL_OPTIMIZE_CONTEXT if is_context else LABEL_OPTIMIZE_THREADS
					block_print("warning", hint_build(MESSAGE_TRIAL_SLOW, FORMAT_TRIAL_SLOW_VALUE.format(value, text_unit, time_format(SECONDS_TRIAL_LIMIT), LABEL_OPTIMIZE_MINUTES)), [MESSAGE_TRIAL_SLOW_NOTICE])
					timed_out[value] = True
					self.count_trials -= COUNT_ROUNDS - index_round - 1
					continue

				# add the figures of this round

				for name_figure in NAMES_FIGURE:
					results[name_figure][value] = results[name_figure].get(value, 0) + figures[name_figure]
				module_output.detail_print([FORMAT_TRIAL_SETUP.format(tenths_format(figures["setup"] // COUNT_TENTHS_SECOND_DIVIDER), tenths_format(figures["reading"])),
						FORMAT_TRIAL_WRITING.format(tenths_format(figures["writing"]))], sys.stdout)
		best = best_find(values, results["whole"], timed_out)
		self.table_print(values, LABEL_TABLE_CONTEXT if is_context else LABEL_TABLE_THREADS, results, timed_out, best)
		if best is None:
			module_output.message_print("error", hint_build(MESSAGE_NONE_FINISHED, self.name_model))
			self.stopped_print()
			raise NoneFinishedError
		return best

	def table_print(self, values: list[int], label: str, results: dict, timed_out: dict, best: int | None) -> None:

		# use to print the table as plain text, then its note

		module_output.block_space()
		module_output.text_write("\n".join(table_lines_build(values, label, results, timed_out, best)) + "\n\n", sys.stdout)
		module_output.space_set(True)
		module_output.detail_print([MESSAGE_TABLE_NOTE], sys.stdout)

	def measure(self) -> tuple[int, int | None]:

		# use to measure threads, then contexts when asked

		best_threads = self.phase_run(self.candidates, None)
		best_context = self.phase_run(list(COUNTS_CONTEXT_CANDIDATES), best_threads) if self.is_context else None
		return best_threads, best_context

	def attempt(self) -> tuple[str, int | None, dict]:

		# use to run one full attempt, its outcome with an exit code and the settings chosen

		_, text_lscpu = command_run(COMMAND_LSCPU, {**os.environ, "LC_ALL": "C"})
		self.candidates = threads_candidates_build(text_lscpu, count_logical_read())
		self.count_trials = len(self.candidates) * COUNT_ROUNDS + (len(COUNTS_CONTEXT_CANDIDATES) * COUNT_ROUNDS if self.is_context else 0)
		self.index_trial, self.seconds_trials_done, self.count_trials_done = 0, 0, 0
		entries = self.entries_scan()

		# header and notices

		count_minutes = (self.count_trials * SECONDS_TRIAL_ESTIMATE + SECONDS_PER_MINUTE - 1) // SECONDS_PER_MINUTE
		notices = list(MESSAGE_OPTIMIZE_NOTICES) + ([MESSAGE_OPTIMIZE_NOTICE_CONTEXT] if self.is_context else [])
		block_print("information", hint_build(FORMAT_OPTIMIZE_HEADER.format(self.word_measured), FORMAT_OPTIMIZE_HEADER_HINT.format(self.name_model, self.count_trials, count_minutes)), notices)

		# what shares the model

		if entries:
			for entry in entries:
				module_output.message_print("warning", hint_build(entry["found"][0], entry["hint"]), sys.stdout)
			if answer_read(PROMPT_OPTIMIZE_CLOSE) not in ANSWERS_YES:
				module_output.message_print("information", hint_build(MESSAGE_OPTIMIZE_NOTHING, self.name_model), sys.stdout)
				return OUTCOME_DONE, 0, {}
			self.processes_close(entries)

		# the folder and the quiet terminal

		if not self.directory_prepare():
			return OUTCOME_DONE, 1, {}
		self.is_restored = False
		if sys.stdin.isatty():
			self.settings_terminal = echo_set(False)
		try:
			best_threads, best_context = self.measure()
		except (KeyboardInterrupt, SystemExit) as interruption:
			module_output.message_print("warning", hint_build(MESSAGE_OPTIMIZE_INTERRUPTED, self.name_model), sys.stdout)
			self.stopped_print()
			self.restore(True)
			if isinstance(interruption, SystemExit):
				raise
			return OUTCOME_DONE, CODE_OPTIMIZE_INTERRUPTED, {}
		except TrialFailedError:

			# offer another go

			echo_restore(self.settings_terminal)
			input_discard()
			is_restart = answer_read(PROMPT_OPTIMIZE_RESTART) in ANSWERS_YES
			self.restore(not is_restart)
			return (OUTCOME_RESTART, None, {}) if is_restart else (OUTCOME_DONE, 1, {})
		except NoneFinishedError:
			self.restore(True)
			return OUTCOME_DONE, 1, {}
		except BaseException:
			self.restore(True)
			raise

		# measured: no preload yet, the question comes first

		self.restore(False)
		input_discard()
		return self.choice_ask(best_threads, best_context)

	def choice_ask(self, best_threads: int, best_context: int | None) -> tuple[str, int | None, dict]:

		# use to offer the fastest settings and act on the answer

		settings = {"threads": best_threads}
		if best_context:
			settings["context"] = best_context
		answer = answer_read(FORMAT_OPTIMIZE_APPLY.format(best_threads, FORMAT_OPTIMIZE_APPLY_CONTEXT.format(best_context) if best_context else ""))
		if answer in ANSWERS_YES:
			return OUTCOME_DONE, None, settings
		if answer in ANSWERS_ALWAYS:

			# keep threads and context in the settings file

			try:
				file_saved = module_configuration.configuration_save(settings)
			except module_configuration.ConfigurationError as error:
				module_output.message_print("error", str(error))
				return OUTCOME_DONE, 2, {}
			module_output.message_print("success", MESSAGE_SETTINGS_SAVED.format(file_saved), sys.stdout)
			return OUTCOME_DONE, None, settings

		# anything else keeps the settings

		module_output.message_print("information", hint_build(MESSAGE_OPTIMIZE_KEPT, self.name_model), sys.stdout)
		preload_start()
		return OUTCOME_DONE, 0, {}

	def run(self) -> tuple[int | None, dict]:

		# use to run attempts until one ends, an exit code or none to go on, and the settings

		try:
			while True:
				outcome, code_exit, settings = self.attempt()
				if outcome != OUTCOME_RESTART:
					return code_exit, settings
		except KeyboardInterrupt:
			module_output.text_write("\n", sys.stdout)
			return CODE_OPTIMIZE_INTERRUPTED, {}

def optimize_run(mode: str, overrides: dict) -> tuple[int | None, dict]:

	# use to optimize the model, an exit code or none to go on with the settings chosen

	try:
		configuration = module_configuration.configuration_load(None, overrides)[0]
	except module_configuration.ConfigurationError as error:
		module_output.message_print("error", str(error))
		return 2, {}

	# the model must be installed

	names_installed = module_ollama.models_list(configuration)
	if names_installed is None:
		module_output.message_print("error", ERROR_OPTIMIZE_UNREACHABLE.format(configuration["host"]))
		return 1, {}
	if module_ollama.model_find(configuration["model"], names_installed) is None:
		module_output.message_print("error", model_missing_text(configuration["model"], names_installed))
		return 2, {}

	# thinking models are measured without thinking

	information_model = module_ollama.model_show(configuration, configuration["model"]) or {}
	list_think = ["--think=false"] if CAPABILITY_THINKING in (information_model.get(KEY_CAPABILITIES) or []) else []
	return Optimization(configuration, mode, list_think).run()
