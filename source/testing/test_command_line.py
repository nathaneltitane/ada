import json, os, subprocess, sys, unittest
from helpers import *  # noqa
from ada_agent import jsonc

ADA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ada")

def ada_run(environment, arguments, stdin=None, mock=None):

	# use to run the ada executable

	configuration = {"roots": [environment.root], "host": mock.url if mock else "http://127.0.0.1:1", "color": "never"}
	json.dump(configuration, open(os.path.join(environment.directory_configuration, "configuration.json"), "w"))
	env = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.datadir, "COLUMNS": "400"}
	return subprocess.run([sys.executable, ADA] + arguments, input=stdin, capture_output=True, text=True, env=env, timeout=60)

def ada_run_terminal(environment, arguments, text_input, configuration_write=True):

	# use to run ada on a terminal

	import pty
	if configuration_write:
		configuration = {"roots": [environment.root], "host": "http://127.0.0.1:1", "color": "never"}
		json.dump(configuration, open(os.path.join(environment.directory_configuration, "configuration.json"), "w"))
	env = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.datadir}
	primary, secondary = pty.openpty()
	process = subprocess.Popen([sys.executable, ADA] + arguments, stdin=secondary, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
	os.close(secondary)
	os.write(primary, text_input.encode())
	try:
		out, err = process.communicate(timeout=60)
	finally:
		os.close(primary)
	return process.returncode, out, err

def roots_read(environment):

	# use to read the saved roots

	return jsonc.text_parse(open(os.path.join(environment.directory_configuration, "configuration.json")).read())["roots"]

class TrustTests(unittest.TestCase):
	def test_yes_trusts_the_folder_for_good(self):

		# use to check a yes adds the root

		with Environment() as environment:
			path_outside = os.path.join(os.path.realpath(environment.temporary.name), "outside")
			os.makedirs(path_outside)
			code, out, err = ada_run_terminal(environment, ["-w", path_outside], "y\n/exit\n")
			self.assertEqual(code, 0, err)
			self.assertIn("trusted directories list", err)
			self.assertEqual(roots_read(environment), [environment.root, path_outside])
			saved = jsonc.text_parse(open(os.path.join(environment.directory_configuration, "configuration.json")).read())
			self.assertEqual(saved["host"], "http://127.0.0.1:1")

			# trusted directories never ask again

			os.makedirs(os.path.join(path_outside, "inner"))
			code, out, err = ada_run_terminal(environment, ["-w", os.path.join(path_outside, "inner")], "/exit\n", configuration_write=False)
			self.assertEqual(code, 0, err)
			self.assertNotIn("trust?", err)

	def test_no_keeps_the_error(self):

		# use to check a no refuses

		with Environment() as environment:
			path_outside = os.path.join(os.path.realpath(environment.temporary.name), "outside")
			os.makedirs(path_outside)
			code, out, err = ada_run_terminal(environment, ["-w", path_outside], "n\n")
			self.assertEqual(code, 2)
			self.assertIn("trusted directories list", err)
			self.assertEqual(roots_read(environment), [environment.root])

	def test_one_shot_and_system_root_never_ask(self):

		# use to check runs that never ask

		with Environment() as environment:
			path_outside = os.path.join(os.path.realpath(environment.temporary.name), "outside")
			os.makedirs(path_outside)
			code, out, err = ada_run_terminal(environment, ["-w", path_outside, "-p", "hello"], "y\n")
			self.assertEqual(code, 2)
			self.assertNotIn("trust?", err)
			code, out, err = ada_run_terminal(environment, ["-w", os.sep], "y\n")
			self.assertEqual(code, 2)
			self.assertNotIn("trust?", err)
			self.assertEqual(roots_read(environment), [environment.root])

	def test_resize_redraws_the_whole_question(self):

		# use to check a terminal resize brings the question lines back

		import io, signal
		from unittest import mock
		from ada_agent import command_line

		handlers = {}

		def handler_set(number, handler):

			# use to keep the handler instead of installing it

			handler_previous = handlers.get(number, signal.SIG_DFL)
			handlers[number] = handler
			return handler_previous

		def answer_give(prompt):

			# use to resize while the question waits

			handlers[signal.SIGWINCH](signal.SIGWINCH, None)
			return "y"

		output = io.StringIO()
		with mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.dict(sys.modules, {"readline": None}), mock.patch.object(signal, "signal", side_effect=handler_set), mock.patch("builtins.input", side_effect=answer_give), mock.patch.object(sys, "stderr", output):
			del sys.modules["readline"]
			self.assertTrue(command_line.trust_ask("/outside"))
		text = output.getvalue()
		self.assertEqual(text.count("trusted directories list"), 2)
		self.assertIn("\x1b[3A\x1b[J", text)
		self.assertIs(handlers[signal.SIGWINCH], signal.SIG_DFL)

class CliTests(unittest.TestCase):
	def test_invalid_workspace_is_concise(self):

		# use to check invalid workspace is concise

		with Environment() as environment:
			result = ada_run(environment, ["--workspace", "/definitely/not/here"])
			self.assertEqual(result.returncode, 2)
			self.assertNotIn("Traceback", result.stderr)
			self.assertIn("[  𐄂  ] Not a directory", result.stderr)
			result = ada_run(environment, ["--workspace", environment.temporary.name])
			self.assertNotIn("Traceback", result.stderr)
			self.assertIn("Directory not trusted", result.stderr)

	def test_bad_config_is_concise(self):

		# use to check bad config is concise

		with Environment() as environment:
			open(os.path.join(environment.directory_configuration, "configuration.json"), "w").write("{bad")
			env = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.datadir}
			result = subprocess.run([sys.executable, ADA, "-w", environment.directory_workspace], capture_output=True, text=True, env=env)
			self.assertEqual(result.returncode, 2)
			self.assertNotIn("Traceback", result.stderr)

	def test_one_shot_json_stats_and_session_resume(self):

		# use to check one shot resume

		with Environment({"a.py": "x = 1\n"}) as environment:
			mock = MockOllama([chunks_call(("read", {"path": "a.py"}), pe=300, ev=10), chunks_text("it is x", pe=400, ev=5), chunks_text("again", pe=450, ev=2)])
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "what is in a.py", "--json-statistics", "-v", "2"], mock=mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			out = json.loads(result.stdout.strip().splitlines()[-1])
			self.assertEqual(out["statistics"]["passes"], 2)
			self.assertEqual(out["statistics"]["tool_calls"], 1)
			self.assertEqual(out["text"], "it is x")
			self.assertIn("[  ▷  ] read a.py", result.stderr)
			files = os.listdir(os.path.join(environment.datadir, "sessions"))
			self.assertEqual(len(files), 1)
			r2 = ada_run(environment, ["-w", environment.directory_workspace, "--resume", "-p", "and now?", "--json-statistics"], mock=mock)
			self.assertEqual(r2.returncode, 0, r2.stderr)
			sent = mock.requests[2]["messages"]
			self.assertEqual([message["role"] for message in sent], ["system", "user", "assistant", "tool", "assistant", "user"])
			self.assertIn("Workspace:", sent[0]["content"])
			sess = json.load(open(os.path.join(environment.datadir, "sessions", files[0])))
			self.assertEqual(sess["statistics"]["passes"], 3)
			mock.close()

	def test_ollama_down_is_concise_and_nonzero(self):

		# use to check ollama down

		with Environment() as environment:
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "hi"])
			self.assertEqual(result.returncode, 1)
			self.assertIn("Ollama not reachable", result.stderr)
			self.assertNotIn("Traceback", result.stderr)

	def test_interactive_slash_commands(self):

		# use to check interactive slash commands

		with Environment() as environment:
			mock = MockOllama([chunks_text("hello", pe=500, ev=3)])
			result = ada_run(environment, ["-w", environment.directory_workspace], stdin="/help\nhi\n/statistics\n/context\n/sessions\n/model foo:1\n/configuration\n/reset\n/bogus\n/exit\n", mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			for needle in ("/resume [id]", "hello", "Inference passes", "Cached tokens", "unavailable", "Context: about", "Model set: foo:1.", "Instructions: built-in", "Session started:"):
				self.assertIn(needle, result.stdout, needle)
			self.assertIn("[  𐄂  ] Not a command: /bogus.", result.stderr)

	def test_chat_has_no_tools_or_folder(self):

		# use to check a chat sends no tools or instructions and keeps its own sessions

		with Environment() as environment:
			mock = MockOllama([chunks_text("hello"), chunks_text("moved")])
			result = ada_run(environment, ["--chat", "-w", "/nowhere-ada"], stdin="hi\n/help\ncd ..\n/sessions\n/statistics\n/exit\n", mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertNotIn("trusted directories", result.stderr)
			self.assertEqual([request["tools"] for request in mock.requests], [[], []])
			self.assertNotIn("system", [message["role"] for request in mock.requests for message in request["messages"]])
			self.assertNotIn("think", mock.requests[0])

			# a plain cd is only words in a chat

			self.assertEqual(mock.requests[1]["messages"][-1]["content"], "cd ..")
			self.assertIn("· chat ] ─", result.stdout)
			self.assertNotIn("/cd", result.stdout)
			self.assertIn("-chat-", result.stdout)
			self.assertNotIn("Tool calls", result.stdout)
			self.assertIn("[  i  ] Done:", result.stderr)
			self.assertNotIn("tools", result.stderr)

	def test_think_flag(self):

		# use to check thinking is asked for, shown and turned off

		with Environment() as environment:
			chunk_thinking = {"message": {"role": "assistant", "content": "", "thinking": "pondering"}, "done": False}
			mock = MockOllama([[chunk_thinking] + chunks_text("answer"), chunks_text("plain")])
			result = ada_run(environment, ["--chat", "--think"], stdin="hi\n/exit\n", mock=mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertTrue(mock.requests[0]["think"])
			self.assertIn("pondering", result.stdout)
			result = ada_run(environment, ["-w", environment.directory_workspace, "--think", "false"], stdin="hi\n/exit\n", mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIs(mock.requests[1]["think"], False)

	def test_blank_lines_around_responses(self):

		# use to check every response sits between blank lines

		with Environment() as environment:
			result = ada_run(environment, ["--chat"], stdin="/sessions\n/bogus\n/exit\n")
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertEqual(result.stderr, "\n" * 3 + "[  𐄂  ] Not a command: /bogus. Type '/help' to see them all.\n" + "\n" * 3)

	def test_thinking_is_parted_from_the_answer(self):
		import io
		from unittest import mock
		from ada_agent.command_line import Terminal
		from ada_agent.messages import INDENT
		terminal = Terminal({"color": "never"})
		terminal.is_indented = True
		with mock.patch("sys.stdout", new=io.StringIO()) as stream, mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((40, 10))):
			terminal.thinking_stream("a thou")
			terminal.thinking_stream("ght")
			terminal.stream("the answer")
			terminal.stream_end()
		self.assertEqual(stream.getvalue(), f"{INDENT}a thought\n\n{INDENT}the answer\n")

	def test_blocks_are_parted_by_blank_lines(self):

		# use to check that the approval, the action, the answer and the summary each sit under a blank line

		import io
		from unittest import mock
		from ada_agent.command_line import Terminal
		terminal = Terminal({"color": "never", "verbosity": 1}, interactive=True)
		terminal.is_indented = False
		output = io.StringIO()
		with mock.patch("sys.stdout", new=output), mock.patch("sys.stderr", new=output), mock.patch("builtins.input", return_value="a"):
			terminal.approval_ask("shell pwd", "arbitrary command", "")
			terminal.tool_announce("shell pwd")
			terminal.stream("the answer")
			terminal.stream_end()
			terminal.information_show("Done.")
		self.assertEqual(output.getvalue(), "[  ?  ] shell pwd\n        Arbitrary command.\n\n[  ▷  ] shell pwd\n\nthe answer\n\n[  i  ] Done.\n")

	def test_session_line_fills_the_width(self):

		# use to check the session sits at the right edge and the path shortens first

		from ada_agent.command_line import header_build
		for width in (100, 70, 40):
			line = header_build("ADA 0.2.0 · ada · ", "/very/long/project/path", "20261127-180902-demo-bcccf6", width, False)
			self.assertEqual(len(line), width)
			self.assertTrue(line.endswith("─ [ 20261127-180902-demo-bcccf6 ]"))
		self.assertIn("· …", header_build("ADA 0.2.0 · ada · ", "/very/long/project/path", "20261127-180902-demo-bcccf6", 70, False))

	def test_answer_lines_are_indented(self):
		import io
		from unittest import mock
		from ada_agent.command_line import Terminal
		from ada_agent.messages import INDENT
		terminal = Terminal({"color": "never"})
		terminal.is_indented = True
		with mock.patch("sys.stdout", new=io.StringIO()) as stream, mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((20, 10))):
			terminal.stream("first li")
			terminal.stream("ne\n\n  code\n")
			terminal.stream("one two three")
			terminal.stream_end()
		self.assertEqual(stream.getvalue(), f"{INDENT}first line\n\n{INDENT}  code\n{INDENT}one two\n{INDENT}three\n")

	def test_tab_completes_slash_commands(self):

		# use to check slash command completion

		import readline
		from unittest import mock
		from ada_agent import command_line

		def matches_list(line, text):

			# use to collect every match for a line

			with mock.patch.object(readline, "get_line_buffer", return_value=line), mock.patch.object(readline, "get_begidx", return_value=len(line) - len(text)):
				matches = []
				while (match := command_line.command_complete(text, len(matches))) is not None:
					matches.append(match)
				return matches

		self.assertEqual(matches_list("/s", "/s"), ["/statistics", "/save", "/sessions"])
		self.assertEqual(matches_list("/re", "/re"), ["/reset", "/resume"])
		self.assertEqual(len(matches_list("/", "/")), len(command_line.COMMANDS))

		# arguments and plain prompts are left alone

		self.assertEqual(matches_list("/cd /s", "/s"), [])
		self.assertEqual(matches_list("hello /s", "/s"), [])

	def test_folder_switch(self):

		# use to check /cd and a plain cd never reach the model

		with Environment() as environment:
			os.makedirs(os.path.join(environment.root, "other"))
			mock = MockOllama([])
			result = ada_run(environment, ["-w", environment.directory_workspace], stdin="cd ../other\n/cd ../ws\ncd /nowhere-ada\n/exit\n", mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertEqual(mock.requests, [])
			self.assertIn(f"{os.path.join(environment.root, 'other')} ] ─", result.stdout)
			self.assertEqual(result.stdout.count(f"{environment.directory_workspace} ] ─"), 2)
			self.assertIn("nowhere-ada", result.stderr)

	def test_warm_up_flag_uses_the_latest_folder(self):

		# use to check the login warm-up

		with Environment() as environment:
			other = os.path.join(environment.root, "other")
			os.makedirs(other)
			mock = MockOllama([chunks_text("one", pe=10, ev=1), chunks_text("", pe=800, ev=1)])
			ada_run(environment, ["-w", other, "-p", "hi"], mock=mock)

			# a newer session outside the roots is skipped

			outside = os.path.realpath(environment.temporary.name)
			session = {"id": "zz-outside", "workspace": outside, "updated": "9999", "messages": []}
			json.dump(session, open(os.path.join(environment.datadir, "sessions", "zz-outside.json"), "w"))
			result = ada_run(environment, ["-W"], mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn(f"Loaded qwen3-coder:30b for {other}", result.stdout)
			self.assertIn(f"Workspace: {other}", mock.requests[1]["messages"][0]["content"])

	def test_warm_up_flag_gives_up_on_errors(self):

		# use to check a model error is not retried

		with Environment() as environment:
			result = ada_run(environment, ["--warm-up", "-w", environment.directory_workspace], mock=MockOllama([]))
			self.assertEqual(result.returncode, 1)
			self.assertIn("Ollama error: 500", result.stderr)

	def test_migrate_flag(self):

		# use to check migrate flag

		with Environment() as environment:
			os.makedirs(environment.datadir, exist_ok=True)
			json.dump({"messages": [{"role": "user", "content": "old"}]}, open(os.path.join(environment.datadir, "session.json"), "w"))
			result = ada_run(environment, ["--migrate"])
			self.assertIn("Old session moved", result.stdout)
			self.assertTrue(os.path.exists(os.path.join(environment.datadir, "session.json")))

class ProfileTests(unittest.TestCase):
	def test_profile_options_reach_ollama(self):

		# use to check profile options are sent

		with Environment() as environment:
			mock = MockOllama([chunks_text("one"), chunks_text("two")])
			arguments = ["-w", environment.directory_workspace, "-p", "hi", "--context", "4096", "--output", "99",
						 "--temperature", "0.5", "--threads", "3", "--keep-alive", "10m"]
			result = ada_run(environment, arguments, mock=mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			request = mock.requests[0]
			self.assertEqual(request["options"], {"num_ctx": 4096, "num_predict": 99, "temperature": 0.5, "num_thread": 3})
			self.assertEqual(request["keep_alive"], "10m")
			result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "hi"], mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertNotIn("num_thread", mock.requests[1]["options"])
			self.assertEqual(mock.requests[1]["keep_alive"], -1)

	def test_save_keeps_profile(self):

		# use to check saved settings stay

		with Environment() as environment:
			directory_extra = os.path.join(environment.root, "extra")
			os.makedirs(directory_extra)
			mock = MockOllama([chunks_text("one")])
			arguments = ["-w", environment.directory_workspace, "-p", "hi", "--context", "4096", "--keep-alive", "300",
						 "--think", "false", "--root", directory_extra, "--ignore", "build/", "--save"]
			result = ada_run(environment, arguments, mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertIn("Settings saved", result.stderr)
			saved = jsonc.text_parse(open(os.path.join(environment.directory_configuration, "configuration.json")).read())
			self.assertEqual(saved["context"], 4096)
			self.assertEqual(saved["keep_alive"], 300)
			self.assertIs(saved["think"], False)
			self.assertEqual(saved["roots"], [environment.root, directory_extra])
			self.assertEqual(saved["ignore"], ["build/"])
			self.assertNotIn("output", saved)

	def test_root_option_trusts_for_one_run(self):

		# use to check an added root is trusted

		with Environment() as environment:
			directory_outside = os.path.join(os.path.dirname(environment.root), "outside")
			os.makedirs(directory_outside)
			mock = MockOllama([chunks_text("one")])
			result = ada_run(environment, ["-w", directory_outside, "-p", "hi"], mock=mock)
			self.assertNotEqual(result.returncode, 0)
			result = ada_run(environment, ["-w", directory_outside, "-p", "hi", "--root", directory_outside], mock=mock)
			mock.close()
			self.assertEqual(result.returncode, 0, result.stderr)
			self.assertEqual(roots_read(environment), [environment.root])

	def test_bad_profile_values_refused(self):

		# use to check bad values are refused

		with Environment() as environment:
			for arguments in (["--keep-alive", "10x"], ["--context", "big"], ["--color", "pink"], ["--context", "100"], ["--root", "/"], ["--save"]):
				result = ada_run(environment, ["-w", environment.directory_workspace, "-p", "hi"] + arguments)
				self.assertEqual(result.returncode, 2, arguments)
				self.assertNotIn("Traceback", result.stderr)

if __name__ == "__main__":
	unittest.main()
