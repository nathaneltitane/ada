import json, os, unittest
from helpers import *  # noqa
from ada_agent import permissions as P
from ada_agent.permissions import ALLOW, ASK, DENY

class PermissionTests(unittest.TestCase):
	def test_default_table(self):

		# use to check default table

		with Environment({"a.py": "x"}, git=True) as environment:
			decide = environment.policy.action_decide
			for tool in ("project", "list", "glob", "grep", "read"):
				self.assertEqual(decide(tool, {"path": "a.py"})[0], ALLOW, tool)
			self.assertEqual(decide("write", {"path": "new.py"})[0], ALLOW)
			self.assertEqual(decide("edit", {"path": "a.py"})[0], ALLOW)
			for operation in ("status", "diff", "log"):
				self.assertEqual(decide("git", {"op": operation})[0], ALLOW)
			self.assertEqual(decide("git", {"op": "commit"})[0], ASK)
			self.assertEqual(decide("git", {"op": "push"})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["ls"]})[0], ASK)
			self.assertEqual(decide("shell", {"argv": ["ls"], "write": True})[0], ASK)
			self.assertEqual(decide("verify", {"argv": ["pytest"]})[0], ASK)
			self.assertEqual(decide("verify", {"internal": True})[0], ALLOW)
			self.assertEqual(decide("rm", {})[0], DENY)

	def test_approvals_header_kept(self):

		# use to check the approvals file keeps its header across rewrites

		with Environment() as environment:
			environment.policy.path_approvals = os.path.join(environment.directory_configuration, "approvals.json")
			environment.policy.approval_save("one")
			environment.policy.approval_save("two")
			text = open(environment.policy.path_approvals).read()
			self.assertTrue(text.startswith(P.APPROVALS_HEADER))
			self.assertEqual(text.count(P.APPROVALS_HEADER), 1)
			self.assertEqual(environment.policy.approvals_load(), {"one", "two"})

	def test_removal_denied_trash_asks(self):

		# use to check that removals are refused even when allowed and that the trash asks

		rules = [{"action": "allow", "tool": "*"}]
		with Environment({"a": "b"}, permissions_override={"rules": rules}) as environment:
			decide = environment.policy.action_decide
			for argv in (["rm", "a"], ["/bin/rm", "-rf", "a"], ["rmdir", "d"], ["unlink", "a"], ["shred", "a"], ["find", ".", "-delete"],
						 ["find", ".", "-exec", "rm", "{}", ";"], ["xargs", "rm"], ["git", "rm", "a"], ["git", "clean", "-fd"], ["gio", "remove", "a"],
						 ["rsync", "-a", "--delete", "a/", "b/"], ["mv", "a", "/dev/null"], ["bash", "-c", "rm a"], ["sh", "-c", "ls; rm -f a"],
						 ["python3", "-c", "import os; os.remove('a')"], ["python3", "-c", "import shutil; shutil.rmtree('d')"]):
				self.assertEqual(decide("shell", {"argv": argv})[0], DENY, argv)
				self.assertEqual(decide("shell", {"argv": argv, "write": True})[0], DENY, argv)
			self.assertEqual(decide("shell", {"argv": ["grep", "-r", "rm", "."]})[0], ALLOW)
			self.assertEqual(decide("shell", {"argv": ["ls", "rmdir-notes"]})[0], ALLOW)
		with Environment({"a": "b"}) as environment:
			self.assertEqual(environment.policy.action_decide("trash", {"paths": ["a"]})[0], ASK)

	def test_hard_denies_not_overridable(self):

		# use to check hard denies not overridable

		rules = [{"action": "allow", "tool": "shell", "argv": [program]} for program in ("sudo", "curl", "git", "ssh")] + [{"action": "allow", "tool": "*"}]
		with Environment({"a": "b"}, permissions_override={"rules": rules, "defaults": {"git.commit": "allow"}}) as environment:
			decide = environment.policy.action_decide
			for argv in (["sudo", "ls"], ["curl", "http://x"], ["/usr/bin/wget", "x"], ["ssh", "h"], ["git", "push"], ["git", "-C", ".", "push", "origin"]):
				self.assertEqual(decide("shell", {"argv": argv})[0], DENY, argv)
			self.assertEqual(decide("git", {"op": "push"})[0], DENY)

			# allow default clamped to ask

			self.assertEqual(decide("git", {"op": "commit"})[0], ASK)

	def test_paths_in_shell_arguments(self):

		# use to check paths in shell arguments

		with Environment({".env": "k", "a.py": "x"}) as environment:
			decide = environment.policy.action_decide
			self.assertEqual(decide("shell", {"argv": ["cat", "/etc/passwd"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", "../x"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", "~/.ssh/id_rsa"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", ".env"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", "./.env"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["tool", "--file=/etc/shadow"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["ls", "/usr/lib"]})[0], ASK)

	def test_allow_rule_matches_argv_prefix_exactly_not_name(self):

		# use to check exact argv prefixes

		rules = [{"action": "allow", "tool": "shell", "argv": ["git", "status", "--short"]},
				 {"action": "allow", "tool": "shell", "argv": ["pytest"]}]
		with Environment({"a": "b"}, permissions_override={"rules": rules}) as environment:
			decide = environment.policy.action_decide
			self.assertEqual(decide("shell", {"argv": ["git", "status", "--short"]})[0], ALLOW)
			self.assertEqual(decide("shell", {"argv": ["git", "status", "--short", "-b"]})[0], ALLOW)
			self.assertEqual(decide("shell", {"argv": ["git", "log"]})[0], ASK)
			self.assertEqual(decide("shell", {"argv": ["ls"]})[0], ASK)
			self.assertEqual(decide("shell", {"argv": ["pytestx"]})[0], ASK)

			# writable commands never allowed

			self.assertEqual(decide("shell", {"argv": ["pytest"], "write": True})[0], ASK)

	def test_deny_beats_allow_regardless_of_order(self):

		# use to check deny beats allow

		for rules in ([{"action": "allow", "tool": "shell", "argv": ["make"]}, {"action": "deny", "tool": "shell", "argv": ["make", "clean"]}],
					  [{"action": "deny", "tool": "shell", "argv": ["make", "clean"]}, {"action": "allow", "tool": "shell", "argv": ["make"]}]):
			with Environment({"a": "b"}, permissions_override={"rules": rules}) as environment:
				self.assertEqual(environment.policy.action_decide("shell", {"argv": ["make", "clean"]})[0], DENY)
				self.assertEqual(environment.policy.action_decide("shell", {"argv": ["make", "all"]})[0], ALLOW)

	def test_interpreter_c_forced_ask(self):

		# use to check interpreter color forced ask

		rules = [{"action": "allow", "tool": "shell", "argv": ["bash"]}, {"action": "allow", "tool": "shell", "argv": ["python3"]}]
		with Environment({"a": "b"}, permissions_override={"rules": rules}) as environment:
			for argv in (["bash", "-c", "ls"], ["python3", "-c", "print(1)"], ["env", "ls"], ["find", ".", "-exec", "cat", "{}", ";"]):
				self.assertEqual(environment.policy.action_decide("shell", {"argv": argv})[0], ASK, argv)
			self.assertEqual(environment.policy.action_decide("shell", {"argv": ["python3", "script.py"]})[0], ALLOW)

	def test_path_rule_deny_for_edits(self):

		# use to check path rule deny for edits

		rules = [{"action": "deny", "tool": "edit", "path": "migrations/**"}]
		with Environment({"migrations/001.sql": "x", "a.py": "y"}, permissions_override={"rules": rules}) as environment:
			self.assertEqual(environment.policy.action_decide("edit", {"path": "migrations/001.sql"})[0], DENY)
			self.assertEqual(environment.policy.action_decide("edit", {"path": "a.py"})[0], ALLOW)

	def test_strict_autonomy_asks_for_writes(self):

		# use to check strict autonomy asks for writes

		with Environment({"a.py": "x"}, permissions_override={"autonomy": "strict"}) as environment:
			self.assertEqual(environment.policy.action_decide("edit", {"path": "a.py"})[0], ASK)
			self.assertEqual(environment.policy.action_decide("read", {"path": "a.py"})[0], ALLOW)

	def test_project_permissions_can_only_tighten(self):

		# use to check project permissions can only tighten

		with Environment({"a": "b"}) as environment:
			os.makedirs(environment.path_join(".ada"))
			json.dump({"rules": [{"action": "allow", "tool": "shell", "argv": ["rm"]}, {"action": "deny", "tool": "read", "path": "secret/**"}]},
					  open(environment.path_join(".ada/permissions.json"), "w"))
			data = P.permissions_load(environment.directory_configuration, environment.directory_workspace)
			self.assertEqual([rule["action"] for rule in data["rules"]], ["deny"])

	def test_invalid_permissions_file(self):

		# use to check invalid permissions file

		with Environment() as environment:
			open(os.path.join(environment.directory_configuration, "permissions.json"), "w").write('{"rules":[{"action":"maybe"}]}')
			with self.assertRaises(P.PermissionError_):
				P.permissions_load(environment.directory_configuration)

if __name__ == "__main__":
	unittest.main()
