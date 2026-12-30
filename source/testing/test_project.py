import os, unittest
from helpers import *  # noqa
from ada_agent import project as module_project

TEXT_TEXT_QT_PROJECTJECT = """TEMPLATE = app
TARGET = {target}
QT += widgets opengl
SOURCES += source/application/sw_main.cpp \\
    source/application/sw_app.cpp
include(source/extra.pri)
"""

def fixture_qt():

	# use to build a qt project

	return {
		"{name}.pro": TEXT_TEXT_QT_PROJECTJECT,
		"source/extra.pri": "SOURCES += $$PWD/lib/engine.cpp\n",
		"source/application/sw_main.cpp": "#include <QApplication>\nint main(int argc, char *argv[])\n{\n\treturn 0;\n}\n",
		"source/application/sw_app.cpp": "void run() {}\n",
		"source/lib/engine.cpp": "int engine() { return 1; }\n",
		"source/lib/engine.h": "int engine();\n",
		"tests/app/tests.pro": "TEMPLATE = app\nTARGET = tests\nSOURCES += main.cpp\n",
		"tests/app/main.cpp": "int main(int argc, char **argv) { return 0; }\n",
		"thumbnailer/thumbnailer.pro": "TEMPLATE = app\nTARGET = thumbnailer\nSOURCES += main.cpp\n",
		"thumbnailer/main.cpp": "int main() { return 0; }\n",
		"blender/addon/importer.py": "def convert(): pass\nif __name__ == '__main__':\n\tconvert()\n",
		"blender/addon/operators.py": "import bpy\nif __name__ == '__main__':\n\tpass\n",
		"website/index.html": "<html></html>\n",
		"website/package.json": '{"name": "website", "scripts": {"build": "make"}}\n',
		"build/gen/main.cpp": "int main() { return 0; }\n",
		"vendor/zlib/example.c": "int main() { return 0; }\n",
	}

class ProjectTests(unittest.TestCase):
	def _fixture_build(self, name="studworx", target="studworx", git=False):

		# use to build a project fixture

		map_files = {name_file.format(name=name): text_file.format(target=target) if name_file.endswith(".pro") and "{target}" in text_file else text_file for name_file, text_file in fixture_qt().items()}
		environment = Environment(map_files, git=git)
		return environment

	def test_primary_application_chosen_over_auxiliary(self):

		# use to check primary application chosen over auxiliary

		with self._fixture_build() as environment:
			result_project = module_project.project_identify(environment.workspace)
			entry_top = result_project["entry_points"][0]
			self.assertEqual(entry_top["path"], "source/application/sw_main.cpp")
			self.assertEqual(result_project["confidence"], "high")
			paths_entry = [entry_candidate["path"] for entry_candidate in result_project["entry_points"]]
			self.assertNotIn("build/gen/main.cpp", paths_entry)
			self.assertNotIn("vendor/zlib/example.c", paths_entry)
			self.assertEqual(result_project["primary_language"], "C++")
			self.assertIn("qmake", [entry_build["system"] for entry_build in result_project["builds"]])
			self.assertTrue(any("primary language" in text_evidence for text_evidence in entry_top["evidence"]))

	def test_no_dependence_on_repository_name(self):

		# use to check no dependence on repository name

		with Environment({name_file.format(name="app"): text_file.format(target="other") if "{target}" in text_file else text_file for name_file, text_file in fixture_qt().items()}) as environment:
			self.assertEqual(module_project.project_identify(environment.workspace)["entry_points"][0]["path"], "source/application/sw_main.cpp")

	def test_git_and_nongit_agree(self):

		# use to check git and nongit agree

		with self._fixture_build(git=True) as environment_tracked, self._fixture_build() as environment_plain:
			self.assertEqual(module_project.project_identify(environment_tracked.workspace)["entry_points"][0]["path"], module_project.project_identify(environment_plain.workspace)["entry_points"][0]["path"])

	def test_python_blender_not_main_app(self):

		# use to check python blender not main app

		with self._fixture_build() as environment:
			result_project = module_project.project_identify(environment.workspace)
			python_points = [entry_candidate for entry_candidate in result_project["entry_points"] if entry_candidate["language"] == "Python"]
			for entry_candidate in python_points:
				self.assertLess(entry_candidate["score"], result_project["entry_points"][0]["score"])
			languages_count = dict(result_project["languages"])
			self.assertGreater(languages_count["C++"], languages_count["Python"])

	def test_plain_directory_overview_ignores_hidden_tool_directories(self):

		with Environment({"main.py": "print(1)\n", ".codex/skills/tool.py": "print(2)\n"}) as environment:
			result = module_project.project_identify(environment.workspace)
			self.assertEqual(result["files_scanned"], 1)
			self.assertEqual(dict(result["languages"]), {"Python": 1})
			self.assertIn((".codex/skills/tool.py", False), list(environment.workspace.files_iterate()))

	def test_directory_of_repositories_is_named_plainly(self):

		# use to check a directory holding repositories is not called one

		with Environment({"first/main.py": "print(1)\n", "first/.git/HEAD": "ref: refs/heads/main\n", "second/.git/HEAD": "ref: refs/heads/main\n", "notes/readme.md": "x\n"}) as environment:
			text = module_project.summary_render(module_project.project_identify(environment.workspace))
			self.assertIn(f"root: {environment.workspace.root} (a directory, not a git repository)", text)
			self.assertIn("separate repositories inside (2): first, second", text)

	def test_cmake_executables_and_tests(self):

		# use to check cmake executables and tests

		map_files = {"CMakeLists.txt": "project(demo)\nfind_package(Qt6)\nadd_executable(demo src/main.cpp src/helper.cpp)\nadd_library(core core.cpp)\nenable_testing()\nadd_subdirectory(tests)\n",
				 "src/main.cpp": "int main() { return 0; }\n", "src/helper.cpp": "int helper() { return 0; }\n",
				 "tests/CMakeLists.txt": "add_executable(tests_all test_main.cpp)\nadd_test(NAME all_tests COMMAND tests_all)\n", "tests/test_main.cpp": "int main() { return 0; }\n"}
		with Environment(map_files) as environment:
			result_project = module_project.project_identify(environment.workspace)
			self.assertEqual(result_project["entry_points"][0]["path"], "src/main.cpp")
			self.assertIn("CMakeLists.txt", result_project["tests"])

	def test_mixed_language_cargo_python_node(self):

		# use to check mixed language cargo python node

		map_files = {"Cargo.toml": '[package]\nname = "core"\n', "src/main.rs": "fn main() {}\n", "src/lib.rs": "pub fn helper() {}\n",
				 "tools/generate.py": "if __name__ == '__main__':\n\tpass\n", "web/package.json": '{"name":"web","main":"server.js","scripts":{"test":"run"}}',
				 "web/server.js": "console.log(1)\n"}
		with Environment(map_files) as environment:
			result_project = module_project.project_identify(environment.workspace)
			systems_build = {entry_build["system"] for entry_build in result_project["builds"]}
			self.assertTrue({"cargo", "node"} <= systems_build)
			self.assertEqual(result_project["entry_points"][0]["path"], "src/main.rs")
			self.assertIn("cargo_check", result_project["verify"])

	def test_python_project_and_go(self):

		# use to check python project and go

		map_files = {"pyproject.toml": '[project]\nname="package"\n[project.scripts]\npackage="package.command_line:main"\n', "package/__main__.py": "from package.command_line import main\nmain()\n",
				 "package/command_line.py": "def main(): pass\n", "tests/test_package.py": "def test_main(): pass\nif __name__ == '__main__': pass\n"}
		with Environment(map_files) as environment:
			result_project = module_project.project_identify(environment.workspace)
			self.assertEqual(result_project["entry_points"][0]["path"], "package/__main__.py")
			self.assertIn("pytest", result_project["verify"])
		with Environment({"go.mod": "module example.com/command\n", "cmd/command/main.go": "package main\nfunc main() {}\n", "library/library.go": "package lib\n"}) as environment:
			self.assertEqual(module_project.project_identify(environment.workspace)["entry_points"][0]["path"], "cmd/command/main.go")

	def test_configured_checks_listed(self):

		# use to check configured checks and loose test files reach the project tool

		map_files = {"calculator.py": "def add(first, second):\n\treturn first + second\n", "test_calculator.py": "import calculator\n"}
		with Environment(map_files, configuration_override={"verify": {"unit": {"argv": ["python3", "-m", "unittest"]}}}) as environment:
			self.assertIn("pytest", module_project.project_identify(environment.workspace)["verify"])
			summary = environment.tools.tool_run("project", {})
			self.assertIn("verify names: unit (configured), py_syntax", summary)

	def test_static_site_fallback(self):

		# use to check static site fallback

		with Environment({"index.html": "<html/>", "style.css": "body {}"}) as environment:
			result_project = module_project.project_identify(environment.workspace)
			self.assertEqual(result_project["entry_points"][0]["path"], "index.html")
			self.assertLessEqual(result_project["entry_points"][0]["score"], 0)

	def test_cache_hit_and_invalidation(self):

		# use to check cache hit and invalidation

		with self._fixture_build() as environment:
			first = module_project.project_identify(environment.workspace, environment.directory_data)
			second = module_project.project_identify(environment.workspace, environment.directory_data)
			self.assertFalse(first["cached"])
			self.assertTrue(second["cached"])
			path_project = environment.path_join("studworx.pro")
			with open(path_project) as handle:
				text_original = handle.read()
			with open(path_project, "w") as handle:
				handle.write(text_original + "\nSOURCES += extra.cpp\n")
			os.utime(path_project, (1, 1))
			self.assertFalse(module_project.project_identify(environment.workspace, environment.directory_data)["cached"])
			self.assertEqual(oct(os.stat(os.path.join(environment.directory_data, "cache")).st_mode & 0o777), "0o700")

	def test_render_is_compact(self):

		# use to check render is compact

		with self._fixture_build() as environment:
			text_summary = module_project.summary_render(module_project.project_identify(environment.workspace))
			self.assertLess(len(text_summary), 2200)
			self.assertIn("source/application/sw_main.cpp", text_summary)

if __name__ == "__main__":
	unittest.main()
