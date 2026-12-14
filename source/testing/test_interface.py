import io, os, stat, sys, tempfile, unittest
from unittest import mock as module_mock
from helpers import *  # noqa
from test_command_line import ada_run
from ada_agent import ollama as module_ollama
from ada_agent.terminal import Terminal
from ada_agent.render import MarkdownRender, STYLE_HEADING, STYLE_KEYWORD, STYLE_STRING, STYLE_COMMENT, GLYPH_BULLET

def line_render(render, line):

	# use to render one line word by word

	list_parts = []
	for index, word in enumerate(line.split(" ")):
		list_parts.append(render.word_render(word, index == 0)[0])
	render.line_end()
	return " ".join(list_parts)

class RenderTests(unittest.TestCase):
	def test_heading_marker_hidden_and_styled(self):

		# use to check headings lose their marker

		render = MarkdownRender()
		text, width = render.word_render("##", True)
		self.assertEqual((text, width), ("", 0))
		self.assertTrue(render.is_spaces_dropped)
		self.assertIn(f"\033[{STYLE_HEADING}mTitle", render.word_render("Title", False)[0])

	def test_bullet_bold_and_code(self):

		# use to check inline styling and widths

		render = MarkdownRender()
		self.assertIn(GLYPH_BULLET, render.word_render("-", True)[0])
		text, width = render.word_render("**bold**", False)
		self.assertEqual(text, "\033[1mbold\033[0m")
		self.assertEqual(width, 4)
		text, width = render.word_render("`x`", False)
		self.assertNotIn("`", text)
		self.assertEqual(width, 1)

	def test_stray_markers_end_with_the_line(self):

		# use to check bold never leaks

		render = MarkdownRender()
		line_render(render, "a **open")
		self.assertEqual(render.word_render("plain", True)[0], "plain")

	def test_code_block_highlighting(self):

		# use to check keywords strings comments

		render = MarkdownRender()
		line_render(render, "```python")
		self.assertTrue(render.is_fenced)
		text = line_render(render, "return 'x' # note")
		self.assertIn(f"\033[{STYLE_KEYWORD}mreturn", text)
		self.assertIn(f"\033[{STYLE_STRING}m'x'", text.replace("\033[0m\033[" + STYLE_STRING + "m", ""))
		self.assertIn(f"\033[{STYLE_COMMENT}m#", text)

		# heading marks inside code stay

		self.assertIn("#", line_render(render, "# plain comment"))
		line_render(render, "```")
		self.assertFalse(render.is_fenced)

	def test_plain_output_unchanged_without_color(self):

		# use to check color off keeps the text

		terminal = Terminal({"color": "never", "verbosity": 1})
		terminal.is_indented = False
		output = io.StringIO()
		with module_mock.patch("sys.stdout", new=output):
			terminal.stream("# Title\n- **item**\n")
			terminal.stream_end()
		self.assertIn("# Title\n", output.getvalue())
		self.assertIn("- **item**", output.getvalue())

	def test_terminal_renders_with_color(self):

		# use to check streamed markdown is styled

		terminal = Terminal({"color": "always", "verbosity": 1})

		# forced color styles piped output

		self.assertTrue(terminal.is_indented)
		output = io.StringIO()
		with module_mock.patch("sys.stdout", new=output):
			terminal.stream("# Title\nsome **bold** text\n")
			terminal.stream_end()
		text = output.getvalue()
		self.assertNotIn("# ", text)
		self.assertNotIn("**", text)
		self.assertIn("\033[1mbold", text)

class ApprovalTests(unittest.TestCase):
	def approval_run(self, answers, details, editor=None):

		# use to answer an approval with scripted input

		terminal = Terminal({"color": "never", "verbosity": 1}, interactive=True)
		output = io.StringIO()
		variables = {"VISUAL": editor or "", "EDITOR": ""}
		with module_mock.patch("sys.stdout", new=output), module_mock.patch("sys.stderr", new=output), module_mock.patch("builtins.input", side_effect=answers) as input_mock, module_mock.patch.dict(os.environ, variables):
			answer = terminal.approval_ask("edit note.txt", "file change", "+short", details)
		return answer, output.getvalue(), [call.args[0] for call in input_mock.call_args_list]

	def test_full_diff_then_yes(self):

		# use to check the full diff is offered

		lines_full = [f"+line {index}" for index in range(50)]
		answer, output, prompts = self.approval_run(["d", "y"], {"diff_full": "\n".join(lines_full)})
		self.assertEqual(answer, "yes")
		self.assertIn("[d]iff in full", prompts[0])
		self.assertIn("+line 49", output)
		self.assertEqual(len(prompts), 2)

	def test_no_full_diff_choice_when_all_shown(self):

		# use to check the choice only when useful

		answer, output, prompts = self.approval_run(["d", "n"], {"diff_full": "+short"})
		self.assertEqual(answer, "no")
		self.assertNotIn("[d]iff", prompts[0])
		self.assertNotIn("[e]dit", prompts[0])

	def test_edit_first_returns_the_new_text(self):

		# use to check the editor changes the proposal

		with Environment() as environment, tempfile.TemporaryDirectory() as directory_editor:
			path_editor = os.path.join(directory_editor, "editor")
			with open(path_editor, "w") as handle:
				handle.write("#!/bin/sh\nprintf 'mine\\n' >> \"$1\"\n")
			os.chmod(path_editor, stat.S_IRWXU)
			details = {"content": "one\n", "path": "note.txt"}
			answer, output, prompts = self.approval_run(["e"], details, path_editor)
			self.assertIn("[e]dit first", prompts[0])
			self.assertEqual(answer, "edited")
			self.assertEqual(details["content_edited"], "one\nmine\n")

	def test_unchanged_edit_is_yes(self):

		# use to check a saved but untouched draft

		with Environment(), tempfile.TemporaryDirectory() as directory_editor:
			path_editor = os.path.join(directory_editor, "editor")
			with open(path_editor, "w") as handle:
				handle.write("#!/bin/sh\nexit 0\n")
			os.chmod(path_editor, stat.S_IRWXU)
			answer, output, prompts = self.approval_run(["e"], {"content": "one\n", "path": "note.txt"}, path_editor)
			self.assertEqual(answer, "yes")

	def test_failed_editor_asks_again(self):

		# use to check a failing editor never applies

		with Environment(), tempfile.TemporaryDirectory() as directory_editor:
			path_editor = os.path.join(directory_editor, "editor")
			with open(path_editor, "w") as handle:
				handle.write("#!/bin/sh\nexit 3\n")
			os.chmod(path_editor, stat.S_IRWXU)
			answer, output, prompts = self.approval_run(["e", "n"], {"content": "one\n", "path": "note.txt"}, path_editor)
			self.assertEqual(answer, "no")
			self.assertIn("Edit dropped: the editor ended with code 3", output)
			self.assertEqual(len(prompts), 2)

class EditedContentTests(unittest.TestCase):
	def test_edit_writes_the_user_version(self):

		# use to check the user's version is written

		with Environment({"note.txt": "one\n"}) as environment:
			arguments = {"path": "note.txt", "old": "one", "new": "two"}
			environment.tools.tool_run("read", {"path": "note.txt"})
			preflight = environment.tools.call_preflight("edit", arguments)
			self.assertEqual(preflight["content"], "two\n")
			environment.tools.content_edited_set(arguments, "three\n")
			output = environment.tools.tool_run("edit", arguments)
			self.assertEqual(file_read(environment.path_join("note.txt")), "three\n")
			self.assertIn("the user changed your proposal", output)
			self.assertIn("+three", output)

	def test_write_creates_the_user_version(self):

		# use to check a new file takes the edit

		with Environment() as environment:
			arguments = {"path": "new.txt", "content": "draft\n"}
			preflight = environment.tools.call_preflight("write", arguments)
			self.assertEqual(preflight["content"], "draft\n")
			environment.tools.content_edited_set(arguments, "final\n")
			output = environment.tools.tool_run("write", arguments)
			self.assertEqual(file_read(environment.path_join("new.txt")), "final\n")
			self.assertIn("the user changed your proposal", output)

	def test_edit_for_another_call_is_ignored(self):

		# use to check edits stay with their call

		with Environment({"note.txt": "one\n"}) as environment:
			environment.tools.content_edited_set({"path": "other.txt", "content": "x"}, "y\n")
			environment.tools.tool_run("write", {"path": "new.txt", "content": "draft\n"})
			self.assertEqual(file_read(environment.path_join("new.txt")), "draft\n")

	def test_full_diff_and_counts_past_the_cut(self):

		# use to check long changes count fully

		text_before = "".join(f"line {index}\n" for index in range(60))
		with Environment({"long.txt": text_before}) as environment:
			environment.tools.tool_run("read", {"path": "long.txt"})
			arguments = {"path": "long.txt", "content": "".join(f"new {index}\n" for index in range(60))}
			preflight = environment.tools.call_preflight("write", arguments)
			self.assertGreater(len(preflight["diff_full"].splitlines()), len(preflight["diff"].splitlines()))
			output = environment.tools.tool_run("write", arguments)
			self.assertIn("+60 -60", output)

class ModelCheckTests(unittest.TestCase):
	def test_models_list_and_find(self):

		# use to check names match with latest

		server_mock = MockOllama([], models=["qwen3:4b", "ada:latest"])
		try:
			names = module_ollama.models_list({"host": server_mock.url})
		finally:
			server_mock.close()
		self.assertEqual(names, ["ada:latest", "qwen3:4b"])
		self.assertEqual(module_ollama.model_find("ada", names), "ada:latest")
		self.assertEqual(module_ollama.model_find("qwen3:4b", names), "qwen3:4b")
		self.assertIsNone(module_ollama.model_find("qwen3", names))

	def test_unreachable_gives_none(self):

		# use to check no answer is not an empty list

		self.assertIsNone(module_ollama.models_list({"host": "http://127.0.0.1:1"}))

	def test_missing_model_refused_at_start(self):

		# use to check --model is checked

		server_mock = MockOllama([], models=["ada:latest"])
		try:
			with Environment() as environment:
				result = ada_run(environment, ["-w", environment.directory_workspace, "--model", "missing:1b", "-p", "hi"], server_mock=server_mock)
		finally:
			server_mock.close()
		self.assertEqual(result.returncode, 2)
		self.assertIn("Model not found: missing:1b, installed are ada:latest. Install it with 'ollama pull missing:1b', then try again.", result.stderr)
		self.assertEqual(server_mock.requests, [])

if __name__ == "__main__":
	unittest.main()
