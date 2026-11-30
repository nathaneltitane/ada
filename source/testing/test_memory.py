import os, unittest
from unittest import mock as module_mock
from helpers import *  # noqa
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

		# use to check a save keeps file and index together

		self.assertEqual(topic_save(self.directory), "saved new topic code")
		header, body = module_memory.topic_parse(module_memory.topic_read(self.directory, "code"))
		self.assertEqual((header["name"], header["kind"], body), ("code", "feedback", "Use full words."))
		index, _ = module_memory.index_read(self.directory, 0)
		self.assertIn("touches.\n\n- [code](code.md): Python naming and comments", index)

	def test_update_rewrites_line_in_place(self):

		# use to check an update keeps one line in its place

		topic_save(self.directory)
		topic_save(self.directory, "bash", "Bash script structure")
		self.assertEqual(topic_save(self.directory, description="Naming rules"), "updated topic code")
		index, _ = module_memory.index_read(self.directory, 0)
		lines = [line for line in index.splitlines() if line.startswith("- ")]
		self.assertEqual(lines, ["- [code](code.md): Naming rules", "- [bash](bash.md): Bash script structure"])

	def test_hand_written_index_lines_stay(self):

		# use to check other index lines survive a save

		os.makedirs(self.directory)
		with open(os.path.join(self.directory, "MEMORY.md"), "w") as handle:
			handle.write("# Mine\n\n- [notes](notes.md): my own wording\n")
		topic_save(self.directory)
		index, _ = module_memory.index_read(self.directory, 0)
		self.assertTrue(index.startswith("# Mine"))
		self.assertIn("- [notes](notes.md): my own wording", index)

	def test_bad_input_refused(self):

		# use to check names, kinds and content are checked

		for name in ("Code", "../x", "", "a b", "x" * 70):
			with self.assertRaises(module_memory.MemoryError_):
				module_memory.topic_save(self.directory, name, "d", "feedback", "body")
		with self.assertRaises(module_memory.MemoryError_):
			module_memory.topic_save(self.directory, "code", "d", "rule", "body")
		with self.assertRaises(module_memory.MemoryError_):
			module_memory.topic_save(self.directory, "code", "", "feedback", "body")
		with self.assertRaises(module_memory.MemoryError_):
			module_memory.topic_save(self.directory, "code", "d", "feedback", " ")
		with self.assertRaises(module_memory.MemoryError_):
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
		index, cut = module_memory.index_read(self.directory, 300)
		self.assertTrue(cut)
		self.assertLessEqual(len(index), 300)
		self.assertTrue(index.splitlines()[-1].endswith(tuple("0123456789")))

	def test_topics_match_request_words(self):

		# use to check topic hints

		module_memory.topic_save(self.directory, "bash", "Bash scripts: usage block, quoting", "feedback", "x", "shell script")
		module_memory.topic_save(self.directory, "naming", "Identifiers in full words", "feedback", "x")
		self.assertEqual(module_memory.topics_match(self.directory, "fix the usage text in this script"), ["bash"])
		self.assertEqual(module_memory.topics_match(self.directory, "rename identifiers"), ["naming"])
		self.assertEqual(module_memory.topics_match(self.directory, "hello there"), [])
		self.assertIn("bash", module_memory.hint_build(self.directory, "write a bash script"))
		self.assertEqual(module_memory.hint_build(self.directory, "what is the weather"), "")

class InstructionsTests(unittest.TestCase):
	def test_order_and_limits(self):

		# use to check rules, index, project file and workspace order

		with Environment(files={"AGENTS.md": "Use tabs.\n" * 100}) as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			topic_save(directory)
			configuration = {**environment.configuration, "project_file_characters": 50}
			text, sources = module_memory.instructions_build("RULES", configuration, directory, environment.directory_workspace)
			positions = [text.index(part) for part in ("RULES", "Memory index:", "(code.md)", "Project instructions from the user's AGENTS.md", "Workspace: ")]
			self.assertEqual(positions, sorted(positions))
			self.assertIn("[cut at the project_file_characters limit]", text)
			self.assertEqual(len(sources), 2)
			self.assertTrue(text.endswith(f"Workspace: {environment.directory_workspace}"))

	def test_switches_turn_parts_off(self):

		# use to check memory and project file can be turned off

		with Environment(files={"AGENTS.md": "Use tabs."}) as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			configuration = {**environment.configuration, "memory": False, "project_file": ""}
			text, sources = module_memory.instructions_build("RULES", configuration, directory, environment.directory_workspace)
			self.assertEqual(text, f"RULES\n\nWorkspace: {environment.directory_workspace}")
			self.assertEqual(sources, [])

	def test_project_file_link_not_followed(self):

		# use to check a linked project file is skipped

		with Environment(files={"real.md": "secret"}) as environment:
			os.symlink(environment.path_join("real.md"), environment.path_join("AGENTS.md"))
			text, path, _ = module_memory.project_file_read(environment.directory_workspace, "AGENTS.md", 0)
			self.assertEqual((text, path), ("", ""))

class MemoryToolTests(unittest.TestCase):
	def test_tool_save_asks_and_read_allowed(self):

		# use to check the memory tool through the agent

		with Environment() as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			tools = Tools(environment.workspace, environment.configuration, environment.datadir, directory)
			arguments_save = {"operation": "save", "name": "code", "description": "Naming", "kind": "feedback", "content": "Full words."}
			mock = MockOllama([chunks_call(("memory", arguments_save)), chunks_call(("memory", {"operation": "read", "name": "code"})), chunks_text("ok")])
			environment.configuration["host"] = mock.url
			interface = StubInterface(answers=["yes"])
			agent = Agent(environment.configuration, tools, environment.policy, interface, "SYSTEM")
			result = agent.turn_run("remember the naming rule")
			mock.close()
			self.assertEqual(result["stop"], "done")
			self.assertEqual(len(interface.asked), 1)
			self.assertIn("memory save code", interface.asked[0][0])
			tool_results = [message["content"] for message in agent.messages if message["role"] == "tool"]
			self.assertEqual(tool_results[0], "saved new topic code")
			self.assertIn("Full words.", tool_results[1])

	def test_hint_on_request_not_instructions(self):

		# use to check hints keep the instructions unchanged

		with Environment() as environment:
			directory = os.path.join(environment.directory_configuration, "memory")
			topic_save(directory, "bash", "Bash scripts and usage blocks")
			tools = Tools(environment.workspace, environment.configuration, environment.datadir, directory)
			mock = MockOllama([chunks_text("ok")])
			environment.configuration["host"] = mock.url
			agent = Agent(environment.configuration, tools, environment.policy, StubInterface(), "SYSTEM")
			agent.turn_run("tidy the bash usage block")
			mock.close()
			sent = mock.requests[0]["messages"]
			self.assertEqual(sent[0]["content"], "SYSTEM")
			self.assertIn("Memory topics that may apply: bash", sent[1]["content"])

	def test_memory_off_hides_tool(self):

		# use to check the tool is left out when memory is off

		with Environment(configuration_override={"memory": False}) as environment:
			tools = Tools(environment.workspace, environment.configuration, environment.datadir, "/nonexistent")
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
