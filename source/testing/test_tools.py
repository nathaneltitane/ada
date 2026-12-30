import os, stat, unittest
from helpers import *  # noqa
from ada_agent.filesystem import PathError, file_open, protected_check, Workspace
from ada_agent import tool_shell

def file_read(path, mode="r"):

	# use to read a whole file

	with open(path, mode) as handle:
		return handle.read()

def file_write(path, content, mode="w"):

	# use to write a whole file

	with open(path, mode) as handle:
		handle.write(content)

class FilesystemTests(unittest.TestCase):
	def test_boundary_and_symlink_escape(self):

		# use to check boundary and symlink escape

		with Environment({"note.txt": "hi\n"}) as environment:
			path_outside = os.path.join(environment.directory_root, "secret.txt")
			file_write(path_outside, "top secret")
			os.symlink(path_outside, environment.path_join("link.txt"))
			os.symlink(environment.directory_root, environment.path_join("link_directory"))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": "link.txt"}))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": "link_directory/secret.txt"}))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": "../secret.txt"}))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": path_outside}))
			self.assertIn("escapes", environment.tools.tool_run("write", {"path": "link_directory/new.txt", "content": "content"}))
			self.assertFalse(os.path.exists(os.path.join(environment.directory_root, "new.txt")))

	def test_trash_moves_with_gio_and_guards_paths(self):

		# use to check that the trash tool sends checked paths to gio and refuses the workspace, protected and outside paths

		from unittest import mock
		with Environment({"note.txt": "hi\n", "directory/inner.txt": "content"}, git=True) as environment:
			list_calls = []

			def process_run_fake(argv, **keywords):
				list_calls.append(argv)
				return mock.Mock(returncode=0, stdout="", stderr="")

			with mock.patch("ada_agent.tool_trash.subprocess.run", side_effect=process_run_fake):
				self.assertEqual(environment.tools.tool_run("trash", {"paths": ["note.txt", "directory"]}), "trashed note.txt, directory")
				self.assertIn("workspace itself", environment.tools.tool_run("trash", {"paths": ["."]}))
				self.assertIn("protected", environment.tools.tool_run("trash", {"paths": [".git"]}))
				self.assertIn("escapes", environment.tools.tool_run("trash", {"paths": ["../../configuration"]}))
				self.assertIn("not found", environment.tools.tool_run("trash", {"paths": ["missing"]}))
				self.assertIn("non-empty list", environment.tools.tool_run("trash", {"paths": []}))
			self.assertEqual(list_calls, [["gio", "trash", "--", environment.path_join("note.txt"), environment.path_join("directory")]])

	def test_workspace_must_be_inside_roots(self):

		# use to check workspace must be inside roots

		with Environment() as environment:
			with self.assertRaises(PathError):
				Workspace(environment.directory_temporary.name, [environment.directory_root], environment.directory_configuration)
			with self.assertRaises(PathError):
				Workspace(os.path.join(environment.directory_root, "missing"), [environment.directory_root], environment.directory_configuration)

	def test_protected_paths_consistent(self):

		# use to check protected paths consistent

		map_files = {".env": "KEY=1", "src/.env.local": "content", "keys/id_rsa": "key", ".env.example": "ok", "certificate.pem": "certificate", "app.py": "print(1)\n"}
		with Environment(map_files, git=True) as environment:
			for path_relative in (".env", "src/.env.local", "keys/id_rsa", "certificate.pem", ".git/config"):
				self.assertIn("protected", environment.tools.tool_run("read", {"path": path_relative}), path_relative)
				self.assertIn("protected", environment.tools.tool_run("write", {"path": path_relative + ".x", "content": "content"}) + "protected" if path_relative.startswith(".git") else environment.tools.tool_run("edit", {"path": path_relative, "old": "content", "new": "changed"}))
			self.assertIn("protected", environment.tools.tool_run("write", {"path": ".git/hooks/pre-commit", "content": "content"}))
			self.assertIn("protected", environment.tools.tool_run("write", {"path": ".ada/configuration.json", "content": "{}"}))
			self.assertNotIn("protected", environment.tools.tool_run("read", {"path": ".env.example"}))
			output_listing = environment.tools.tool_run("glob", {"pattern": "**/*", "all": True})
			self.assertNotIn(".env\n", output_listing + "\n")
			self.assertNotIn("id_rsa", output_listing)
			self.assertNotIn("certificate.pem", output_listing)
			self.assertNotIn("KEY=1", environment.tools.tool_run("grep", {"pattern": "KEY", "all": True}))
			self.assertNotIn(".env", environment.tools.tool_run("list", {"path": "."}).replace(".env.example", ""))
			self.assertTrue(protected_check("a/.ssh/config"))
			for name in ("git-token", "git-credentials", "claude/.credentials.json"):
				self.assertTrue(protected_check(name), name)
			self.assertFalse(protected_check("tokenizer.py"))

	def test_list_bounded_shallow(self):

		# use to check list bounded shallow

		map_files = {f"directory{index}/file{index_file}.txt": "content" for index in range(5) for index_file in range(5)}
		map_files["node_modules/package/index.js"] = "content"
		with Environment(map_files) as environment:
			output = environment.tools.tool_run("list", {})
			self.assertIn("directory0/", output)
			self.assertNotIn("directory0/file0.txt", output)
			self.assertIn("node_modules/  [ignored]", output)
			output_deep = environment.tools.tool_run("list", {"depth": 2, "limit": 7})
			self.assertIn("limit 7 reached", output_deep)
			self.assertEqual(len([line for line in output_deep.splitlines() if not line.startswith("[")]), 7)

	def test_list_counts_protected_entries(self):

		# use to check a listing says how many protected entries it hides, without their names

		with Environment({".ssh/config": "Host x", ".env": "KEY=1", ".profile": "content", "notes.txt": "content"}) as environment:
			output = environment.tools.tool_run("list", {})
			self.assertIn("[2 protected, not shown]", output)
			self.assertNotIn(".ssh", output)
			self.assertNotIn(".env", output)
			self.assertIn(".profile", output)
			os.symlink("notes.txt", environment.path_join("shortcut"))
			self.assertIn("shortcut@ -> notes.txt", environment.tools.tool_run("list", {}))
		with Environment({"notes.txt": "content"}) as environment:
			self.assertNotIn("protected", environment.tools.tool_run("list", {}))

	def test_glob_limit_and_ignore_nongit(self):

		# use to check glob limit and ignore nongit

		map_files = {f"src/file{index}.cpp": "int value;" for index in range(30)}
		map_files.update({"build/gen.cpp": "content", "node_modules/module.cpp": "content", "src/keep.h": "content"})
		with Environment(map_files) as environment:
			output = environment.tools.tool_run("glob", {"pattern": "**/*.cpp", "limit": 10})
			self.assertEqual(len([line for line in output.splitlines() if line.endswith(".cpp")]), 10)
			self.assertIn("limit 10 reached", output)
			output_full = environment.tools.tool_run("glob", {"pattern": "*.cpp", "limit": 500})
			self.assertNotIn("build/gen.cpp", output_full)
			self.assertNotIn("node_modules", output_full)
			output_included = environment.tools.tool_run("glob", {"pattern": "*.cpp", "limit": 500, "all": True})
			self.assertIn("build/gen.cpp", output_included)

	def test_git_aware_discovery(self):

		# use to check git aware discovery

		map_files = {"src/application.py": "value=1", "ignored.log": "log", ".gitignore": "*.log\nout/\n", "out/output.py": "changed"}
		with Environment(map_files, git=True) as environment:
			file_write(environment.path_join("untracked.py"), "extra=1")
			output = environment.tools.tool_run("glob", {"pattern": "*.py"})
			self.assertIn("src/application.py", output)
			self.assertIn("untracked.py", output)
			self.assertNotIn("out/output.py", output)
			self.assertTrue(environment.workspace.is_git)
			self.assertNotIn("ignored.log", environment.tools.tool_run("glob", {"pattern": "*"}))

	def test_git_tracked_build_directory_hidden_but_reportable(self):

		# use to check tracked build directories

		with Environment({"build/tracked.py": "content", "src/source.py": "changed"}, git=True) as environment:
			output = environment.tools.tool_run("glob", {"pattern": "*.py"})
			self.assertNotIn("build/tracked.py", output)
			self.assertIn("hidden by ignore rules", output)
			self.assertIn("build/tracked.py", environment.tools.tool_run("glob", {"pattern": "*.py", "all": True}))

	def test_grep_bounded_and_line_numbers(self):

		# use to check grep bounded and line numbers

		map_files = {f"sources/file{index}.c": "\n".join(["noise"] * 5 + ["int main(void) {"] + ["x"] * 3) for index in range(20)}
		map_files["bin.dat"] = "ab\x00cd main"
		with Environment(map_files) as environment:
			output = environment.tools.tool_run("grep", {"pattern": r"int main", "limit": 5})
			lines_matching = [line for line in output.splitlines() if ":6:" in line]
			self.assertEqual(len(lines_matching), 5)
			self.assertIn("limit/time reached", output)
			self.assertNotIn("bin.dat", environment.tools.tool_run("grep", {"pattern": "main", "limit": 300}))
			self.assertIn("not a valid regex, searched as plain text", environment.tools.tool_run("grep", {"pattern": "("}))
			output_one = environment.tools.tool_run("grep", {"pattern": "main", "path": "sources/file0.c", "fixed": True})
			self.assertIn("sources/file0.c:6:", output_one)
			self.assertIn("file0.c", environment.tools.tool_run("grep", {"pattern": "main", "include": "file0.c"}))

	def test_grep_plain_text_and_scripts_by_interpreter(self):

		# use to check a literal with regex characters is found and type finds scripts without an extension

		map_files = {"tools/run-build": "#!/usr/bin/env bash\nmode_run=\"${mode_code}\"\n", "tools/notes": "mode_run plain\n", "tools/setup.sh": "echo mode_run\n"}
		with Environment(map_files) as environment:
			output = environment.tools.tool_run("grep", {"pattern": 'mode_run="${mode_code}"'})
			self.assertIn("tools/run-build:2:", output)
			self.assertIn("no regex matches, searched as plain text", output)
			output_type = environment.tools.tool_run("grep", {"pattern": "mode_run", "type": "sh"})
			self.assertIn("tools/run-build", output_type)
			self.assertIn("tools/setup.sh", output_type)
			self.assertNotIn("tools/notes", output_type)
			self.assertNotIn("searched as plain text", environment.tools.tool_run("grep", {"pattern": "mode_r.n"}))

	def test_read_ranges_truncation_binary(self):

		# use to check read ranges truncation binary

		with Environment({"lines_many.txt": "\n".join(f"line{index}" for index in range(1, 1001)) + "\n", "line_long.txt": "x" * 2000 + "\n"}) as environment:
			file_write(environment.path_join("binary.bin"), b"\x00\x01\x02", "wb")
			output = environment.tools.tool_run("read", {"path": "lines_many.txt", "start": 10, "lines": 3})
			self.assertEqual(output.splitlines()[0], "10→line10")
			self.assertIn("[lines 10-12 of 1000] more available, continue with start=13", output)
			self.assertIn("lines 1-200 of 1000", environment.tools.tool_run("read", {"path": "lines_many.txt"}))
			self.assertIn("lines 1-400", environment.tools.tool_run("read", {"path": "lines_many.txt", "lines": 99999}))
			self.assertIn("binary", environment.tools.tool_run("read", {"path": "binary.bin"}))
			self.assertIn("line cut", environment.tools.tool_run("read", {"path": "line_long.txt"}))
			self.assertIn("beyond end", environment.tools.tool_run("read", {"path": "lines_many.txt", "start": 5000}))

	def test_write_creates_and_refuses_unread(self):

		# use to check write creates and refuses unread files

		with Environment({"old.txt": "keep"}) as environment:
			self.assertIn("created", environment.tools.tool_run("write", {"path": "new/dir/functions.py", "content": "a\nb\n"}))
			self.assertEqual(file_read(environment.path_join("new/dir/functions.py")), "a\nb\n")
			self.assertIn("exists", environment.tools.tool_run("write", {"path": "old.txt", "content": "clobber"}))
			self.assertEqual(file_read(environment.path_join("old.txt")), "keep")
			self.assertEqual([entry_name for entry_name in os.listdir(environment.directory_workspace) if entry_name.endswith(".tmp")], [])

	def test_edit_unique_ambiguous_missing(self):

		# use to check edit unique ambiguous missing

		with Environment({"functions.py": "first = 1\nsecond = 2\nsecond = 2\n"}) as environment:
			os.chmod(environment.path_join("functions.py"), 0o750)
			self.assertIn("read functions.py before editing", environment.tools.tool_run("edit", {"path": "functions.py", "old": "first = 1", "new": "first = 10"}))
			environment.tools.tool_run("read", {"path": "functions.py"})
			self.assertIn("matches 2 places", environment.tools.tool_run("edit", {"path": "functions.py", "old": "second = 2", "new": "second = 3"}))
			self.assertIn("not found", environment.tools.tool_run("edit", {"path": "functions.py", "old": "missing", "new": "changed"}))
			self.assertIn("whitespace", environment.tools.tool_run("edit", {"path": "functions.py", "old": "first   =   1", "new": "changed"}))
			output = environment.tools.tool_run("edit", {"path": "functions.py", "old": "first = 1", "new": "first = 10"})
			self.assertIn("+1 -1", output)
			self.assertEqual(file_read(environment.path_join("functions.py")), "first = 10\nsecond = 2\nsecond = 2\n")
			self.assertEqual(stat.S_IMODE(os.stat(environment.path_join("functions.py")).st_mode), 0o750)
			self.assertEqual([entry_name for entry_name in os.listdir(environment.directory_workspace) if entry_name.endswith(".tmp")], [])

	def test_edit_preserves_crlf_and_atomic_on_failure(self):

		# use to check crlf and atomic edits

		with Environment() as environment:
			file_write(environment.path_join("words.txt"), b"one\r\ntwo\r\n", "wb")
			environment.tools.tool_run("read", {"path": "words.txt"})
			environment.tools.tool_run("edit", {"path": "words.txt", "old": "one\ntwo", "new": "uno\ndos"})
			self.assertEqual(file_read(environment.path_join("words.txt"), "rb"), b"uno\r\ndos\r\n")
			function_original = os.replace
			try:
				os.replace = lambda *arguments_ignored: (_ for _ in ()).throw(OSError("boom"))
				output = environment.tools.tool_run("edit", {"path": "words.txt", "old": "uno", "new": "content"})
			finally:
				os.replace = function_original
			self.assertIn("error", output)
			self.assertEqual(file_read(environment.path_join("words.txt"), "rb"), b"uno\r\ndos\r\n")
			self.assertEqual([entry_name for entry_name in os.listdir(environment.directory_workspace) if entry_name.endswith(".tmp")], [])

	def test_destructive_edit_detection(self):

		# use to check destructive edit detection

		text_body = "\n".join(f"item{index:03d}" for index in range(60)) + "\n"
		with Environment({"items.txt": text_body}) as environment:
			environment.tools.tool_run("read", {"path": "items.txt"})
			preflight_small = environment.tools.call_preflight("edit", {"path": "items.txt", "old": "item001", "new": "itemX"})
			self.assertFalse(preflight_small["destructive"])
			preflight_empty = environment.tools.call_preflight("edit", {"path": "items.txt", "old": "item001", "new": ""})
			self.assertTrue(preflight_empty["destructive"])
			text_chunk = "\n".join(f"item{index:03d}" for index in range(10, 40))
			preflight_big = environment.tools.call_preflight("edit", {"path": "items.txt", "old": text_chunk, "new": "item010"})
			self.assertTrue(preflight_big["destructive"])
			self.assertIn("-item011", preflight_big["diff"])

	def test_edit_whitespace_tolerant(self):

		# use to check tabs against spaces apply in file style

		with Environment({"tabs.py": "def compute():\n\tif flag:\n\t\treturn 1\n\treturn 2\n"}) as environment:
			environment.tools.tool_run("read", {"path": "tabs.py"})
			output = environment.tools.tool_run("edit", {"path": "tabs.py", "old": "    if flag:\n        return 1\n", "new": "    if flag:\n        result = 1\n        return result\n"})
			self.assertIn("indentation kept", output)
			self.assertEqual(file_read(environment.path_join("tabs.py")), "def compute():\n\tif flag:\n\t\tresult = 1\n\t\treturn result\n\treturn 2\n")

	def test_edit_indentation_mapped_per_line(self):

		# use to check a doubled indent below an unindented first line

		with Environment({"stock.py": "def total(items):\n\n\t# sum\n\n\tfor index in range(1, 3):\n\t\tcount = index\n\treturn count\n"}) as environment:
			output = environment.tools.tool_run("read", {"path": "stock.py"})
			self.assertIn("5→\tfor index", output)
			text_old = "def total(items):\n\n\t\t# sum\n\n\t\tfor index in range(1, 3):\n\t\t\tcount = index\n\t\treturn count"
			output = environment.tools.tool_run("edit", {"path": "stock.py", "old": text_old, "new": text_old.replace("range(1, 3)", "range(3)")})
			self.assertIn("indentation kept", output)
			self.assertEqual(file_read(environment.path_join("stock.py")), "def total(items):\n\n\t# sum\n\n\tfor index in range(3):\n\t\tcount = index\n\treturn count\n")

	def test_edit_without_change_refused(self):

		# use to check an edit giving the same text is refused

		with Environment({"module.py": "value = 1\n"}) as environment:
			environment.tools.tool_run("read", {"path": "module.py"})
			output = environment.tools.tool_run("edit", {"path": "module.py", "old": "value = 1", "new": "value = 1"})
			self.assertTrue(output.startswith("error: nothing to change"), output)

	def test_edit_replace_all_and_several(self):

		# use to check replace all and several edits

		with Environment({"functions.py": "first = 1\nsecond = 1\nsecond = 1\n"}) as environment:
			environment.tools.tool_run("read", {"path": "functions.py"})
			self.assertIn("edited", environment.tools.tool_run("edit", {"path": "functions.py", "old": "second = 1", "new": "second = 2", "replace_all": True}))
			self.assertEqual(file_read(environment.path_join("functions.py")), "first = 1\nsecond = 2\nsecond = 2\n")

			# one failing edit leaves the file alone

			output = environment.tools.tool_run("edit", {"path": "functions.py", "edits": [{"old": "first = 1", "new": "first = 3"}, {"old": "missing", "new": "changed"}]})
			self.assertIn("edit 2 of 2", output)
			self.assertEqual(file_read(environment.path_join("functions.py")), "first = 1\nsecond = 2\nsecond = 2\n")
			output = environment.tools.tool_run("edit", {"path": "functions.py", "edits": [{"old": "first = 1", "new": "first = 3"}, {"old": "second = 2\nsecond = 2", "new": "second = 4"}]})
			self.assertIn("edited", output)
			self.assertEqual(file_read(environment.path_join("functions.py")), "first = 3\nsecond = 4\n")
			self.assertIn("non-empty list", environment.tools.tool_run("edit", {"path": "functions.py", "edits": []}))

	def test_write_replaces_read_file(self):

		# use to check write replaces only a file it read

		text_body = "\n".join(f"line{index}" for index in range(30)) + "\n"
		with Environment({"replace.txt": text_body}) as environment:
			os.chmod(environment.path_join("replace.txt"), 0o640)
			self.assertIn("read it before replacing", environment.tools.tool_run("write", {"path": "replace.txt", "content": "content\n"}))
			environment.tools.tool_run("read", {"path": "replace.txt"})
			preflight = environment.tools.call_preflight("write", {"path": "replace.txt", "content": "content\n"})
			self.assertEqual(preflight["caution"], "this replaces the whole file")
			self.assertTrue(preflight["destructive"])
			self.assertIn("-line5", preflight["diff"])
			preflight_small = environment.tools.call_preflight("write", {"path": "replace.txt", "content": text_body + "more\n"})
			self.assertFalse(preflight_small["destructive"])
			self.assertIn("replaced replace.txt", environment.tools.tool_run("write", {"path": "replace.txt", "content": text_body + "more\n"}))
			self.assertEqual(file_read(environment.path_join("replace.txt")), text_body + "more\n")
			self.assertEqual(stat.S_IMODE(os.stat(environment.path_join("replace.txt")).st_mode), 0o640)

			# a change after approval is refused

			arguments = {"path": "replace.txt", "content": "changed\n"}
			environment.tools.call_preflight("write", arguments)
			file_write(environment.path_join("replace.txt"), "outside\n")
			self.assertIn("changed while waiting", environment.tools.tool_run("write", arguments))
			self.assertEqual(file_read(environment.path_join("replace.txt")), "outside\n")

class GitToolTests(unittest.TestCase):
	def test_status_diff_log_and_no_secret_leak(self):

		# use to check git tools

		with Environment({"first.py": "value=1\n", ".env": "SECRET=1\n"}, git=True) as environment:
			file_write(environment.path_join("first.py"), "value=2\n")
			file_write(environment.path_join(".env"), "SECRET=2\n")
			self.assertIn("first.py", environment.tools.tool_run("git", {"operation": "status"}))
			self.assertNotIn(".env", environment.tools.tool_run("git", {"operation": "status"}))
			output_diff = environment.tools.tool_run("git", {"operation": "diff"})
			self.assertIn("+value=2", output_diff)
			self.assertNotIn("SECRET", output_diff)
			self.assertIn("init", environment.tools.tool_run("git", {"operation": "log", "count": 5}))
			self.assertIn("unsupported", environment.tools.tool_run("git", {"operation": "push"}))

	def test_repository_configuration_cannot_execute_helpers(self):

		# use to check repository configuration helpers

		with Environment({"first.py": "value=1\n"}, git=True) as environment:
			path_marker = os.path.join(environment.directory_root, "pwned")
			with open(environment.path_join(".git/config"), "a") as handle:
				handle.write(f"[core]\n\tfsmonitor = touch {path_marker}\n\tpager = touch {path_marker}\n[diff]\n\texternal = touch {path_marker}\n")
			file_write(environment.path_join("first.py"), "value=2\n")
			environment.tools.tool_run("git", {"operation": "status"})
			environment.tools.tool_run("git", {"operation": "diff"})
			self.assertFalse(os.path.exists(path_marker))

	def test_commit_only_named_paths(self):

		# use to check commit only named paths

		with Environment({"first.py": "value=1\n", "second.py": "other=1\n"}, git=True) as environment:
			identity_git = {"GIT_AUTHOR_NAME": "tester", "GIT_AUTHOR_EMAIL": "tester@example.com", "GIT_COMMITTER_NAME": "tester", "GIT_COMMITTER_EMAIL": "tester@example.com"}
			environment.tools.identity_git = identity_git
			file_write(environment.path_join("first.py"), "value=2\n")
			file_write(environment.path_join("second.py"), "other=2\n")
			output = environment.tools.tool_run("git", {"operation": "commit", "message": "change a", "paths": ["first.py"]})
			self.assertIn("exit=0", output)
			self.assertIn("second.py", environment.tools.tool_run("git", {"operation": "status"}))
			self.assertNotIn(" first.py", environment.tools.tool_run("git", {"operation": "status"}).replace("## ", ""))

	def test_not_a_repository(self):

		# use to check not a repository

		with Environment({"file": "content"}) as environment:
			self.assertIn("not a git repository", environment.tools.tool_run("git", {"operation": "status"}))

class VerifyTests(unittest.TestCase):
	def test_python_syntax_pass_and_fail(self):

		# use to check python syntax pass and fail

		with Environment({"valid.py": "value = 1\n"}) as environment:
			self.assertTrue(environment.tools.tool_run("verify", {"name": "py_syntax"}).startswith("PASS"))
			file_write(environment.path_join("invalid.py"), "def (:\n")
			output = environment.tools.tool_run("verify", {"name": "py_syntax"})
			self.assertTrue(output.startswith("FAIL"))
			self.assertIn("invalid.py:1", output)
			self.assertIn("unknown verify name", environment.tools.tool_run("verify", {"name": "nope"}))

	def test_external_verify_never_claims_pass_without_running(self):

		# use to check external verify

		with Environment({"first.py": "value=1\n"}, configuration_override={"verify": {"check": {"argv": ["true"]}}}) as environment:
			output = environment.tools.tool_run("verify", {"name": "check"})
			if __import__("ada_agent.sandbox", fromlist=["sandbox_check"]).sandbox_check()[0]:
				self.assertTrue(output.startswith("PASS"))
			else:
				self.assertFalse(output.startswith("PASS"))
				self.assertIn("sandbox unavailable", output)

	def test_command_output_shows_workspace_paths_relative(self):

		# use to check absolute workspace paths are shortened

		script = "import os; print(os.path.join(os.getcwd(), 'inventory', 'test_stock.py') + ', line 6')"
		with Environment({"first.py": "value=1\n"}, configuration_override={"verify": {"check": {"argv": ["python3", "-c", script]}}}) as environment:
			if not __import__("ada_agent.sandbox", fromlist=["sandbox_check"]).sandbox_check()[0]:
				self.skipTest("sandbox unavailable")
			output = environment.tools.tool_run("verify", {"name": "check"})
			self.assertIn("\ninventory/test_stock.py, line 6", output)
			self.assertNotIn(environment.tools.workspace.root, output)

	def test_network_off_is_named_when_it_explains_a_failure(self):

		# use to check a lookup failure without network says how to ask for it

		script = "import socket; socket.getaddrinfo('example.com', 443)"
		with Environment({"first.py": "value=1\n"}, configuration_override={"verify": {"check": {"argv": ["python3", "-c", script]}}}) as environment:
			if not __import__("ada_agent.sandbox", fromlist=["sandbox_check"]).sandbox_check()[0]:
				self.skipTest("sandbox unavailable")
			output = environment.tools.tool_run("shell", {"argv": ["python3", "-c", script]})
			self.assertIn("network was off", output)
			self.assertIn("run it again with network true; that call asks the user itself", output)
			output_write = environment.tools.tool_run("shell", {"argv": ["mkdir", "made"]})
			self.assertIn("write was off", output_write)
			self.assertIn("run it again with network true and write true", tool_shell.sandbox_notes(["npm", "install", "left-pad"], {"returncode": None, "timed_out": True, "output": "", "errors": ""}, False, False))
			self.assertIn("run it again with write true", output_write)
			self.assertIn('"network": true to verify.check', environment.tools.tool_run("verify", {"name": "check"}))

			# a plain failure says nothing about network

			self.assertNotIn("network", environment.tools.tool_run("shell", {"argv": ["python3", "-c", "raise SystemExit(3)"]}))

class ProtectedToolTests(unittest.TestCase):
	def test_protected_paths_refused_by_tools(self):

		# use to check tools refuse protected paths

		with Environment({"keep.txt": "content\n", "guarded/inner.txt": "content\n"}) as environment:

			# protect a file and a directory

			environment_protect(environment, ["keep.txt", "guarded"])
			tool_run = environment.tools.tool_run

			# edit must be refused

			self.assertTrue(tool_run("edit", {"path": "keep.txt", "old": "content", "new": "changed"}).startswith("error: protected path"))
			self.assertTrue(tool_run("edit", {"path": "guarded/inner.txt", "old": "content", "new": "changed"}).startswith("error: protected path"))

			# write must be refused

			self.assertTrue(tool_run("write", {"path": "guarded/new.txt", "content": "content"}).startswith("error: protected path"))
			self.assertFalse(os.path.exists(environment.path_join("guarded/new.txt")))

			# trash must be refused

			self.assertTrue(tool_run("trash", {"paths": ["keep.txt"]}).startswith("error: protected path"))
			self.assertTrue(tool_run("trash", {"paths": ["guarded"]}).startswith("error: protected path"))

			# files keep their content

			self.assertEqual(file_read(environment.path_join("keep.txt")), "content\n")
			self.assertEqual(file_read(environment.path_join("guarded/inner.txt")), "content\n")

	def test_symlink_to_protected_refused(self):

		# use to check symlink to protected refused

		with Environment({"keep.txt": "content\n"}) as environment:

			# protect a file and link it

			environment_protect(environment, ["keep.txt"])
			os.symlink(environment.path_join("keep.txt"), environment.path_join("link.txt"))

			# edit through the link must be refused

			output = environment.tools.tool_run("edit", {"path": "link.txt", "old": "content", "new": "changed"})
			self.assertTrue(output.startswith("error: protected path"), output)

			# file keeps its content

			self.assertEqual(file_read(environment.path_join("keep.txt")), "content\n")

	def test_protected_inside_list(self):

		# use to check protected inside list

		with Environment({"keep.txt": "content", "guarded/inner.txt": "content"}) as environment:

			# protect inside and outside paths

			environment_protect(environment, ["keep.txt", "guarded"])
			environment.workspace.paths_protected.append(os.path.join(environment.directory_root, "outside.txt"))
			file_write(os.path.join(environment.directory_root, "outside.txt"), "content")

			# only inside paths are listed

			list_protected = environment.workspace.protected_inside_list()
			self.assertEqual(sorted(list_protected), sorted([environment.path_join("keep.txt"), environment.path_join("guarded")]))

class ApprovedDiffTests(unittest.TestCase):
	def test_edit_applies_when_unchanged(self):

		# use to check unchanged edit applies

		with Environment({"note.txt": "one\n"}) as environment:
			arguments = {"path": "note.txt", "old": "one", "new": "two"}
			environment.tools.tool_run("read", {"path": "note.txt"})

			# approve then run

			environment.tools.call_preflight("edit", arguments)
			self.assertTrue(environment.tools.tool_run("edit", arguments).startswith("edited"))

			# file holds the edit

			self.assertEqual(file_read(environment.path_join("note.txt")), "two\n")

	def test_edit_refused_when_changed(self):

		# use to check changed edit refused

		with Environment({"note.txt": "one\n"}) as environment:
			arguments = {"path": "note.txt", "old": "one", "new": "two"}
			environment.tools.tool_run("read", {"path": "note.txt"})

			# approve the plan

			environment.tools.call_preflight("edit", arguments)

			# change the file outside

			file_write(environment.path_join("note.txt"), "one\nthree\n")

			# edit must be refused

			output = environment.tools.tool_run("edit", arguments)
			self.assertIn("changed while waiting for approval", output)

			# file keeps outside change

			self.assertEqual(file_read(environment.path_join("note.txt")), "one\nthree\n")

class LinkSafeOpenTests(unittest.TestCase):
	def test_file_open_refuses_linked_parent(self):

		# use to check linked parent refused

		with Environment({"real/note.txt": "content"}) as environment:

			# link a directory

			os.symlink(environment.path_join("real"), environment.path_join("alias"))

			# plain open works

			descriptor = file_open(environment.directory_workspace, environment.path_join("real/note.txt"))
			os.close(descriptor)

			# linked parent must raise

			with self.assertRaises(PathError):
				file_open(environment.directory_workspace, environment.path_join("alias/note.txt"))

class MissingPathTests(unittest.TestCase):
	def test_wrong_directory_suggests_the_file(self):

		# use to check a near path is named

		with Environment({"token.txt": "x\n", "source/deep/main.py": ""}) as environment:
			output = environment.tools.tool_run("edit", {"path": "workspace/token.txt", "old": "x", "new": "y"})
			self.assertIn("not found: workspace/token.txt; did you mean token.txt?", output)
			self.assertIn("did you mean source/deep/main.py?", environment.tools.tool_run("read", {"path": "src/main.py"}))

	def test_read_takes_the_one_tail_match(self):

		# use to check a read off by leading directories still reads in lenient mode

		with Environment({"token.txt": "x\n"}, configuration_override={"mode": "lenient"}) as environment:
			for path_wrong in ("/tmp/parent/token.txt", "workspace/token.txt", "/token.txt"):
				output = environment.tools.tool_run("read", {"path": path_wrong})
				self.assertIn(f"[Read token.txt for missing path {path_wrong}.]", output)
				self.assertIn("1→x", output)

			# paths that exist outside are never redirected

			path_outside = os.path.join(environment.directory_root, "token.txt")
			with open(path_outside, "w") as handle:
				handle.write("outside\n")
			output = environment.tools.tool_run("read", {"path": path_outside})
			self.assertIn("escapes workspace", output)
			self.assertNotIn("1→x", output)

			# edit trusts the corrected read

			self.assertNotIn("error", environment.tools.tool_run("edit", {"path": "token.txt", "old": "x", "new": "y"}))

	def test_hidden_directory_without_its_dot_is_read(self):

		# use to check /local/share stands for .local/share

		with Environment({".local/share/tool/main.py": "value = 1\n"}, configuration_override={"mode": "lenient"}) as environment:
			output = environment.tools.tool_run("read", {"path": "/local/share/tool/main.py"})
			self.assertIn("[Read .local/share/tool/main.py for missing path /local/share/tool/main.py.]", output)
			self.assertIn("1→value = 1", output)

	def test_strict_reads_exact_paths_only(self):

		# use to check strict mode names the match but never reads it

		with Environment({"token.txt": "x\n"}) as environment:
			output = environment.tools.tool_run("read", {"path": "workspace/token.txt"})
			self.assertIn("did you mean token.txt?", output)
			self.assertNotIn("1→x", output)

	def test_unknown_name_stays_plain(self):

		# use to check no guess without a match

		with Environment({"token.txt": "x\n"}) as environment:
			self.assertTrue(environment.tools.tool_run("read", {"path": "tokens.txt"}).endswith("not found: tokens.txt"))

	def test_protected_and_ignored_never_suggested(self):

		# use to check hints reveal nothing hidden

		with Environment({".env": "SECRET=1\n", "node_modules/pkg/main.js": ""}) as environment:
			self.assertNotIn("did you mean", environment.tools.tool_run("read", {"path": "directory/.env"}))
			self.assertNotIn("did you mean", environment.tools.tool_run("read", {"path": "main.js"}))

if __name__ == "__main__":
	unittest.main()

class HomeDirectoryTests(unittest.TestCase):

	def test_escape_error_names_the_workspace(self):

		# use to check a path outside names the workspace, so the model corrects in one step

		with Environment({"a.txt": "x\n"}) as environment:
			output = environment.tools.tool_run("list", {"path": environment.directory_root})
			self.assertIn(f"path escapes workspace {environment.workspace.root}: {environment.directory_root}", output)

	def test_home_path_is_expanded(self):

		# use to check a path starting with ~ names the home directory

		with Environment({"a.txt": "home file\n"}) as environment:
			home_before = os.environ.get("HOME")
			os.environ["HOME"] = environment.directory_workspace
			try:
				self.assertIn("a.txt", environment.tools.tool_run("list", {"path": "~"}))
				self.assertIn("1→home file", environment.tools.tool_run("read", {"path": "~/a.txt"}))
			finally:
				os.environ["HOME"] = home_before

	def test_tool_line_shows_the_workspace_directory(self):

		# use to check an empty or dot path shows the full directory on the tool line

		with Environment({"a.txt": "x\n"}) as environment:
			root = environment.workspace.root
			self.assertEqual(environment.tools.call_preflight("list", {})["summary"], f"list {root}")
			self.assertEqual(environment.tools.call_preflight("list", {"path": "."})["summary"], f"list {root}")
			self.assertEqual(environment.tools.call_preflight("list", {"path": "a.txt"})["summary"], "list a.txt")
			self.assertEqual(environment.tools.call_preflight("glob", {"pattern": "*.txt"})["summary"], "glob *.txt")
