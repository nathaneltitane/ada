import io, json, os, select, signal, subprocess, sys, time, unittest
from unittest import mock

from helpers import Environment
from ada_agent import screen as module_screen
from ada_agent.messages import (CODE_EXIT_REFUSED, COUNT_COLUMN_FIRST, COUNT_ROW_GAP_PANEL, COUNT_ROW_OUTPUT, COUNT_ROW_REGION, COUNT_ROW_SESSION, COUNT_ROW_STATUS, FORMAT_POSITION, FORMAT_REGION, LABEL_PANEL_LOADING,
	SEQUENCE_CURSOR_RESTORE, SEQUENCE_CURSOR_SAVE, SEQUENCE_CURSOR_SHOW, SEQUENCE_LINE_CLEAR, SEQUENCE_REGION_RESET, SEQUENCE_SCREEN_CLEAR, SEQUENCE_WRAP_ON, TICKERS_WAIT)

class StreamTerminal(io.StringIO):
	def isatty(self):

		# use to stand in for a terminal

		return True

ADA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ada")

class TranscriptTests(unittest.TestCase):
	def test_lines_follow_the_terminal(self):

		# use to check line handling

		transcript = module_screen.Transcript()
		transcript.write("first\nsecond line\n")
		transcript.write("Mapping 10 files")
		transcript.write("\r\033[KMapped 12 files\n")
		transcript.write("\033[1mbold\033[0m plain\n")
		self.assertEqual(transcript.lines_render(80), ["first", "second line", "Mapped 12 files", "\033[1mbold\033[0m plain", ""])

	def test_cursor_up_and_erase_below_drop_lines(self):

		# use to check a redrawn block

		transcript = module_screen.Transcript()
		transcript.write("keep\nquestion\nmore\nprompt: ")
		transcript.write("\r\033[3A\033[Jquestion again\nprompt: ")
		self.assertEqual(transcript.lines_render(80), ["question again", "prompt: "])

	def test_built_lines_fit_the_width(self):

		# use to check built lines

		transcript = module_screen.Transcript()
		transcript.write("\r\033[K")
		transcript.line_build_set(lambda width: "─" * width)
		transcript.write("\n\n")
		transcript.line_build_set(lambda width: "one\ntwo" if width < 10 else "one two")
		transcript.write("\n")
		self.assertEqual(transcript.lines_render(12), ["─" * 12, "", "one two", ""])
		self.assertEqual(transcript.lines_render(6), ["─" * 6, "", "one", "two", ""])

	def test_oldest_lines_are_dropped(self):

		# use to check the line limit

		transcript = module_screen.Transcript()
		with mock.patch.object(module_screen, "COUNT_LINES_KEPT", 3):
			transcript.write("1\n2\n3\n4\n5")
		self.assertEqual(transcript.lines_render(80), ["3", "4", "5"])

class LayoutTests(unittest.TestCase):
	def test_widths_count_styles_tabs_and_wide_characters(self):

		# use to check column counts

		self.assertEqual(module_screen.width_measure("\033[38;5;183m[ > ]\033[0m "), 6)
		self.assertEqual(module_screen.width_measure("a\tb"), 9)
		self.assertEqual(module_screen.width_measure("日本"), 4)
		self.assertEqual(module_screen.rows_count("", 10), 1)
		self.assertEqual(module_screen.rows_count("x" * 10, 10), 1)
		self.assertEqual(module_screen.rows_count("x" * 11, 10), 2)

	def test_cut_keeps_styles(self):

		# use to check the cut

		self.assertEqual(module_screen.text_cut("\033[1mabcdef\033[0m", 4), "\033[1mef\033[0m\033[m")

	def test_tail_fills_the_rows_with_the_cursor_on_the_input(self):

		# use to check the repaint layout

		lines = ["header", "", "older", "x" * 25, "last", ""]
		text_output = module_screen.repaint_build(lines, "[ > ] typed", 8, 11, 15, 10)
		self.assertTrue(text_output.startswith("\033[0m\033[11;15r\033[11;1H\033[J"))
		body = text_output[len("\033[0m\033[11;15r\033[11;1H\033[J"):]

		# five rows fit

		self.assertEqual(body, "x" * 15 + "\033[m\r\nlast\r\n[ > ] typed\033[14;9H")

	def test_short_record_starts_at_the_top_row(self):

		# use to check a short record

		text_output = module_screen.repaint_build(["header", "", ""], "", 0, 3, 20, 40)
		self.assertTrue(text_output.endswith("\033[3;1H\033[Jheader\r\n\r\n"))

	def test_no_room_draws_nothing(self):

		# use to check no room

		self.assertEqual(module_screen.repaint_build(["a"], "", 0, 12, 10, 40), "")

class RecordTests(unittest.TestCase):
	def setUp(self):

		# use to keep the state

		self.streams = (sys.stdout, sys.stderr)
		self.state = dict(module_screen.state_screen)

	def tearDown(self):

		# use to restore the state

		sys.stdout, sys.stderr = self.streams
		module_screen.state_screen.update(self.state)

	def test_setup_needs_a_terminal_on_input_and_output(self):

		# use to check plain runs

		for is_input, is_output in ((False, True), (True, False), (False, False)):
			with mock.patch.object(sys, "stdin", StreamTerminal() if is_input else io.StringIO()), mock.patch.object(sys, "stdout", StreamTerminal() if is_output else io.StringIO()):
				self.assertFalse(module_screen.screen_setup())
		self.assertFalse(module_screen.screen_active())

	def test_setup_records_a_terminal_and_leaves_a_redirected_error_stream_alone(self):

		# use to check the record start

		stream_error = io.StringIO()
		with mock.patch.object(sys, "stdin", StreamTerminal()), mock.patch.object(sys, "stdout", StreamTerminal()), mock.patch.object(sys, "stderr", stream_error):
			self.assertTrue(module_screen.screen_setup())
			self.assertIsInstance(sys.stdout, module_screen.StreamRecorded)
			self.assertIs(sys.stderr, stream_error)
		self.assertEqual((module_screen.state_screen["row_session"], module_screen.state_screen["row_top"]), (COUNT_ROW_SESSION, COUNT_ROW_REGION))
		self.assertTrue(module_screen.screen_active())

	def test_repaint_writes_once_for_the_new_size(self):

		# use to check one repaint write

		stream_output, stream_error = StreamTerminal(), StreamTerminal()
		with mock.patch.object(sys, "stdin", StreamTerminal()), mock.patch.object(sys, "stdout", stream_output), mock.patch.object(sys, "stderr", stream_error):
			self.assertTrue(module_screen.screen_setup())
			module_screen.text_built(sys.stdout, lambda width: "=" * width, 30)
			sys.stdout.write("\n\n")
			print("answer", file=sys.stderr)
			writes = []
			with mock.patch("os.get_terminal_size", return_value=os.terminal_size((12, 20))), mock.patch("os.write", side_effect=lambda descriptor, data: writes.append(data) or len(data)):
				module_screen.screen_repaint(lambda: ("[ > ] hi", 8))
		self.assertEqual(stream_output.getvalue(), "=" * 30 + "\n\n")
		self.assertEqual(stream_error.getvalue(), "answer\n")
		self.assertEqual(len(writes), 1)
		self.assertEqual(writes[0].decode(), "\033[0m\033[12;20r\033[12;1H\033[J\r\n" + "=" * 12 + "\r\n\r\nanswer\r\n[ > ] hi\033[16;9H")

class PagerTests(unittest.TestCase):
	def test_pager_ends_with_ada(self):

		# use to check that a pager does not outlive a killed ADA

		directory_source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
		text_script = "import subprocess, sys, os; from ada_agent import screen; process = subprocess.Popen(['sleep', '30'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=screen.parent_death_follow); print(process.pid, flush=True); os._exit(0)"
		result = subprocess.run([sys.executable, "-c", text_script], capture_output=True, text=True, cwd=directory_source, timeout=20)
		pid_child = int(result.stdout.strip())
		time_limit = time.monotonic() + 5
		while time.monotonic() < time_limit:
			try:
				with open(f"/proc/{pid_child}/stat") as handle:
					if handle.read().split()[2] == "Z":
						break
			except OSError:
				break
			time.sleep(0.1)
		else:
			os.kill(pid_child, signal.SIGKILL)
			self.fail("the child outlived its parent")

def pty_session(test, environment, extra_options=None, directory_bin=None, rows=24, columns=100):

	# use to run ADA on a stand-in terminal with a host that does not answer, stand-in system commands first on the path

	import fcntl, pty, struct, termios
	configuration = {"roots": [environment.directory_root], "host": "http://127.0.0.1:1", "color": "never", "context": 4096, "preload_seconds": 0}
	with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
		json.dump(configuration, handle)
	directory_stand_in = directory_bin or os.path.join(environment.directory_root, "bin")
	os.makedirs(directory_stand_in, exist_ok=True)
	for name_command in ("systemctl", "journalctl"):
		path_command = os.path.join(directory_stand_in, name_command)
		if not os.path.exists(path_command):
			with open(path_command, "w") as handle:
				handle.write("#!/bin/sh\nexit 1\n")
			os.chmod(path_command, 0o755)
	environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data, "PATH": directory_stand_in + os.pathsep + os.environ.get("PATH", "")}
	environment_variables.pop("COLUMNS", None)
	environment_variables.pop("LINES", None)
	descriptor_primary, descriptor_secondary = pty.openpty()
	fcntl.ioctl(descriptor_secondary, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
	process = subprocess.Popen([sys.executable, ADA, "-w", environment.directory_root] + (extra_options or []), stdin=descriptor_secondary, stdout=descriptor_secondary, stderr=descriptor_secondary, env=environment_variables,
		start_new_session=True)
	os.close(descriptor_secondary)
	state = {"text": ""}

	def output_read(text_wanted: str, seconds: float = 20) -> str:

		# use to read until the text

		time_limit = time.monotonic() + seconds
		while text_wanted not in state["text"] and time.monotonic() < time_limit:
			list_ready, _, _ = select.select([descriptor_primary], [], [], 0.2)
			if list_ready:
				try:
					state["text"] += os.read(descriptor_primary, 65536).decode("utf-8", "replace")
				except OSError:
					break
		return state["text"]

	def cleanup() -> None:

		# use to end the run

		if process.poll() is None:
			process.kill()
			process.wait()
		os.close(descriptor_primary)

	test.addCleanup(cleanup)
	return process, descriptor_primary, output_read, state

class TerminalScreenTests(unittest.TestCase):
	def test_the_screen_draws_itself_and_ends_clean(self):

		# use to check the whole screen on a stand-in terminal

		with Environment() as environment:
			process, descriptor_primary, output_read, state = pty_session(self, environment)
			text_screen = output_read("[  >  ]")
			self.assertIn("[  >  ]", text_screen)

			# clear, status line, scroll region, then the cursor under the session line

			self.assertTrue(text_screen.startswith(SEQUENCE_SCREEN_CLEAR + SEQUENCE_CURSOR_SAVE))
			self.assertIn(LABEL_PANEL_LOADING, text_screen)
			self.assertIn(FORMAT_REGION.format(COUNT_ROW_REGION, 24), text_screen)
			self.assertIn(FORMAT_POSITION.format(COUNT_ROW_OUTPUT, COUNT_COLUMN_FIRST), text_screen)

			# the session line sits on its own row, the panel and critter rows are drawn

			self.assertIn(SEQUENCE_CURSOR_SAVE + FORMAT_POSITION.format(COUNT_ROW_SESSION, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR + "[ ADA ", text_screen)
			self.assertIn(FORMAT_POSITION.format(COUNT_ROW_SESSION - 1 - 1, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR, text_screen)
			self.assertIn("server not answering", text_screen)

			# the animation frames move in the first cell group

			output_read(FORMAT_POSITION.format(COUNT_ROW_STATUS, COUNT_COLUMN_FIRST) + "\033[38;5;141m[ " + TICKERS_WAIT[1])
			self.assertIn("[ " + TICKERS_WAIT[1] + " ]", state["text"])
			os.write(descriptor_primary, b"/exit\r")
			self.assertEqual(process.wait(timeout=20), 0)
			text_end = output_read(SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET + SEQUENCE_CURSOR_RESTORE + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_SHOW + SEQUENCE_SCREEN_CLEAR, 5)
			self.assertTrue(text_end.endswith(SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET + SEQUENCE_CURSOR_RESTORE + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_SHOW + SEQUENCE_SCREEN_CLEAR))

	def test_the_setting_turns_the_screen_off(self):

		# use to check the plain screen on a terminal

		with Environment() as environment:
			process, descriptor_primary, output_read, state = pty_session(self, environment, ["--panels", "false"])
			text_plain = output_read("[  >  ]")
			self.assertIn("[  >  ]", text_plain)
			os.write(descriptor_primary, b"/exit\r")
			self.assertEqual(process.wait(timeout=20), 0)
			text_plain = output_read("never", 1)
			self.assertNotIn(LABEL_PANEL_LOADING, text_plain)
			self.assertNotIn(FORMAT_REGION.format(COUNT_ROW_REGION, 24), text_plain)
			self.assertNotIn(SEQUENCE_SCREEN_CLEAR, text_plain)
			self.assertIn("[ ADA ", text_plain)

	def test_a_refused_start_leaves_its_message_on_the_screen(self):

		# use to check that a refusal is not cleared

		with Environment() as environment:
			os.makedirs(os.path.join(environment.directory_root, ".ada"))
			with open(os.path.join(environment.directory_root, ".ada", "configuration.json"), "w") as handle:
				json.dump({"context": 100}, handle)
			process, descriptor_primary, output_read, state = pty_session(self, environment)
			self.assertEqual(process.wait(timeout=30), CODE_EXIT_REFUSED)
			text_screen = output_read(SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET + SEQUENCE_CURSOR_RESTORE + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_SHOW, 5)
			self.assertTrue(text_screen.endswith(SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET + SEQUENCE_CURSOR_RESTORE + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_SHOW))
			self.assertIn("context", text_screen)

class TerminalResizeTests(unittest.TestCase):
	def test_a_resize_redraws_the_status_line_and_repaints_the_conversation(self):

		# use to check a live resize

		import fcntl, struct, termios
		with Environment() as environment:
			process, descriptor_primary, output_read, state = pty_session(self, environment)
			self.assertIn("[  >  ]", output_read("[  >  ]"))
			os.write(descriptor_primary, b"/help")
			self.assertIn("/help", output_read("/help"))

			# narrower terminal: the panels see the new size and ask ADA to repaint

			state["text"] = ""
			fcntl.ioctl(descriptor_primary, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 40, 0, 0))
			text_repaint = output_read("[  >  ] /help\033[")
			self.assertIn(FORMAT_REGION.format(COUNT_ROW_REGION, 20) + FORMAT_POSITION.format(COUNT_ROW_REGION, COUNT_COLUMN_FIRST) + "\033[J", text_repaint)
			self.assertIn(FORMAT_REGION.format(COUNT_ROW_REGION, 20), text_repaint)

			# the rows above are cleared and drawn for the new width, the session line comes back on its row

			line_session = text_repaint.split(FORMAT_POSITION.format(COUNT_ROW_SESSION, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR, 1)[1].split(SEQUENCE_CURSOR_RESTORE, 1)[0]
			self.assertEqual(len(line_session), 40, repr(text_repaint))
			self.assertIn(FORMAT_POSITION.format(COUNT_ROW_GAP_PANEL, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR, text_repaint)
			self.assertIn("[  >  ] /help", text_repaint)
			os.write(descriptor_primary, b"\x15/exit\r")
			self.assertEqual(process.wait(timeout=20), 0)

	def test_page_up_pages_back_holds_the_panels_and_keeps_the_draft(self):

		# use to check the pager, the held panels and the draft

		with Environment() as environment:
			directory_bin = os.path.join(environment.directory_root, "bin")
			os.makedirs(directory_bin)
			path_paged = os.path.join(environment.directory_root, "paged.txt")
			path_started = os.path.join(environment.directory_root, "started")
			path_finished = os.path.join(environment.directory_root, "finished")

			# pager stand-in keeps what it got and stays open for a while

			with open(os.path.join(directory_bin, "less"), "w") as handle:
				handle.write(f"#!/bin/sh\ncat > '{path_paged}'\n: > '{path_started}'\nsleep 1.5\n: > '{path_finished}'\n")
			os.chmod(os.path.join(directory_bin, "less"), 0o755)
			process, descriptor_primary, output_read, state = pty_session(self, environment, directory_bin=directory_bin)
			self.assertIn("[  >  ]", output_read("[  >  ]"))
			os.write(descriptor_primary, b"/context\r")
			output_read("0 messages")

			# draft with the cursor moved back, then Page Up

			state["text"] = ""
			os.write(descriptor_primary, b"/hlp\x1b[D\x1b[D\x1b[5~")
			time_limit = time.monotonic() + 10
			while not os.path.exists(path_started) and time.monotonic() < time_limit:
				output_read("never", 0.1)
			self.assertTrue(os.path.exists(path_started))
			with open(path_paged) as handle:
				text_paged = handle.read()
			self.assertIn("/context", text_paged)
			self.assertIn("0 messages", text_paged)
			self.assertNotIn("/hlp", text_paged)

			# no panel frame is drawn while the pager owns the screen

			state["text"] = ""
			while not os.path.exists(path_finished) and time.monotonic() < time_limit:
				output_read("never", 0.1)
			self.assertTrue(os.path.exists(path_finished))
			marker_frame = FORMAT_POSITION.format(COUNT_ROW_STATUS, COUNT_COLUMN_FIRST) + "\033[38;5;141m[ "
			self.assertNotIn(marker_frame, state["text"])

			# the repaint comes after, then the panels draw again, everything once

			output_read(FORMAT_REGION.format(COUNT_ROW_REGION, 24) + FORMAT_POSITION.format(COUNT_ROW_REGION, COUNT_COLUMN_FIRST) + "\033[J")
			state["text"] = ""
			output_read(marker_frame, 10)
			self.assertIn(marker_frame, state["text"])

			# draft back with the cursor where it was

			state["text"] = ""
			os.write(descriptor_primary, b"e\r")
			self.assertIn("/history", output_read("/history"))

			# Up arrow skips the paging line

			state["text"] = ""
			os.write(descriptor_primary, b"\x1b[A\x1b[A\r")
			self.assertIn("0 messages", output_read("0 messages"))
			os.write(descriptor_primary, b"/exit\r")
			self.assertEqual(process.wait(timeout=20), 0)

if __name__ == "__main__":
	unittest.main()
