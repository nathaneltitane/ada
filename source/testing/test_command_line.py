import json, os, re, subprocess, sys, time, unittest
from helpers import *  # noqa
from ada_agent.messages import PROMPT_RESULTS_SHOWN, PROMPT_TRUST
from ada_agent import __version__, jsonc
from ada_agent.messages import DETAIL_WORKSPACE_READY, TICKER_ELAPSED, SEPARATOR_VALUES, STATUS_PRELOAD_PENDING, STATUS_PRELOAD_PROGRESS, STATUS_PRELOAD_REQUESTED

from ada_agent.messages import LABEL_STATISTICS_SESSION, ERROR_EXIT_ONLY_CONFLICT, ERROR_UNLOAD_FAILED, MESSAGE_UNLOAD_DONE, MESSAGE_UNLOAD_NONE, LABEL_SESSIONS, LABEL_SETTINGS_DIRECTORY, LABEL_SETTINGS, DETAIL_PLACE_CHAT
from ada_agent import command_line

ADA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ada")

def ada_run(environment, arguments, stdin=None, server_mock=None):

	# use to run the ada executable

	configuration = {"roots": [environment.directory_root], "host": server_mock.url if server_mock else "http://127.0.0.1:1", "color": "never"}
	with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
		json.dump(configuration, handle)
	environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data, "COLUMNS": "400"}
	return subprocess.run([sys.executable, ADA] + arguments, input=stdin, capture_output=True, text=True, env=environment_variables, timeout=60)

def ada_run_terminal(environment, arguments, text_input, is_configuration_written=True, text_wait=None):

	# use to run ada on a terminal, typing once text_wait shows: a question drops keys typed before it

	import pty, threading
	if is_configuration_written:
		configuration = {"roots": [environment.directory_root], "host": "http://127.0.0.1:1", "color": "never"}
		with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
			json.dump(configuration, handle)
	environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data}
	descriptor_primary, descriptor_secondary = pty.openpty()
	process = subprocess.Popen([sys.executable, ADA] + arguments, stdin=descriptor_secondary, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment_variables)
	os.close(descriptor_secondary)
	parts = {"stdout": [], "stderr": []}

	def stream_follow(name_stream):

		# use to collect one stream as it comes

		for text_chunk in iter(lambda: getattr(process, name_stream).read(1), ""):
			parts[name_stream].append(text_chunk)

	threads = [threading.Thread(target=stream_follow, args=(name_stream,), daemon=True) for name_stream in parts]
	for thread in threads:
		thread.start()
	try:
		time_end = time.monotonic() + 60
		while text_wait and text_wait not in "".join(parts["stdout"] + parts["stderr"]) and process.poll() is None and time.monotonic() < time_end:
			time.sleep(0.05)
		os.write(descriptor_primary, text_input.encode())
		process.wait(timeout=60)
		for thread in threads:
			thread.join(10)
	finally:
		os.close(descriptor_primary)
	return process.returncode, "".join(parts["stdout"]), "".join(parts["stderr"])

def roots_read(environment):

	# use to read the saved roots

	return jsonc.text_parse(file_read(os.path.join(environment.directory_configuration, "configuration.json")))["roots"]

class TrustTests(unittest.TestCase):
	def test_yes_trusts_the_directory_for_this_session(self):

		# use to check yes trusts without saving

		with Environment() as environment:
			directory_outside = os.path.join(os.path.realpath(environment.directory_temporary.name), "outside")
			os.makedirs(directory_outside)
			code_exit, text_output, text_error = ada_run_terminal(environment, ["-w", directory_outside], "y\n/exit\n", text_wait=PROMPT_TRUST)
			self.assertEqual(code_exit, 0, text_error)
			self.assertIn("[y]es for this session / [n]o / [a]lways", text_output + text_error)
			self.assertEqual(roots_read(environment), [environment.directory_root])

			# the next session asks again

			code_exit, text_output, text_error = ada_run_terminal(environment, ["-w", directory_outside], "n\n", is_configuration_written=False, text_wait=PROMPT_TRUST)
			self.assertEqual(code_exit, 2)
			self.assertIn("trusted directories list", text_error)

	def test_always_trusts_the_directory_for_good(self):

		# use to check always adds the root

		with Environment() as environment:
			directory_outside = os.path.join(os.path.realpath(environment.directory_temporary.name), "outside")
			os.makedirs(directory_outside)
			code_exit, text_output, text_error = ada_run_terminal(environment, ["-w", directory_outside], "a\n/exit\n", text_wait=PROMPT_TRUST)
			self.assertEqual(code_exit, 0, text_error)
			self.assertIn("trusted directories list", text_error)
			self.assertEqual(roots_read(environment), [environment.directory_root, directory_outside])
			saved = jsonc.text_parse(file_read(os.path.join(environment.directory_configuration, "configuration.json")))
			self.assertEqual(saved["host"], "http://127.0.0.1:1")

			# trusted directories never ask again

			os.makedirs(os.path.join(directory_outside, "inner"))
			code_exit, text_output, text_error = ada_run_terminal(environment, ["-w", os.path.join(directory_outside, "inner")], "/exit\n", is_configuration_written=False)
			self.assertEqual(code_exit, 0, text_error)
			self.assertNotIn("trusted directories list", text_error)

	def test_no_keeps_the_error(self):

		# use to check no refuses

		with Environment() as environment:
			directory_outside = os.path.join(os.path.realpath(environment.directory_temporary.name), "outside")
			os.makedirs(directory_outside)
			code_exit, text_output, text_error = ada_run_terminal(environment, ["-w", directory_outside], "n\n", text_wait=PROMPT_TRUST)
			self.assertEqual(code_exit, 2)
			self.assertIn("trusted directories list", text_error)
			self.assertEqual(roots_read(environment), [environment.directory_root])

	def test_one_shot_and_system_root_never_ask(self):

		# use to check runs that never ask

		with Environment() as environment:
			directory_outside = os.path.join(os.path.realpath(environment.directory_temporary.name), "outside")
			os.makedirs(directory_outside)
			code_exit, text_output, text_error = ada_run_terminal(environment, ["-w", directory_outside, "-p", "hello"], "y\n")
			self.assertEqual(code_exit, 2)
			self.assertNotIn("trust?", text_error)
			code_exit, text_output, text_error = ada_run_terminal(environment, ["-w", os.sep], "y\n")
			self.assertEqual(code_exit, 2)
			self.assertNotIn("trust?", text_error)
			self.assertEqual(roots_read(environment), [environment.directory_root])

	def test_resize_redraws_the_whole_question(self):

		# use to check resize redraws the question

		import io, signal
		from unittest import mock as module_mock
		from ada_agent import terminal_input

		handlers = {}

		def handler_set(number_signal, handler):

			# use to keep the handler

			handler_previous = handlers.get(number_signal, signal.SIG_DFL)
			handlers[number_signal] = handler
			return handler_previous

		def answer_give(prompt):

			# use to resize while the question waits

			handlers[signal.SIGWINCH](signal.SIGWINCH, None)
			return "y"

		output = io.StringIO()
		with module_mock.patch.object(sys.stdin, "isatty", return_value=True), module_mock.patch.dict(sys.modules, {"readline": None}), module_mock.patch.object(signal, "signal", side_effect=handler_set), module_mock.patch("builtins.input", side_effect=answer_give), module_mock.patch.object(sys, "stderr", output):
			del sys.modules["readline"]
			self.assertEqual(terminal_input.trust_ask("/outside"), "yes")
		text = output.getvalue()
		self.assertEqual(text.count("trusted directories list"), 2)
		self.assertIn("\x1b[3A\x1b[J", text)
		self.assertIs(handlers[signal.SIGWINCH], signal.SIG_DFL)

class CommandLineTests(unittest.TestCase):
	def test_elapsed_time_keeps_a_fixed_width(self):

		# use to check the elapsed time pads the number and the unit

		from ada_agent.terminal import elapsed_build
		for seconds, text in ((0, " 0 seconds"), (1, " 1 second "), (9, " 9 seconds"), (10, "10 seconds"), (42, "42 seconds")):
			self.assertEqual(elapsed_build(seconds), text)

	def test_summary_wraps_with_an_indent(self):

		# use to keep wrapped summary lines aligned

		import io
		from unittest.mock import patch
		from ada_agent.terminal import Terminal
		terminal = Terminal({"color": "never", "verbosity": 1, "preview_lines": 20, "tool_characters": 1000})
		with patch("shutil.get_terminal_size", return_value=os.terminal_size((30, 24))), patch("sys.stderr", new_callable=io.StringIO) as output:
			terminal.summary_show("Preload · 0.3 seconds · model setup 0.0 seconds · prompt evaluation 0.3 seconds")
		lines = output.getvalue().splitlines()
		self.assertGreater(len(lines), 1)
		self.assertTrue(all(line.startswith(" " * 8) for line in lines))

	def test_invalid_workspace_is_concise(self):

		# use to check invalid workspace is concise

		with Environment() as environment:
			result = ada_run(environment, ["--workspace", "/definitely/not/here"])
			self.assertEqual(result.returncode, 2)
			self.assertNotIn("Traceback", result.stderr)
			self.assertIn("[  𐄂  ] Not a directory", result.stderr)
			result = ada_run(environment, ["--workspace", environment.directory_temporary.name])
			self.assertNotIn("Traceback", result.stderr)
			self.assertIn("Directory not trusted", result.stderr)

	def test_invalid_configuration_is_concise(self):

		# use to check invalid configuration is concise

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				handle.write("{bad")
			environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data}
			result = subprocess.run([sys.executable, ADA, "-w", environment.directory_workspace], capture_output=True, text=True, env=environment_variables)
			self.assertEqual(result.returncode, 2)
			self.assertNotIn("Traceback", result.stderr)

	def test_one_shot_statistics_and_session_resume(self):

		# use to check one shot and resume

		with Environment({"module.py": "value = 1\n"}) as environment:
			server_mock = MockOllama([chunks_call(("read", {"path": "module.py"}), count_prompt=300, count_generated=10), chunks_text("it is x", count_prompt=400, count_generated=5), chunks_text("again", count_prompt=450, count_generated=2)])
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "what is in module.py", "--statistics", "json", "-v", "2"], server_mock=server_mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			output_json = json.loads(result.stdout.strip().splitlines()[-1])
			self.assertEqual(output_json["statistics"]["passes"], 2)
			self.assertEqual(output_json["statistics"]["tool_calls"], 1)
			self.assertEqual(output_json["text"], "it is x")
			self.assertIn("[  ▷  ] Tool · read · module.py\n\n", result.stderr)
			self.assertIn(" · 1 tool (read) · ", result.stderr)
			files = sorted(os.listdir(os.path.join(environment.directory_data, "sessions")))
			self.assertEqual(len(files), 2)
			self.assertEqual(files[1], "index.json")
			result_second = ada_run(environment, ["-w", environment.directory_workspace, "--resume", "-p", "and now?", "--statistics", "json"], server_mock=server_mock)
			self.assertEqual(result_second.returncode, 0, result_second.stderr)
			sent = server_mock.requests[2]["messages"]
			self.assertEqual([message["role"] for message in sent], ["system", "user", "user", "assistant", "tool", "assistant", "user"])
			self.assertEqual(sent[1]["content"], f"Workspace: {environment.directory_workspace}\n{PROMPT_RESULTS_SHOWN}")
			with open(os.path.join(environment.directory_data, "sessions", files[0])) as handle:
				session_saved = json.load(handle)
			self.assertEqual(session_saved["statistics"]["passes"], 3)
			server_mock.close()

	def test_ollama_down_is_concise_and_nonzero(self):

		# use to check Ollama down

		with Environment() as environment:
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "hi"])
			self.assertEqual(result.returncode, 1)
			self.assertIn("Server not reachable", result.stderr)
			self.assertNotIn("Traceback", result.stderr)

	def test_unload_frees_the_model(self):

		# use to check /unload asks Ollama to drop the model and reports a failure

		with Environment() as environment:
			server_mock = MockOllama([(200, {"model": "ada", "done": True, "done_reason": "unload"}), (500, {"error": "busy"})], models=["ada"])
			result = ada_run(environment, ["-w", environment.directory_workspace], stdin="/unload\n/unload\n/exit\n", server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn("Model unloaded: ada. The next request loads it again.", result.stdout)
			self.assertIn("did not confirm it.", result.stderr)
			self.assertEqual(server_mock.requests[0], {"model": "ada", "keep_alive": 0})
			self.assertNotIn("Traceback", result.stderr)

	def test_interactive_slash_commands(self):

		# use to check interactive slash commands

		with Environment() as environment:
			server_mock = MockOllama([chunks_text("hello", count_prompt=500, count_generated=3)], models=["foo:1", "ada"])
			result = ada_run(environment, ["-w", environment.directory_workspace], stdin="/help\nhi\n/statistics\n/context\n/sessions\n/model\n/model bar:2\n/model foo:1\n/configuration\n/reset\n/bogus\n/exit\n", server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			for needle in ("/resume [id]", "hello", "Session:", "Times:", "cached unavailable", "Context: ≈", "Model set: foo:1.", "Instructions: built-in", "Session started:"):
				self.assertIn(needle, result.stdout, needle)
			self.assertIn("[  𐄂  ] Not a command: /bogus.", result.stderr)
			self.assertIn("Installed: ada · foo:1", result.stdout)
			self.assertIn("Model not found: bar:2, installed are ada, foo:1.", result.stderr)

	def test_preload_progress_lives_in_the_session_line(self):

		# use to check elapsed preload progress and the available timings

		import pty, select, threading
		started, joined = threading.Event(), threading.Event()
		def chunks_login():

			started.set()
			joined.wait(10)
			yield from chunks_text("", count_prompt=10, count_generated=1)

		def chunks_delayed():

			time.sleep(1.3)
			yield from chunks_text("", count_prompt=10, count_generated=1, load_duration=100_000_000, prompt_eval_duration=400_000_000)

		with Environment({"other/.ada/configuration.json": '{"context": 4096}', "same/readme.txt": "same settings"}) as environment:
			server_mock = MockOllama([chunks_login(), chunks_delayed()])
			configuration = {"roots": [environment.directory_root], "host": server_mock.url, "color": "never", "context": 8192, "preload_seconds": 30}
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump(configuration, handle)
			environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data, "COLUMNS": "200"}
			login = subprocess.Popen([sys.executable, ADA, "--preload", "-w", environment.directory_workspace], env=environment_variables, stdout=subprocess.PIPE)
			self.assertTrue(started.wait(10))
			descriptor_primary, descriptor_secondary = pty.openpty()
			process = subprocess.Popen([sys.executable, ADA, "-w", environment.directory_workspace], stdin=descriptor_secondary, stdout=descriptor_secondary, stderr=descriptor_secondary, env=environment_variables)
			os.close(descriptor_secondary)
			text_output = ""
			time_end = time.monotonic() + 30
			while "Ready." not in text_output and time.monotonic() < time_end:
				if select.select([descriptor_primary], [], [], 0.5)[0]:
					text_output += os.read(descriptor_primary, 65536).decode(errors="replace")
				if STATUS_PRELOAD_PENDING in text_output:
					joined.set()
			login.communicate(timeout=10)
			self.assertEqual(login.returncode, 0)
			os.write(descriptor_primary, b"/cd same\n/cd ../other\n")
			time_end = time.monotonic() + 30
			while "prompt evaluation 0.4 seconds" not in text_output and time.monotonic() < time_end:
				if select.select([descriptor_primary], [], [], 0.5)[0]:
					text_output += os.read(descriptor_primary, 65536).decode(errors="replace")
			os.write(descriptor_primary, b"/exit\n")
			process.wait(timeout=30)
			os.close(descriptor_primary)
			server_mock.close()
			self.assertIn("Shared preload · ", text_output)
			self.assertIn(STATUS_PRELOAD_PENDING + SEPARATOR_VALUES, text_output)
			self.assertIn(STATUS_PRELOAD_REQUESTED + SEPARATOR_VALUES + DETAIL_WORKSPACE_READY, text_output)
			self.assertRegex(text_output, re.escape(STATUS_PRELOAD_PROGRESS + SEPARATOR_VALUES) + r"[ 0-9][0-9] (second |seconds) [" + "".join(TICKER_ELAPSED) + "]")
			self.assertRegex(text_output, r"Ready\.\r?\n\r?\n {8}Preload · [\d.]+ seconds · model setup 0\.1 seconds · prompt evaluation 0\.4 seconds")
			self.assertNotIn("any moment now", text_output)
			self.assertNotIn("30 seconds", text_output)
			self.assertEqual(text_output.count("Ready."), 2)
			self.assertIn(os.path.join(environment.directory_workspace, "same"), text_output)
			self.assertEqual(len(server_mock.requests), 2)
			self.assertEqual(server_mock.requests[-1]["options"]["num_ctx"], 4096)
			self.assertTrue(server_mock.requests[-1]["messages"][-1]["content"].splitlines()[0].endswith("/other"))
			index_final = text_output.rindex(environment.directory_workspace[-20:], 0, text_output.index("Ready."))
			self.assertGreater(index_final, text_output.index(STATUS_PRELOAD_REQUESTED))
			self.assertNotIn("[  i  ] Loading", text_output)

	def test_mapping_progress_shown_as_it_happens(self):

		# use to check the mapping line names the directory, files and seconds, then stays

		import io
		from ada_agent import instructions as module_instructions
		class StreamTerminal(io.StringIO):
			def isatty(self):
				return True
		stream = StreamTerminal()
		progress = module_instructions.MapProgress("/home/user", stream)
		progress(10)
		self.assertEqual(stream.getvalue(), "")
		progress.time_started -= module_instructions.SECONDS_WAITING_SHOWN
		progress(1200)
		progress.finish()
		text = stream.getvalue()
		self.assertIn("Mapping /home/user · 1200 files · ", text)
		self.assertTrue(text.endswith(" seconds\n"))
		self.assertIn("Mapped /home/user · 1200 files · ", text)

	def test_conversation_repainted_when_the_panels_ask(self):

		# use to check the repaint request from the panels

		import io, signal
		from unittest import mock
		from ada_agent import terminal as module_terminal, terminal_input as module_terminal_input, screen as module_screen
		class StreamTerminal(io.StringIO):
			def isatty(self):
				return True
		handler_previous = signal.getsignal(module_screen.SIGNAL_REPAINT)
		state_previous = dict(module_screen.state_screen)
		readline_mock = mock.Mock()
		readline_mock.get_line_buffer.return_value = "half typed"
		writes = []
		try:
			with mock.patch.object(sys, "stdin", StreamTerminal()), mock.patch.object(sys, "stdout", StreamTerminal()), mock.patch.object(sys, "stderr", StreamTerminal()):
				self.assertTrue(module_terminal_input.screen_redraw_setup())
				writes_header = []
				with mock.patch("os.get_terminal_size", return_value=os.terminal_size((40, 24))), mock.patch("os.write", side_effect=lambda descriptor, data: writes_header.append(data) or len(data)):
					module_terminal.header_print("/workspace", "20261201-150028-terminal-5072f4", False)
				self.assertTrue(writes_header[0].decode().startswith("\0337\033[11;1H\033[2K[ ADA "))
				with mock.patch.dict(sys.modules, {"readline": readline_mock}), mock.patch.dict(module_terminal_input.state_input, {"prompt": "\001\033[1m\002[ > ]\001\033[0m\002 "}), mock.patch("ctypes.CDLL", side_effect=OSError), mock.patch("os.get_terminal_size", return_value=os.terminal_size((40, 24))), mock.patch("os.write", side_effect=lambda descriptor, data: writes.append(data) or len(data)):
					os.kill(os.getpid(), module_screen.SIGNAL_REPAINT)
					time.sleep(0.05)
			self.assertEqual(len(writes), 1)
			text_repaint = writes[0].decode()
			text_header, text_conversation = text_repaint.split("\0338", 1)
			self.assertEqual(len(text_header.split("\033[2K", 1)[1]), 40)
			self.assertTrue(text_conversation.startswith("\033[0m\033[12;24r\033[12;1H\033[J"))
			self.assertTrue(text_conversation.endswith("\r\n\033[1m[ > ]\033[0m half typed\033[13;17H"))
			with mock.patch.object(sys, "stdin", io.StringIO()):
				self.assertFalse(module_terminal_input.screen_redraw_setup())
		finally:
			signal.signal(module_screen.SIGNAL_REPAINT, handler_previous)
			module_screen.state_screen.update(state_previous)

	def test_typed_lines_and_editors_keep_the_record(self):

		# use to check record hooks

		import io, signal
		from unittest import mock
		from ada_agent import terminal_input as module_terminal_input, screen as module_screen
		transcript = module_screen.Transcript()
		state_previous = dict(module_screen.state_screen)
		try:
			module_screen.state_screen.update({"transcript": transcript, "row_top": 11})
			with mock.patch("builtins.input", return_value="hello"):
				self.assertEqual(module_terminal_input.input_read("\001\033[1m\002[ > ]\001\033[0m\002 "), "hello")
			self.assertEqual(transcript.lines_render(80), ["\033[1m[ > ]\033[0m hello", ""])
			with mock.patch("subprocess.run") as run_mock, mock.patch.object(module_screen, "screen_repaint") as repaint_mock:
				module_terminal_input.editor_run(["editor", "file"])
			run_mock.assert_called_once_with(["editor", "file"])
			repaint_mock.assert_called_once()
			with mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.dict(sys.modules, {"readline": None}), mock.patch.object(signal, "signal") as signal_mock, mock.patch("builtins.input", return_value="y"), mock.patch.object(sys, "stderr", io.StringIO()):
				del sys.modules["readline"]
				module_terminal_input.question_ask(["question"], "answer: ")
			signal_mock.assert_not_called()
		finally:
			module_screen.state_screen.update(state_previous)

	def test_short_commands_expand(self):

		# use to check a unique short form runs the command

		with Environment() as environment:
			server_mock = MockOllama([chunks_text("hello", count_prompt=500, count_generated=3)])
			result = ada_run(environment, ["--chat", "-w", "/nowhere-ada"], stdin="hi\n/stats\n/info\n/config\n/s\n/exit\n", server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn("Session:", result.stdout)
			self.assertIn("Settings directory:", result.stdout)
			self.assertIn("Not a command: /s.", result.stderr)

	def test_chat_has_no_tools_or_directory(self):

		# use to check chat sends no tools

		from ada_agent.messages import INDENT

		with Environment() as environment:
			server_mock = MockOllama([chunks_text("hello"), chunks_text("moved")])
			result = ada_run(environment, ["--chat", "-w", "/nowhere-ada"], stdin="hi\n/help\ncd ..\n/sessions\n/statistics\n/exit\n", server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertNotIn("trusted directories", result.stderr)
			self.assertEqual([request["tools"] for request in server_mock.requests], [[], []])
			self.assertNotIn("system", [message["role"] for request in server_mock.requests for message in request["messages"]])
			self.assertIs(server_mock.requests[0]["think"], False)

			# a plain cd is only words in a chat

			self.assertEqual(server_mock.requests[1]["messages"][-1]["content"], "cd ..")
			self.assertIn(f"[ ADA {__version__} ] ─", result.stdout)
			self.assertNotIn("· chat", result.stdout)
			self.assertNotIn("/cd", result.stdout)
			self.assertIn("-chat-", result.stdout)
			self.assertNotIn("Tool calls", result.stdout)
			self.assertIn(INDENT + "Done: the request finished.\n" + INDENT + "Done [0] · ", result.stderr)
			self.assertNotIn("[  i  ] Done", result.stderr)
			self.assertNotIn("tools", result.stderr)

	def test_think_flag(self):

		# use to check the thinking flag

		with Environment() as environment:
			chunk_thinking = {"message": {"role": "assistant", "content": "", "thinking": "pondering"}, "done": False}
			server_mock = MockOllama([[chunk_thinking] + chunks_text("answer"), chunks_text("plain")])
			result = ada_run(environment, ["--chat", "--think"], stdin="hi\n/exit\n", server_mock=server_mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertTrue(server_mock.requests[0]["think"])
			self.assertIn("pondering", result.stdout)
			result = ada_run(environment, ["-w", environment.directory_workspace, "--think", "false"], stdin="hi\n/exit\n", server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIs(server_mock.requests[1]["think"], False)

	def test_blank_lines_around_responses(self):

		# use to check responses sit between blank lines

		with Environment() as environment:
			result = ada_run(environment, ["--chat"], stdin="/sessions\n/bogus\n/exit\n")
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertEqual(result.stderr, "\n" * 3 + "[  𐄂  ] Not a command: /bogus. Type '/help' to see them all.\n" + "\n" * 3)

	def test_thinking_is_parted_from_the_answer(self):

		# use to check thinking sits apart

		import io
		from unittest import mock as module_mock
		from ada_agent.terminal import Terminal
		from ada_agent.messages import INDENT
		terminal = Terminal({"color": "never"})
		terminal.is_indented = True
		with module_mock.patch("sys.stdout", new=io.StringIO()) as stream_output, module_mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((40, 10))):
			terminal.thinking_stream("a thou")
			terminal.thinking_stream("ght")
			terminal.stream("the answer")
			terminal.stream_end()
		self.assertEqual(stream_output.getvalue(), f"{INDENT}a thought\n\n{INDENT}the answer\n")

	def test_blocks_are_parted_by_blank_lines(self):

		# use to check blocks sit apart

		import io
		from unittest import mock as module_mock
		from ada_agent.terminal import Terminal
		terminal = Terminal({"color": "never", "verbosity": 1}, interactive=True)
		terminal.is_indented = False
		output = io.StringIO()
		with module_mock.patch("sys.stdout", new=output), module_mock.patch("sys.stderr", new=output), module_mock.patch("builtins.input", return_value="a"):
			terminal.approval_ask("shell pwd", "arbitrary command", "")
			terminal.tool_announce("shell pwd")
			terminal.stream("the answer")
			terminal.stream_end()
			terminal.information_show("Done.")

		# the mocked input writes no prompt line, so the blank lines around it meet

		self.assertEqual(output.getvalue(), "[  ?  ] shell pwd\n        Arbitrary command.\n\n\n[  ▷  ] Tool · shell · pwd\n\nthe answer\n\n[  i  ] Done.\n")

	def test_terminal_reports_each_activity(self):

		# use to check the session line hears every phase of a request

		import io
		from unittest import mock as module_mock
		from ada_agent.terminal import Terminal
		from ada_agent.messages import STATUS_ANSWER_PROGRESS, STATUS_APPROVAL_PENDING, STATUS_REQUEST_PROGRESS, STATUS_THINKING_PROGRESS, STATUS_TOOL_PROGRESS
		terminal = Terminal({"color": "never", "verbosity": 1, "preview_lines": 20, "tool_characters": 1000}, interactive=True)
		phases = []
		terminal.on_phase = phases.append
		output = io.StringIO()
		with module_mock.patch("sys.stdout", new=output), module_mock.patch("sys.stderr", new=output), module_mock.patch("builtins.input", return_value="y"):
			terminal.thinking_stream("hmm")
			terminal.stream("the answer")
			terminal.approval_ask("shell pwd", "arbitrary command", "")
			terminal.tool_announce("shell pwd")
			terminal.result_show("/workspace", False, 0.1)
		self.assertEqual(phases, [STATUS_THINKING_PROGRESS, STATUS_ANSWER_PROGRESS, STATUS_APPROVAL_PENDING, STATUS_TOOL_PROGRESS + SEPARATOR_VALUES + "shell", STATUS_REQUEST_PROGRESS])

	def test_always_confirmation_warns_and_asks(self):

		# use to check the second question for a risky always

		import io
		from unittest import mock as module_mock
		from ada_agent.terminal import Terminal
		terminal = Terminal({"color": "never", "verbosity": 1}, interactive=True)
		output = io.StringIO()
		for answers, is_kept in ((["y"], True), (["yes"], True), (["n"], False), (["", "maybe", "no"], False)):
			with module_mock.patch("sys.stdout", new=output), module_mock.patch("sys.stderr", new=output), module_mock.patch("builtins.input", side_effect=answers) as input_mock:
				self.assertEqual(terminal.approval_confirm("shell git reset --hard", "deletes or discards"), is_kept)
			self.assertIn("Keep it for good? [y]es / [n]o", input_mock.call_args[0][0])

			# an empty or unknown answer asks again

			self.assertEqual(input_mock.call_count, len(answers))
		self.assertIn("Always keeps this for good: shell git reset --hard deletes or discards", output.getvalue())

	def test_approval_answers_ask_again_until_they_mean_something(self):

		# use to check an empty or unknown answer never counts as a refusal

		import io
		from unittest import mock as module_mock
		from ada_agent.terminal import Terminal
		terminal = Terminal({"color": "never", "verbosity": 1}, interactive=True)
		output = io.StringIO()
		for answers, answer_expected in ((["", "a"], "always"), (["x", " A "], "always"), (["", "n"], "no"), (["Y"], "yes"), (["always"], "always")):
			with module_mock.patch("sys.stdout", new=output), module_mock.patch("sys.stderr", new=output), module_mock.patch("builtins.input", side_effect=answers) as input_mock:
				self.assertEqual(terminal.approval_ask("search studworx", "reads the web", ""), answer_expected)
			self.assertEqual(input_mock.call_count, len(answers))

	def test_questions_drop_early_keys_and_show_the_answer(self):

		# use to check a question during a request drops keys typed before it and turns echo on while it reads, then puts the request's settings back

		import termios
		from unittest import mock as module_mock
		from ada_agent import terminal_input
		calls = []
		with module_mock.patch.object(sys.stdin, "isatty", return_value=True), \
				module_mock.patch.object(termios, "tcflush", side_effect=lambda *arguments: calls.append("flush")), \
				module_mock.patch.object(terminal_input, "echo_set", side_effect=lambda is_echo: calls.append(("echo", is_echo)) or ["settings"]), \
				module_mock.patch.object(terminal_input, "echo_restore", side_effect=lambda settings: calls.append(("restore", settings))), \
				module_mock.patch.object(terminal_input, "input_read", side_effect=lambda prompt: calls.append("read") or "a"):
			self.assertEqual(terminal_input.question_read("Allow? "), "a")
		self.assertEqual(calls, ["flush", ("echo", True), "read", ("restore", ["settings"])])

	def test_results_and_questions_sit_apart(self):

		# use to check results, options and answers get blank lines around them

		import io
		from unittest import mock as module_mock
		from ada_agent.terminal import Terminal
		from ada_agent.messages import INDENT
		terminal = Terminal({"color": "never", "verbosity": 2, "preview_lines": 20, "tool_characters": 1000}, interactive=True)
		output = io.StringIO()
		with module_mock.patch("sys.stdout", new=output), module_mock.patch("sys.stderr", new=output), module_mock.patch("builtins.input", return_value="1"):
			terminal.tool_announce("shell[network] pwd")
			terminal.result_show("/media/internal/Git\n", False, 0.1)
			terminal.question_answer("Which one?", ["first", "second"])
		self.assertEqual(output.getvalue(), f"[  ▷  ] Tool · shell[network] · pwd\n\n{INDENT}/media/internal/Git\n\n[  ?  ] Which one?\n\n{INDENT}1. first\n{INDENT}2. second\n\n")

	def test_session_line_fills_the_width(self):

		# use to check the header fills the width

		from ada_agent.terminal import header_build
		for width in (100, 70, 64, 40):
			line = header_build("ADA 0.2.0 · ada · ", "/very/long/project/path", "20261127-180902-demo-bcccf6", width, False)
			self.assertEqual(len(line), width)
			if width > 64:
				self.assertTrue(line.endswith("─ [ 20261127-180902-demo-bcccf6 ]"))
			else:
				self.assertTrue(line.endswith("[ ... ]"))
		self.assertIn("· ...", header_build("ADA 0.2.0 · ada · ", "/very/long/project/path", "20261127-180902-demo-bcccf6", 70, False))

	def test_preload_interrupt_keeps_the_prompt(self):

		# use to check Ctrl+C during an owned or shared preload stops only the wait

		import pty, select, signal, threading
		for is_shared in (False, True):
			with self.subTest(is_shared=is_shared):
				released = threading.Event()
				def chunks_held():

					released.wait(30)
					yield from chunks_text("", count_prompt=10, count_generated=1)

				with Environment({".ada/configuration.json": '{"context": 32768}'}) as environment:
					server_mock = MockOllama([chunks_held(), chunks_text("pong", count_prompt=20, count_generated=1)])
					configuration = {"roots": [environment.directory_root], "host": server_mock.url, "color": "never", "context": 32768, "preload_seconds": 30}
					with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
						json.dump(configuration, handle)
					environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data, "COLUMNS": "200"}
					login = None
					if is_shared:
						login = subprocess.Popen([sys.executable, ADA, "--preload", "-w", environment.directory_workspace], env=environment_variables, stdout=subprocess.PIPE)
						time_end = time.monotonic() + 10
						while not server_mock.requests and time.monotonic() < time_end:
							time.sleep(0.05)
					descriptor_primary, descriptor_secondary = pty.openpty()
					process = subprocess.Popen([sys.executable, ADA, "-w", environment.directory_workspace], stdin=descriptor_secondary, stdout=descriptor_secondary, stderr=descriptor_secondary, env=environment_variables)
					os.close(descriptor_secondary)
					text_output = ""

					def output_until(text_wanted: str) -> None:
						nonlocal text_output
						time_end = time.monotonic() + 30
						while text_wanted not in text_output and time.monotonic() < time_end:
							if select.select([descriptor_primary], [], [], 0.25)[0]:
								try:
									text_output += os.read(descriptor_primary, 65536).decode(errors="replace")
								except OSError:
									return

					output_until(STATUS_PRELOAD_PENDING if is_shared else STATUS_PRELOAD_PROGRESS)
					process.send_signal(signal.SIGINT)
					output_until("Preload continues in the background")
					os.write(descriptor_primary, b"ping\n")

					# the request waits behind the held preload

					time.sleep(1.5)
					self.assertEqual(len(server_mock.requests), 1)
					self.assertIsNone(process.poll())
					if login:
						self.assertIsNone(login.poll())
					released.set()
					output_until("pong")
					os.write(descriptor_primary, b"/exit\n")
					process.wait(timeout=30)
					if login:
						login.communicate(timeout=30)
						self.assertEqual(login.returncode, 0)
					os.close(descriptor_primary)
					server_mock.close()
					self.assertIn("Preload continues in the background: the first answer may wait for it.", text_output)
					self.assertNotIn("Loading skipped", text_output)
					self.assertNotIn("Traceback", text_output)
					self.assertIn("pong", text_output)
					self.assertEqual(len(server_mock.requests), 2)
					self.assertEqual(server_mock.requests[0]["options"]["num_predict"], 1)
					self.assertEqual(server_mock.requests[1]["messages"][-1]["content"], "ping")

	def test_chat_session_line_names_no_directory(self):

		# use to check a chat shows no directory in the session line

		import io
		from unittest.mock import patch
		from ada_agent.terminal import header_print
		with patch("shutil.get_terminal_size", return_value=os.terminal_size((80, 24))), patch("sys.stdout", new_callable=io.StringIO) as output:
			header_print("chat", "20261201-150028-chat-5072f4", False)
		self.assertIn("[ ADA ", output.getvalue())
		self.assertNotIn("chat", output.getvalue().split("20261201")[0])

	def test_narrow_terminal_keeps_preload_status(self):

		import io
		from unittest.mock import patch
		from ada_agent.terminal import header_print
		status = f"{STATUS_PRELOAD_PENDING}{SEPARATOR_VALUES}42 seconds {TICKER_ELAPSED[0]}"
		for width in (28, 80):
			with patch("shutil.get_terminal_size", return_value=os.terminal_size((width, 24))), patch("sys.stdout", new_callable=io.StringIO) as output:
				header_print("/workspace", "20261201-150028-terminal-5072f4", False, status, False)
				line = output.getvalue()
				self.assertLessEqual(len(line), width)
				self.assertIn(status if width == 80 else STATUS_PRELOAD_PENDING, line)

	def test_answer_lines_are_indented(self):

		# use to check answer lines indent

		import io
		from unittest import mock as module_mock
		from ada_agent.terminal import Terminal
		from ada_agent.messages import INDENT
		terminal = Terminal({"color": "never"})
		terminal.is_indented = True
		with module_mock.patch("sys.stdout", new=io.StringIO()) as stream_output, module_mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((20, 10))):
			terminal.stream("first li")
			terminal.stream("ne\n\n  code\n")
			terminal.stream("one two three")
			terminal.stream_end()
		self.assertEqual(stream_output.getvalue(), f"{INDENT}first line\n\n{INDENT}  code\n{INDENT}one two\n{INDENT}three\n")

	def test_every_command_has_a_handler(self):

		# use to check each command in the help runs a handler or ends the session, and chat sessions offer no directory commands

		from ada_agent import commands
		for command in commands.COMMANDS:
			self.assertTrue(command in commands.HANDLERS or command in commands.COMMANDS_EXIT, command)
		self.assertEqual(set(commands.HANDLERS) | set(commands.COMMANDS_EXIT), set(commands.COMMANDS))
		self.assertNotIn("/cd", commands.COMMANDS_CHAT)
		self.assertNotIn("/memory", commands.COMMANDS_CHAT)

	def test_tab_completes_slash_commands(self):

		# use to check slash command completion

		import readline
		from unittest import mock as module_mock
		from ada_agent import commands

		def matches_list(line, text):

			# use to collect every match for a line

			with module_mock.patch.object(readline, "get_line_buffer", return_value=line), module_mock.patch.object(readline, "get_begidx", return_value=len(line) - len(text)):
				matches = []
				while (match := commands.command_complete(text, len(matches))) is not None:
					matches.append(match)
				return matches

		self.assertEqual(matches_list("/s", "/s"), ["/statistics", "/save", "/sessions"])
		self.assertEqual(matches_list("/re", "/re"), ["/reset", "/resume"])
		self.assertEqual(len(matches_list("/", "/")), len(commands.COMMANDS))

		# arguments and plain prompts are left alone

		self.assertEqual(matches_list("/cd /s", "/s"), [])
		self.assertEqual(matches_list("hello /s", "/s"), [])

	def test_directory_switch(self):

		# use to check directory switches stay local

		with Environment() as environment:
			os.makedirs(os.path.join(environment.directory_root, "other"))
			server_mock = MockOllama([])
			result = ada_run(environment, ["-w", environment.directory_workspace], stdin="cd ../other\n/cd ../workspace\ncd /nowhere-ada\n/exit\n", server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertEqual(server_mock.requests, [])
			self.assertIn(f"{os.path.join(environment.directory_root, 'other')} ] ─", result.stdout)
			self.assertEqual(result.stdout.count(f"{environment.directory_workspace} ] ─"), 2)
			self.assertIn("nowhere-ada", result.stderr)

	def test_preload_flag_uses_the_latest_directory(self):

		# use to check the login preload

		with Environment() as environment:
			directory_other = os.path.join(environment.directory_root, "other")
			os.makedirs(directory_other)
			server_mock = MockOllama([chunks_text("one", count_prompt=10, count_generated=1), chunks_text("", count_prompt=800, count_generated=1)])
			ada_run(environment, ["-w", directory_other, "-p", "hi"], server_mock=server_mock)

			# a newer session outside the roots is skipped

			directory_outside = os.path.realpath(environment.directory_temporary.name)
			session = {"id": "zz-outside", "workspace": directory_outside, "updated": "9999", "messages": []}
			with open(os.path.join(environment.directory_data, "sessions", "zz-outside.json"), "w") as handle:
				json.dump(session, handle)
			result = ada_run(environment, ["-l"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(f"Loaded ada for {directory_other}", result.stdout)
			# the workspace line follows the system prompt and tools, so the cached prefix holds in every directory

			messages_preload = server_mock.requests[1]["messages"]
			self.assertNotIn("Workspace: ", messages_preload[0]["content"])
			self.assertEqual(messages_preload[1], {"role": "user", "content": f"Workspace: {directory_other}\n{PROMPT_RESULTS_SHOWN}"})

	def test_preload_flag_follows_the_newest_session(self):

		# use to check the login preload loads chat after a chat, the directory after a directory

		with Environment() as environment:
			directory_sessions = os.path.join(environment.directory_data, "sessions")
			os.makedirs(directory_sessions, exist_ok=True)
			for id_session, workspace, updated in (("aa-directory", environment.directory_workspace, "2026-12-04T10:00:00"), ("bb-chat", "chat", "2026-12-04T11:00:00")):
				with open(os.path.join(directory_sessions, f"{id_session}.json"), "w") as handle:
					json.dump({"id": id_session, "workspace": workspace, "updated": updated, "messages": []}, handle)
			server_mock = MockOllama([chunks_text("", count_prompt=9, count_generated=1), chunks_text("", count_prompt=800, count_generated=1)])
			result = ada_run(environment, ["-l"], server_mock=server_mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn("Loaded ada for chat", result.stdout)

			# chat profile: no tools and no workspace line

			self.assertFalse(server_mock.requests[-1].get("tools"))
			self.assertNotIn("Workspace: ", json.dumps(server_mock.requests[-1]["messages"]))

			# a newer directory session brings the directory back

			with open(os.path.join(directory_sessions, "cc-directory.json"), "w") as handle:
				json.dump({"id": "cc-directory", "workspace": environment.directory_workspace, "updated": "2026-12-04T12:00:00", "messages": []}, handle)
			result = ada_run(environment, ["-l"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(f"Loaded ada for {environment.directory_workspace}", result.stdout)
			self.assertTrue(server_mock.requests[-1].get("tools"))

	def test_preload_flag_gives_up_on_errors(self):

		# use to check model errors are not retried

		with Environment() as environment:
			result = ada_run(environment, ["--preload", "-w", environment.directory_workspace], server_mock=MockOllama([]))
			self.assertEqual(result.returncode, 1)
			self.assertIn("Server error: 500", result.stderr)

class EndSignalTests(unittest.TestCase):
	def test_end_signal_runs_cleanup_then_ends_by_it(self):

		# use to check a closed terminal or a stop request runs the exit cleanup and still ends by its signal

		import signal, tempfile
		directory_source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
		for number in (signal.SIGHUP, signal.SIGTERM):
			with self.subTest(number=number), tempfile.TemporaryDirectory() as directory:
				path_mark = os.path.join(directory, "cleaned")
				code = (f"import atexit, sys, time; sys.path.insert(0, {directory_source!r}); "
						"from ada_agent.command_line import signals_end_follow; signals_end_follow(); "
						f"atexit.register(lambda: open({path_mark!r}, 'w').close()); print('ready', flush=True); time.sleep(30)")
				process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
				self.assertEqual(process.stdout.readline().strip(), "ready")
				process.send_signal(number)
				self.assertEqual(process.wait(timeout=10), -number)
				process.stdout.close()
				self.assertTrue(os.path.exists(path_mark))

class StatusLineTests(unittest.TestCase):
	def test_outcome_names_status_message_and_code(self):

		# use to check every way a request ends maps to its status, message kind and code

		from ada_agent.command_line import outcome_build
		cases = [
			({"kind": "done", "value": "", "checked": True}, ("Done", "information", "the request finished.", 0)),
			({"kind": "done", "value": "", "checked": False}, ("Done, not checked", "warning", None, 0)),
			({"kind": "step_limit", "value": 50, "checked": True}, ("Stopped, step limit", "warning", "the request took 50 steps, the most allowed. Send a follow-up to continue.", 1)),
			({"kind": "context_full", "value": "", "checked": True}, ("Stopped, context full", "warning", None, 1)),
			({"kind": "length", "value": "", "checked": True}, ("Stopped, length limit", "warning", None, 1)),
			({"kind": "approval", "value": "shell ls", "checked": True}, ("Stopped, needs approval", "warning", "shell ls. Run the request interactively, or allow these in permissions.json.", 1)),
		]
		for result, (status, kind_message, detail, code) in cases:
			outcome = outcome_build(result)
			self.assertEqual((outcome[0], outcome[1], outcome[3]), (status, kind_message, code), result)
			if detail is not None:
				self.assertEqual(outcome[2], detail)

	def test_finished_request_shows_its_line_and_code(self):

		# use to check a finished request says so above its summary

		from ada_agent.messages import INDENT
		with Environment() as environment:
			server_mock = MockOllama([chunks_text("hello")])
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "say hello"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(INDENT + "Done: the request finished.\n" + INDENT + "Done [0] · ", result.stderr)
			self.assertNotIn("[  i  ]", result.stderr)

	def test_quiet_request_shows_no_line(self):

		# use to check verbosity 0 keeps a finished request silent

		with Environment() as environment:
			server_mock = MockOllama([chunks_text("hello")])
			result = ada_run(environment, ["-w", environment.directory_workspace, "-v", "0", "-p", "say hello"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertNotIn("Done", result.stderr)

	def test_quiet_stop_still_names_its_reason(self):

		# use to check verbosity 0 keeps the reason of a stop, without figures

		from ada_agent.messages import INDENT
		with Environment() as environment:
			server_mock = MockOllama([chunks_call(("list", {})), chunks_text("summary")])
			result = ada_run(environment, ["-w", environment.directory_workspace, "-v", "0", "--step-limit", "1", "-p", "look around"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 1, result.stderr)
			self.assertIn(INDENT + "Stopped, step limit: the request took 1 steps, the most allowed. Send a follow-up to continue.\n" + INDENT + "Stopped, step limit [1]\n", result.stderr)

	def test_step_limit_shows_its_reason_and_code(self):

		# use to check a stop names its reason on both lines and exits with 1

		from ada_agent.messages import INDENT
		with Environment() as environment:
			server_mock = MockOllama([chunks_call(("list", {})), chunks_text("summary")])
			result = ada_run(environment, ["-w", environment.directory_workspace, "--step-limit", "1", "-p", "look around"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 1, result.stderr)
			self.assertIn(INDENT + "Stopped, step limit: the request took 1 steps, the most allowed. Send a follow-up to continue.\n" + INDENT + "Stopped, step limit [1] · ", result.stderr)
			self.assertNotIn("[  !  ]", result.stderr)

	def test_failed_request_shows_its_reason_and_code(self):

		# use to check a model error fails the request with both lines and exits with 1

		from ada_agent.messages import INDENT
		with Environment() as environment:
			server_mock = MockOllama([(500, {"error": "model crashed"})])
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "say hello"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 1, result.stderr)
			self.assertIn(INDENT + "Failed: ", result.stderr)
			self.assertIn("The conversation is kept, so you can try again.\n" + INDENT + "Failed [1] · ", result.stderr)
			self.assertNotIn("Traceback", result.stderr)

class ProfileTests(unittest.TestCase):
	def test_profile_options_reach_ollama(self):

		# use to check profile options are sent

		with Environment() as environment:
			server_mock = MockOllama([chunks_text("one"), chunks_text("two")])
			arguments = ["-w", environment.directory_workspace, "-p", "hi", "--context", "4096", "--output", "99",
						 "--temperature", "0.5", "--threads", "3", "--keep-alive", "10m"]
			result = ada_run(environment, arguments, server_mock=server_mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			request = server_mock.requests[0]
			self.assertEqual(request["options"], {"num_ctx": 4096, "num_predict": 99, "temperature": 0.5, "num_thread": 3})
			self.assertEqual(request["keep_alive"], "10m")
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "hi"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertNotIn("num_thread", server_mock.requests[1]["options"])
			self.assertEqual(server_mock.requests[1]["keep_alive"], -1)

	def test_save_keeps_profile(self):

		# use to check saved settings stay

		with Environment() as environment:
			directory_extra = os.path.join(environment.directory_root, "extra")
			os.makedirs(directory_extra)
			server_mock = MockOllama([chunks_text("one")])
			arguments = ["-w", environment.directory_workspace, "-p", "hi", "--context", "8192", "--keep-alive", "300",
						 "--think", "false", "--root", directory_extra, "--ignore", "build/", "--save"]
			result = ada_run(environment, arguments, server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn("Settings saved", result.stderr)
			saved = jsonc.text_parse(file_read(os.path.join(environment.directory_configuration, "configuration.json")))
			self.assertEqual(saved["context"], 8192)
			self.assertEqual(saved["keep_alive"], 300)
			self.assertIs(saved["think"], False)
			self.assertEqual(saved["roots"], [environment.directory_root, directory_extra])
			self.assertEqual(saved["ignore"], ["build/"])
			self.assertNotIn("output", saved)

	def test_root_option_trusts_for_one_run(self):

		# use to check added roots are trusted

		with Environment() as environment:
			directory_outside = os.path.join(os.path.dirname(environment.directory_root), "outside")
			os.makedirs(directory_outside)
			server_mock = MockOllama([chunks_text("one")])
			result = ada_run(environment, ["-w", directory_outside, "-p", "hi"], server_mock=server_mock)
			self.assertNotEqual(result.returncode, 0)
			result = ada_run(environment, ["-w", directory_outside, "-p", "hi", "--root", directory_outside], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertEqual(roots_read(environment), [environment.directory_root])

	def test_bad_profile_values_refused(self):

		# use to check invalid values are refused

		with Environment() as environment:
			for arguments in (["--keep-alive", "10x"], ["--context", "big"], ["--color", "pink"], ["--context", "100"], ["--root", "/"], ["--save"]):
				result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "hi"] + arguments)
				self.assertEqual(result.returncode, 2, arguments)
				self.assertNotIn("Traceback", result.stderr)

if __name__ == "__main__":
	unittest.main()


class ExitOnlyOptionTests(unittest.TestCase):
	def test_last_mode_given_wins(self):

		# use to check chat and code set one mode

		for list_options, is_chat in ((["-c", "-a"], True), (["-a", "-c"], False), (["--code", "--chat"], True), (["--chat", "--code"], False), (["-a"], True), (["-c"], False), ([], False)):
			self.assertEqual(command_line.arguments_parse(list_options).chat, is_chat, list_options)
		self.assertIsNone(command_line.arguments_parse([]).mode_agent)

	def test_threads_has_a_short_option(self):

		# use to check -e sets threads

		self.assertEqual(command_line.arguments_parse(["-e", "4"]).threads, 4)
		self.assertEqual(command_line.arguments_parse(["--threads", "3"]).threads, 3)

	def test_model_given_as_a_word(self):

		# use to check a plain word names the model

		self.assertEqual(command_line.arguments_parse(["qwen3:8b"]).model, "qwen3:8b")
		self.assertEqual(command_line.arguments_parse(["-a", "qwen3:8b"]).model, "qwen3:8b")
		self.assertEqual(command_line.arguments_parse(["--model", "ada", "qwen3:8b"]).model, "ada")
		self.assertIsNone(command_line.arguments_parse([]).model)

	def test_resume_word_names_the_model_unless_an_id(self):

		# use to check the word after resume

		arguments = command_line.arguments_parse(["-r", "qwen3:8b"])
		self.assertEqual((arguments.resume, arguments.model), ("latest", "qwen3:8b"))
		arguments = command_line.arguments_parse(["-r", "20261210-192914-home-e24c0a"])
		self.assertEqual((arguments.resume, arguments.model), ("20261210-192914-home-e24c0a", None))
		arguments = command_line.arguments_parse(["-r"])
		self.assertEqual((arguments.resume, arguments.model), ("latest", None))

	def test_unload_with_no_model_loaded(self):

		# use to check an empty server reports it

		with Environment() as environment:
			server_mock = MockOllama([], loaded=[])
			result = ada_run(environment, ["-u"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(MESSAGE_UNLOAD_NONE, result.stdout)
			self.assertEqual(server_mock.requests, [])

	def test_unload_frees_every_loaded_model(self):

		# use to check each model is unloaded and reported without a session

		with Environment() as environment:
			server_mock = MockOllama([(200, {"done": True}), (200, {"done": True})], loaded=["ada", "other:1"])
			result = ada_run(environment, ["--unload"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(MESSAGE_UNLOAD_DONE.format("ada"), result.stdout)
			self.assertIn(MESSAGE_UNLOAD_DONE.format("other:1"), result.stdout)
			self.assertEqual(server_mock.requests, [{"model": "ada", "keep_alive": 0}, {"model": "other:1", "keep_alive": 0}])
			self.assertFalse(os.path.exists(os.path.join(environment.directory_data, "sessions")))

	def test_unload_failure_exits_one(self):

		# use to check a refused unload names the model

		with Environment() as environment:
			server_mock = MockOllama([(200, {"done": True}), (500, {"error": "busy"})], loaded=["ada", "other:1"])
			result = ada_run(environment, ["-u"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 1)
			self.assertIn(MESSAGE_UNLOAD_DONE.format("ada"), result.stdout)
			self.assertIn(ERROR_UNLOAD_FAILED.format("other:1"), result.stderr)
			self.assertNotIn("Traceback", result.stderr)

	def test_unload_with_the_server_down_exits_one(self):

		# use to check an unreachable server is an error

		with Environment() as environment:
			result = ada_run(environment, ["-u"])
			self.assertEqual(result.returncode, 1)
			self.assertNotIn("Traceback", result.stderr)

	def test_sessions_list_and_exit(self):

		# use to check the sessions of a directory and of chats print without a new session

		with Environment() as environment:
			server_mock = MockOllama([chunks_text("one", count_prompt=10, count_generated=1), chunks_text("two", count_prompt=10, count_generated=1)])
			ada_run(environment, ["-w", environment.directory_workspace, "-p", "hello directory"], server_mock=server_mock)
			result_made = ada_run(environment, ["-a", "-p", "hello chat"], server_mock=server_mock)
			self.assertEqual(result_made.returncode, 0, result_made.stderr)
			server_mock.close()
			count_before = len(os.listdir(os.path.join(environment.directory_data, "sessions")))
			result = ada_run(environment, ["--sessions", "-w", environment.directory_workspace])
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(LABEL_SESSIONS, result.stdout)
			self.assertIn("hello directory", result.stdout)
			self.assertNotIn("hello chat", result.stdout)
			result_chat = ada_run(environment, ["--sessions", "-a"])
			self.assertEqual(result_chat.returncode, 0, result_chat.stderr)
			self.assertIn("hello chat", result_chat.stdout)
			self.assertNotIn("hello directory", result_chat.stdout)
			self.assertEqual(len(os.listdir(os.path.join(environment.directory_data, "sessions"))), count_before)

	def test_sessions_none_for_a_new_directory(self):

		# use to check an empty list says so

		with Environment() as environment:
			result = ada_run(environment, ["--sessions", "-w", environment.directory_workspace])
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(LABEL_SESSIONS, result.stdout)

	def test_configuration_prints_and_exits(self):

		# use to check the settings print once without a session

		with Environment() as environment:
			result = ada_run(environment, ["--configuration", "-e", "3"])
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(LABEL_SETTINGS_DIRECTORY, result.stdout)
			self.assertIn(LABEL_SETTINGS, result.stdout)
			self.assertIn("threads 3", result.stdout.replace(":", " ").replace("=", " "))
			self.assertFalse(os.path.exists(os.path.join(environment.directory_data, "sessions")))

	def test_exit_only_options_conflict(self):

		# use to check two exit-only options are refused

		with Environment() as environment:
			for list_options in (["-u", "--sessions"], ["--sessions", "--configuration"], ["-l", "-u"], ["--configuration", "-l"]):
				result = ada_run(environment, list_options)
				self.assertEqual(result.returncode, 2, list_options)
				self.assertIn(ERROR_EXIT_ONLY_CONFLICT, result.stderr)

	def test_statistics_text_prints_the_command_lines(self):

		# use to check text statistics reuse the in-session lines and a bad format is refused

		with Environment() as environment:
			server_mock = MockOllama([chunks_text("hello", count_prompt=500, count_generated=3)])
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "hi", "-i", "text"], server_mock=server_mock)
			server_mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(LABEL_STATISTICS_SESSION, result.stdout)
			self.assertNotIn('"statistics"', result.stdout)
			result_bad = ada_run(environment, ["-i", "xml"])
			self.assertEqual(result_bad.returncode, 2)
