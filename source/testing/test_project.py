import os, unittest
from helpers import *  # noqa
from ada_agent import project as module_project

QT_PRO = """TEMPLATE = app
TARGET = {target}
QT += widgets opengl
SOURCES += source/application/sw_main.cpp \\
    source/application/sw_app.cpp
include(source/extra.pri)
"""

def fixture_qt():

	# use to build a qt project

	return {
		"{name}.pro": QT_PRO,
		"source/extra.pri": "SOURCES += $$PWD/lib/engine.cpp\n",
		"source/application/sw_main.cpp": "#include <QApplication>\nint main(int argc, char *argv[])\n{\n\treturn 0;\n}\n",
		"source/application/sw_app.cpp": "void run() {}\n",
		"source/lib/engine.cpp": "int engine() { return 1; }\n",
		"source/lib/engine.h": "int engine();\n",
		"tests/app/tests.pro": "TEMPLATE = app\nTARGET = tests\nSOURCES += main.cpp\n",
		"tests/app/main.cpp": "int main(int argc, char **argv) { return 0; }\n",
		"thumbnailer/thumbnailer.pro": "TEMPLATE = app\nTARGET = thumbnailer\nSOURCES += main.cpp\n",
		"thumbnailer/main.cpp": "int main() { return 0; }\n",
		"blender/addon/io.py": "def x(): pass\nif __name__ == '__main__':\n\tx()\n",
		"blender/addon/ops.py": "import bpy\nif __name__ == '__main__':\n\tpass\n",
		"website/index.html": "<html></html>\n",
		"website/package.json": '{"name": "site", "scripts": {"build": "x"}}\n',
		"build/gen/main.cpp": "int main() { return 0; }\n",
		"vendor/zlib/example.c": "int main() { return 0; }\n",
	}

class ProjectTests(unittest.TestCase):
	def _fixture_build(self, name="studworx", target="studworx", git=False):

		# use to build a project fixture

		files = {key.format(name=name): v.format(target=target) if key.endswith(".pro") and "{target}" in v else v for key, v in fixture_qt().items()}
		environment = Environment(files, git=git)
		return environment

	def test_primary_application_chosen_over_auxiliary(self):

		# use to check primary application chosen over auxiliary

		with self._fixture_build() as environment:
			info = module_project.project_identify(environment.workspace)
			top = info["entry_points"][0]
			self.assertEqual(top["path"], "source/application/sw_main.cpp")
			self.assertEqual(info["confidence"], "high")
			paths = [candidate["path"] for candidate in info["entry_points"]]
			self.assertNotIn("build/gen/main.cpp", paths)
			self.assertNotIn("vendor/zlib/example.c", paths)
			self.assertEqual(info["primary_language"], "C++")
			self.assertIn("qmake", [build["system"] for build in info["builds"]])
			self.assertTrue(any("primary language" in evidence for evidence in top["evidence"]))

	def test_no_dependence_on_repository_name(self):

		# use to check no dependence on repository name

		with Environment({key.format(name="app"): v.format(target="other") if "{target}" in v else v for key, v in fixture_qt().items()}) as environment:
			self.assertEqual(module_project.project_identify(environment.workspace)["entry_points"][0]["path"], "source/application/sw_main.cpp")

	def test_git_and_nongit_agree(self):

		# use to check git and nongit agree

		with self._fixture_build(git=True) as tracked, self._fixture_build() as plain:
			self.assertEqual(module_project.project_identify(tracked.workspace)["entry_points"][0]["path"], module_project.project_identify(plain.workspace)["entry_points"][0]["path"])

	def test_python_blender_not_main_app(self):

		# use to check python blender not main app

		with self._fixture_build() as environment:
			info = module_project.project_identify(environment.workspace)
			python_points = [candidate for candidate in info["entry_points"] if candidate["language"] == "Python"]
			for candidate in python_points:
				self.assertLess(candidate["score"], info["entry_points"][0]["score"])
			langs = dict(info["languages"])
			self.assertGreater(langs["C++"], langs["Python"])

	def test_cmake_executables_and_tests(self):

		# use to check cmake executables and tests

		files = {"CMakeLists.txt": "project(demo)\nfind_package(Qt6)\nadd_executable(demo src/main.cpp src/a.cpp)\nadd_library(core core.cpp)\nenable_testing()\nadd_subdirectory(t)\n",
				 "src/main.cpp": "int main() { return 0; }\n", "src/a.cpp": "x\n",
				 "t/CMakeLists.txt": "add_executable(t_all test_main.cpp)\nadd_test(NAME a COMMAND t_all)\n", "t/test_main.cpp": "int main() { return 0; }\n"}
		with Environment(files) as environment:
			info = module_project.project_identify(environment.workspace)
			self.assertEqual(info["entry_points"][0]["path"], "src/main.cpp")
			self.assertIn("CMakeLists.txt", info["tests"])

	def test_mixed_language_cargo_python_node(self):

		# use to check mixed language cargo python node

		files = {"Cargo.toml": '[package]\nname = "core"\n', "src/main.rs": "fn main() {}\n", "src/lib.rs": "pub fn a() {}\n",
				 "tools/gen.py": "if __name__ == '__main__':\n\tpass\n", "web/package.json": '{"name":"web","main":"server.js","scripts":{"test":"x"}}',
				 "web/server.js": "console.log(1)\n"}
		with Environment(files) as environment:
			info = module_project.project_identify(environment.workspace)
			systems = {build["system"] for build in info["builds"]}
			self.assertTrue({"cargo", "node"} <= systems)
			self.assertEqual(info["entry_points"][0]["path"], "src/main.rs")
			self.assertIn("cargo_check", info["verify"])

	def test_python_project_and_go(self):

		# use to check python project and go

		files = {"pyproject.toml": '[project]\nname="p"\n[project.scripts]\np="p.cli:main"\n', "p/__main__.py": "from p.cli import main\nmain()\n",
				 "p/cli.py": "def main(): pass\n", "tests/test_a.py": "def test(): pass\nif __name__ == '__main__': pass\n"}
		with Environment(files) as environment:
			info = module_project.project_identify(environment.workspace)
			self.assertEqual(info["entry_points"][0]["path"], "p/__main__.py")
			self.assertIn("pytest", info["verify"])
		with Environment({"go.mod": "module ex.com/x\n", "cmd/x/main.go": "package main\nfunc main() {}\n", "lib/l.go": "package lib\n"}) as environment:
			self.assertEqual(module_project.project_identify(environment.workspace)["entry_points"][0]["path"], "cmd/x/main.go")

	def test_configured_checks_listed(self):

		# use to check configured checks and loose test files reach the project tool

		files = {"calculator.py": "def add(first, second):\n\treturn first + second\n", "test_calculator.py": "import calculator\n"}
		with Environment(files, configuration_override={"verify": {"unit": {"argv": ["python3", "-m", "unittest"]}}}) as environment:
			self.assertIn("pytest", module_project.project_identify(environment.workspace)["verify"])
			summary = environment.tools.tool_run("project", {})
			self.assertIn("verify names: unit (configured), py_syntax", summary)

	def test_static_site_fallback(self):

		# use to check static site fallback

		with Environment({"index.html": "<html/>", "style.css": "a{}"}) as environment:
			info = module_project.project_identify(environment.workspace)
			self.assertEqual(info["entry_points"][0]["path"], "index.html")
			self.assertLessEqual(info["entry_points"][0]["score"], 0)

	def test_cache_hit_and_invalidation(self):

		# use to check cache hit and invalidation

		with self._fixture_build() as environment:
			first = module_project.project_identify(environment.workspace, environment.datadir)
			second = module_project.project_identify(environment.workspace, environment.datadir)
			self.assertFalse(first["cached"])
			self.assertTrue(second["cached"])
			path = environment.path_join("studworx.pro")
			text = open(path).read()
			with open(path, "w") as handle:
				handle.write(text + "\nSOURCES += extra.cpp\n")
			os.utime(path, (1, 1))
			self.assertFalse(module_project.project_identify(environment.workspace, environment.datadir)["cached"])
			self.assertEqual(oct(os.stat(os.path.join(environment.datadir, "cache")).st_mode & 0o777), "0o700")

	def test_render_is_compact(self):

		# use to check render is compact

		with self._fixture_build() as environment:
			text = module_project.summary_render(module_project.project_identify(environment.workspace))
			self.assertLess(len(text), 2200)
			self.assertIn("source/application/sw_main.cpp", text)

if __name__ == "__main__":
	unittest.main()
