import json, os, select, signal, subprocess, sys, time, unittest
from unittest import mock

from helpers import Environment
from ada_agent import screen as module_screen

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

	def test_setup_needs_the_wrapper_and_a_terminal(self):

		# use to check plain runs

		with mock.patch.dict(os.environ, {module_screen.NAME_ROW_SESSION: ""}):
			self.assertFalse(module_screen.screen_setup())
		with mock.patch.dict(os.environ, {module_screen.NAME_ROW_SESSION: "11"}), mock.patch.object(sys.stdout, "isatty", return_value=False):
			self.assertFalse(module_screen.screen_setup())
		self.assertFalse(module_screen.screen_active())

	def test_repaint_writes_once_for_the_new_size(self):

		# use to check one repaint write

		import io
		class StreamTerminal(io.StringIO):
			def isatty(self):
				return True
		stream_output, stream_error = StreamTerminal(), StreamTerminal()
		with mock.patch.dict(os.environ, {module_screen.NAME_ROW_SESSION: "11"}), mock.patch.object(sys, "stdout", stream_output), mock.patch.object(sys, "stderr", stream_error):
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

class TerminalResizeTests(unittest.TestCase):
	def test_wrapper_resize_repaints_the_conversation(self):

		# use to check a live resize

		import fcntl, pty, struct, termios
		with Environment() as environment:
			configuration = {"roots": [environment.directory_root], "host": "http://127.0.0.1:1", "color": "never", "context": 4096, "preload_seconds": 0}
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump(configuration, handle)
			environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data, module_screen.NAME_ROW_SESSION: "3"}
			environment_variables.pop("COLUMNS", None)
			environment_variables.pop("LINES", None)
			descriptor_primary, descriptor_secondary = pty.openpty()
			fcntl.ioctl(descriptor_secondary, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 80, 0, 0))
			process = subprocess.Popen([sys.executable, ADA, "-w", environment.directory_root], stdin=descriptor_secondary, stdout=descriptor_secondary, stderr=descriptor_secondary, env=environment_variables, start_new_session=True)
			os.close(descriptor_secondary)
			text_output = ""

			def output_read(text_wanted: str, seconds: float = 20) -> str:

				# use to read until the text

				nonlocal text_output
				time_limit = time.monotonic() + seconds
				while text_wanted not in text_output and time.monotonic() < time_limit:
					list_ready, _, _ = select.select([descriptor_primary], [], [], 0.2)
					if list_ready:
						try:
							text_output += os.read(descriptor_primary, 65536).decode("utf-8", "replace")
						except OSError:
							break
				return text_output

			try:
				self.assertIn("[  >  ]", output_read("[  >  ]"))
				os.write(descriptor_primary, b"/help")
				self.assertIn("/help", output_read("/help"))

				# narrower terminal, then the request

				text_output = ""
				fcntl.ioctl(descriptor_primary, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 40, 0, 0))
				time.sleep(0.2)
				os.kill(process.pid, module_screen.SIGNAL_REPAINT)
				text_repaint = output_read("[  >  ] /help")
				self.assertIn("\033[4;20r\033[4;1H\033[J", text_repaint)

				# session line on its own row, draft and cursor

				self.assertIn("\0337\033[3;1H\033[2K", text_repaint)
				line_session = text_repaint.split("\033[3;1H\033[2K", 1)[1].split("\0338", 1)[0]
				self.assertEqual(len(line_session), 40, repr(text_repaint))
				self.assertTrue(text_repaint.endswith("[  >  ] /help\033[5;14H"), repr(text_repaint[-80:]))
				os.write(descriptor_primary, b"\x15/exit\r")
				self.assertEqual(process.wait(timeout=20), 0)
			finally:
				if process.poll() is None:
					process.kill()
				os.close(descriptor_primary)

	def test_page_up_pages_back_and_keeps_the_draft(self):

		# use to check the pager, the held panels and the draft

		import fcntl, pty, struct, termios
		with Environment() as environment:
			configuration = {"roots": [environment.directory_root], "host": "http://127.0.0.1:1", "color": "never", "context": 4096, "preload_seconds": 0}
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump(configuration, handle)

			# pager stand-in keeps what it got and the panels' state

			directory_bin = os.path.join(environment.directory_root, "bin")
			os.makedirs(directory_bin)
			path_paged = os.path.join(environment.directory_root, "paged.txt")
			path_state = os.path.join(environment.directory_root, "state.txt")
			process_panels = subprocess.Popen(["sleep", "60"])
			with open(os.path.join(directory_bin, "less"), "w") as handle:
				handle.write(f"#!/bin/sh\ncat > '{path_paged}'\ncut -d ' ' -f 3 /proc/{process_panels.pid}/stat > '{path_state}'\n")
			os.chmod(os.path.join(directory_bin, "less"), 0o755)
			environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data, module_screen.NAME_ROW_SESSION: "3", module_screen.NAME_PID_PANELS: str(process_panels.pid), "PATH": directory_bin + os.pathsep + os.environ.get("PATH", "")}
			environment_variables.pop("COLUMNS", None)
			environment_variables.pop("LINES", None)
			descriptor_primary, descriptor_secondary = pty.openpty()
			fcntl.ioctl(descriptor_secondary, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 80, 0, 0))
			process = subprocess.Popen([sys.executable, ADA, "-w", environment.directory_root], stdin=descriptor_secondary, stdout=descriptor_secondary, stderr=descriptor_secondary, env=environment_variables, start_new_session=True)
			os.close(descriptor_secondary)
			text_output = ""

			def output_read(text_wanted: str, seconds: float = 20) -> str:

				# use to read until the text

				nonlocal text_output
				time_limit = time.monotonic() + seconds
				while text_wanted not in text_output and time.monotonic() < time_limit:
					list_ready, _, _ = select.select([descriptor_primary], [], [], 0.2)
					if list_ready:
						try:
							text_output += os.read(descriptor_primary, 65536).decode("utf-8", "replace")
						except OSError:
							break
				return text_output

			try:
				self.assertIn("[  >  ]", output_read("[  >  ]"))
				os.write(descriptor_primary, b"/context\r")
				output_read("Messages so far")

				# draft with the cursor moved back, then Page Up

				text_output = ""
				os.write(descriptor_primary, b"/hlp\x1b[D\x1b[D\x1b[5~")
				output_read("\033[3;20r\033[3;1H\033[J")
				time_limit = time.monotonic() + 10
				while not os.path.exists(path_state) and time.monotonic() < time_limit:
					time.sleep(0.1)
				with open(path_paged) as handle:
					text_paged = handle.read()
				self.assertIn("/context", text_paged)
				self.assertIn("Messages so far", text_paged)
				self.assertNotIn("/hlp", text_paged)
				with open(path_state) as handle:
					self.assertEqual(handle.read().strip(), "T")
				with open(f"/proc/{process_panels.pid}/stat") as handle:
					self.assertNotEqual(handle.read().split()[2], "T")

				# draft back with the cursor where it was

				text_output = ""
				os.write(descriptor_primary, b"e\r")
				self.assertIn("/history", output_read("/history"))

				# Up arrow skips the paging line

				text_output = ""
				os.write(descriptor_primary, b"\x1b[A\x1b[A\r")
				self.assertIn("Messages so far", output_read("Messages so far"))
				os.write(descriptor_primary, b"/exit\r")
				self.assertEqual(process.wait(timeout=20), 0)
			finally:
				if process.poll() is None:
					process.kill()
				process_panels.kill()
				process_panels.wait()
				os.close(descriptor_primary)

if __name__ == "__main__":
	unittest.main()
