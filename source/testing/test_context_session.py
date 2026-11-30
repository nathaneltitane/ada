import json, os, stat, unittest
from helpers import *  # noqa
from ada_agent.context import ContextManager, tokens_estimate, messages_repair, messages_validate
from ada_agent.session import SessionStore, SessionError, PATTERN_ID_SAFE
from ada_agent.tools import TOOLS

def exchange_build(index, size=3000):

	# use to build one tool exchange

	return [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read", "arguments": {"path": f"f{index}"}}}]},
			{"role": "tool", "tool_name": "read", "content": f"R{index} " + "x" * size}]

def conversation_build(turns=6, per=3, size=3000):

	# use to build a conversation

	messages = [{"role": "system", "content": "sys"}]
	for turn in range(turns):
		messages.append({"role": "user", "content": f"task {turn}: do thing {turn}"})
		for step in range(per):
			messages += exchange_build(turn * 10 + step, size)
		messages.append({"role": "assistant", "content": f"done {turn}"})
	return messages

class ContextTests(unittest.TestCase):
	def manager_make(self, limit=8192):

		# use to build a context manager

		return ContextManager(limit, 512, 0.8, 0.55, TOOLS)

	def test_no_pruning_below_threshold(self):

		# use to check no pruning below threshold

		messages = conversation_build(1, 1, 200)
		self.assertEqual(self.manager_make().messages_prune(messages), (False, False))

	def test_pruning_preserves_structure_and_current_task(self):

		# use to check pruning keeps structure

		messages = conversation_build(8, 3, 3000)
		before_last_user = [item for item in messages if item["role"] == "user"][-1]["content"]
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(pruned)
		self.assertEqual(messages_validate(messages), [])
		self.assertEqual(messages[0]["role"], "system")
		last_user = [item for item in messages if item["role"] == "user" and not item.get("_digest")][-1]
		self.assertEqual(last_user.get("_request", last_user["content"]), before_last_user)
		self.assertTrue(last_user["content"].endswith(before_last_user))
		self.assertLessEqual(self.manager_make().tokens_count(messages), 0.55 * 8192 + 200)

	def test_old_turns_dropped_with_digest_when_stubbing_is_not_enough(self):

		# use to check old turn digests

		messages = conversation_build(80, 3, 3000)
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(pruned and not exhausted)
		self.assertEqual(messages_validate(messages), [])


		# the digest rides on the kept request, so no two user messages follow each other

		digest = [item for item in messages if item.get("_digest_text")]
		self.assertEqual(len(digest), 1)
		self.assertIn("task", digest[0]["_digest_text"])
		self.assertIn("task 79", digest[0]["content"])
		self.assertIn("[current request]", digest[0]["content"])
		roles = [item["role"] for item in messages]
		self.assertFalse(any(first == second == "user" for first, second in zip(roles, roles[1:])))

		# second prune changes nothing

		self.manager_make().messages_prune(messages)
		self.assertEqual(len([item for item in messages if item.get("_digest_text")]), 1)

	def test_current_turn_results_stubbed_not_dropped(self):

		# use to check current turn stubbing

		messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "big task"}]
		for index in range(10):
			messages += exchange_build(index, 3500)
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(pruned)
		self.assertEqual(messages_validate(messages), [])
		self.assertEqual(messages[1]["content"], "big task")
		self.assertTrue(any(item.get("_pruned") for item in messages))
		self.assertTrue(messages[-1]["content"].startswith("R9"))

	def test_exhaustion_is_reported(self):

		# use to check exhaustion is reported

		messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "x" * 40000}]
		pruned, exhausted = self.manager_make().messages_prune(messages)
		self.assertTrue(exhausted)

	def test_deterministic(self):

		# use to check deterministic

		a, session_other = conversation_build(8), conversation_build(8)
		self.manager_make().messages_prune(a)
		self.manager_make().messages_prune(session_other)
		self.assertEqual(json.dumps(a), json.dumps(session_other))

	def test_calibration_and_estimates(self):

		# use to check calibration and estimates

		item = self.manager_make()
		messages = conversation_build(1, 1, 700)
		estimate = tokens_estimate(messages, TOOLS)
		item.ratio_calibrate(messages, estimate * 2)
		self.assertAlmostEqual(item.ratio, 2.0, places=1)
		item.ratio_calibrate(messages, estimate * 100)
		self.assertEqual(item.ratio, 2.0)

	def test_validate_and_repair(self):

		# use to check validate and repair

		messages = [{"role": "user", "content": "u"}] + exchange_build(1)[:1]
		self.assertTrue(messages_validate(messages))
		self.assertEqual(messages_repair(messages), 1)
		self.assertEqual(messages_validate(messages), [])
		self.assertIn("interrupted", messages[-1]["content"])
		orphan = [{"role": "tool", "content": "x"}, {"role": "user", "content": "u"}]
		messages_repair(orphan)
		self.assertEqual([item["role"] for item in orphan], ["user"])
		multi = [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "a", "arguments": {}}}, {"function": {"name": "b", "arguments": {}}}]},
				 {"role": "tool", "content": "only first"}]
		messages_repair(multi)
		self.assertEqual(messages_validate(multi), [])
		self.assertEqual(len(multi), 3)

	def test_tool_schema_budget(self):

		# use to check tool schema budget

		total = tokens_estimate([{"role": "system", "content": open(os.path.join(os.path.dirname(__file__), "..", "..", "resources", "configuration", "system.md")).read() + "\nWorkspace: /home/user/projects/example"}], TOOLS)
		self.assertLess(total, 1700, f"initial overhead estimate {total}")

class SessionTests(unittest.TestCase):
	def test_atomic_roundtrip_permissions(self):

		# use to check atomic roundtrip permissions

		with Environment() as environment:
			store = SessionStore(environment.datadir)
			session_data = store.session_create(environment.directory_workspace, "m")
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
			store = SessionStore(environment.datadir)
			session_data = store.session_create(environment.directory_workspace, "m")
			session_data["messages"] = [{"role": "user", "content": "v1"}]
			store.session_save(session_data)
			orig = os.replace
			os.replace = lambda *a: (_ for _ in ()).throw(OSError("disk"))
			try:
				session_data["messages"] = [{"role": "user", "content": "v2"}]
				with self.assertRaises(OSError):
					store.session_save(session_data)
			finally:
				os.replace = orig
			self.assertEqual(store.session_load(session_data["id"], environment.directory_workspace)["messages"][0]["content"], "v1")
			self.assertEqual([entry_name for entry_name in os.listdir(store.directory) if entry_name.startswith(".tmp")], [])

	def test_workspace_validation_and_safe_ids(self):

		# use to check workspace validation and safe ids

		with Environment() as environment:
			store = SessionStore(environment.datadir)
			session_data = store.session_create(environment.directory_workspace, "m")
			store.session_save(session_data)
			with self.assertRaises(SessionError):
				store.session_load(session_data["id"], "/other/workspace")
			for bad in ("../x", "a/b", "", "a b", "x" * 200):
				with self.assertRaises(SessionError):
					store.path_build(bad)
			self.assertTrue(PATTERN_ID_SAFE.match(session_data["id"]))

	def test_recovery_of_interrupted_session(self):

		# use to check recovery of interrupted session

		with Environment() as environment:
			store = SessionStore(environment.datadir)
			session_data = store.session_create(environment.directory_workspace, "m")
			session_data["messages"] = [{"role": "user", "content": "go"}] + exchange_build(1)[:1]
			store.session_save(session_data)
			loaded = store.session_load(session_data["id"], environment.directory_workspace)
			self.assertEqual(loaded["repairs"], 1)
			self.assertEqual(messages_validate(loaded["messages"]), [])

	def test_list_latest_scoped_to_workspace(self):

		# use to check list latest scoped to workspace

		with Environment() as environment:
			store = SessionStore(environment.datadir)
			a = store.session_create(environment.directory_workspace, "m")
			a["id"] = "a-1"
			a["messages"] = [{"role": "user", "content": "first"}]
			session_other = store.session_create("/elsewhere", "m")
			session_other["id"] = "b-1"
			store.session_save(a)
			store.session_save(session_other)
			self.assertEqual([entry["id"] for entry in store.sessions_list(environment.directory_workspace)], ["a-1"])
			self.assertEqual(store.latest_find(environment.directory_workspace), "a-1")
			self.assertIsNone(store.latest_find("/none"))

	def test_legacy_migration_keeps_original(self):

		# use to check legacy migration keeps original

		with Environment() as environment:
			store = SessionStore(environment.datadir)
			os.makedirs(environment.datadir, exist_ok=True)
			legacy = os.path.join(environment.datadir, "session.json")
			json.dump({"messages": [{"role": "user", "content": "old"}, {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read", "arguments": {}}}]}]}, open(legacy, "w"))
			id_session = store.legacy_migrate(environment.directory_workspace)
			self.assertTrue(id_session.startswith("legacy-"))
			self.assertTrue(os.path.exists(legacy))
			loaded = store.session_load(id_session, environment.directory_workspace)
			self.assertEqual(messages_validate(loaded["messages"]), [])
			open(legacy, "w").write("garbage")
			self.assertIsNone(store.legacy_migrate(environment.directory_workspace))

if __name__ == "__main__":
	unittest.main()
