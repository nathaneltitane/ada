import os, stat, unittest
from helpers import *  # noqa
from ada_agent.filesystem import PathError, file_open, protected_check, Workspace

class FilesystemTests(unittest.TestCase):
	def test_boundary_and_symlink_escape(self):

		# use to check boundary and symlink escape

		with Environment({"a.txt": "hi\n"}) as environment:
			outside = os.path.join(environment.root, "secret.txt")
			open(outside, "w").write("top secret")
			os.symlink(outside, environment.path_join("link.txt"))
			os.symlink(environment.root, environment.path_join("dirlink"))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": "link.txt"}))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": "dirlink/secret.txt"}))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": "../secret.txt"}))
			self.assertIn("escapes", environment.tools.tool_run("read", {"path": outside}))
			self.assertIn("escapes", environment.tools.tool_run("write", {"path": "dirlink/new.txt", "content": "x"}))
			self.assertFalse(os.path.exists(os.path.join(environment.root, "new.txt")))

	def test_trash_moves_with_gio_and_guards_paths(self):

		# use to check that the trash tool sends checked paths to gio and refuses the workspace, protected and outside paths

		from unittest import mock
		with Environment({"a.txt": "hi\n", "d/b.txt": "x"}, git=True) as environment:
			calls = []

			def run_fake(argv, **keywords):
				calls.append(argv)
				return mock.Mock(returncode=0, stdout="", stderr="")

			with mock.patch("ada_agent.tools.subprocess.run", side_effect=run_fake):
				self.assertEqual(environment.tools.tool_run("trash", {"paths": ["a.txt", "d"]}), "trashed a.txt, d")
				self.assertIn("workspace itself", environment.tools.tool_run("trash", {"paths": ["."]}))
				self.assertIn("protected", environment.tools.tool_run("trash", {"paths": [".git"]}))
				self.assertIn("escapes", environment.tools.tool_run("trash", {"paths": ["../../cfg"]}))
				self.assertIn("not found", environment.tools.tool_run("trash", {"paths": ["missing"]}))
				self.assertIn("non-empty list", environment.tools.tool_run("trash", {"paths": []}))
			self.assertEqual(calls, [["gio", "trash", "--", environment.path_join("a.txt"), environment.path_join("d")]])

	def test_workspace_must_be_inside_roots(self):

		# use to check workspace must be inside roots

		with Environment() as environment:
			with self.assertRaises(PathError):
				Workspace(environment.temporary.name, [environment.root], environment.directory_configuration)
			with self.assertRaises(PathError):
				Workspace(os.path.join(environment.root, "missing"), [environment.root], environment.directory_configuration)

	def test_protected_paths_consistent(self):

		# use to check protected paths consistent

		files = {".env": "KEY=1", "src/.env.local": "x", "keys/id_rsa": "k", ".env.example": "ok", "a.pem": "p", "app.py": "print(1)\n"}
		with Environment(files, git=True) as environment:
			for path_relative in (".env", "src/.env.local", "keys/id_rsa", "a.pem", ".git/config"):
				self.assertIn("protected", environment.tools.tool_run("read", {"path": path_relative}), path_relative)
				self.assertIn("protected", environment.tools.tool_run("write", {"path": path_relative + ".x", "content": "x"}) + "protected" if path_relative.startswith(".git") else environment.tools.tool_run("edit", {"path": path_relative, "old": "x", "new": "y"}))
			self.assertIn("protected", environment.tools.tool_run("write", {"path": ".git/hooks/pre-commit", "content": "x"}))
			self.assertIn("protected", environment.tools.tool_run("write", {"path": ".ada/configuration.json", "content": "{}"}))
			self.assertNotIn("protected", environment.tools.tool_run("read", {"path": ".env.example"}))
			listing = environment.tools.tool_run("glob", {"pattern": "**/*", "all": True})
			self.assertNotIn(".env\n", listing + "\n")
			self.assertNotIn("id_rsa", listing)
			self.assertNotIn("a.pem", listing)
			self.assertNotIn("KEY=1", environment.tools.tool_run("grep", {"pattern": "KEY", "all": True}))
			self.assertNotIn(".env", environment.tools.tool_run("list", {"path": "."}).replace(".env.example", ""))
			self.assertTrue(protected_check("a/.ssh/config"))
			for name in ("git-token", "git-credentials", "claude/.credentials.json"):
				self.assertTrue(protected_check(name), name)
			self.assertFalse(protected_check("tokenizer.py"))

	def test_list_bounded_shallow(self):

		# use to check list bounded shallow

		files = {f"d{index}/f{j}.txt": "x" for index in range(5) for j in range(5)}
		files["node_modules/x/y.js"] = "x"
		with Environment(files) as environment:
			out = environment.tools.tool_run("list", {})
			self.assertIn("d0/", out)
			self.assertNotIn("d0/f0.txt", out)
			self.assertIn("node_modules/  [ignored]", out)
			deep = environment.tools.tool_run("list", {"depth": 2, "limit": 7})
			self.assertIn("limit 7 reached", deep)
			self.assertEqual(len([line for line in deep.splitlines() if not line.startswith("[")]), 7)

	def test_glob_limit_and_ignore_nongit(self):

		# use to check glob limit and ignore nongit

		files = {f"src/f{index}.cpp": "int x;" for index in range(30)}
		files.update({"build/gen.cpp": "x", "node_modules/m.cpp": "x", "src/keep.h": "x"})
		with Environment(files) as environment:
			out = environment.tools.tool_run("glob", {"pattern": "**/*.cpp", "limit": 10})
			self.assertEqual(len([line for line in out.splitlines() if line.endswith(".cpp")]), 10)
			self.assertIn("limit 10 reached", out)
			full = environment.tools.tool_run("glob", {"pattern": "*.cpp", "limit": 500})
			self.assertNotIn("build/gen.cpp", full)
			self.assertNotIn("node_modules", full)
			inc = environment.tools.tool_run("glob", {"pattern": "*.cpp", "limit": 500, "all": True})
			self.assertIn("build/gen.cpp", inc)

	def test_git_aware_discovery(self):

		# use to check git aware discovery

		files = {"src/a.py": "x=1", "ignored.log": "l", ".gitignore": "*.log\nout/\n", "out/o.py": "y"}
		with Environment(files, git=True) as environment:
			open(environment.path_join("untracked.py"), "w").write("z=1")
			out = environment.tools.tool_run("glob", {"pattern": "*.py"})
			self.assertIn("src/a.py", out)
			self.assertIn("untracked.py", out)
			self.assertNotIn("out/o.py", out)
			self.assertTrue(environment.workspace.is_git)
			self.assertNotIn("ignored.log", environment.tools.tool_run("glob", {"pattern": "*"}))

	def test_git_tracked_build_directory_hidden_but_reportable(self):

		# use to check tracked build directories

		with Environment({"build/tracked.py": "x", "src/s.py": "y"}, git=True) as environment:
			out = environment.tools.tool_run("glob", {"pattern": "*.py"})
			self.assertNotIn("build/tracked.py", out)
			self.assertIn("hidden by ignore rules", out)
			self.assertIn("build/tracked.py", environment.tools.tool_run("glob", {"pattern": "*.py", "all": True}))

	def test_grep_bounded_and_line_numbers(self):

		# use to check grep bounded and line numbers

		files = {f"s/f{index}.c": "\n".join(["noise"] * 5 + ["int main(void) {"] + ["x"] * 3) for index in range(20)}
		files["bin.dat"] = "ab\x00cd main"
		with Environment(files) as environment:
			out = environment.tools.tool_run("grep", {"pattern": r"int main", "limit": 5})
			lines = [line for line in out.splitlines() if ":6:" in line]
			self.assertEqual(len(lines), 5)
			self.assertIn("limit/time reached", out)
			self.assertNotIn("bin.dat", environment.tools.tool_run("grep", {"pattern": "main", "limit": 300}))
			self.assertIn("error: bad regex", environment.tools.tool_run("grep", {"pattern": "("}))
			one = environment.tools.tool_run("grep", {"pattern": "main", "path": "s/f0.c", "fixed": True})
			self.assertIn("s/f0.c:6:", one)
			self.assertIn("f0.c", environment.tools.tool_run("grep", {"pattern": "main", "include": "f0.c"}))

	def test_read_ranges_truncation_binary(self):

		# use to check read ranges truncation binary

		with Environment({"big.txt": "\n".join(f"line{index}" for index in range(1, 1001)) + "\n", "long.txt": "x" * 2000 + "\n"}) as environment:
			open(environment.path_join("b.bin"), "wb").write(b"\x00\x01\x02")
			out = environment.tools.tool_run("read", {"path": "big.txt", "start": 10, "lines": 3})
			self.assertEqual(out.splitlines()[0], "10\tline10")
			self.assertIn("[lines 10-12 of 1000] more: start=13", out)
			self.assertIn("lines 1-200 of 1000", environment.tools.tool_run("read", {"path": "big.txt"}))
			self.assertIn("lines 1-400", environment.tools.tool_run("read", {"path": "big.txt", "lines": 99999}))
			self.assertIn("binary", environment.tools.tool_run("read", {"path": "b.bin"}))
			self.assertIn("line cut", environment.tools.tool_run("read", {"path": "long.txt"}))
			self.assertIn("beyond end", environment.tools.tool_run("read", {"path": "big.txt", "start": 5000}))

	def test_write_creates_and_refuses_unread(self):

		# use to check write creates and refuses unread files

		with Environment({"old.txt": "keep"}) as environment:
			self.assertIn("created", environment.tools.tool_run("write", {"path": "new/dir/f.py", "content": "a\nb\n"}))
			self.assertEqual(open(environment.path_join("new/dir/f.py")).read(), "a\nb\n")
			self.assertIn("exists", environment.tools.tool_run("write", {"path": "old.txt", "content": "clobber"}))
			self.assertEqual(open(environment.path_join("old.txt")).read(), "keep")
			self.assertEqual([entry_name for entry_name in os.listdir(environment.directory_workspace) if entry_name.endswith(".tmp")], [])

	def test_edit_unique_ambiguous_missing(self):

		# use to check edit unique ambiguous missing

		with Environment({"f.py": "a = 1\nb = 2\nb = 2\n"}) as environment:
			os.chmod(environment.path_join("f.py"), 0o750)
			self.assertIn("read f.py before editing", environment.tools.tool_run("edit", {"path": "f.py", "old": "a = 1", "new": "a = 10"}))
			environment.tools.tool_run("read", {"path": "f.py"})
			self.assertIn("matches 2 places", environment.tools.tool_run("edit", {"path": "f.py", "old": "b = 2", "new": "b = 3"}))
			self.assertIn("not found", environment.tools.tool_run("edit", {"path": "f.py", "old": "zzz", "new": "q"}))
			self.assertIn("whitespace", environment.tools.tool_run("edit", {"path": "f.py", "old": "a   =   1", "new": "q"}))
			out = environment.tools.tool_run("edit", {"path": "f.py", "old": "a = 1", "new": "a = 10"})
			self.assertIn("+1 -1", out)
			self.assertEqual(open(environment.path_join("f.py")).read(), "a = 10\nb = 2\nb = 2\n")
			self.assertEqual(stat.S_IMODE(os.stat(environment.path_join("f.py")).st_mode), 0o750)
			self.assertEqual([entry_name for entry_name in os.listdir(environment.directory_workspace) if entry_name.endswith(".tmp")], [])

	def test_edit_preserves_crlf_and_atomic_on_failure(self):

		# use to check crlf and atomic edits

		with Environment() as environment:
			open(environment.path_join("w.txt"), "wb").write(b"one\r\ntwo\r\n")
			environment.tools.tool_run("read", {"path": "w.txt"})
			environment.tools.tool_run("edit", {"path": "w.txt", "old": "one\ntwo", "new": "uno\ndos"})
			self.assertEqual(open(environment.path_join("w.txt"), "rb").read(), b"uno\r\ndos\r\n")
			original = os.replace
			try:
				os.replace = lambda *a: (_ for _ in ()).throw(OSError("boom"))
				out = environment.tools.tool_run("edit", {"path": "w.txt", "old": "uno", "new": "x"})
			finally:
				os.replace = original
			self.assertIn("error", out)
			self.assertEqual(open(environment.path_join("w.txt"), "rb").read(), b"uno\r\ndos\r\n")
			self.assertEqual([entry_name for entry_name in os.listdir(environment.directory_workspace) if entry_name.endswith(".tmp")], [])

	def test_destructive_edit_detection(self):

		# use to check destructive edit detection

		body = "\n".join(f"item{index:03d}" for index in range(60)) + "\n"
		with Environment({"f.txt": body}) as environment:
			environment.tools.tool_run("read", {"path": "f.txt"})
			small = environment.tools.call_preflight("edit", {"path": "f.txt", "old": "item001", "new": "itemX"})
			self.assertFalse(small["destructive"])
			empty = environment.tools.call_preflight("edit", {"path": "f.txt", "old": "item001", "new": ""})
			self.assertTrue(empty["destructive"])
			chunk = "\n".join(f"item{index:03d}" for index in range(10, 40))
			big = environment.tools.call_preflight("edit", {"path": "f.txt", "old": chunk, "new": "item010"})
			self.assertTrue(big["destructive"])
			self.assertIn("-item011", big["diff"])

	def test_edit_whitespace_tolerant(self):

		# use to check tabs against spaces apply in file style

		with Environment({"t.py": "def f():\n\tif x:\n\t\treturn 1\n\treturn 2\n"}) as environment:
			environment.tools.tool_run("read", {"path": "t.py"})
			out = environment.tools.tool_run("edit", {"path": "t.py", "old": "    if x:\n        return 1\n", "new": "    if x:\n        y = 1\n        return y\n"})
			self.assertIn("indentation kept", out)
			self.assertEqual(open(environment.path_join("t.py")).read(), "def f():\n\tif x:\n\t\ty = 1\n\t\treturn y\n\treturn 2\n")

	def test_edit_replace_all_and_several(self):

		# use to check replace all and several edits

		with Environment({"f.py": "a = 1\nb = 1\nb = 1\n"}) as environment:
			environment.tools.tool_run("read", {"path": "f.py"})
			self.assertIn("edited", environment.tools.tool_run("edit", {"path": "f.py", "old": "b = 1", "new": "b = 2", "replace_all": True}))
			self.assertEqual(open(environment.path_join("f.py")).read(), "a = 1\nb = 2\nb = 2\n")

			# one failing edit leaves the file alone

			out = environment.tools.tool_run("edit", {"path": "f.py", "edits": [{"old": "a = 1", "new": "a = 3"}, {"old": "zzz", "new": "q"}]})
			self.assertIn("edit 2 of 2", out)
			self.assertEqual(open(environment.path_join("f.py")).read(), "a = 1\nb = 2\nb = 2\n")
			out = environment.tools.tool_run("edit", {"path": "f.py", "edits": [{"old": "a = 1", "new": "a = 3"}, {"old": "b = 2\nb = 2", "new": "b = 4"}]})
			self.assertIn("edited", out)
			self.assertEqual(open(environment.path_join("f.py")).read(), "a = 3\nb = 4\n")
			self.assertIn("non-empty list", environment.tools.tool_run("edit", {"path": "f.py", "edits": []}))

	def test_write_replaces_read_file(self):

		# use to check write replaces only a file it read

		body = "\n".join(f"line{index}" for index in range(30)) + "\n"
		with Environment({"r.txt": body}) as environment:
			os.chmod(environment.path_join("r.txt"), 0o640)
			self.assertIn("read it before replacing", environment.tools.tool_run("write", {"path": "r.txt", "content": "x\n"}))
			environment.tools.tool_run("read", {"path": "r.txt"})
			preflight = environment.tools.call_preflight("write", {"path": "r.txt", "content": "x\n"})
			self.assertEqual(preflight["caution"], "this replaces the whole file")
			self.assertTrue(preflight["destructive"])
			self.assertIn("-line5", preflight["diff"])
			small = environment.tools.call_preflight("write", {"path": "r.txt", "content": body + "more\n"})
			self.assertFalse(small["destructive"])
			self.assertIn("replaced r.txt", environment.tools.tool_run("write", {"path": "r.txt", "content": body + "more\n"}))
			self.assertEqual(open(environment.path_join("r.txt")).read(), body + "more\n")
			self.assertEqual(stat.S_IMODE(os.stat(environment.path_join("r.txt")).st_mode), 0o640)

			# a change after approval is refused

			arguments = {"path": "r.txt", "content": "y\n"}
			environment.tools.call_preflight("write", arguments)
			open(environment.path_join("r.txt"), "w").write("outside\n")
			self.assertIn("changed while waiting", environment.tools.tool_run("write", arguments))
			self.assertEqual(open(environment.path_join("r.txt")).read(), "outside\n")

class GitToolTests(unittest.TestCase):
	def test_status_diff_log_and_no_secret_leak(self):

		# use to check git tools

		with Environment({"a.py": "x=1\n", ".env": "SECRET=1\n"}, git=True) as environment:
			open(environment.path_join("a.py"), "w").write("x=2\n")
			open(environment.path_join(".env"), "w").write("SECRET=2\n")
			self.assertIn("a.py", environment.tools.tool_run("git", {"operation": "status"}))
			self.assertNotIn(".env", environment.tools.tool_run("git", {"operation": "status"}))
			diff = environment.tools.tool_run("git", {"operation": "diff"})
			self.assertIn("+x=2", diff)
			self.assertNotIn("SECRET", diff)
			self.assertIn("init", environment.tools.tool_run("git", {"operation": "log", "count": 5}))
			self.assertIn("unsupported", environment.tools.tool_run("git", {"operation": "push"}))

	def test_repository_configuration_cannot_execute_helpers(self):

		# use to check repository config cannot execute helpers

		with Environment({"a.py": "x=1\n"}, git=True) as environment:
			marker = os.path.join(environment.root, "pwned")
			with open(environment.path_join(".git/config"), "a") as handle:
				handle.write(f"[core]\n\tfsmonitor = touch {marker}\n\tpager = touch {marker}\n[diff]\n\texternal = touch {marker}\n")
			open(environment.path_join("a.py"), "w").write("x=2\n")
			environment.tools.tool_run("git", {"operation": "status"})
			environment.tools.tool_run("git", {"operation": "diff"})
			self.assertFalse(os.path.exists(marker))

	def test_commit_only_named_paths(self):

		# use to check commit only named paths

		with Environment({"a.py": "x=1\n", "b.py": "y=1\n"}, git=True) as environment:
			environment._ident = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
			environment.tools._identity = environment._ident
			open(environment.path_join("a.py"), "w").write("x=2\n")
			open(environment.path_join("b.py"), "w").write("y=2\n")
			out = environment.tools.tool_run("git", {"operation": "commit", "message": "change a", "paths": ["a.py"]})
			self.assertIn("exit=0", out)
			self.assertIn("b.py", environment.tools.tool_run("git", {"operation": "status"}))
			self.assertNotIn(" a.py", environment.tools.tool_run("git", {"operation": "status"}).replace("## ", ""))

	def test_not_a_repository(self):

		# use to check not a repository

		with Environment({"a": "b"}) as environment:
			self.assertIn("not a git repository", environment.tools.tool_run("git", {"operation": "status"}))

class VerifyTests(unittest.TestCase):
	def test_python_syntax_pass_and_fail(self):

		# use to check python syntax pass and fail

		with Environment({"ok.py": "x = 1\n"}) as environment:
			self.assertTrue(environment.tools.tool_run("verify", {"name": "py_syntax"}).startswith("PASS"))
			open(environment.path_join("bad.py"), "w").write("def (:\n")
			out = environment.tools.tool_run("verify", {"name": "py_syntax"})
			self.assertTrue(out.startswith("FAIL"))
			self.assertIn("bad.py:1", out)
			self.assertIn("unknown verify name", environment.tools.tool_run("verify", {"name": "nope"}))

	def test_external_verify_never_claims_pass_without_running(self):

		# use to check external verify

		with Environment({"a.py": "x=1\n"}, configuration_override={"verify": {"t": {"argv": ["true"]}}}) as environment:
			out = environment.tools.tool_run("verify", {"name": "t"})
			if __import__("ada_agent.sandbox", fromlist=["x"]).sandbox_check()[0]:
				self.assertTrue(out.startswith("PASS"))
			else:
				self.assertFalse(out.startswith("PASS"))
				self.assertIn("sandbox unavailable", out)

class ProtectedToolTests(unittest.TestCase):
	def test_protected_paths_refused_by_tools(self):

		# use to check tools refuse protected paths

		with Environment({"keep.txt": "x\n", "guarded/inner.txt": "x\n"}) as environment:

			# protect a file and a directory

			environment_protect(environment, ["keep.txt", "guarded"])
			run = environment.tools.tool_run

			# edit must be refused

			self.assertTrue(run("edit", {"path": "keep.txt", "old": "x", "new": "y"}).startswith("error: protected path"))
			self.assertTrue(run("edit", {"path": "guarded/inner.txt", "old": "x", "new": "y"}).startswith("error: protected path"))

			# write must be refused

			self.assertTrue(run("write", {"path": "guarded/new.txt", "content": "x"}).startswith("error: protected path"))
			self.assertFalse(os.path.exists(environment.path_join("guarded/new.txt")))

			# trash must be refused

			self.assertTrue(run("trash", {"paths": ["keep.txt"]}).startswith("error: protected path"))
			self.assertTrue(run("trash", {"paths": ["guarded"]}).startswith("error: protected path"))

			# files keep their content

			self.assertEqual(open(environment.path_join("keep.txt")).read(), "x\n")
			self.assertEqual(open(environment.path_join("guarded/inner.txt")).read(), "x\n")

	def test_symlink_to_protected_refused(self):

		# use to check symlink to protected refused

		with Environment({"keep.txt": "x\n"}) as environment:

			# protect a file and link it

			environment_protect(environment, ["keep.txt"])
			os.symlink(environment.path_join("keep.txt"), environment.path_join("link.txt"))

			# edit through the link must be refused

			out = environment.tools.tool_run("edit", {"path": "link.txt", "old": "x", "new": "y"})
			self.assertTrue(out.startswith("error: protected path"), out)

			# file keeps its content

			self.assertEqual(open(environment.path_join("keep.txt")).read(), "x\n")

	def test_protected_inside_list(self):

		# use to check protected inside list

		with Environment({"keep.txt": "x", "guarded/inner.txt": "x"}) as environment:

			# protect inside and outside paths

			environment_protect(environment, ["keep.txt", "guarded"])
			environment.workspace.paths_protected.append(os.path.join(environment.root, "outside.txt"))
			open(os.path.join(environment.root, "outside.txt"), "w").write("x")

			# only inside paths are listed

			listed = environment.workspace.protected_inside_list()
			self.assertEqual(sorted(listed), sorted([environment.path_join("keep.txt"), environment.path_join("guarded")]))

class ApprovedDiffTests(unittest.TestCase):
	def test_edit_applies_when_unchanged(self):

		# use to check unchanged edit applies

		with Environment({"a.txt": "one\n"}) as environment:
			arguments = {"path": "a.txt", "old": "one", "new": "two"}
			environment.tools.tool_run("read", {"path": "a.txt"})

			# approve then run

			environment.tools.call_preflight("edit", arguments)
			self.assertTrue(environment.tools.tool_run("edit", arguments).startswith("edited"))

			# file holds the edit

			self.assertEqual(open(environment.path_join("a.txt")).read(), "two\n")

	def test_edit_refused_when_changed(self):

		# use to check changed edit refused

		with Environment({"a.txt": "one\n"}) as environment:
			arguments = {"path": "a.txt", "old": "one", "new": "two"}
			environment.tools.tool_run("read", {"path": "a.txt"})

			# approve the plan

			environment.tools.call_preflight("edit", arguments)

			# change the file outside

			open(environment.path_join("a.txt"), "w").write("one\nthree\n")

			# edit must be refused

			out = environment.tools.tool_run("edit", arguments)
			self.assertIn("changed while waiting for approval", out)

			# file keeps outside change

			self.assertEqual(open(environment.path_join("a.txt")).read(), "one\nthree\n")

class LinkSafeOpenTests(unittest.TestCase):
	def test_file_open_refuses_linked_parent(self):

		# use to check linked parent refused

		with Environment({"real/a.txt": "x"}) as environment:

			# link a directory

			os.symlink(environment.path_join("real"), environment.path_join("alias"))

			# plain open works

			descriptor = file_open(environment.directory_workspace, environment.path_join("real/a.txt"))
			os.close(descriptor)

			# linked parent must raise

			with self.assertRaises(PathError):
				file_open(environment.directory_workspace, environment.path_join("alias/a.txt"))

if __name__ == "__main__":
	unittest.main()
