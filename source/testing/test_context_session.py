import json, os, stat, tempfile, unittest
from helpers import *  # noqa
from ada_agent.context import ContextManager, tokens_estimate, messages_repair, messages_validate, result_fact, DIGEST_CHARACTERS, SEED_WEIGHT
from ada_agent.session import SessionStore, SessionError, PATTERN_ID_SAFE
from unittest import mock as module_mock
import ada_agent.session as module_session
from ada_agent.tools import TOOLS

def exchange_build(index, size=3000):

	# use to build one tool exchange

	return [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read", "arguments": {"path": f"file_{index}"}}}]},
			{"role": "tool", "tool_name": "read", "content": f"result_{index} " + "x" * size}]

def conversation_build(turns=6, steps_per_turn=3, size=3000):

	# use to build a conversation

	messages = [{"role": "system", "content": "system prompt"}]
	for turn in range(turns):
		messages.append({"role": "user", "content": f"task {turn}: do thing {turn}"})
		for step in range(steps_per_turn):
			messages += exchange_build(turn * 10 + step, size)
		messages.append({"role": "assistant", "content": f"done {turn}"})
	return messages

class ContextTests(unittest.TestCase):
	def manager_make(self, limit_context=8192):

		# use to build a context manager

		return ContextManager(limit_context, 512, 0.8, 0.55, TOOLS)

	def test_no_pruning_below_threshold(self):

		# use to check no pruning below threshold

		messages = conversation_build(1, 1, 200)
		self.assertEqual(self.manager_make().messages_prune(messages), (False, False))

	def test_pruning_preserves_structure_and_current_task(self):

		# use to check pruning keeps structure

		messages = conversation_build(8, 3, 3000)
		before_last_user = [message for message in messages if message["role"] == "user"][-1]["content"]
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(pruned)
		self.assertEqual(messages_validate(messages), [])
		self.assertEqual(messages[0]["role"], "system")
		last_user = [message for message in messages if message["role"] == "user"][-1]
		self.assertEqual(last_user.get("_request", last_user["content"]), before_last_user)
		self.assertTrue(last_user["content"].endswith(before_last_user))
		self.assertLessEqual(self.manager_make().tokens_count(messages), 0.55 * 8192 + 200)

	def test_old_turns_dropped_with_digest_when_stubbing_is_not_enough(self):

		# use to check old turn digests

		messages = conversation_build(80, 3, 3000)
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(pruned and not exhausted)
		self.assertEqual(messages_validate(messages), [])

		# digest rides on the kept request

		digest = [message for message in messages if message.get("_digest_text")]
		self.assertEqual(len(digest), 1)
		self.assertIn("task", digest[0]["_digest_text"])
		self.assertIn("task 79", digest[0]["content"])
		self.assertIn("[current request]", digest[0]["content"])
		roles = [message["role"] for message in messages]
		self.assertFalse(any(role_first == role_second == "user" for role_first, role_second in zip(roles, roles[1:])))

		# second prune changes nothing

		self.manager_make().messages_prune(messages)
		self.assertEqual(len([message for message in messages if message.get("_digest_text")]), 1)

	def test_current_turn_results_stubbed_not_dropped(self):

		# use to check current turn stubbing

		messages = [{"role": "system", "content": "system prompt"}, {"role": "user", "content": "big task"}]
		for index in range(10):
			messages += exchange_build(index, 3500)
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(pruned)
		self.assertEqual(messages_validate(messages), [])
		self.assertEqual(messages[1]["content"], "big task")
		self.assertTrue(any(message.get("_pruned") for message in messages))
		self.assertTrue(messages[-1]["content"].startswith("result_9"))

	def test_exhaustion_is_reported(self):

		# use to check exhaustion is reported

		messages = [{"role": "system", "content": "system prompt"}, {"role": "user", "content": "x" * 40000}]
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(exhausted)

	def test_deterministic(self):

		# use to check deterministic

		messages_first, messages_second = conversation_build(8), conversation_build(8)
		self.manager_make().messages_prune(messages_first)
		self.manager_make().messages_prune(messages_second)
		self.assertEqual(json.dumps(messages_first), json.dumps(messages_second))

	def test_calibration_and_estimates(self):

		# use to check calibration and estimates

		manager = self.manager_make()
		messages = conversation_build(1, 1, 700)
		estimate = tokens_estimate(messages, TOOLS)
		manager.ratio_calibrate(messages, estimate * 2)
		self.assertAlmostEqual(manager.ratio, 2.0, places=1)
		manager.ratio_calibrate(messages, estimate * 100)
		self.assertEqual(manager.ratio, 2.0)

	def test_measured_prompt_anchors_the_count(self):

		# use to check counts start from the last measured prompt

		manager = self.manager_make()
		messages = [{"role": "system", "content": "s" * 3500}, {"role": "user", "content": "task"}]
		manager.measure_record(messages, TOOLS, 2000)
		self.assertEqual(manager.tokens_count(messages), 2000)

		# only what was added is estimated

		messages_grown = messages + exchange_build(1, 3500)
		growth = tokens_estimate(messages_grown[2:])
		self.assertEqual(manager.tokens_count(messages_grown), 2000 + int(growth * manager.ratio))

		# the measured growth teaches the ratio, weighed against the seed

		ratio_seed = manager.ratio
		manager.measure_record(messages_grown, TOOLS, 2000 + growth // 2)
		ratio_expected = (ratio_seed * SEED_WEIGHT + growth // 2) / (SEED_WEIGHT + growth)
		self.assertAlmostEqual(manager.ratio, ratio_expected, places=6)
		self.assertEqual(manager.tokens_count(messages_grown), 2000 + growth // 2)

		# other tools or a changed message leave the anchor

		self.assertNotEqual(manager.tokens_count(messages_grown, []), 2000 + growth // 2)
		messages_changed = [messages_grown[0], {"role": "user", "content": "other"}] + messages_grown[2:]
		self.assertNotEqual(manager.tokens_count(messages_changed), 2000 + growth // 2)

	def test_small_growth_and_reset(self):

		# use to check tiny growth teaches nothing and a new model forgets

		manager = self.manager_make()
		messages = [{"role": "system", "content": "s" * 3500}, {"role": "user", "content": "task"}]
		manager.measure_record(messages, TOOLS, 2000)
		ratio_seed = manager.ratio
		manager.measure_record(messages + [{"role": "assistant", "content": "ok"}], TOOLS, 2010)
		self.assertEqual(manager.ratio, ratio_seed)
		manager.calibration_reset()
		self.assertEqual((manager.ratio, manager.ratio_instructions, manager.measure_latest, manager.measure_base), (1.0, 1.0, None, None))

	def test_measured_instructions_survive_pruning(self):

		# use to check the instructions stay exact after pruning

		manager = self.manager_make()
		system = {"role": "system", "content": "s" * 7000}
		manager.measure_record([system], TOOLS, 2600)
		messages = [dict(system), {"role": "user", "content": "task"}] + exchange_build(1, 3500)
		manager.measure_record(messages, TOOLS, 4000)

		# a stubbed result breaks the latest anchor, the base still holds

		messages[3] = {**messages[3], "content": "[pruned]"}
		self.assertEqual(manager.tokens_count(messages), 2600 + int(tokens_estimate(messages[1:]) * manager.ratio))

		# with nothing measured the two ratios apply apart

		manager.calibration_reset()
		manager.ratio_instructions, manager.ratio = 0.5, 1.5
		self.assertEqual(manager.tokens_count(messages), int(tokens_estimate(messages[:1], TOOLS) * 0.5 + tokens_estimate(messages[1:]) * 1.5))

	def test_result_facts(self):

		# use to check pruned results keep their key facts

		self.assertEqual(result_fact("read", {"path": "calc.py"}, "1→def add(a, b):\n2→\treturn a - b\n[lines 1-2 of 90] more available, continue with start=3"), "read calc.py: lines 1-2 of 90")
		self.assertEqual(result_fact("read", {"path": "nope.py"}, "error: not found: nope.py"), "read nope.py: error: not found: nope.py")
		self.assertEqual(result_fact("grep", {"pattern": "def "}, "2 matches in 2 files (scanned 9)\na.py:1: def a():\nb.py:4: def b():"),
						 "grep def: 2 matches in 2 files (scanned 9); at a.py:1, b.py:4")
		text_failed = ("PASS py_syntax (2 files parsed)\nFAIL (exit 1) unit in 0.1s\n=====\nTraceback (most recent call last):\n  File \"/work/test_calc.py\", line 5, in test_add\n"
					   "AssertionError: -1 != 3\n-----\nRan 1 test in 0.0s\nFAILED (failures=1)")
		self.assertEqual(result_fact("verify", {}, text_failed, "/work"), "verify: PASS py_syntax, FAIL unit; AssertionError: -1 != 3; FAILED (failures=1); at test_calc.py:5")
		self.assertEqual(result_fact("shell", {"command": "pytest -q"}, "exit=1 3.0s\n..F\nE       assert 1 == 2\ntests/test_m.py:7: AssertionError\n==== 1 failed, 2 passed in 0.1s ===="),
						 "shell pytest -q: exit=1 3.0s; E assert 1 == 2; 1 failed, 2 passed in 0.1s; at tests/test_m.py:7")
		self.assertEqual(result_fact("git", {"operation": "diff"}, "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2"), "git diff: 1 file (+1 -1): a.py")
		self.assertEqual(result_fact("glob", {"pattern": "*.py"}, "a.py\nb.py\nc.py\nd.py"), "glob *.py: 4 entries: a.py, b.py, c.py, …")
		self.assertEqual(result_fact("shell", {"command": "ls"}, "exit=0 0.1s\nerror_log.txt\nmain.py"), "shell ls: exit=0 0.1s (+2 lines)")

	def test_pruned_results_and_dropped_turns_keep_facts(self):

		# use to check stubs and digests carry the facts

		messages = [{"role": "system", "content": "system prompt"}]
		for turn in range(40):
			messages += [{"role": "user", "content": f"task {turn}"},
						 {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "verify", "arguments": json.dumps({"name": "unit"})}}]},
						 {"role": "tool", "tool_name": "verify", "content": f"FAIL (exit 1) unit in 0.1s\nsource/m{turn}.py:{turn + 1}: ValueError: bad {turn}\n" + "x" * 3000},
						 {"role": "assistant", "content": f"Fixed m{turn}.py.\nDetails follow."}]
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(pruned and not exhausted)
		self.assertEqual(messages_validate(messages), [])
		digest = [message for message in messages if message.get("_digest_text")][0]["_digest_text"]
		self.assertLessEqual(len(digest), DIGEST_CHARACTERS)
		self.assertIn("  verify unit: FAIL (exit 1) unit in 0.1s; source/m38.py:39: ValueError: bad 38\n", digest)
		self.assertIn("  answer: Fixed m38.py.", digest)
		self.assertTrue(digest.splitlines()[0].startswith(("- task", "  verify", "  answer")))
		self.assertNotIn("task 0\n", digest + "\n")

		# a stub of the current turn keeps its fact

		messages = [{"role": "system", "content": "system prompt"}, {"role": "user", "content": "big task"}]
		for index in range(10):
			messages += exchange_build(index, 3500)
		self.manager_make().messages_prune(messages)
		stubs = [message for message in messages if message.get("_pruned")]
		self.assertTrue(stubs)
		self.assertEqual(stubs[0]["_fact"], "read file_0: 1 lines")
		self.assertTrue(stubs[0]["content"].startswith("[pruned 3509 characters, call again to see it] read file_0"))

	def test_validate_and_repair(self):

		# use to check validate and repair

		messages = [{"role": "user", "content": "request"}] + exchange_build(1)[:1]
		self.assertTrue(messages_validate(messages))
		self.assertEqual(messages_repair(messages), 1)
		self.assertEqual(messages_validate(messages), [])
		self.assertIn("interrupted", messages[-1]["content"])
		messages_orphan = [{"role": "tool", "content": "result"}, {"role": "user", "content": "request"}]
		messages_repair(messages_orphan)
		self.assertEqual([message["role"] for message in messages_orphan], ["user"])
		messages_multiple = [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read", "arguments": {}}}, {"function": {"name": "grep", "arguments": {}}}]},
				 {"role": "tool", "content": "only first"}]
		messages_repair(messages_multiple)
		self.assertEqual(messages_validate(messages_multiple), [])
		self.assertEqual(len(messages_multiple), 3)

	def test_notes_and_thinking_pruning(self):

		# use to check notes are not turns and old reasoning goes first

		messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "first"}, {"role": "assistant", "content": "a", "thinking": "t" * 50},
					{"role": "user", "content": "second"}, {"role": "assistant", "content": "", "thinking": "u" * 50}, {"role": "user", "content": "check it", "_note": True}]
		self.assertEqual(ContextManager._turns_find(messages), [1, 3])
		self.assertEqual(ContextManager._thinking_drop(messages), 1)
		self.assertNotIn("thinking", messages[2])
		self.assertEqual(messages[4]["thinking"], "u" * 50)

	def test_tool_schema_budget(self):

		# use to check tool schema budget

		text_system = file_read(os.path.join(os.path.dirname(__file__), "..", "..", "resources", "configuration", "system.md"))
		messages_system = [{"role": "system", "content": text_system + "\nWorkspace: /home/user/projects/example"}]

		# tools offered by default, optional ones off

		tools_default = [tool for tool in TOOLS if tool["function"]["name"] not in ("fetch", "search", "image", "diagnostics")]
		total = tokens_estimate(messages_system, tools_default)
		self.assertLess(total, 2950, f"initial overhead estimate {total}")
		total_all = tokens_estimate(messages_system, TOOLS)
		self.assertLess(total_all, 3200, f"overhead estimate with every tool {total_all}")

class SessionTests(unittest.TestCase):
	def test_atomic_roundtrip_permissions(self):

		# use to check atomic roundtrip permissions

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			session_data = store.session_create(environment.directory_workspace, "example:1")
			session_data["messages"] = [{"role": "user", "content": "hi"}]
			store.session_save(session_data)
			path = store.path_build(session_data["id"])
			self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
			self.assertEqual(stat.S_IMODE(os.stat(store.directory).st_mode), 0o700)
			self.assertEqual([entry_name for entry_name in os.listdir(store.directory) if entry_name.startswith(".tmp")], [])
			self.assertEqual(store.session_load(session_data["id"], environment.directory_workspace)["messages"][0]["content"], "hi")

	def test_failed_write_leaves_previous_intact(self):

		# use to check failed write leaves previous intact

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			session_data = store.session_create(environment.directory_workspace, "example:1")
			session_data["messages"] = [{"role": "user", "content": "v1"}]
			store.session_save(session_data)
			replace_original = os.replace
			os.replace = lambda *arguments: (_ for _ in ()).throw(OSError("disk"))
			try:
				session_data["messages"] = [{"role": "user", "content": "v2"}]
				with self.assertRaises(OSError):
					store.session_save(session_data)
			finally:
				os.replace = replace_original
			self.assertEqual(store.session_load(session_data["id"], environment.directory_workspace)["messages"][0]["content"], "v1")
			self.assertEqual([entry_name for entry_name in os.listdir(store.directory) if entry_name.startswith(".tmp")], [])

	def test_workspace_validation_and_safe_ids(self):

		# use to check workspace validation and safe ids

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			session_data = store.session_create(environment.directory_workspace, "example:1")
			store.session_save(session_data)
			with self.assertRaises(SessionError):
				store.session_load(session_data["id"], "/other/workspace")
			for id_invalid in ("../outside", "first/second", "", "a b", "x" * 200):
				with self.assertRaises(SessionError):
					store.path_build(id_invalid)
			self.assertTrue(PATTERN_ID_SAFE.match(session_data["id"]))

	def test_recovery_of_interrupted_session(self):

		# use to check recovery of interrupted session

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			session_data = store.session_create(environment.directory_workspace, "example:1")
			session_data["messages"] = [{"role": "user", "content": "go"}] + exchange_build(1)[:1]
			store.session_save(session_data)
			loaded = store.session_load(session_data["id"], environment.directory_workspace)
			self.assertEqual(loaded["repairs"], 1)
			self.assertEqual(messages_validate(loaded["messages"]), [])

	def test_list_latest_scoped_to_workspace(self):

		# use to check list latest scoped to workspace

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			session_first = store.session_create(environment.directory_workspace, "example:1")
			session_first["id"] = "first-1"
			session_first["messages"] = [{"role": "user", "content": "first"}]
			session_other = store.session_create("/elsewhere", "example:1")
			session_other["id"] = "second-1"
			store.session_save(session_first)
			store.session_save(session_other)
			self.assertEqual([entry["id"] for entry in store.sessions_list(environment.directory_workspace)], ["first-1"])
			self.assertEqual(store.latest_find(environment.directory_workspace), "first-1")
			self.assertIsNone(store.latest_find("/missing"))

def trash_fake(directory_trash):

	# use to move files aside like gio trash

	def run_fake(command, **arguments):

		# use to move every given path

		for path in command[command.index("--") + 1:]:
			os.rename(path, os.path.join(directory_trash, os.path.basename(path)))
		return module_mock.Mock(returncode=0)
	return run_fake

class SessionIndexTests(unittest.TestCase):
	def session_add(self, store, workspace, text):

		# use to save one session, ids apart within a second

		session_data = store.session_create(workspace, "example:1")
		session_data["id"] += "-" + str(len(os.listdir(store.directory)) if os.path.isdir(store.directory) else 0)
		session_data["messages"] = [{"role": "user", "content": text}]
		store.session_save(session_data)
		return session_data

	def test_index_written_on_save(self):

		# use to check the index follows saves

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			session_data = self.session_add(store, environment.directory_workspace, "first request")
			with open(store.path_index) as handle:
				entries = json.load(handle)["sessions"]
			self.assertEqual(entries[session_data["id"]]["preview"], "first request")
			self.assertEqual(store.sessions_list()[0]["id"], session_data["id"])

	def test_unchanged_files_are_not_read(self):

		# use to check listing reads only changes

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			self.session_add(store, environment.directory_workspace, "one")
			store.sessions_list()

			# same size and time, unreadable text

			path_session = store.path_build(store.sessions_list()[0]["id"])
			status_file = os.stat(path_session)
			with open(path_session, "w") as handle:
				handle.write("x" * status_file.st_size)
			os.utime(path_session, ns=(status_file.st_atime_ns, status_file.st_mtime_ns))
			self.assertEqual([entry["preview"] for entry in store.sessions_list()], ["one"])

	def test_index_rebuilt_and_pruned(self):

		# use to check outside changes are noticed

		with Environment() as environment:
			store = SessionStore(environment.directory_data)
			session_first = self.session_add(store, environment.directory_workspace, "one")
			session_second = self.session_add(store, environment.directory_workspace, "two")
			os.rename(store.path_index, store.path_index + ".old")
			self.assertEqual({entry["id"] for entry in store.sessions_list()}, {session_first["id"], session_second["id"]})
			os.rename(store.path_build(session_first["id"]), os.path.join(environment.directory_data, "moved.json"))
			self.assertEqual([entry["id"] for entry in store.sessions_list()], [session_second["id"]])

	def test_index_name_is_reserved(self):

		# use to check the index is not a session

		with Environment() as environment:
			with self.assertRaises(SessionError):
				SessionStore(environment.directory_data).path_build("index")

	def test_rotation_trashes_the_oldest(self):

		# use to check the count limit

		with Environment() as environment, tempfile.TemporaryDirectory() as directory_trash:
			store = SessionStore(environment.directory_data, count_keep=2)
			with module_mock.patch.object(module_session.shutil, "which", return_value="/usr/bin/gio"), module_mock.patch.object(module_session.subprocess, "run", side_effect=trash_fake(directory_trash)):
				ids_saved = []
				for index in range(3):
					session_data = self.session_add(store, environment.directory_workspace, f"request {index}")
					session_data["updated"] = f"2026-01-0{index + 1}"
					ids_saved.append(session_data["id"])

					# give each a distinct time

					entries = store.index_load()
					entries[session_data["id"]]["updated"] = f"2026-01-0{index + 1}T00:00:00"
					store.index_save(entries)

				# saving again rotates nothing

				store.session_save(session_data)
			self.assertEqual(sorted(os.listdir(directory_trash)), [ids_saved[0] + ".json"])
			self.assertEqual({entry["id"] for entry in store.sessions_list()}, set(ids_saved[1:]))

	def test_no_gio_keeps_every_session(self):

		# use to check nothing is lost without gio

		with Environment() as environment:
			store = SessionStore(environment.directory_data, count_keep=1)
			with module_mock.patch.object(module_session.shutil, "which", return_value=None):
				for index in range(3):
					self.session_add(store, environment.directory_workspace, f"request {index}")
			self.assertEqual(len(store.sessions_list()), 3)

	def test_zero_keeps_every_session(self):

		# use to check 0 turns rotation off

		with Environment() as environment:
			store = SessionStore(environment.directory_data, count_keep=0)
			with module_mock.patch.object(module_session.subprocess, "run", side_effect=AssertionError("trash called")):
				for index in range(3):
					self.session_add(store, environment.directory_workspace, f"request {index}")
			self.assertEqual(len(store.sessions_list()), 3)

if __name__ == "__main__":
	unittest.main()
