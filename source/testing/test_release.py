import os, shutil, subprocess, sys, tempfile, unittest

from helpers import *  # noqa: F401,F403

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
FILE_RELEASE = os.path.join(ROOT, "tools", "ada-release")
FILE_VERSION_TOOL = os.path.join(ROOT, "tools", "ada-version")
TEXT_VERSION_LATER = "__version__ = \"2999-12-31\"\n"
TEXT_HOOK_REFUSED = "push refused by tools/ada-release"
CODE_GREEN = 0
CODE_AMBER = 1
CODE_RED = 2
STATUS_GREEN = "status: GREEN / GO"
STATUS_AMBER = "status: AMBER / NO-GO"
STATUS_RED = "status: RED / NO-GO"
TEXT_TEST_PASSING = "import unittest\n\nclass TestSample(unittest.TestCase):\n\n\tdef test_pass(self):\n\n\t\tself.assertTrue(True)\n"
TEXT_TEST_FAILING = "import unittest\n\nclass TestSample(unittest.TestCase):\n\n\tdef test_fail(self):\n\n\t\tself.assertTrue(False)\n"
TEXT_TEST_ERROR = "import unittest\n\nclass TestSample(unittest.TestCase):\n\n\tdef test_error(self):\n\n\t\traise RuntimeError(\"broken\")\n"
TEXT_TEST_SKIPPED = TEXT_TEST_PASSING + "\n\t@unittest.skip(\"platform\")\n\tdef test_skipped(self):\n\n\t\tpass\n"
TEXT_TASKS_CLOSED = "# Tasks\n\n## Open\n\nOpen items go here.\n\n## Done (2026-12-14)\n\n1. **Old item.** Completed.\n"
TEXT_TASKS_OPEN = "# Tasks\n\n## Open\n\n1. **New item.** PENDING.\n\n## Done\n"
TEXT_TASKS_NO_SECTION = "# Tasks\n\n## Done\n\n1. **Old item.** Completed.\n"
LIST_KEYS_EVIDENCE = ["tree", "date", "tests_run", "tests_failed", "tests_errors", "tests_skipped", "status_tests", "status_benchmark"]

def text_benchmark(code_exit):

	# use to make a benchmark stand-in with a set exit code

	return f"import sys\n\nsys.exit({code_exit})\n"

TEXT_BENCHMARK_OUTPUTS = "import os\n\nfor path in ['benchmarks/results/offline.json', 'source/__pycache__/module.cpython.pyc', 'source/module.pyc']:\n\tos.makedirs(os.path.dirname(path), exist_ok=True)\n\topen(path, 'w').write('x')\n"
TEXT_TEST_WRITES_SOURCE = TEXT_TEST_PASSING + "\n\tdef test_write(self):\n\n\t\topen('source/written.py', 'w').write('VALUE = 1')\n"

def file_write(path, content):

	# use to write a whole file, directories included

	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w") as handle:
		handle.write(content)

class TestRelease(unittest.TestCase):

	def setUp(self):

		# a throwaway repository with its own git settings

		self.directory_temporary = tempfile.TemporaryDirectory()
		self.directory = self.directory_temporary.name
		self.environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "ADA_RELEASE_PYTHON": sys.executable}
		self.git_run("init", "--quiet", "--initial-branch=main")
		file_write(os.path.join(self.directory, ".git", "info", "exclude"), "TASKS.md\n__pycache__/\n")
		self.repository_fill()

	def tearDown(self):

		self.directory_temporary.cleanup()

	def git_run(self, *arguments):

		# use to run git in the fixture

		return subprocess.run(["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", *arguments], cwd=self.directory, env=self.environment, capture_output=True, text=True, check=True).stdout.strip()

	def repository_fill(self, text_test=TEXT_TEST_PASSING, code_benchmark=0, text_tasks=TEXT_TASKS_CLOSED):

		# use to write the fixture files

		file_write(os.path.join(self.directory, "source", "testing", "test_sample.py"), text_test)
		file_write(os.path.join(self.directory, "benchmarks", "benchmark"), text_benchmark(code_benchmark))
		file_write(os.path.join(self.directory, "TASKS.md"), text_tasks)

	def release_run(self, *arguments):

		# use to run the validator in the fixture

		return subprocess.run(["bash", FILE_RELEASE, *arguments], cwd=self.directory, env=self.environment, capture_output=True, text=True)

	def evidence_path(self):

		return os.path.join(self.directory, ".git", "ada-release", "evidence")

	def evidence_read(self):

		with open(self.evidence_path()) as handle:
			return dict(line.rstrip("\n").split("=", 1) for line in handle if "=" in line)

	def evidence_write(self, values):

		file_write(self.evidence_path(), "".join(f"{key}={value}\n" for key, value in values.items()))

	def assert_status(self, result, code, status):

		self.assertEqual(result.returncode, code, result.stdout + result.stderr)
		self.assertIn(status, result.stdout)

	def test_passing_candidate_is_green(self):

		result = self.release_run("--test")
		self.assert_status(result, CODE_GREEN, STATUS_GREEN)
		self.assertIn("1 ran, 0 failed, 0 skipped", result.stdout)
		self.assertNotIn("tasks      PASS", result.stdout)
		values = self.evidence_read()
		self.assertEqual(sorted(values), sorted(LIST_KEYS_EVIDENCE))
		self.assertEqual(values["tests_run"], "1")
		self.assert_status(self.release_run("--check"), CODE_GREEN, STATUS_GREEN)

	def test_committed_candidate_matches_its_test(self):

		self.release_run("--test")
		self.git_run("add", "--all")
		self.git_run("commit", "--quiet", "--message", "candidate")
		result = self.release_run("--check", self.git_run("rev-parse", "HEAD"))
		self.assert_status(result, CODE_GREEN, STATUS_GREEN)
		self.assertIn("tested tree matches", result.stdout)

	def test_failing_test_is_red(self):

		self.repository_fill(text_test=TEXT_TEST_FAILING)
		self.assert_status(self.release_run("--test"), CODE_RED, STATUS_RED)
		result = self.release_run("--check")
		self.assert_status(result, CODE_RED, STATUS_RED)
		self.assertIn("1 failed, 0 errors of 1", result.stdout)
		output_test = self.release_run("--test").stdout
		self.assertIn("suite exited 1, log:", output_test)
		self.assertIn("FAIL: test_fail", output_test)

	def test_test_error_is_red(self):

		self.repository_fill(text_test=TEXT_TEST_ERROR)
		result = self.release_run("--test")
		self.assert_status(result, CODE_RED, STATUS_RED)
		self.assertIn("0 failed, 1 errors of 1", result.stdout)

	def test_no_tests_is_not_a_pass(self):

		os.remove(os.path.join(self.directory, "source", "testing", "test_sample.py"))
		result = self.release_run("--test")
		self.assertNotEqual(result.returncode, CODE_GREEN, result.stdout)
		self.assertIn("no tests ran", result.stdout)
		self.assertNotIn(STATUS_GREEN, result.stdout)

	def test_skipped_tests_are_counted_not_passed(self):

		self.repository_fill(text_test=TEXT_TEST_SKIPPED)
		result = self.release_run("--test")
		self.assert_status(result, CODE_GREEN, STATUS_GREEN)
		self.assertIn("2 ran, 0 failed, 1 skipped", result.stdout)

	def test_failing_benchmark_is_red(self):

		self.repository_fill(code_benchmark=3)
		result = self.release_run("--test")
		self.assert_status(result, CODE_RED, STATUS_RED)
		self.assertIn("offline benchmark exited 3", result.stdout)

	def test_missing_benchmark_is_red(self):

		os.remove(os.path.join(self.directory, "benchmarks", "benchmark"))
		result = self.release_run("--test")
		self.assert_status(result, CODE_RED, STATUS_RED)
		self.assertIn("offline benchmark exited 127", result.stdout)

	def test_generated_outputs_leave_candidate_alone(self):

		# no ignore file: a fresh clone in continuous integration sees every generated file

		file_write(os.path.join(self.directory, ".git", "info", "exclude"), "")
		file_write(os.path.join(self.directory, "benchmarks", "benchmark"), TEXT_BENCHMARK_OUTPUTS)
		result = self.release_run("--test")
		self.assert_status(result, CODE_GREEN, STATUS_GREEN)
		self.assertTrue(os.path.exists(os.path.join(self.directory, "benchmarks", "results", "offline.json")))

	def test_generated_outputs_already_ignored_are_fine(self):

		# a local clone that ignores generated directories itself

		file_write(os.path.join(self.directory, ".git", "info", "exclude"), "TASKS.md\n__pycache__/\n*.pyc\nbenchmarks/results/\n")
		file_write(os.path.join(self.directory, "benchmarks", "benchmark"), TEXT_BENCHMARK_OUTPUTS)
		self.release_run("--test")
		result = self.release_run("--test")
		self.assert_status(result, CODE_GREEN, STATUS_GREEN)

	def test_source_written_during_run_is_stale(self):

		self.repository_fill(text_test=TEXT_TEST_WRITES_SOURCE)
		result = self.release_run("--test")
		self.assert_status(result, CODE_AMBER, STATUS_AMBER)
		self.assertIn("is stale", result.stdout)

	def test_change_after_test_is_stale(self):

		self.release_run("--test")
		file_write(os.path.join(self.directory, "source", "testing", "test_sample.py"), TEXT_TEST_PASSING + "\n")
		result = self.release_run("--check")
		self.assert_status(result, CODE_AMBER, STATUS_AMBER)
		self.assertIn("is stale", result.stdout)

	def test_new_untracked_file_is_stale(self):

		self.release_run("--test")
		file_write(os.path.join(self.directory, "source", "extra.py"), "VALUE = 1\n")
		self.assert_status(self.release_run("--check"), CODE_AMBER, STATUS_AMBER)

	def test_ignored_file_leaves_candidate_alone(self):

		self.release_run("--test")
		file_write(os.path.join(self.directory, "TASKS.md"), TEXT_TASKS_CLOSED + "\nMore history.\n")
		self.assert_status(self.release_run("--check"), CODE_GREEN, STATUS_GREEN)

	def test_other_commit_is_stale(self):

		self.git_run("add", "--all")
		self.git_run("commit", "--quiet", "--message", "old")
		commit_old = self.git_run("rev-parse", "HEAD")
		file_write(os.path.join(self.directory, "source", "extra.py"), "VALUE = 1\n")
		self.release_run("--test")
		self.assert_status(self.release_run("--check", commit_old), CODE_AMBER, STATUS_AMBER)

	def test_unknown_commit_fails_closed(self):

		self.release_run("--test")
		result = self.release_run("--check", "0" * 40)
		self.assert_status(result, CODE_AMBER, STATUS_AMBER)
		self.assertIn("candidate tree unknown", result.stdout)

	def test_missing_record_fails_closed(self):

		result = self.release_run("--check")
		self.assert_status(result, CODE_AMBER, STATUS_AMBER)
		self.assertIn("no record", result.stdout)

	def test_malformed_record_fails_closed(self):

		self.release_run("--test")
		values = self.evidence_read()
		for key, value in [("tests_run", None), ("tests_failed", "none"), ("tree", "not-a-hash")]:
			with self.subTest(key=key, value=value):
				changed = {name: text for name, text in values.items() if not (name == key and value is None)}
				if value is not None:
					changed[key] = value
				self.evidence_write(changed)
				result = self.release_run("--check")
				self.assert_status(result, CODE_AMBER, STATUS_AMBER)
				self.assertIn("evidence   AMBER", result.stdout)

	def test_open_task_blocks(self):

		self.repository_fill(text_tasks=TEXT_TASKS_OPEN)
		self.release_run("--test")
		result = self.release_run("--check")
		self.assert_status(result, CODE_AMBER, STATUS_AMBER)
		self.assertIn("1 open in TASKS.md", result.stdout)

	def test_missing_ledger_fails_closed(self):

		self.release_run("--test")
		for text_tasks in [None, TEXT_TASKS_NO_SECTION]:
			with self.subTest(text_tasks=text_tasks):
				path_tasks = os.path.join(self.directory, "TASKS.md")
				if text_tasks is None:
					os.remove(path_tasks)
				else:
					file_write(path_tasks, text_tasks)
				result = self.release_run("--check")
				self.assert_status(result, CODE_AMBER, STATUS_AMBER)
				self.assertIn("section missing", result.stdout)

	def hook_run(self):

		# use to run the pre-push hook on HEAD, its release gate first

		for path_tool in [FILE_RELEASE, FILE_VERSION_TOOL]:
			path_copy = os.path.join(self.directory, "tools", os.path.basename(path_tool))
			os.makedirs(os.path.dirname(path_copy), exist_ok=True)
			shutil.copy2(path_tool, path_copy)

		# a version no push today would bump

		file_write(os.path.join(self.directory, "source", "ada_agent", "__init__.py"), TEXT_VERSION_LATER)
		self.git_run("add", "--all")
		self.git_run("commit", "--quiet", "--allow-empty", "--message", "candidate")
		commit_head = self.git_run("rev-parse", "HEAD")
		line_push = f"refs/heads/main {commit_head} refs/heads/main {'0' * 40}\n"
		return subprocess.run(["bash", os.path.join(self.directory, "tools", "ada-version"), "origin", "https://example.invalid"], cwd=self.directory, env=self.environment, input=line_push, capture_output=True, text=True)

	def test_hook_refuses_untested_push(self):

		result = self.hook_run()
		self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
		self.assertIn(TEXT_HOOK_REFUSED, result.stdout)
		self.assertIn(STATUS_AMBER, result.stdout)

	def test_hook_refuses_push_with_open_task(self):

		self.repository_fill(text_tasks=TEXT_TASKS_OPEN)
		self.hook_run()
		self.release_run("--test")
		result = self.hook_run()
		self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
		self.assertIn(TEXT_HOOK_REFUSED, result.stdout)

	def test_hook_lets_tested_push_through(self):

		self.hook_run()
		self.release_run("--test")
		result = self.hook_run()
		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
		self.assertIn(STATUS_GREEN, result.stdout)
		self.assertNotIn(TEXT_HOOK_REFUSED, result.stdout)

	def test_outside_repository_fails_closed(self):

		with tempfile.TemporaryDirectory() as directory_plain:
			result = subprocess.run(["bash", FILE_RELEASE, "--check"], cwd=directory_plain, env=self.environment, capture_output=True, text=True)
		self.assert_status(result, CODE_AMBER, STATUS_AMBER)
		self.assertIn("not inside a git repository", result.stdout)

	def test_help_footer_uses_frobulator_markers(self):

		# a stand-in frobulator with its own hint marker

		directory_home = os.path.join(self.directory, "home")
		file_write(os.path.join(directory_home, ".local", "bin", "frobulator"), "marker_hnt='HINT'\nmarker_spc='_'\n")
		for path_tool in [FILE_RELEASE, FILE_VERSION_TOOL]:
			with self.subTest(tool=os.path.basename(path_tool)):
				result = subprocess.run(["bash", path_tool, "--help"], cwd=self.directory, env={**self.environment, "HOME": directory_home}, capture_output=True, text=True)
				self.assertEqual(result.returncode, 0, result.stderr)
				self.assertRegex(result.stdout, r"\[ Version_HINT_[0-9]{4}-[0-9]{2}-[0-9]{2} \]")

	def test_bash_tools_type_no_hint_separator(self):

		# hints come from frobulator's markers, never a typed separator

		directory_tools = os.path.join(ROOT, "tools")
		for name_tool in sorted(os.listdir(directory_tools)):
			path_tool = os.path.join(directory_tools, name_tool)
			with open(path_tool, encoding="utf-8") as handle:
				text_tool = handle.read()
			if not text_tool.startswith("#!/bin/bash"):
				continue
			with self.subTest(tool=name_tool):
				self.assertNotIn(" // ", text_tool)

	def test_unknown_option_is_refused(self):

		result = self.release_run("--bogus")
		self.assertEqual(result.returncode, 1)
		self.assertIn("Unknown option", result.stdout)

if __name__ == "__main__":
	unittest.main()
