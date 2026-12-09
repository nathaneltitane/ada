import glob, io, os, re, unittest
from unittest import mock as module_mock
from helpers import *  # noqa
from test_command_line import ada_run
from ada_agent import output as module_output
from ada_agent.messages import (COLOR_OUTPUT, INDENT, ITEM_OPTION, ITEM_SESSIONS_COUNT, ITEM_SESSIONS_NONE,
	ITEM_TOPICS_HINT, ITEM_TOPICS_NONE, LABEL_CONTEXT, LABEL_DATA_FOLDER, LABEL_INSTALLED, LABEL_INSTRUCTIONS, LABEL_MEMORY, LABEL_MODEL,
	LABEL_SESSIONS, LABEL_SETTINGS, LABEL_SETTINGS_FOLDER, LABEL_STATISTICS_LAST, LABEL_STATISTICS_RATES, LABEL_STATISTICS_SESSION, LABEL_STATISTICS_TIMES,
	LABEL_STATISTICS_TRIMMING, LABEL_TOPICS, SEPARATOR_VALUES, SEPARATOR_WRAPPED, items_join, marker_build)

PROMPT_INPUT = marker_build("input") + " "
DIRECTORY_PACKAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ada_agent")

# files that may write to the terminal

FILES_WRITING = ("output.py", "screen.py")
PATTERN_WRITE = re.compile(r"\bprint\(|sys\.stdout\.write\(|sys\.stderr\.write\(")

def lines_of(text):

	# use to split command output into lines

	return [line.removeprefix(PROMPT_INPUT) for line in text.splitlines()]

class OutputTests(unittest.TestCase):
	def test_nothing_writes_outside_the_output_module(self):

		# use to check every terminal write goes through output.py

		offenders = []
		for path_file in sorted(glob.glob(os.path.join(DIRECTORY_PACKAGE, "*.py"))):
			if os.path.basename(path_file) in FILES_WRITING:
				continue
			with open(path_file, encoding="utf-8") as handle:
				for number, line in enumerate(handle, 1):
					if PATTERN_WRITE.search(line.split("#")[0]):
						offenders.append(f"{os.path.basename(path_file)}:{number}")
		self.assertEqual(offenders, [])

	def test_wrapped_line_ends_with_the_separator_and_continues_at_the_indent(self):

		# use to check the wrapping rule of item lines

		text = SEPARATOR_VALUES.join(["Label: first value", "second value", "third value", "fourth value"])
		lines = module_output.lines_wrap(text, 40)
		self.assertGreater(len(lines), 1)
		for line in lines[:-1]:
			self.assertTrue(line.endswith(SEPARATOR_WRAPPED), line)
		for line in lines:
			self.assertTrue(line.startswith(INDENT) and not line[len(INDENT)].isspace(), line)
			self.assertLessEqual(len(line), 40)

	def test_a_long_value_wraps_at_words(self):

		# use to check a value wider than the window wraps at a word

		lines = module_output.lines_wrap("Label: " + "word " * 20 + "end", 30)
		self.assertTrue(all(line.startswith(INDENT) and len(line) <= 30 for line in lines))
		self.assertEqual(" ".join(line.strip() for line in lines), "Label: " + "word " * 20 + "end")

	def test_code_does_not_wrap(self):

		# use to check diffs and JSON keep their lines

		stream = io.StringIO()
		line_long = "+" + "x" * 100
		with module_mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((30, 24))):
			module_output.detail_print([line_long], stream, False, is_wrapped=False)
		self.assertEqual(stream.getvalue(), INDENT + line_long + "\n")

	def test_color_only_when_asked(self):

		# use to check the colors of each kind

		stream = io.StringIO()
		module_output.output_print(["Model: ada"], stream, True)
		self.assertIn(f"\033[{COLOR_OUTPUT}m{INDENT}Model: ada\033[0m", stream.getvalue())
		stream = io.StringIO()
		module_output.output_print(["Model: ada"], stream)
		self.assertNotIn("\033", stream.getvalue())

	def test_blocks_are_parted_by_one_blank_line(self):

		# use to check the module owns the blank line above each block

		stream = io.StringIO()
		module_output.space_set(True)
		with module_mock.patch("sys.stderr", new=stream):
			module_output.output_print(["one"], stream, False)
			module_output.summary_print("two", stream, False)
			module_output.detail_print([ITEM_OPTION.format(1, "three")], stream, False)
		self.assertEqual(stream.getvalue(), f"{INDENT}one\n\n{INDENT}two\n\n{INDENT}1. three\n")
		module_output.space_set(True)

class CommandOutputTests(unittest.TestCase):
	def commands_run(self, stdin, arguments=None, server_mock=None, files=None):

		# use to run commands and return the output lines

		with Environment(files) as environment:
			result = ada_run(environment, (arguments or []) + ["-w", environment.directory_workspace], stdin=stdin + "/exit\n", server_mock=server_mock)
			self.assertEqual(result.returncode, 0, result.stderr)
			return result, environment

	def test_context_is_one_item_line(self):

		# use to check /context

		result, _ = self.commands_run("/context\n")
		line = next(line for line in lines_of(result.stdout) if LABEL_CONTEXT in line)
		self.assertRegex(line, r"^" + INDENT + r"Context: ≈ [\d,]+ of [\d,]+ tokens · \d+% used · trimmed at 80% · 0 messages$")
		self.assertNotIn("about", result.stdout)

	def test_model_lists_the_installed_models(self):

		# use to check /model

		server_mock = MockOllama([], models=["foo:1", "qwen3.6:35b-a3b-coding"])
		result, _ = self.commands_run("/model\n", server_mock=server_mock)
		server_mock.close()
		lines = lines_of(result.stdout)
		self.assertIn(INDENT + items_join(LABEL_MODEL, ["qwen3.6:35b-a3b-coding"]), lines)
		self.assertIn(INDENT + items_join(LABEL_INSTALLED, ["foo:1", "qwen3.6:35b-a3b-coding"]), lines)

	def test_sessions_name_the_count_and_one_line_each(self):

		# use to check /sessions

		result, environment = self.commands_run("/sessions\n")
		self.assertIn(INDENT + items_join(LABEL_SESSIONS, [ITEM_SESSIONS_NONE.format("directory")]), lines_of(result.stdout))
		server_mock = MockOllama([chunks_text("hello", count_prompt=500, count_generated=3)])
		with Environment() as environment:
			result = ada_run(environment, ["-w", environment.directory_workspace], stdin="hi there\n/sessions\n/exit\n", server_mock=server_mock)
		server_mock.close()
		lines = lines_of(result.stdout)
		self.assertIn(INDENT + items_join(LABEL_SESSIONS, [ITEM_SESSIONS_COUNT.format(1, "directory")]), lines)
		line_session = lines[lines.index(INDENT + items_join(LABEL_SESSIONS, [ITEM_SESSIONS_COUNT.format(1, "directory")])) + 1]
		self.assertRegex(line_session, r"^" + INDENT + r"\S+: \d+ messages? · \d{4}-\d\d-\d\d \d\d:\d\d · hi there$")

	def test_memory_names_the_state_and_the_topics(self):

		# use to check /memory

		result, _ = self.commands_run("/memory\n")
		lines = lines_of(result.stdout)
		line_memory = next(line for line in lines if line.startswith(INDENT + LABEL_MEMORY))
		self.assertRegex(line_memory, r"^" + INDENT + r"Memory: on · /")
		self.assertIn(INDENT + items_join(LABEL_TOPICS, [ITEM_TOPICS_NONE, ITEM_TOPICS_HINT]), lines)

	def test_configuration_is_item_lines(self):

		# use to check /configuration

		result, environment = self.commands_run("/configuration\n")
		lines = lines_of(result.stdout)
		self.assertIn(INDENT + items_join(LABEL_SETTINGS_FOLDER, [environment.directory_configuration]), lines)
		self.assertIn(INDENT + items_join(LABEL_DATA_FOLDER, [environment.directory_data]), lines)
		self.assertTrue(any(line.startswith(INDENT + LABEL_INSTRUCTIONS + " built-in") for line in lines))
		line_settings = next(line for line in lines if line.startswith(INDENT + LABEL_SETTINGS))
		self.assertIn("model qwen3.6:35b-a3b-coding · ", line_settings)
		self.assertIn("roots " + environment.directory_root, line_settings)
		self.assertNotIn('"model"', result.stdout)

	def test_statistics_are_item_lines(self):

		# use to check /statistics

		server_mock = MockOllama([chunks_text("hello", count_prompt=500, count_generated=3)])
		result, _ = self.commands_run("hi\n/statistics\n", server_mock=server_mock)
		server_mock.close()
		lines = [line.strip() for line in lines_of(result.stdout)]
		for label in (LABEL_STATISTICS_LAST, LABEL_STATISTICS_SESSION, LABEL_STATISTICS_TIMES, LABEL_STATISTICS_RATES, LABEL_STATISTICS_TRIMMING):
			self.assertTrue(any(line.startswith(label) for line in lines), label)
		line_session = next(line for line in lines if line.startswith(LABEL_STATISTICS_SESSION))
		self.assertIn("1 pass · 0 tool calls · 500 tokens sent", line_session)
		self.assertIn("seconds", next(line for line in lines if line.startswith(LABEL_STATISTICS_TIMES)))
		self.assertNotIn("Inference passes", result.stdout)

	def test_help_is_indented(self):

		# use to check /help keeps its columns

		result, _ = self.commands_run("/help\n")
		lines = [line for line in lines_of(result.stdout) if "/resume [id]" in line]
		self.assertEqual(len(lines), 1)
		self.assertTrue(lines[0].startswith(INDENT + "/resume [id]   "))
