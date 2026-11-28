import json, os, unittest
from helpers import *  # noqa
from ada_agent import config as C

class ConfigTests(unittest.TestCase):
	def test_legacy_config_compatible(self):

		# use to check legacy config compatible

		with Environment() as environment:
			legacy = {"model": "qwen3-coder:30b-8k", "context": 8192, "output": 512, "roots": [environment.root], "max_steps": 12, "tool_chars": 6000}
			with open(os.path.join(environment.directory_configuration, "config.json"), "w") as handle:
				json.dump(legacy, handle)
			configuration, warns = C.configuration_load(None)
			self.assertEqual(configuration["tool_chars"], 6000)
			self.assertEqual(configuration["temperature"], 0.1)
			self.assertEqual(configuration["keep_alive"], -1)

	def test_validation_errors(self):

		# use to check validation errors

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "config.json"), "w") as handle:
				json.dump({"context": "big", "max_steps": 0}, handle)
			with self.assertRaises(C.ConfigError) as cm:
				C.configuration_load(None)
			self.assertIn("context", str(cm.exception))

	def test_bad_json_is_concise_error(self):

		# use to check bad json is concise error

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "config.json"), "w") as handle:
				handle.write("{nope")
			with self.assertRaises(C.ConfigError):
				C.configuration_load(None)

	def test_project_config_cannot_expand_roots_or_security(self):

		# use to check project configuration limits

		with Environment() as environment:
			os.makedirs(environment.path_join(".ada"))
			with open(environment.path_join(".ada/config.json"), "w") as handle:
				json.dump({"roots": ["/"], "shell_timeout": 9999, "model": "x:1", "ignore": ["gen/"]}, handle)
			configuration, warns = C.configuration_load(environment.directory_workspace, {"roots": [environment.root]})
			self.assertEqual(configuration["roots"], [environment.root])
			self.assertEqual(configuration["model"], "x:1")
			self.assertIn("gen/", configuration["ignore"])
			self.assertEqual(len(warns), 2)

	def test_cli_override_wins(self):

		# use to check cli override wins

		with Environment() as environment:
			configuration, _ = C.configuration_load(environment.directory_workspace, {"roots": [environment.root], "model": "cli:1"})
			self.assertEqual(configuration["model"], "cli:1")

	def test_system_prompt_precedence(self):

		# use to check system prompt precedence

		with Environment() as environment:
			configuration = dict(environment.configuration)
			self.assertEqual(C.prompt_load(configuration)[1], "built-in")
			with open(os.path.join(environment.directory_configuration, "system.md"), "w") as handle:
				handle.write("from file")
			self.assertEqual(C.prompt_load(configuration), ("from file", os.path.join(environment.directory_configuration, "system.md")))
			configuration["system"] = "legacy string"
			self.assertEqual(C.prompt_load(configuration)[0], "legacy string")
			path_alternate = os.path.join(environment.directory_configuration, "alt.md")
			with open(path_alternate, "w") as handle:
				handle.write("explicit")
			configuration["system_file"] = path_alternate
			self.assertEqual(C.prompt_load(configuration)[0], "explicit")

	def test_keep_alive_values(self):

		# use to check keep-alive values

		self.assertEqual(C.keep_alive_parse("-1"), -1)
		self.assertEqual(C.keep_alive_parse("300"), 300)
		self.assertEqual(C.keep_alive_parse("1h30m"), "1h30m")
		self.assertEqual(C.keep_alive_parse("1.5s"), "1.5s")
		for value in ("", "m", "10x", "10m5", True, None):
			self.assertIsNone(C.keep_alive_parse(value), value)

	def test_profile_validation(self):

		# use to check profile setting checks

		with Environment() as environment:
			for override in ({"color": "pink"}, {"approvals": "nowhere"}, {"keep_alive": "soon"}, {"threads": -1}, {"think": "yes"}, {"host": ""}):
				with self.assertRaises(C.ConfigError, msg=override):
					C.configuration_load(None, override)

	def test_save_merges_lists(self):

		# use to check saving grows lists

		with Environment() as environment:
			file_configuration = os.path.join(environment.directory_configuration, "config.json")
			with open(file_configuration, "w") as handle:
				json.dump({"roots": ["/a"], "context": 1024}, handle)
			C.configuration_save({"roots": ["/a", "/b"], "context": 2048, "threads": 4})
			saved = json.load(open(file_configuration))
			self.assertEqual(saved, {"roots": ["/a", "/b"], "context": 2048, "threads": 4})

if __name__ == "__main__":
	unittest.main()
