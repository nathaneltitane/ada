import json, os, unittest
from helpers import *  # noqa
from ada_agent import configuration as module_configuration
from ada_agent import jsonc

class ConfigTests(unittest.TestCase):
	def test_legacy_config_compatible(self):

		# use to check legacy config compatible

		with Environment() as environment:
			legacy = {"model": "qwen3-coder:30b-8k", "context": 8192, "output": 512, "roots": [environment.root], "step_limit": 12, "tool_characters": 6000}
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump(legacy, handle)
			configuration, warns = module_configuration.configuration_load(None)
			self.assertEqual(configuration["tool_characters"], 6000)
			self.assertEqual(configuration["temperature"], 0.1)
			self.assertEqual(configuration["keep_alive"], -1)

	def test_validation_errors(self):

		# use to check validation errors

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump({"context": "big", "step_limit": 0}, handle)
			with self.assertRaises(module_configuration.ConfigError) as cm:
				module_configuration.configuration_load(None)
			self.assertIn("context", str(cm.exception))

	def test_bad_json_is_concise_error(self):

		# use to check bad json is concise error

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				handle.write("{nope")
			with self.assertRaises(module_configuration.ConfigError):
				module_configuration.configuration_load(None)

	def test_project_config_cannot_expand_roots_or_security(self):

		# use to check project configuration limits

		with Environment() as environment:
			os.makedirs(environment.path_join(".ada"))
			with open(environment.path_join(".ada/configuration.json"), "w") as handle:
				json.dump({"roots": ["/"], "shell_timeout": 9999, "model": "x:1", "ignore": ["gen/"]}, handle)
			configuration, warns = module_configuration.configuration_load(environment.directory_workspace, {"roots": [environment.root]})
			self.assertEqual(configuration["roots"], [environment.root])
			self.assertEqual(configuration["model"], "x:1")
			self.assertIn("gen/", configuration["ignore"])
			self.assertEqual(len(warns), 2)

	def test_cli_override_wins(self):

		# use to check command line override wins

		with Environment() as environment:
			configuration, _ = module_configuration.configuration_load(environment.directory_workspace, {"roots": [environment.root], "model": "command-line:1"})
			self.assertEqual(configuration["model"], "command-line:1")

	def test_system_prompt_precedence(self):

		# use to check system prompt precedence

		with Environment() as environment:
			configuration = dict(environment.configuration)
			self.assertEqual(module_configuration.prompt_load(configuration)[1], "built-in")
			with open(os.path.join(environment.directory_configuration, "system.md"), "w") as handle:
				handle.write("from file")
			self.assertEqual(module_configuration.prompt_load(configuration), ("from file", os.path.join(environment.directory_configuration, "system.md")))
			configuration["system"] = "legacy string"
			self.assertEqual(module_configuration.prompt_load(configuration)[0], "legacy string")
			path_alternate = os.path.join(environment.directory_configuration, "alt.md")
			with open(path_alternate, "w") as handle:
				handle.write("explicit")
			configuration["system_file"] = path_alternate
			self.assertEqual(module_configuration.prompt_load(configuration)[0], "explicit")

	def test_keep_alive_values(self):

		# use to check keep-alive values

		self.assertEqual(module_configuration.keep_alive_parse("-1"), -1)
		self.assertEqual(module_configuration.keep_alive_parse("300"), 300)
		self.assertEqual(module_configuration.keep_alive_parse("1h30m"), "1h30m")
		self.assertEqual(module_configuration.keep_alive_parse("1.5s"), "1.5s")
		for value in ("", "m", "10x", "10m5", True, None):
			self.assertIsNone(module_configuration.keep_alive_parse(value), value)

	def test_profile_validation(self):

		# use to check profile setting checks

		with Environment() as environment:
			for override in ({"color": "pink"}, {"approvals": "nowhere"}, {"keep_alive": "soon"}, {"threads": -1}, {"think": "yes"}, {"host": ""}):
				with self.assertRaises(module_configuration.ConfigError, msg=override):
					module_configuration.configuration_load(None, override)

	def test_save_merges_lists(self):

		# use to check saving grows lists

		with Environment() as environment:
			file_configuration = os.path.join(environment.directory_configuration, "configuration.json")
			with open(file_configuration, "w") as handle:
				json.dump({"roots": ["/a"], "context": 1024}, handle)
			module_configuration.configuration_save({"roots": ["/a", "/b"], "context": 2048, "threads": 4})
			saved = jsonc.text_parse(open(file_configuration).read())
			self.assertEqual(saved, {"roots": ["/a", "/b"], "context": 2048, "threads": 4})

	def test_context_zero_and_output_limit(self):

		# use to check context 0 waits for the model and output keeps half the context

		with Environment() as environment:
			configuration, _ = module_configuration.configuration_load(None)
			self.assertTrue(configuration["context_auto"])
			self.assertEqual((configuration["context"], configuration["output"], configuration["step_limit"]), (16384, 4096, 50))
			configuration, _ = module_configuration.configuration_load(None, {"context": 4096})
			self.assertFalse(configuration["context_auto"])
			self.assertEqual(configuration["output"], 2048)
			with self.assertRaises(module_configuration.ConfigError):
				module_configuration.configuration_load(None, {"context": 100})

	def test_comments_and_trailing_commas_read(self):

		# use to check commented settings files load

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				handle.write('// header\n{\n\t// "context": 16384,\n\n\t"context": 4096,\n\t"model": "a // not a comment",\n\t"roots": ["/x",],\n}\n')
			configuration, _ = module_configuration.configuration_load(None)
			self.assertEqual(configuration["context"], 4096)
			self.assertEqual(configuration["model"], "a // not a comment")
			self.assertEqual(configuration["roots"], ["/x"])

	def test_save_keeps_comments(self):

		# use to check saving changes only the saved values

		with Environment() as environment:
			file_configuration = os.path.join(environment.directory_configuration, "configuration.json")
			text = '// header\n\n{\n\t// "roots": [],\n\n\t"roots": [\n\t\t"/a"\n\t],\n\n\t// "model": "m",\n\n\t"model": "a"\n\n\t// "context": 16384,\n\n}\n'
			with open(file_configuration, "w") as handle:
				handle.write(text)
			module_configuration.configuration_save({"context": 4096})
			module_configuration.root_add("/b")
			module_configuration.configuration_save({"threads": 2})
			saved = open(file_configuration).read()
			self.assertEqual(jsonc.text_parse(saved), {"model": "a", "context": 4096, "roots": ["/a", "/b"], "threads": 2})
			self.assertIn('// "context": 16384,\n\n\t"context": 4096,', saved)
			self.assertIn('"model": "a",', saved)
			self.assertTrue(saved.startswith("// header\n"))
			self.assertIn('\t"threads": 2,\n}', saved)

	def test_lower_limits(self):

		# use to check counts and time limits refuse 0

		with Environment():
			for key in ("output", "shell_timeout", "request_timeout", "search_timeout"):
				with self.assertRaises(module_configuration.ConfigError, msg=key):
					module_configuration.configuration_load(None, {key: 0})

	def test_protected_paths_and_caps_validated(self):

		# use to check protection and caps validated

		with Environment():

			# protected paths must be strings

			for value in ("~/.bashrc", [1], [""]):
				with self.assertRaises(module_configuration.ConfigError, msg=repr(value)):
					module_configuration.configuration_load(None, {"protected_paths": value})

			# caps refuse negatives

			for key in ("sandbox_memory_megabytes", "sandbox_processes"):
				with self.assertRaises(module_configuration.ConfigError, msg=key):
					module_configuration.configuration_load(None, {key: -1})

	def test_configuration_directory_protected(self):

		# use to check configuration directory protected

		with Environment() as environment:

			# list holds the configuration directory

			self.assertIn(module_configuration.configuration_locate(), module_configuration.paths_protected_list(environment.configuration))

			# list holds it without settings

			self.assertIn(module_configuration.configuration_locate(), module_configuration.paths_protected_list({"protected_paths": []}))

if __name__ == "__main__":
	unittest.main()
