import json, os, unittest
from helpers import *  # noqa
from ada_agent import permissions as module_permissions
from ada_agent.permissions import ALLOW, ASK, DENY

class PermissionTests(unittest.TestCase):
	def test_default_table(self):

		# use to check default table

		with Environment({"module.py": "text"}, git=True) as environment:
			decide = environment.policy.action_decide
			for tool in ("project", "list", "glob", "grep", "read"):
				self.assertEqual(decide(tool, {"path": "module.py"})[0], ALLOW, tool)
			self.assertEqual(decide("write", {"path": "new.py"})[0], ALLOW)
			self.assertEqual(decide("edit", {"path": "module.py"})[0], ALLOW)
			for operation in ("status", "diff", "log"):
				self.assertEqual(decide("git", {"operation": operation})[0], ALLOW)
			self.assertEqual(decide("git", {"operation": "commit"})[0], ASK)
			self.assertEqual(decide("git", {"operation": "push"})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["ls"]})[0], ASK)
			self.assertEqual(decide("shell", {"argv": ["ls"], "write": True})[0], ASK)
			self.assertEqual(decide("verify", {"argv": ["pytest"]})[0], ASK)
			self.assertEqual(decide("verify", {"internal": True})[0], ALLOW)
			self.assertEqual(decide("rm", {})[0], DENY)

	def test_approvals_header_kept(self):

		# use to check the approvals header stays

		with Environment() as environment:
			environment.policy.path_approvals = os.path.join(environment.directory_configuration, "approvals.json")
			environment.policy.approval_save("one")
			environment.policy.approval_save("two")
			text = file_read(environment.policy.path_approvals)
			self.assertTrue(text.startswith(module_permissions.MESSAGE_APPROVALS_HEADER))
			self.assertEqual(text.count(module_permissions.MESSAGE_APPROVALS_HEADER), 1)
			self.assertEqual(environment.policy.approvals_load(), {"one", "two"})

	def test_removal_denied_trash_asks(self):

		# use to check removals are refused

		rules = [{"action": "allow", "tool": "*"}]
		with Environment({"notes.txt": "text"}, permissions_override={"rules": rules}) as environment:
			decide = environment.policy.action_decide
			for argv in (["rm", "notes.txt"], ["/bin/rm", "-rf", "notes.txt"], ["rmdir", "directory"], ["unlink", "notes.txt"], ["shred", "notes.txt"], ["find", ".", "-delete"],
						 ["find", ".", "-exec", "rm", "{}", ";"], ["xargs", "rm"], ["git", "rm", "notes.txt"], ["git", "clean", "-fd"], ["gio", "remove", "notes.txt"],
						 ["rsync", "-a", "--delete", "notes/", "backup/"], ["mv", "notes.txt", "/dev/null"], ["bash", "-c", "rm notes.txt"], ["sh", "-c", "ls; rm -f notes.txt"],
						 ["python3", "-c", "import os; os.remove('notes.txt')"], ["python3", "-c", "import shutil; shutil.rmtree('directory')"]):
				self.assertEqual(decide("shell", {"argv": argv})[0], DENY, argv)
				self.assertEqual(decide("shell", {"argv": argv, "write": True})[0], DENY, argv)
			self.assertEqual(decide("shell", {"argv": ["grep", "-r", "rm", "."]})[0], ALLOW)
			self.assertEqual(decide("shell", {"argv": ["ls", "rmdir-notes"]})[0], ALLOW)
		with Environment({"notes.txt": "text"}) as environment:
			self.assertEqual(environment.policy.action_decide("trash", {"paths": ["notes.txt"]})[0], ASK)

	def test_hard_denies_not_overridable(self):

		# use to check hard denies not overridable

		rules = [{"action": "allow", "tool": "shell", "argv": [program]} for program in ("sudo", "curl", "git", "ssh")] + [{"action": "allow", "tool": "*"}]
		with Environment({"notes.txt": "text"}, permissions_override={"rules": rules, "defaults": {"git.commit": "allow"}}) as environment:
			decide = environment.policy.action_decide
			for argv in (["sudo", "ls"], ["curl", "http://example.com"], ["/usr/bin/wget", "http://example.com"], ["ssh", "host"], ["git", "push"], ["git", "-C", ".", "push", "origin"]):
				self.assertEqual(decide("shell", {"argv": argv})[0], DENY, argv)
			self.assertEqual(decide("git", {"operation": "push"})[0], DENY)

			# allow default clamped to ask

			self.assertEqual(decide("git", {"operation": "commit"})[0], ASK)

	def test_paths_in_shell_arguments(self):

		# use to check paths in shell arguments

		with Environment({".env": "secret", "module.py": "text"}) as environment:
			decide = environment.policy.action_decide
			self.assertEqual(decide("shell", {"argv": ["cat", "/etc/passwd"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", "../outside.txt"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", "~/.ssh/id_rsa"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", ".env"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["cat", "./.env"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["tool", "--file=/etc/shadow"]})[0], DENY)
			self.assertEqual(decide("shell", {"argv": ["ls", "/usr/lib"]})[0], ASK)

	def test_allow_rule_matches_argv_prefix_exactly_not_name(self):

		# use to check argv prefixes match exactly

		rules = [{"action": "allow", "tool": "shell", "argv": ["git", "status", "--short"]},
				 {"action": "allow", "tool": "shell", "argv": ["pytest"]}]
		with Environment({"notes.txt": "text"}, permissions_override={"rules": rules}) as environment:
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
			with Environment({"notes.txt": "text"}, permissions_override={"rules": rules}) as environment:
				self.assertEqual(environment.policy.action_decide("shell", {"argv": ["make", "clean"]})[0], DENY)
				self.assertEqual(environment.policy.action_decide("shell", {"argv": ["make", "all"]})[0], ALLOW)

	def test_interpreter_command_option_forced_ask(self):

		# use to check interpreter command option asks

		rules = [{"action": "allow", "tool": "shell", "argv": ["bash"]}, {"action": "allow", "tool": "shell", "argv": ["python3"]}]
		with Environment({"notes.txt": "text"}, permissions_override={"rules": rules}) as environment:
			for argv in (["bash", "-c", "ls"], ["python3", "-c", "print(1)"], ["env", "ls"], ["find", ".", "-exec", "cat", "{}", ";"]):
				self.assertEqual(environment.policy.action_decide("shell", {"argv": argv})[0], ASK, argv)
			self.assertEqual(environment.policy.action_decide("shell", {"argv": ["python3", "script.py"]})[0], ALLOW)

	def test_path_rule_deny_for_edits(self):

		# use to check path rule deny for edits

		rules = [{"action": "deny", "tool": "edit", "path": "migrations/**"}]
		with Environment({"migrations/001.sql": "text", "module.py": "text"}, permissions_override={"rules": rules}) as environment:
			self.assertEqual(environment.policy.action_decide("edit", {"path": "migrations/001.sql"})[0], DENY)
			self.assertEqual(environment.policy.action_decide("edit", {"path": "module.py"})[0], ALLOW)

	def test_strict_autonomy_asks_for_writes(self):

		# use to check strict autonomy asks for writes

		with Environment({"module.py": "text"}, permissions_override={"autonomy": "strict"}) as environment:
			self.assertEqual(environment.policy.action_decide("edit", {"path": "module.py"})[0], ASK)
			self.assertEqual(environment.policy.action_decide("read", {"path": "module.py"})[0], ALLOW)

	def test_project_permissions_can_only_tighten(self):

		# use to check project permissions can only tighten

		with Environment({"notes.txt": "text"}) as environment:
			os.makedirs(environment.path_join(".ada"))
			with open(environment.path_join(".ada/permissions.json"), "w") as handle:
				json.dump({"rules": [{"action": "allow", "tool": "shell", "argv": ["rm"]}, {"action": "deny", "tool": "read", "path": "secret/**"}]}, handle)
			data_permissions = module_permissions.permissions_load(environment.directory_configuration, environment.directory_workspace)
			self.assertEqual([rule["action"] for rule in data_permissions["rules"]], ["deny"])

	def test_invalid_permissions_file(self):

		# use to check invalid permissions file

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "permissions.json"), "w") as handle:
				handle.write('{"rules":[{"action":"maybe"}]}')
			with self.assertRaises(module_permissions.PermissionsError):
				module_permissions.permissions_load(environment.directory_configuration)

class ProtectedPathTests(unittest.TestCase):
	def test_protected_changes_denied(self):

		# use to check protected changes denied

		with Environment({"keep.txt": "text", "guarded/inner.txt": "text", "other.txt": "text"}) as environment:

			# protect a file and a directory

			environment_protect(environment, ["keep.txt", "guarded"])
			decide = environment.policy.action_decide

			# changes must be denied

			for tool, arguments in (("edit", {"path": "keep.txt"}), ("write", {"path": "keep.txt"}), ("trash", {"paths": ["keep.txt"]}),
									("edit", {"path": "guarded/inner.txt"}), ("write", {"path": "guarded/new.txt"}), ("trash", {"paths": ["guarded"]})):
				verdict = decide(tool, arguments)
				self.assertEqual(verdict[0], DENY, (tool, arguments))
				self.assertIn("protected path", verdict[1])

			# reads stay allowed

			self.assertEqual(decide("read", {"path": "keep.txt"})[0], ALLOW)
			self.assertEqual(decide("read", {"path": "guarded/inner.txt"})[0], ALLOW)

			# unprotected files stay editable

			self.assertEqual(decide("edit", {"path": "other.txt"})[0], ALLOW)

	def test_symlink_to_protected_denied(self):

		# use to check symlink to protected denied

		with Environment({"keep.txt": "text"}) as environment:

			# protect a file and link it

			environment_protect(environment, ["keep.txt"])
			os.symlink(environment.path_join("keep.txt"), environment.path_join("link.txt"))

			# the link must be denied

			verdict = environment.policy.action_decide("edit", {"path": "link.txt"})
			self.assertEqual(verdict[0], DENY)
			self.assertIn("protected path", verdict[1])
			self.assertEqual(environment.policy.action_decide("trash", {"paths": ["link.txt"]})[0], DENY)

class RemovalDetectionTests(unittest.TestCase):
	def test_emptying_commands_denied(self):

		# use to check emptying commands denied

		with Environment({"notes.txt": "text"}) as environment:

			# truncate and dd must be denied

			for argv in (["truncate", "-s", "0", "notes.txt"], ["dd", "if=/dev/zero", "of=notes.txt"]):
				self.assertEqual(environment.policy.action_decide("shell", {"argv": argv})[0], DENY, argv)

	def test_targets_outside_workspace_denied(self):

		# use to check outside targets denied

		with Environment({"notes.txt": "text"}) as environment:
			decide = environment.policy.action_decide

			# moves and copies out must be denied

			for argv in (["mv", "notes.txt", "/tmp/target"], ["cp", "notes.txt", "/tmp/target"], ["install", "notes.txt", "/tmp/target"], ["mv", "-t", "/tmp/target", "notes.txt"],
						 ["cp", "--target-directory=/tmp/target", "notes.txt"]):
				self.assertEqual(decide("shell", {"argv": argv})[0], DENY, argv)

			# moves inside must ask

			self.assertEqual(decide("shell", {"argv": ["mv", "notes.txt", "renamed.txt"]})[0], ASK)
			self.assertEqual(decide("shell", {"argv": ["cp", "notes.txt", "copy.txt"]})[0], ASK)

	def test_git_destructive_detected(self):

		# use to check git destructive detected

		# destructive commands give a reason

		for argv in (["git", "checkout", "--", "notes.txt"], ["git", "checkout", "."], ["git", "restore", "notes.txt"], ["git", "reset", "--hard"],
					 ["git", "stash", "drop"], ["git", "switch", "-f", "main"]):
			self.assertIsNotNone(module_permissions.argv_destructive(argv), argv)

		# safe commands give none

		for argv in (["git", "restore", "--staged", "notes.txt"], ["git", "checkout", "main"], ["git", "status"]):
			self.assertIsNone(module_permissions.argv_destructive(argv), argv)

	def test_in_place_and_interpreter_reasons(self):

		# use to check in place reasons

		with Environment({"notes.txt": "text"}) as environment:
			judge = environment.policy.argv_judge

			# in place rewrites ask

			self.assertEqual(judge(["sed", "-i", "s/old/new/", "notes.txt"]), (ASK, "it rewrites files in place"))
			self.assertEqual(judge(["perl", "-pi", "s/old/new/", "notes.txt"]), (ASK, "it rewrites files in place"))

			# redirects may overwrite

			verdict = judge(["bash", "-c", "echo text > notes.txt"])
			self.assertEqual(verdict[0], ASK)
			self.assertIn("may overwrite files", verdict[1])

			# null redirects stay plain

			self.assertEqual(judge(["bash", "-c", "echo text > /dev/null"]), (ASK, "it runs a command interpreter"))

	def test_git_push_and_removal_checks(self):

		# use to check git push checks

		with Environment({"notes.txt": "text"}, git=True) as environment:
			judge = environment.policy.argv_judge

			# a grep for push is fine

			self.assertIsNone(judge(["git", "log", "--grep", "push"]))

			# options before push are seen

			self.assertEqual(judge(["git", "-C", ".", "push"])[0], DENY)
			self.assertEqual(judge(["git", "-c", "name=value", "push"])[0], DENY)

			# a grep for rm is no removal

			self.assertIsNone(judge(["git", "log", "--grep", "rm"]))

			# git rm is removal

			self.assertEqual(judge(["git", "rm", "notes.txt"])[0], DENY)

	def test_network_always_asks(self):

		# use to check network asks over allow rules and keeps refusals

		rule_allow = {"action": "allow", "tool": "shell", "argv": ["pip", "install", "requests"]}
		with Environment(permissions_override={"rules": [rule_allow], "defaults": {"network": "allow"}}) as environment:
			decide = environment.policy.action_decide
			self.assertEqual(decide("shell", {"argv": ["pip", "install", "requests"]})[0], ALLOW)
			action, reason = decide("shell", {"argv": ["pip", "install", "requests"], "network": True})
			self.assertEqual(action, ASK)
			self.assertIn("internet", reason)
			self.assertEqual(decide("verify", {"argv": ["npm", "ci"], "network": True})[0], ASK)
			self.assertEqual(decide("shell", {"argv": ["curl", "https://example.com"], "network": True})[0], DENY)
		with Environment(permissions_override={"defaults": {"network": "deny"}}) as environment:
			self.assertEqual(environment.policy.action_decide("shell", {"argv": ["npm", "ci"], "network": True})[0], DENY)

if __name__ == "__main__":
	unittest.main()
