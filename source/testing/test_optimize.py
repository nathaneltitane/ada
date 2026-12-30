import contextlib, io, json, os, signal, subprocess, tempfile, unittest
from unittest import mock
from helpers import *  # noqa
from ada_agent import command_line, jsonc, configuration as module_configuration, ollama as module_ollama, optimize as module_optimize
from ada_agent.messages import (ANSWERS_YES, CODE_OPTIMIZE_INTERRUPTED, CODE_TRIAL_TIMEOUT, COMMAND_PRELOAD_ACTIVE, COMMAND_PRELOAD_LOADED, COMMAND_PRELOAD_START,
	COMMAND_PRELOAD_STOP, COMMAND_TRASH, COUNTS_CONTEXT_CANDIDATES, ERROR_EXIT_ONLY_CONFLICT, ERROR_MODEL_MISSING, ERROR_OPTIMIZE_UNREACHABLE, FORMAT_OPTIMIZE_APPLY,
	FORMAT_OPTIMIZE_APPLY_CONTEXT, FOUND_BUILD, FOUND_DOWNLOAD, FOUND_INSTANCE, LABEL_LSCPU_CORES, LABEL_LSCPU_SOCKETS, LABEL_TABLE_THREADS, MARKER_BEST, MESSAGE_NONE_FINISHED,
	MESSAGE_OPTIMIZE_INTERRUPTED, MESSAGE_OPTIMIZE_KEPT, MESSAGE_OPTIMIZE_NOTHING, MESSAGE_OPTIMIZE_STOPPED, MESSAGE_SETTINGS_SAVED, MESSAGE_TABLE_NOTE, MESSAGE_TRIAL_FAILED,
	MESSAGE_TRIAL_SLOW, MESSAGE_TRIAL_SLOW_NOTICE, MODE_OPTIMIZE_CONTEXT, MODE_OPTIMIZE_MODEL, PROMPT_OPTIMIZE_CLOSE, PROMPT_OPTIMIZE_RESTART, SECONDS_TRIAL_LIMIT,
	STATE_PRELOAD_ACTIVATING, STATE_PRELOAD_LOADED, SUFFIX_TRIAL_ERRORS, SUFFIX_TRIAL_JSON, TEXT_TRIAL_PROMPT, UNIT_PRELOAD)

NAME_MODEL = "ada"
ANSWER_YES = ANSWERS_YES[0]
ANSWER_NO = "no"
ANSWER_ALWAYS = "always"
LOGICAL_COUNT = 16
TEXT_LSCPU = f"Architecture:  x86_64\n{LABEL_LSCPU_CORES}   8\n{LABEL_LSCPU_SOCKETS}:   1\n"


# seconds of generation per thread count and per context, whole answers differ by it

SECONDS_GENERATION = {8: 2.0, 16: 3.0, 4: 5.0}
SECONDS_GENERATION_CONTEXT = {32768: 6.0, 16384: 4.0, 8192: 4.0}

def statistics_line_build(seconds_generation):

	# use to build the json line a trial prints last

	return json.dumps({"stop": "done", "checked": True, "text": "1 2 3", "statistics": {"load_seconds": 1.0, "prompt_tokens": 100, "prompt_evaluation_seconds": 0.5,
					  "generated_tokens": 40, "generation_seconds": seconds_generation}})

class Scenario:

	# use to run optimize with stand-ins for every outside thing

	def __init__(self, answers, text_lscpu=TEXT_LSCPU, script=None, thinking=False, state_preload="inactive", loaded=None, prepare=None):
		self.prepare = prepare
		self.answers, self.script, self.thinking, self.state_preload = list(answers), script, thinking, state_preload
		self.text_lscpu, self.loaded = text_lscpu, loaded or []
		self.commands, self.questions, self.trials, self.signals, self.unloads = [], [], [], [], 0
		self.clock = 0

	def command_run(self, arguments, environment=None):

		# use to answer program calls without running any

		self.commands.append(tuple(arguments))
		arguments = tuple(arguments)
		if arguments == COMMAND_PRELOAD_ACTIVE:
			return 0, self.state_preload + "\n"
		if arguments == COMMAND_PRELOAD_LOADED:
			return 0, STATE_PRELOAD_LOADED + "\n"
		if arguments[0] == "lscpu":
			return 0, self.text_lscpu
		return 0, ""

	def trial_run(self, command, environment, file_json, file_errors, on_tick):

		# use to answer a trial from the script

		count_threads = int(command[command.index("--threads") + 1])
		count_context = int(command[command.index("--context") + 1]) if "--context" in command else None
		self.trials.append({"threads": count_threads, "context": count_context, "command": command})
		self.clock += 100
		for path_file in (file_json, file_errors):
			open(path_file, "w").close()
		result = self.script(count_threads, count_context) if self.script else (0, statistics_line_build(SECONDS_GENERATION_CONTEXT[count_context] if count_context else SECONDS_GENERATION.get(count_threads, 9.0)), "")
		status, text_json, text_errors = result
		with open(file_json, "w") as handle:
			handle.write("1 2 3\n" + text_json + "\n" if text_json else "")
		with open(file_errors, "w") as handle:
			handle.write(text_errors)
		return status

	def answer_read(self, text):

		# use to give the next scripted answer

		self.questions.append(text)
		return self.answers.pop(0)

	def models_unload(self, configuration):

		# use to count the unloads

		self.unloads += 1
		return [], []

	def run(self, mode=MODE_OPTIMIZE_MODEL, names_installed=None):

		# use to run and give the code, settings, output and error text

		output, error = io.StringIO(), io.StringIO()
		with Environment() as environment, tempfile.TemporaryDirectory() as directory_processes, tempfile.TemporaryDirectory() as directory_cache:
			self.directory_cache, self.directory_processes, self.environment = directory_cache, directory_processes, environment
			variables = {"ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "XDG_CACHE_HOME": directory_cache, "COLUMNS": "400"}
			patches = [mock.patch.dict(os.environ, variables),
				mock.patch.object(module_optimize, "command_run", self.command_run),
				mock.patch.object(module_optimize, "trial_process_run", self.trial_run),
				mock.patch.object(module_optimize, "answer_read", self.answer_read),
				mock.patch.object(module_optimize, "count_logical_read", lambda: LOGICAL_COUNT),
				mock.patch.object(module_optimize, "seconds_now", lambda: self.clock),
				mock.patch.object(module_optimize, "seconds_wait", lambda seconds: None),
				mock.patch.object(module_optimize, "process_signal", lambda number_process, number_signal: self.signals.append((number_process, number_signal))),
				mock.patch.object(module_optimize, "DIRECTORY_PROCESSES", directory_processes),
				mock.patch.object(module_optimize, "echo_set", lambda is_echo: None),
				mock.patch.object(module_optimize, "echo_restore", lambda settings: None),
				mock.patch.object(module_optimize, "input_discard", lambda: None),
				mock.patch.object(module_ollama, "models_list", lambda configuration: names_installed if names_installed is not None else [NAME_MODEL + ":latest"]),
				mock.patch.object(module_ollama, "model_show", lambda configuration, name: {"capabilities": ["completion"] + (["thinking"] if self.thinking else [])}),
				mock.patch.object(module_ollama, "models_parents_list", lambda configuration: {}),
				mock.patch.object(module_ollama, "models_loaded_list", lambda configuration: self.loaded),
				mock.patch.object(module_ollama, "models_unload", self.models_unload),
				contextlib.redirect_stdout(output), contextlib.redirect_stderr(error)]
			if self.prepare:
				self.prepare(directory_processes)
			with contextlib.ExitStack() as stack:
				for patch in patches:
					stack.enter_context(patch)
				try:
					self.code, self.settings = module_optimize.optimize_run(mode, {})
				except BaseException as exception:
					self.code, self.settings = exception, {}
			self.trashed = [command[-1] for command in self.commands if command[:len(COMMAND_TRASH)] == COMMAND_TRASH]
			self.file_saved = ""
			path_saved = os.path.join(environment.directory_configuration, "configuration.json")
			if os.path.exists(path_saved):
				self.file_saved = open(path_saved).read()
		self.text = output.getvalue() + error.getvalue()
		return self.code, self.settings, self.text

class CandidateTests(unittest.TestCase):
	def test_cores_logical_and_half_in_that_order(self):

		# use to check the three counts

		self.assertEqual(module_optimize.threads_candidates_build(TEXT_LSCPU, 16), [8, 16, 4])

	def test_sockets_multiply_the_cores(self):

		# use to check cores per socket times sockets

		text_lscpu = f"{LABEL_LSCPU_CORES}  8\n{LABEL_LSCPU_SOCKETS}  2\n"
		self.assertEqual(module_optimize.threads_candidates_build(text_lscpu, 32), [16, 32, 8])

	def test_equal_counts_and_zero_are_left_out(self):

		# use to check repeats and zeros drop

		self.assertEqual(module_optimize.threads_candidates_build(f"{LABEL_LSCPU_CORES}  4\n{LABEL_LSCPU_SOCKETS}  1\n", 4), [4, 2])
		self.assertEqual(module_optimize.threads_candidates_build(f"{LABEL_LSCPU_CORES}  1\n{LABEL_LSCPU_SOCKETS}  1\n", 1), [1])

	def test_missing_labels_default_to_one(self):

		# use to check text without the labels

		self.assertEqual(module_optimize.threads_candidates_build("nothing here", 6), [1, 6])

class MeasureTests(unittest.TestCase):
	def test_statistics_milliseconds_truncate_and_exponents_are_nothing(self):

		# use to check the number reading

		line_json = json.dumps({"statistics": {"load_seconds": 1.2349, "prompt_tokens": 7, "prompt_evaluation_seconds": 1.2e-05, "generated_tokens": 3, "generation_seconds": 2}})
		self.assertEqual(module_optimize.statistics_milliseconds_read(line_json, "load_seconds"), 1234)
		self.assertEqual(module_optimize.statistics_milliseconds_read(line_json, "prompt_evaluation_seconds"), 0)
		self.assertEqual(module_optimize.statistics_milliseconds_read(line_json, "generation_seconds"), 2000)
		self.assertEqual(module_optimize.statistics_count_read(line_json, "prompt_tokens"), 7)
		self.assertEqual(module_optimize.statistics_count_read(line_json, "missing"), 0)

	def test_figures_are_tenths_per_second_and_milliseconds(self):

		# use to check rates and sums

		figures = module_optimize.figures_build(statistics_line_build(2.0))
		self.assertEqual(figures, {"setup": 1000, "reading": 2000, "writing": 200, "first": 1500, "whole": 3500})

	def test_best_takes_the_lowest_and_the_earliest_on_a_tie(self):

		# use to check the best rule

		self.assertEqual(module_optimize.best_find([8, 16, 4], {8: 100, 16: 90, 4: 90}, {}), 16)
		self.assertEqual(module_optimize.best_find([8, 16, 4], {8: 90, 16: 90, 4: 90}, {}), 8)
		self.assertEqual(module_optimize.best_find([8, 16, 4], {8: 50, 16: 90, 4: 95}, {8: True}), 16)
		self.assertIsNone(module_optimize.best_find([8], {8: 50}, {8: True}))

	def test_table_text(self):

		# use to check the columns, the best mark and the slow row

		results = {"setup": {8: 2000, 16: 2600}, "reading": {8: 4000, 16: 3800}, "writing": {8: 700, 16: 600}, "first": {8: 7800, 16: 8000}, "whole": {8: 14800, 16: 16400}}
		lines = module_optimize.table_lines_build([8, 16, 4], LABEL_TABLE_THREADS, results, {4: True}, 8)
		self.assertEqual(lines[0], "Threads   Setup     Reading   Writing   First answer   Whole answer   ")
		self.assertEqual(lines[1], "8         1.0       200.0     35.0      3.9            7.4            " + MARKER_BEST)
		self.assertEqual(lines[2], "16        1.3       190.0     30.0      4.0            8.2            ")
		self.assertEqual(lines[3], "4         -         -         -         -              over 10:00     ")

	def test_ticker_line_shows_estimates_and_the_limit_warning(self):

		# use to check the progress line

		line = module_optimize.ticker_line_build(0, 105, 0, 6, 0, 120, False)
		self.assertIn("0 seconds / ≈ 1:45 minutes · run 0:00 / ≈ 10:30 minutes [ ", line)
		line_late = module_optimize.ticker_line_build(545, 105, 105, 6, 1, 120, True)
		self.assertIn("9:05 / ≈ 1:45 minutes · stops at 10:00 minutes", line_late)
		self.assertIn("\033[38;5;202m", line_late)

	def test_time_and_tenths_formats(self):

		# use to check the small formats

		self.assertEqual(module_optimize.time_format(105), "1:45")
		self.assertEqual(module_optimize.time_format(3725), "62:05")
		self.assertEqual(module_optimize.tenths_format(833), "83.3")

	def test_trial_command_runs_ada_with_the_trial_options(self):

		# use to check the command of a trial

		command = module_optimize.trial_command_build(NAME_MODEL, "/trial", 8, 16384, ["--think=false"])
		self.assertEqual(command[1:3], ["-m", "ada_agent.command_line"])
		for part in (["-w", "/trial"], ["--root", "/trial"], ["--model", NAME_MODEL], ["--threads", "8"], ["--context", "16384"], ["-p", TEXT_TRIAL_PROMPT], ["--statistics", "json"]):
			self.assertEqual(command[command.index(part[0]) + 1], part[1])
		self.assertIn("--think=false", command)
		self.assertIn("--no-session", command)
		self.assertNotIn("--context", module_optimize.trial_command_build(NAME_MODEL, "/trial", 8, None, []))

class FakeProcess:
	def __init__(self, is_stubborn=False):
		self.returncode, self.signals, self.is_stubborn, self.is_killed = None, [], is_stubborn, False

	def poll(self):
		return self.returncode

	def send_signal(self, number_signal):
		self.signals.append(number_signal)
		if not self.is_stubborn:
			self.returncode = 130

	def kill(self):
		self.is_killed, self.returncode = True, -9

	def wait(self, timeout=None):
		if self.returncode is None:
			if timeout is not None:
				raise subprocess.TimeoutExpired("trial", timeout)
			self.returncode = -9
		return self.returncode

class ProcessWaitTests(unittest.TestCase):
	def test_a_trial_over_the_limit_is_stopped_and_reports_the_timeout_code(self):

		# use to check the limit stops the trial with an interrupt

		process, state = FakeProcess(), {"clock": 0, "ticks": 0}
		def clock():
			state["clock"] += 300
			return state["clock"]
		with mock.patch.object(module_optimize, "seconds_now", clock):
			code = module_optimize.process_wait(process, lambda: state.update(ticks=state["ticks"] + 1))
		self.assertEqual(code, CODE_TRIAL_TIMEOUT)
		self.assertEqual(process.signals, [signal.SIGINT])
		self.assertGreaterEqual(state["ticks"], 1)

	def test_a_stubborn_trial_is_killed_after_the_grace(self):

		# use to check the kill after the grace

		process = FakeProcess(is_stubborn=True)
		module_optimize.process_stop(process)
		self.assertTrue(process.is_killed)

	def test_a_finished_trial_gives_its_status(self):

		# use to check a negative status becomes the shell code

		process = FakeProcess()
		process.returncode = -signal.SIGINT
		with mock.patch.object(module_optimize, "seconds_now", lambda: 0):
			self.assertEqual(module_optimize.process_wait(process, None), CODE_OPTIMIZE_INTERRUPTED)

class RunTests(unittest.TestCase):
	def test_trials_alternate_the_order_every_round(self):

		# use to check the order and the trial numbers

		scenario = Scenario([ANSWER_NO])
		code, settings, text = scenario.run()
		self.assertEqual([trial["threads"] for trial in scenario.trials], [8, 16, 4, 4, 16, 8])
		self.assertTrue(all(trial["context"] is None for trial in scenario.trials))
		self.assertIn("Trial 6 of 6", text)
		self.assertIn("Measuring model [ ada · 6 trials · ≈ 11 minutes ]", text)
		self.assertIn(MESSAGE_TABLE_NOTE, text)

	def test_answer_yes_goes_on_with_the_best_threads(self):

		# use to check yes keeps the best settings for this run

		scenario = Scenario([ANSWER_YES])
		code, settings, text = scenario.run()
		self.assertIsNone(code)
		self.assertEqual(settings, {"threads": 8})
		self.assertIn(FORMAT_OPTIMIZE_APPLY.format(8, ""), scenario.questions)
		self.assertIn(MARKER_BEST, text)
		self.assertEqual(scenario.file_saved, "")
		self.assertNotIn(COMMAND_PRELOAD_START, scenario.commands)

	def test_context_mode_measures_contexts_at_the_best_threads(self):

		# use to check the context phase

		scenario = Scenario([ANSWER_YES])
		code, settings, text = scenario.run(MODE_OPTIMIZE_CONTEXT)
		contexts = [trial["context"] for trial in scenario.trials if trial["context"]]
		self.assertEqual(contexts, [32768, 16384, 8192, 8192, 16384, 32768])
		self.assertTrue(all(trial["threads"] == 8 for trial in scenario.trials if trial["context"]))
		self.assertIn("Trial 12 of 12", text)
		self.assertEqual(settings, {"threads": 8, "context": 16384})
		self.assertIn(FORMAT_OPTIMIZE_APPLY.format(8, FORMAT_OPTIMIZE_APPLY_CONTEXT.format(16384)), scenario.questions)

	def test_answer_always_saves_threads_and_context_only(self):

		# use to check always writes only the two settings

		scenario = Scenario([ANSWER_ALWAYS])
		code, settings, text = scenario.run(MODE_OPTIMIZE_CONTEXT)
		self.assertIsNone(code)
		saved = jsonc.text_parse(scenario.file_saved)
		self.assertEqual(saved["threads"], 8)
		self.assertEqual(saved["context"], 16384)
		self.assertNotIn("model", saved)
		self.assertIn(MESSAGE_SETTINGS_SAVED.format(os.path.join(scenario.environment.directory_configuration, "configuration.json")), text)

	def test_any_other_answer_keeps_settings_and_starts_the_preload(self):

		# use to check no keeps everything and restarts the service

		scenario = Scenario([ANSWER_NO])
		code, settings, text = scenario.run()
		self.assertEqual(code, 0)
		self.assertEqual(settings, {})
		self.assertIn(f"{MESSAGE_OPTIMIZE_KEPT} [ {NAME_MODEL} ]", text)
		self.assertIn(COMMAND_PRELOAD_START, scenario.commands)
		self.assertEqual(scenario.file_saved, "")
		for answer in ("", "Y", "YES", "n"):
			scenario_other = Scenario([answer])
			self.assertEqual(scenario_other.run()[0], 0)

	def test_trial_files_go_to_the_trash_after_the_run(self):

		# use to check the directory and its two files are trashed, never deleted

		scenario = Scenario([ANSWER_NO])
		scenario.run()
		directory_trial = scenario.trials[0]["command"][scenario.trials[0]["command"].index("-w") + 1]
		self.assertEqual(sorted(scenario.trashed), sorted([directory_trial, directory_trial + SUFFIX_TRIAL_JSON, directory_trial + SUFFIX_TRIAL_ERRORS]))
		self.assertTrue(directory_trial.startswith(scenario.directory_cache))
		self.assertGreaterEqual(scenario.unloads, 7)

	def test_a_slow_trial_is_left_out_of_later_rounds_and_the_table(self):

		# use to check the slow rule

		def script(count_threads, count_context):
			if count_threads == 16:
				return CODE_TRIAL_TIMEOUT, "", ""
			return 0, statistics_line_build(SECONDS_GENERATION[count_threads]), ""
		scenario = Scenario([ANSWER_YES], script=script)
		code, settings, text = scenario.run()
		self.assertEqual([trial["threads"] for trial in scenario.trials], [8, 16, 4, 4, 8])
		self.assertIn(f"{MESSAGE_TRIAL_SLOW} [ 16 threads · 10:00 minutes ]", text)
		self.assertIn(MESSAGE_TRIAL_SLOW_NOTICE, text)
		self.assertIn("Trial 5 of 5", text)
		self.assertRegex(text, r"16 +- +- +- +- +over 10:00")
		self.assertEqual(settings, {"threads": 8})

	def test_every_trial_slow_stops_with_no_setting_finished(self):

		# use to check nothing finished ends with an error and the preload start

		scenario = Scenario([], script=lambda count_threads, count_context: (CODE_TRIAL_TIMEOUT, "", ""))
		code, settings, text = scenario.run()
		self.assertEqual(code, 1)
		self.assertIn(f"{MESSAGE_NONE_FINISHED} [ {NAME_MODEL} ]", text)
		self.assertIn(MESSAGE_OPTIMIZE_STOPPED, text)
		self.assertIn(COMMAND_PRELOAD_START, scenario.commands)
		self.assertEqual(scenario.questions, [])

	def test_a_failed_trial_declined_restart_stops_with_the_reason(self):

		# use to check the failure, the reason and the question

		scenario = Scenario([ANSWER_NO], script=lambda count_threads, count_context: (1, "", "[  𐄂  ] Out of memory\n        use less context\n"))
		code, settings, text = scenario.run()
		self.assertEqual(code, 1)
		self.assertIn(f"{MESSAGE_TRIAL_FAILED} [ 8 threads · status 1 ]", text)
		self.assertIn("Out of memory use less context", text)
		self.assertIn(MESSAGE_OPTIMIZE_STOPPED, text)
		self.assertEqual(scenario.questions, [PROMPT_OPTIMIZE_RESTART])
		self.assertEqual(len(scenario.trials), 1)
		self.assertIn(COMMAND_PRELOAD_START, scenario.commands)
		self.assertEqual(len(scenario.trashed), 3)

	def test_a_failed_trial_accepted_restart_runs_again_without_the_preload(self):

		# use to check yes starts over from zero

		state = {"failed": False}
		def script(count_threads, count_context):
			if not state["failed"]:
				state["failed"] = True
				return 1, "", ""
			return 0, statistics_line_build(SECONDS_GENERATION[count_threads]), ""
		scenario = Scenario([ANSWER_YES, ANSWER_NO], script=script)
		code, settings, text = scenario.run()
		self.assertEqual(code, 0)
		self.assertEqual(len(scenario.trials), 7)
		self.assertEqual(scenario.questions[0], PROMPT_OPTIMIZE_RESTART)
		self.assertEqual(scenario.commands.count(COMMAND_PRELOAD_START), 1)
		self.assertEqual(len(scenario.trashed), 6)

	def test_a_trial_without_a_json_line_is_a_failure(self):

		# use to check a zero status without statistics fails

		scenario = Scenario([ANSWER_NO], script=lambda count_threads, count_context: (0, "", ""))
		code, settings, text = scenario.run()
		self.assertEqual(code, 1)
		self.assertIn("status 0", text)

	def test_an_interrupt_restores_and_exits_130(self):

		# use to check Ctrl+C reports, trashes and restarts the preload

		def script(count_threads, count_context):
			raise KeyboardInterrupt
		scenario = Scenario([], script=script)
		code, settings, text = scenario.run()
		self.assertEqual(code, CODE_OPTIMIZE_INTERRUPTED)
		self.assertIn(f"{MESSAGE_OPTIMIZE_INTERRUPTED} [ {NAME_MODEL} ]", text)
		self.assertIn(MESSAGE_OPTIMIZE_STOPPED, text)
		self.assertEqual(len(scenario.trashed), 3)
		self.assertIn(COMMAND_PRELOAD_START, scenario.commands)

	def test_a_status_130_from_the_trial_is_an_interrupt(self):

		# use to check ada exiting 130 is taken as Ctrl+C

		scenario = Scenario([], script=lambda count_threads, count_context: (CODE_OPTIMIZE_INTERRUPTED, "", ""))
		self.assertEqual(scenario.run()[0], CODE_OPTIMIZE_INTERRUPTED)

	def test_a_stop_signal_restores_then_goes_on(self):

		# use to check a stop request restores before it ends the run

		def script(count_threads, count_context):
			raise SystemExit(143)
		scenario = Scenario([], script=script)
		scenario.run()
		self.assertIsInstance(scenario.code, SystemExit)
		self.assertEqual(len(scenario.trashed), 3)
		self.assertIn(COMMAND_PRELOAD_START, scenario.commands)

	def test_thinking_models_run_without_thinking(self):

		# use to check the think option passes to every trial

		scenario = Scenario([ANSWER_NO], thinking=True)
		scenario.run()
		self.assertTrue(all("--think=false" in trial["command"] for trial in scenario.trials))
		scenario_plain = Scenario([ANSWER_NO])
		scenario_plain.run()
		self.assertTrue(all("--think=false" not in trial["command"] for trial in scenario_plain.trials))

	def test_missing_model_and_unreachable_server_are_errors(self):

		# use to check the pre-checks

		scenario = Scenario([])
		code, settings, text = scenario.run(names_installed=["other:latest"])
		self.assertEqual(code, 2)
		self.assertIn(ERROR_MODEL_MISSING.split("{")[0], text)
		self.assertEqual(scenario.trials, [])
		output = io.StringIO()
		with Environment() as environment, contextlib.redirect_stderr(output), mock.patch.object(module_ollama, "models_list", lambda configuration: None), \
				mock.patch.dict(os.environ, {"ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "COLUMNS": "400"}):
			self.assertEqual(module_optimize.optimize_run(MODE_OPTIMIZE_MODEL, {})[0], 1)
		self.assertIn(ERROR_OPTIMIZE_UNREACHABLE.split("{")[0], output.getvalue())

class CloseTests(unittest.TestCase):
	def entries_make(self, directory_processes):

		# use to write a fake process list: an ada run, a pull, a build, a vanished and an unreadable entry

		path_agent = os.path.realpath(module_optimize.sys.argv[0])
		for number_process, arguments in ((4001, ["/usr/bin/python3", path_agent, "--model", "first", "--model=second"]), (4002, ["/usr/bin/ollama", "pull", "model:7b"]),
				(4003, ["/usr/bin/ollama", "create", "ada", "-f", "file"]), (4004, ["/usr/bin/vim", "notes"]), (4005, [path_agent])):
			os.makedirs(os.path.join(directory_processes, str(number_process)))
			with open(os.path.join(directory_processes, str(number_process), "cmdline"), "wb") as handle:
				handle.write(b"\0".join(argument.encode() for argument in arguments) + b"\0")
		os.makedirs(os.path.join(directory_processes, "4006"))
		os.makedirs(os.path.join(directory_processes, "self"))

	def test_scan_finds_runs_downloads_and_builds_and_skips_the_rest(self):

		# use to check the scan skips self, parents, vanished entries and other programs

		with tempfile.TemporaryDirectory() as directory_processes:
			self.entries_make(directory_processes)
			paths_agent = {os.path.realpath(module_optimize.sys.argv[0])}
			entries = module_optimize.processes_scan(directory_processes, paths_agent, {4005})
		self.assertEqual([entry["pid"] for entry in entries], [4001, 4002, 4003])
		self.assertEqual([entry["found"] for entry in entries], [FOUND_INSTANCE, FOUND_DOWNLOAD, FOUND_BUILD])
		self.assertEqual([entry["hint"] for entry in entries], ["second · 4001", "model:7b · 4002", "ada · 4003"])

	def test_the_instance_model_defaults_to_ada_and_the_last_one_wins(self):

		# use to check the model name reading

		self.assertEqual(module_optimize.instance_model_read(["python", "ada"]), NAME_MODEL)
		self.assertEqual(module_optimize.instance_model_read(["a", "--model", "one", "--model", "two"]), "two")

	def test_ancestors_follow_the_parent_chain(self):

		# use to check the chain through the status files

		with tempfile.TemporaryDirectory() as directory_processes:
			for number_process, number_parent in ((os.getpid(), 7001), (7001, 7002), (7002, 1)):
				os.makedirs(os.path.join(directory_processes, str(number_process)), exist_ok=True)
				with open(os.path.join(directory_processes, str(number_process), "stat"), "w") as handle:
					handle.write(f"{number_process} (name with) paren) S {number_parent} 0 0\n")
			self.assertEqual(module_optimize.processes_ancestors_read(directory_processes), {os.getpid(), 7001, 7002, 1})

	def scenario_run(self, answers, state_preload="inactive", loaded=None):

		# use to run with a fake process list and give the scenario

		scenario = Scenario(answers, state_preload=state_preload, loaded=loaded, prepare=self.entries_make)
		paths_agent = {os.path.realpath(module_optimize.sys.argv[0])}
		with mock.patch.object(module_optimize, "processes_ancestors_read", lambda directory_processes: {4005}), mock.patch.object(module_optimize, "agent_paths_find", lambda: paths_agent):
			scenario.run()
		return scenario

	def test_answer_no_to_closing_measures_nothing(self):

		# use to check no changes nothing

		scenario = self.scenario_run([ANSWER_NO], state_preload=STATE_PRELOAD_ACTIVATING)
		self.assertEqual(scenario.code, 0)
		self.assertIn(f"{MESSAGE_OPTIMIZE_NOTHING} [ {NAME_MODEL} ]", scenario.text)
		self.assertEqual(scenario.questions, [PROMPT_OPTIMIZE_CLOSE])
		self.assertEqual(scenario.signals, [])
		self.assertEqual(scenario.trials, [])
		self.assertNotIn(COMMAND_PRELOAD_STOP, scenario.commands)
		self.assertNotIn(COMMAND_PRELOAD_START, scenario.commands)
		self.assertIn("Instance found [ second · 4001 ]", scenario.text)
		self.assertIn("Service found [ " + UNIT_PRELOAD + " ]", scenario.text)

	def test_answer_yes_to_closing_stops_with_term_then_kill(self):

		# use to check term first, kill for what stays, the service stop and the model unload

		scenario = self.scenario_run([ANSWER_YES, ANSWER_NO], state_preload=STATE_PRELOAD_ACTIVATING, loaded=["other:7b"])
		term = [item for item in scenario.signals if item[1] == signal.SIGTERM]
		kill = [item for item in scenario.signals if item[1] == signal.SIGKILL]
		self.assertEqual(sorted(number for number, _ in term), [4001, 4002, 4003])
		self.assertEqual(sorted(number for number, _ in kill), [4001, 4002, 4003])
		self.assertIn(COMMAND_PRELOAD_STOP, scenario.commands)
		for text in ("Instance closed [ second · 4001 ]", "Download stopped [ model:7b · 4002 ]", "Model build stopped [ ada · 4003 ]", "Service stopped [ " + UNIT_PRELOAD + " ]", "Model unloaded [ other:7b ]"):
			self.assertIn(text, scenario.text)
		self.assertEqual(len(scenario.trials), 6)

class CommandLineTests(unittest.TestCase):
	def test_optimize_takes_an_optional_mode(self):

		# use to check bare, model and context

		self.assertEqual(command_line.arguments_parse(["-o"]).optimize, MODE_OPTIMIZE_MODEL)
		self.assertEqual(command_line.arguments_parse(["--optimize"]).optimize, MODE_OPTIMIZE_MODEL)
		self.assertEqual(command_line.arguments_parse(["-o", "model"]).optimize, MODE_OPTIMIZE_MODEL)
		self.assertEqual(command_line.arguments_parse(["-o", "context"]).optimize, MODE_OPTIMIZE_CONTEXT)
		self.assertIsNone(command_line.arguments_parse([]).optimize)

	def test_optimize_conflicts_with_the_exit_only_options(self):

		# use to check each exit-only option refuses to share a run with optimize

		self.assertIn("optimize", command_line.NAMES_EXIT_ONLY)
		for list_options in (["-o", "-l"], ["-o", "-u"], ["-o", "--sessions"], ["-o", "--configuration"], ["--optimize", "context", "-u"]):
			error = io.StringIO()
			with mock.patch.dict(os.environ, {"COLUMNS": "400"}), contextlib.redirect_stderr(error), mock.patch.object(module_optimize, "optimize_run", side_effect=AssertionError("must not run")):
				self.assertEqual(command_line.main(list_options), 2, list_options)
			self.assertIn(ERROR_EXIT_ONLY_CONFLICT.split(":")[0], error.getvalue())

	def test_main_goes_on_with_the_settings_chosen(self):

		# use to check yes puts threads and context on the run as command line overrides

		state = {}
		def session_run(self):
			state["overrides"] = dict(self.overrides)
			return 0
		with Environment() as environment, mock.patch.dict(os.environ, {"COLUMNS": "400", "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data}), \
				mock.patch.object(module_optimize, "optimize_run", lambda mode, overrides: (None, {"threads": 8, "context": 16384})), \
				mock.patch.object(command_line.CommandLine, "run", session_run), mock.patch.object(command_line, "sandbox_check", lambda: (True, "")):
			self.assertEqual(command_line.main(["-o", "context", "-m", NAME_MODEL]), 0)
		self.assertEqual(state["overrides"]["threads"], 8)
		self.assertEqual(state["overrides"]["context"], 16384)
		self.assertEqual(state["overrides"]["model"], NAME_MODEL)

	def test_main_exits_with_the_optimize_code(self):

		# use to check a code ends the run before any session

		with Environment() as environment, mock.patch.dict(os.environ, {"ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data}), \
				mock.patch.object(module_optimize, "optimize_run", lambda mode, overrides: (0, {})), mock.patch.object(command_line.CommandLine, "run", side_effect=AssertionError("no session")):
			self.assertEqual(command_line.main(["-o"]), 0)

if __name__ == "__main__":
	unittest.main()
