import importlib, os, unittest
from helpers import *  # noqa
from ada_agent import tools as module_tools
from ada_agent import tools_shared
from ada_agent.messages import ERROR_RUN_ARGUMENTS, ERROR_RUN_UNKNOWN

# schema order the prompt cache depends on

NAMES_ORDER = ["project", "plan", "ask", "task", "list", "glob", "grep", "symbol", "read", "edit", "write", "trash", "git", "shell", "job", "verify", "diagnostics",
			   "image", "fetch", "search", "memory"]

# tools that change files or run commands

NAMES_CHANGING = {"edit", "write", "trash", "shell", "job", "verify", "memory", "task", "ask", "plan"}

# package directory of the tool modules

DIRECTORY_PACKAGE = os.path.dirname(module_tools.__file__)

class ToolModuleTests(unittest.TestCase):

	def test_every_tool_has_its_own_module(self):

		# use to check each tool lives in tool_<name>.py with a name, schema and runner

		for name in module_tools.TOOL_NAMES:
			module = importlib.import_module(f"ada_agent.tool_{name}")
			self.assertEqual(module.NAME, name)
			self.assertEqual(module.SCHEMA["function"]["name"], name)
			self.assertTrue(callable(module.call_run), name)
			self.assertIs(module_tools.MODULES_BY_NAME[name], module)

	def test_every_module_file_is_registered(self):

		# use to check no tool module sits outside the registry

		names_file = sorted(name_entry[len("tool_"):-len(".py")] for name_entry in os.listdir(DIRECTORY_PACKAGE) if name_entry.startswith("tool_") and name_entry.endswith(".py"))
		self.assertEqual(names_file, sorted(module_tools.TOOL_NAMES))

	def test_schema_order_is_stable(self):

		# use to check the schema order stays fixed for the prompt cache

		self.assertEqual(module_tools.TOOL_NAMES, NAMES_ORDER)
		self.assertEqual([tool["function"]["name"] for tool in module_tools.TOOLS], NAMES_ORDER)

	def test_helper_tools_only_read(self):

		# use to check the helper gets only reading tools

		self.assertLessEqual(module_tools.TOOLS_HELPER, set(module_tools.TOOL_NAMES))
		self.assertFalse(module_tools.TOOLS_HELPER & NAMES_CHANGING)

	def test_handlers_cover_every_tool(self):

		# use to check each tool has a bound handler and bad calls are refused

		with Environment() as environment:
			self.assertEqual(sorted(environment.tools.handlers), sorted(module_tools.TOOL_NAMES))
			self.assertEqual(environment.tools.tool_run("bogus", {}), ERROR_RUN_UNKNOWN.format("bogus"))
			self.assertEqual(environment.tools.tool_run("read", "nope"), ERROR_RUN_ARGUMENTS)

	def test_handler_override_is_used(self):

		# use to check a replaced handler runs in place of the module

		with Environment() as environment:
			environment.tools.handlers["verify"] = lambda arguments: "PASS replaced"
			self.assertEqual(environment.tools.tool_run("verify", {}), "PASS replaced")

	def test_preflight_never_raises_and_names_the_tool(self):

		# use to check every preflight survives empty arguments and its summary starts with the tool name

		with Environment() as environment:
			for name in module_tools.TOOL_NAMES:
				result_preflight = environment.tools.call_preflight(name, {})
				self.assertTrue(result_preflight["summary"].startswith(name), (name, result_preflight["summary"]))
				self.assertEqual(result_preflight["policy_tool"], name)

	def test_availability_follows_configuration(self):

		# use to check turned off features hide their tools

		with Environment(configuration_override={"memory": False, "web": False, "vision_model": ""}) as environment:
			names = {tool["function"]["name"] for tool in environment.tools.definitions_available()}
			self.assertFalse(names & {"memory", "fetch", "search", "image"})
			self.assertLessEqual({"read", "edit", "shell", "git"}, names)
		with Environment(configuration_override={"web": True, "vision_model": "vision"}) as environment:
			names = {tool["function"]["name"] for tool in environment.tools.definitions_available()}
			self.assertLessEqual({"fetch", "search", "image"}, names)

class ToolSharedTests(unittest.TestCase):

	def test_integer_and_boolean_parsing(self):

		# use to check bounded integers and loose booleans

		self.assertEqual(tools_shared.integer_clamp("7", 1, 1, 5), 5)
		self.assertEqual(tools_shared.integer_clamp(None, 3, 1, 5), 3)
		self.assertEqual(tools_shared.integer_clamp(-4, 3, 1, 5), 1)
		self.assertTrue(tools_shared.boolean_parse("TRUE"))
		self.assertFalse(tools_shared.boolean_parse("yes"))

	def test_sizes_and_line_counts(self):

		# use to check size text, removal checks and diff counts

		self.assertEqual(tools_shared.size_format(512), "512B")
		self.assertEqual(tools_shared.size_format(2048), "2.0K")
		self.assertTrue(tools_shared.removal_large(["line"] * 25, []))
		self.assertTrue(tools_shared.removal_large(["line"] * 10, ["line"] * 4))
		self.assertFalse(tools_shared.removal_large(["line"] * 10, ["line"] * 6))
		diff, diff_full = tools_shared.diff_build(["a", "b"], ["a", "c", "d"])
		self.assertEqual(tools_shared.lines_count(diff_full), (2, 1))
		self.assertEqual(diff, diff_full)

	def test_root_shorten_keeps_the_root_itself(self):

		# use to check paths inside the root shorten and the root stays whole

		self.assertEqual(tools_shared.root_shorten("/work/source/a.py and /work", "/work"), "source/a.py and /work")

if __name__ == "__main__":
	unittest.main()
