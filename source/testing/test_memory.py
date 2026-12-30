import os, unittest
from unittest import mock as module_mock
from helpers import *  # noqa
from ada_agent.messages import PROMPT_RESULTS_SHOWN
from ada_agent import memory as module_memory
from ada_agent.agent import Agent
from ada_agent.tools import Tools

def topic_save(directory, name="code", description="Python naming and comments", body="Use full words."):

	# use to save a test topic

	return module_memory.topic_save(directory, name, description, "feedback", body)

class MemoryStoreTests(unittest.TestCase):
	def setUp(self):

		# use to make a memory directory

		self.environment = Environment()
		self.directory = os.path.join(self.environment.directory_configuration, "memory")

	def tearDown(self):

		# use to remove the memory directory

		self.environment.__exit__()

	def test_save_writes_topic_and_index_line(self):

		# use to check a save updates both files

		self.assertEqual(topic_save(self.directory), "saved new topic code")
		header, body = module_memory.topic_parse(module_memory.topic_read(self.directory, "code"))
		self.assertEqual((header["name"], header["kind"], body), ("code", "feedback", "Use full words."))
		index, _ = module_memory.index_read(self.directory, 0)
		self.assertIn("touches.\n\n- [code](code.md): Python naming and comments", index)

	def test_update_rewrites_line_in_place(self):

		# use to check an update keeps its line

		topic_save(self.directory)
		topic_save(self.directory, "bash", "Bash script structure")
		self.assertEqual(topic_save(self.directory, description="Naming rules"), "updated topic code")
		index, _ = module_memory.index_read(self.directory, 0)
		lines = [line for line in index.splitlines() if line.startswith("- ")]
		self.assertEqual(lines, ["- [code](code.md): Naming rules", "- [bash](bash.md): Bash script structure"])

	def test_hand_written_index_lines_stay(self):

		# use to check index lines survive a save

		os.makedirs(self.directory)
		with open(os.path.join(self.directory, "MEMORY.md"), "w") as handle:
			handle.write("# Mine\n\n- [notes](notes.md): my own wording\n")
		topic_save(self.directory)
		index, _ = module_memory.index_read(self.directory, 0)
		self.assertTrue(index.startswith("# Mine"))
		self.assertIn("- [notes](notes.md): my own wording", index)

	def test_invalid_input_refused(self):

		# use to check invalid input is refused

		for name in ("Code", "../outside", "", "a b", "x" * 70):
			with self.assertRaises(module_memory.MemoryTopicError):
				module_memory.topic_save(self.directory, name, "description", "feedback", "body")
		with self.assertRaises(module_memory.MemoryTopicError):
			module_memory.topic_save(self.directory, "code", "description", "rule", "body")
		with self.assertRaises(module_memory.MemoryTopicError):
			module_memory.topic_save(self.directory, "code", "", "feedback", "body")
		with self.assertRaises(module_memory.MemoryTopicError):
			module_memory.topic_save(self.directory, "code", "description", "feedback", " ")
		with self.assertRaises(module_memory.MemoryTopicError):
			module_memory.topic_read(self.directory, "missing")

	def test_forget_trashes_and_drops_line(self):

		# use to check forget goes through the trash

		topic_save(self.directory)
		calls = []

		def trash_run(argv, **options):

			# use to stand in for gio trash

			calls.append(argv)
			return module_mock.Mock(returncode=0, stdout="", stderr="")

		with module_mock.patch.object(module_memory.subprocess, "run", trash_run):
			self.assertEqual(module_memory.topic_forget(self.directory, "code"), "trashed topic code")
		self.assertEqual(calls[0][:3], ["gio", "trash", "--"])
		self.assertTrue(calls[0][3].endswith("/memory/code.md"))
		index, _ = module_memory.index_read(self.directory, 0)
		self.assertNotIn("(code.md)", index)

	def test_index_cut_at_line_end(self):

		# use to check the index limit

		for number in range(30):
			topic_save(self.directory, f"topic-{number}", f"description number {number}")
		index, is_cut = module_memory.index_read(self.directory, 300)
		self.assertTrue(is_cut)
		self.assertLessEqual(len(index), 300)
		self.assertTrue(index.splitlines()[-1].endswith(tuple("0123456789")))

	def test_topics_match_request_words(self):

		# use to check topic hints

		module_memory.topic_save(self.directory, "bash", "Bash scripts: usage block, quoting", "feedback", "body", "shell script")
		module_memory.topic_save(self.directory, "naming", "Identifiers in full words", "feedback", "body")
		self.assertEqual(module_memory.topics_match(self.directory, "fix the usage text in this script"), ["bash"])
		self.assertEqual(module_memory.topics_match(self.directory, "rename identifiers"), ["naming"])
		self.assertEqual(module_memory.topics_match(self.directory, "hello there"), [])
		self.assertIn("bash", module_memory.hint_build(self.directory, "write a bash script"))
		self.assertEqual(module_memory.hint_build(self.directory, "what is the weather"), "")

		# one shared word is conversation, not work (Screenshot-20261201-085427: "test" hinted bash)

		module_memory.topic_save(self.directory, "testing", "Bracketed tests in scripts", "feedback", "body")
		self.assertEqual(module_memory.hint_build(self.directory, "test"), "")
		self.assertEqual(module_memory.hint_build(self.directory, "script"), "")
		self.assertIn("If this message asks for work", module_memory.hint_build(self.directory, "write a bash script"))

class InstructionsTests(unittest.TestCase):
	def test_order_and_limits(self):

		# use to check instruction order and limits

		with Environment(files={"AGENTS.md": "Use tabs.\n" * 100}) as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			topic_save(directory)
			configuration = {**environment.configuration, "project_file_characters": 50}
			text, sources = module_memory.instructions_build("RULES", configuration, directory)
			positions = [text.index(part) for part in ("RULES", "Memory index:", "(code.md)")]
			self.assertEqual(positions, sorted(positions))
			self.assertNotIn("Use tabs.", text)
			self.assertNotIn("Workspace: ", text)
			self.assertEqual(len(sources), 1)
			text_project, sources_project = module_memory.workspace_context_build(environment.directory_workspace, configuration, "Repository map:\nmain.py")
			positions = [text_project.index(part) for part in ("Project instructions from the user's AGENTS.md", "[cut at the project_file_characters limit]", "Repository map:")]
			self.assertEqual(positions, sorted(positions))
			self.assertEqual(sources_project, ["AGENTS.md (cut)", "repository map (23 characters)"])

	def test_switches_turn_parts_off(self):

		# use to check switches turn parts off

		with Environment(files={"AGENTS.md": "Use tabs."}) as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			configuration = {**environment.configuration, "memory": False, "project_file": "", "mode": "lenient"}
			text, sources = module_memory.instructions_build("RULES", configuration, directory)
			self.assertEqual(text, "RULES")
			self.assertEqual(sources, [])

	def test_project_file_link_not_followed(self):

		# use to check a linked project file is skipped

		with Environment(files={"real.md": "secret"}) as environment:
			os.symlink(environment.path_join("real.md"), environment.path_join("AGENTS.md"))
			text, path, _ = module_memory.project_file_read(environment.directory_workspace, "AGENTS.md", 0)
			self.assertEqual((text, path), ("", ""))

	def test_project_file_falls_back_to_claude(self):

		# use to check CLAUDE.md is read when AGENTS.md is missing

		with Environment(files={"CLAUDE.md": "claude rules"}) as environment:
			text, path, _ = module_memory.project_file_read(environment.directory_workspace, "AGENTS.md", 0)
			self.assertEqual((text, os.path.basename(path)), ("claude rules", "CLAUDE.md"))

			# the configured name wins

			with open(environment.path_join("AGENTS.md"), "w") as handle:
				handle.write("agents rules")
			self.assertEqual(module_memory.project_file_read(environment.directory_workspace, "AGENTS.md", 0)[0], "agents rules")

			# empty name turns both off

			self.assertEqual(module_memory.project_file_read(environment.directory_workspace, "", 0)[1], "")

	def test_nested_files_stay_inside(self):

		# use to check nested search stops at the workspace

		with Environment(files={"part/AGENTS.md": "part rules", "part/code.py": ""}) as environment:
			root = environment.directory_workspace
			self.assertEqual([os.path.basename(os.path.dirname(path)) for _, path, _ in module_memory.project_files_nested(root, "part/code.py", "AGENTS.md", 0, set())], ["part"])
			self.assertEqual(module_memory.project_files_nested(root, "../outside.py", "AGENTS.md", 0, set()), [])
			self.assertEqual(module_memory.project_files_nested(root, "part", "", 0, set()), [])

class MemoryToolTests(unittest.TestCase):
	def test_tool_save_asks_and_read_allowed(self):

		# use to check the memory tool through the agent

		with Environment() as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			tools = Tools(environment.workspace, environment.configuration, environment.directory_data, directory)
			arguments_save = {"operation": "save", "name": "code", "description": "Naming", "kind": "feedback", "content": "Full words."}
			server_mock = MockOllama([chunks_call(("memory", arguments_save)), chunks_call(("memory", {"operation": "read", "name": "code"})), chunks_text("ok")])
			environment.configuration["host"] = server_mock.url
			interface = StubInterface(answers=["yes"])
			agent = Agent(environment.configuration, tools, environment.policy, interface, "SYSTEM")
			result = agent.turn_run("remember the naming rule")
			server_mock.close()
			self.assertEqual(result["stop"], "done")
			self.assertEqual(len(interface.asked), 1)
			self.assertIn("memory save code", interface.asked[0][0])
			tool_results = [message["content"] for message in agent.messages if message["role"] == "tool"]
			self.assertEqual(tool_results[0], "saved new topic code")
			self.assertIn("Full words.", tool_results[1])

	def test_mode_leaves_the_instructions_alone(self):

		# use to check conversation rules live in the base prompt, the same in both modes

		text_strict, _ = module_memory.instructions_build("System.", {"mode": "strict"}, None)
		text_lenient, _ = module_memory.instructions_build("System.", {"mode": "lenient"}, None)
		self.assertEqual(text_strict, text_lenient)

	def test_instructions_name_the_directories_of_ada(self):

		# use to check the base instructions give ADA's own directories, so it answers questions about its settings from them

		with Environment() as environment:
			from ada_agent import instructions as module_instructions
			text, _, _ = module_instructions.instructions_load(environment.configuration)
			for directory in (environment.directory_configuration, os.path.join(environment.directory_configuration, "memory"), environment.directory_data):
				self.assertIn(directory, text)

	def test_hint_on_request_not_instructions(self):

		# use to check hints keep the instructions unchanged

		with Environment() as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			topic_save(directory, "bash", "Bash scripts and usage blocks")
			tools = Tools(environment.workspace, environment.configuration, environment.directory_data, directory)
			server_mock = MockOllama([chunks_text("ok")])
			environment.configuration["host"] = server_mock.url
			agent = Agent(environment.configuration, tools, environment.policy, StubInterface(), "SYSTEM")
			agent.turn_run("tidy the bash usage block")
			server_mock.close()
			messages_sent = server_mock.requests[0]["messages"]
			self.assertEqual(messages_sent[0]["content"], "SYSTEM")
			self.assertEqual(messages_sent[1]["content"], f"Workspace: {environment.workspace.root}\n{PROMPT_RESULTS_SHOWN}")
			self.assertIn("Memory topics that may apply: bash", messages_sent[2]["content"])

	def test_memory_off_hides_tool(self):

		# use to check memory off hides the tool

		with Environment(configuration_override={"memory": False}) as environment:
			tools = Tools(environment.workspace, environment.configuration, environment.directory_data, "/nonexistent")
			agent = Agent(environment.configuration, tools, environment.policy, StubInterface(), "SYSTEM")
			self.assertNotIn("memory", [tool["function"]["name"] for tool in agent.definitions])
			self.assertIn("turned off", tools.tool_run("memory", {"operation": "list"}))

	def test_policy_categories(self):

		# use to check memory permissions

		with Environment() as environment:
			decide = environment.policy.action_decide
			self.assertEqual(decide("memory", {"operation": "read"})[0], "allow")
			self.assertEqual(decide("memory", {"operation": "list"})[0], "allow")
			self.assertEqual(decide("memory", {"operation": "save"})[0], "ask")
			self.assertEqual(decide("memory", {"operation": "forget"})[0], "ask")
			self.assertEqual(decide("memory", {"operation": "wipe"})[0], "deny")

if __name__ == "__main__":
	unittest.main()
