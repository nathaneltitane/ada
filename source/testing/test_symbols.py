import os, time, unittest
from unittest import mock

from helpers import Environment
from ada_agent import messages as module_messages
from ada_agent import sandbox as module_sandbox
from ada_agent import symbols as module_symbols
from ada_agent.filesystem import IgnoreRules, glob_match

SOURCE_PYTHON = '''import os

LIMIT_COUNT = 3

class Parser(Base):

	def parse(self, text):

		def helper():
			return 1

		return helper()

async def fetch_all(url, *, timeout=5):
	return url

if True:
	def guarded():
		return 2
'''

SOURCE_CPP = '''#define SW_PI 3.14
namespace sw {
class swModel : public QObject
{
public:
	swModel(int Count);
	int GetCount() const;
	void SetCount(int Count) { mCount = Count; }
};
}

int swModel::GetCount() const
{
	QString Name(tr("x"));
	return Helper(mCount);
}

static void swHelperFree(int Value)
{
	swModel Model(Value);
}
'''

SOURCE_JS = '''export class Viewer {
	render(scene) {
		return scene;
	}
}
export function viewer_open(path) {}
const card_add = (item) => item;
'''

class IgnoreRuleTests(unittest.TestCase):
	def test_negation_anchoring_and_directories(self):

		# use to check gitignore semantics

		rules = IgnoreRules(["*.log", "!keep.log", "/top.txt", "build/", "docs/**/*.tmp", "cache/", "!cache/kept.txt", "data[!0-9].csv", "\\#hash"])
		self.assertTrue(rules.hidden_check("deep/a.log"))
		self.assertFalse(rules.hidden_check("deep/keep.log"))
		self.assertTrue(rules.hidden_check("top.txt"))
		self.assertFalse(rules.hidden_check("sub/top.txt"))
		self.assertTrue(rules.hidden_check("a/build/x.c"))
		self.assertTrue(rules.hidden_check("build", True))
		self.assertFalse(rules.hidden_check("build"))
		self.assertTrue(rules.hidden_check("docs/a/b/c.tmp"))
		self.assertTrue(rules.hidden_check("docs/c.tmp"))

		# an ignored directory cannot be reopened inside

		self.assertTrue(rules.hidden_check("cache/kept.txt"))
		self.assertTrue(rules.hidden_check("dataX.csv"))
		self.assertFalse(rules.hidden_check("data1.csv"))
		self.assertTrue(rules.hidden_check("#hash"))

	def test_nested_gitignore_without_git(self):

		# use to check nested gitignore files

		files = {".gitignore": "*.out\n", "sub/.gitignore": "local.txt\n!kept.out\n", "sub/local.txt": "x", "sub/kept.out": "x", "sub/other.out": "x",
				 "local.txt": "x", "main.py": "x"}
		with Environment(files) as environment:
			names = {path for path, is_hidden in environment.workspace.files_iterate() if not is_hidden}
			self.assertIn("main.py", names)
			self.assertIn("local.txt", names)
			self.assertIn("sub/kept.out", names)
			self.assertNotIn("sub/local.txt", names)
			self.assertNotIn("sub/other.out", names)
			self.assertTrue(environment.workspace.ignore_check("sub/local.txt"))
			self.assertIn("[ignored]", [line for line in environment.tools.tool_run("list", {"path": "sub"}).splitlines() if "local.txt" in line][0])

	def test_ada_patterns_win_over_gitignore(self):

		# use to check settings override gitignore

		with Environment({".gitignore": "!build/\n", "build/out.c": "x", "keep.py": "x"}) as environment:
			self.assertTrue(environment.workspace.ignore_check("build/out.c"))

	def test_glob_keeps_leading_dot(self):

		# use to check dotted directory globs

		self.assertTrue(glob_match(".github/workflows/*.yml", ".github/workflows/ci.yml"))
		self.assertTrue(glob_match("./source/*.py", "source/a.py"))

class MaskCacheTests(unittest.TestCase):
	def test_unchanged_directories_are_not_scanned_again(self):

		# use to check the mask scan cache

		with Environment({"one/two/a.py": "x", "one/.env": "SECRET=1", "three/b.py": "x"}) as environment:
			root = environment.directory_workspace

			# settle the directory times in the past

			time_past = time.time() - 60
			for directory_base, _, _ in os.walk(root):
				os.utime(directory_base, (time_past, time_past))
			files_first, _, _ = module_sandbox.masks_find(root, 1000)
			with mock.patch.object(module_sandbox, "_masks_directory_scan", wraps=module_sandbox._masks_directory_scan) as scan:
				files_second, _, _ = module_sandbox.masks_find(root, 1000)
				self.assertEqual(scan.call_count, 0)
				self.assertEqual(files_first, files_second)

				# a new protected file changes its directory

				with open(os.path.join(root, "three", "id_rsa"), "w") as handle:
					handle.write("key")
				files_third, _, _ = module_sandbox.masks_find(root, 1000)
				self.assertEqual(scan.call_count, 1)
			self.assertEqual(sorted(os.path.basename(path) for path in files_third), [".env", "id_rsa"])

	def test_truncation_still_fails_closed_with_cache(self):

		# use to check cached scans keep the limit

		with Environment({f"directory/file{index_file}": "x" for index_file in range(50)}) as environment:
			self.assertFalse(module_sandbox.masks_find(environment.directory_workspace, 1000)[2])
			self.assertTrue(module_sandbox.masks_find(environment.directory_workspace, 10)[2])

class SymbolIndexTests(unittest.TestCase):
	def test_python_symbols(self):

		# use to check the python parser index

		symbols = module_symbols.file_symbols(SOURCE_PYTHON, "python")
		found = {(symbol[0], symbol[1], symbol[4]) for symbol in symbols}
		self.assertIn(("LIMIT_COUNT", "constant", ""), found)
		self.assertIn(("Parser", "class", ""), found)
		self.assertIn(("parse", "method", "Parser"), found)
		self.assertIn(("helper", "function", "Parser.parse"), found)
		self.assertIn(("fetch_all", "function", ""), found)
		self.assertIn(("guarded", "function", ""), found)
		signature = [symbol[5] for symbol in symbols if symbol[0] == "fetch_all"][0]
		self.assertEqual(signature, "async def fetch_all(url, *, timeout=5)")

		# broken files still give names

		self.assertEqual([symbol[0] for symbol in module_symbols.file_symbols("def broken(:\n\tpass\nclass Kept:\n", "python")], ["broken", "Kept"])

	def test_cpp_symbols_skip_bodies(self):

		# use to check c++ scope tracking

		symbols = module_symbols.file_symbols(SOURCE_CPP, "c")
		found = {(symbol[0], symbol[1], symbol[4]) for symbol in symbols}
		self.assertIn(("SW_PI", "macro", ""), found)
		self.assertIn(("sw", "namespace", ""), found)
		self.assertIn(("swModel", "class", "sw"), found)
		self.assertIn(("GetCount", "method", "swModel"), found)
		self.assertIn(("SetCount", "method", "swModel"), found)
		self.assertIn(("swHelperFree", "function", ""), found)

		# statements inside bodies are not definitions

		names = [symbol[0] for symbol in symbols]
		self.assertNotIn("Name", names)
		self.assertNotIn("Model", names)
		self.assertNotIn("Helper", names)

		# closed bodies give end lines

		spans = {(symbol[0], symbol[2]): symbol[3] for symbol in symbols}
		self.assertEqual(spans[("swModel", 3)], 9)
		self.assertEqual(spans[("GetCount", 12)], 16)
		self.assertEqual(module_symbols._enclosing_mark(symbols, 20), "  [in swHelperFree]")
		self.assertEqual(module_symbols._enclosing_mark(symbols, 15), "  [in swModel.GetCount]")

	def test_javascript_symbols(self):

		# use to check pattern languages

		names = {symbol[0]: symbol[1] for symbol in module_symbols.file_symbols(SOURCE_JS, "javascript")}
		self.assertEqual(names, {"Viewer": "class", "render": "method", "viewer_open": "function", "card_add": "function"})

	def test_tool_definition_references_outline_map(self):

		# use to check the symbol tool

		files = {
			"source/parser.py": SOURCE_PYTHON,
			"source/main.py": "from parser import Parser\n\ndef main():\n\treturn Parser().parse('x')\n",
			"source/other.py": "from parser import Parser\nPARSER = Parser()\n",
			"source/lonely.py": "def lonely_function():\n\treturn 0\n",
			"build/generated.py": "class Parser:\n\tpass\n",
		}
		with Environment(files) as environment:
			tools = environment.tools
			text = tools.tool_run("symbol", {"operation": "definition", "name": "Parser.parse"})
			self.assertIn("source/parser.py:7: method def parse(self, text)", text)
			self.assertNotIn("build/", tools.tool_run("symbol", {"operation": "definition", "name": "Parser"}))
			self.assertIn("similar names: PARSER, Parser, parse", tools.tool_run("symbol", {"operation": "definition", "name": "pars"}))
			text = tools.tool_run("symbol", {"operation": "references", "name": "Parser"})
			self.assertIn("source/parser.py:5: class Parser(Base):  [definition]", text)
			self.assertIn("source/main.py:4: return Parser().parse('x')  [in main]", text)
			self.assertIn("source/other.py:2:", text)
			text = tools.tool_run("symbol", {"operation": "outline", "path": "source/parser.py"})
			self.assertIn("5-12 class class Parser(Base)", text)
			self.assertIn("\t7-12 method def parse(self, text)", text)
			self.assertIn("\t\t9-10 function def helper()", text)
			self.assertIn("error", tools.tool_run("symbol", {"operation": "outline", "path": "source"}))
			self.assertIn("error: name required", tools.tool_run("symbol", {"operation": "references"}))

			# the most used file leads the map

			lines_map = tools.tool_run("symbol", {"operation": "map"}).splitlines()
			self.assertTrue(lines_map[0].startswith("source/parser.py: class Parser"), lines_map)
			self.assertEqual(tools.call_preflight("symbol", {"operation": "map"})["summary"], "symbol map ")

	def test_grep_points_name_searches_at_symbol(self):

		# use to check the grep hint

		with Environment({"source/parser.py": SOURCE_PYTHON, "notes.txt": "Parser notes\n"}) as environment:
			tools = environment.tools
			self.assertIn("symbol references Parser gives every use", tools.tool_run("grep", {"pattern": "\\bParser\\b"}))
			self.assertIn("symbol definition parse gives the exact definition", tools.tool_run("grep", {"pattern": "^\\s*def parse"}))

			# text searches and plain files get none

			self.assertNotIn("symbol", tools.tool_run("grep", {"pattern": "return|import"}))
			self.assertNotIn("symbol", tools.tool_run("grep", {"pattern": "Parser", "path": "notes.txt"}))
			self.assertNotIn("symbol", tools.tool_run("grep", {"pattern": "Parser", "mode": "files"}))

		# the instructions name the tool

		from ada_agent import configuration as module_configuration
		self.assertIn("with symbol before grep", module_messages.PROMPT_SYSTEM_BUILTIN)

	def test_cache_reuse_and_refresh(self):

		# use to check the saved index

		with Environment({"a.py": "def first():\n\tpass\n"}) as environment:
			index = module_symbols.SymbolIndex(environment.workspace, environment.directory_data)
			index.refresh()
			self.assertTrue(os.path.isfile(index.path_cache))

			# a fresh index reads the cache without parsing

			index_second = module_symbols.SymbolIndex(environment.workspace, environment.directory_data)
			with mock.patch.object(module_symbols, "file_symbols", wraps=module_symbols.file_symbols) as parse:
				index_second.refresh()
				self.assertEqual(parse.call_count, 0)

				# a changed file is parsed again

				with open(environment.path_join("a.py"), "w") as handle:
					handle.write("def second():\n\tpass\n")
				os.utime(environment.path_join("a.py"), ns=(time.time_ns(), time.time_ns() + 5_000_000))
				index_second.refresh()
				self.assertEqual(parse.call_count, 1)
			self.assertEqual([symbol[0] for symbol in index_second.files["a.py"][2]], ["second"])

			# removed files leave the index

			os.remove(environment.path_join("a.py"))
			index_second.refresh()
			self.assertEqual(index_second.files, {})

	def test_links_and_protected_files_skipped(self):

		# use to check unsafe files stay out

		with Environment({"real.py": "def real():\n\tpass\n", ".env.py": "def secret():\n\tpass\n"}) as environment:
			path_outside = os.path.join(environment.directory_root, "outside.py")
			with open(path_outside, "w") as handle:
				handle.write("def outside():\n\tpass\n")
			os.symlink(path_outside, environment.path_join("linked.py"))
			index = module_symbols.SymbolIndex(environment.workspace, None)
			index.refresh()
			self.assertEqual(sorted(index.files), ["real.py"])

	def test_map_in_project_context_not_instructions(self):

		# use to check the map joins the project context of the first workspace call, never the base instructions

		with Environment({"tool.py": "class Engine:\n\tdef run(self):\n\t\tpass\n", "use.py": "from tool import Engine\nEngine().run()\n"}, configuration_override={"mode": "lenient"}) as environment:
			from ada_agent import instructions as module_instructions
			text_base, _, _ = module_instructions.instructions_load(environment.configuration)
			self.assertNotIn("Repository map", text_base)
			text, sources = module_instructions.workspace_context_load(environment.configuration, environment.workspace)
			self.assertIn("Repository map", text)
			self.assertIn("tool.py: class Engine [1 methods]", text)
			self.assertTrue(any(source.startswith("repository map") for source in sources))
			text_off, _ = module_instructions.workspace_context_load({**environment.configuration, "repository_map_characters": 0}, environment.workspace)
			self.assertNotIn("Repository map", text_off)

	def test_strict_maps_projects_and_lenient_any_directory(self):

		# use to check strict mode skips a directory with no git or manifest

		with Environment({"tool.py": "def run():\n\tpass\n"}) as environment:
			self.assertEqual(module_symbols.map_build(environment.workspace, None, 2000), "")
			self.assertIn("Repository map", module_symbols.map_build(environment.workspace, None, 2000, is_any=True))
			with open(environment.path_join("pyproject.toml"), "w") as handle:
				handle.write("")
			self.assertIn("Repository map", module_symbols.map_build(environment.workspace, None, 2000))

	def test_map_reports_progress(self):

		# use to check mapping says how far it got

		files = {f"notes/file_{index}.py": "def item():\n\tpass\n" for index in range(6)}
		with Environment(files) as environment:
			counts_heard = []
			seconds_saved = module_symbols.SECONDS_PROGRESS
			module_symbols.SECONDS_PROGRESS = 0.0
			try:
				text_map = module_symbols.map_build(environment.workspace, None, 2000, progress=counts_heard.append, is_any=True)
			finally:
				module_symbols.SECONDS_PROGRESS = seconds_saved
			self.assertIn("Repository map", text_map)
			self.assertEqual(counts_heard[-1], 6)
			self.assertEqual(counts_heard, sorted(counts_heard))

if __name__ == "__main__":
	unittest.main()
