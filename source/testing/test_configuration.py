import json, os, unittest
from helpers import *  # noqa
from ada_agent import configuration as module_configuration
from ada_agent import jsonc

class ConfigTests(unittest.TestCase):
	def test_partial_configuration_fills_defaults(self):

		# use to check partial configuration loads

		with Environment() as environment:
			partial = {"model": "qwen3-coder:30b-8k", "context": 8192, "output": 512, "roots": [environment.directory_root], "step_limit": 12, "tool_characters": 6000}
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump(partial, handle)
			configuration, warnings = module_configuration.configuration_load(None)
			self.assertEqual(configuration["tool_characters"], 6000)
			self.assertEqual(configuration["temperature"], 0.1)
			self.assertEqual(configuration["keep_alive"], -1)

	def test_validation_errors(self):

		# use to check validation errors

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump({"context": "big", "step_limit": 0}, handle)
			with self.assertRaises(module_configuration.ConfigurationError) as error_raised:
				module_configuration.configuration_load(None)
			self.assertIn("context", str(error_raised.exception))

	def test_invalid_json_is_concise_error(self):

		# use to check invalid json gives one error

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				handle.write("{nope")
			with self.assertRaises(module_configuration.ConfigurationError):
				module_configuration.configuration_load(None)

	def test_project_configuration_cannot_expand_roots_or_security(self):

		# use to check project configuration limits

		with Environment() as environment:
			os.makedirs(environment.path_join(".ada"))
			with open(environment.path_join(".ada/configuration.json"), "w") as handle:
				json.dump({"roots": ["/"], "shell_timeout": 9999, "model": "example:1", "ignore": ["generated/"]}, handle)
			configuration, warnings = module_configuration.configuration_load(environment.directory_workspace, {"roots": [environment.directory_root]})
			self.assertEqual(configuration["roots"], [environment.directory_root])
			self.assertEqual(configuration["model"], "example:1")
			self.assertIn("generated/", configuration["ignore"])
			self.assertEqual(len(warnings), 2)

	def test_command_line_override_wins(self):

		# use to check command line override wins

		with Environment() as environment:
			configuration, _ = module_configuration.configuration_load(environment.directory_workspace, {"roots": [environment.directory_root], "model": "command-line:1"})
			self.assertEqual(configuration["model"], "command-line:1")

	def test_system_prompt_precedence(self):

		# use to check system prompt precedence

		with Environment() as environment:
			configuration = dict(environment.configuration)
			self.assertEqual(module_configuration.prompt_load(configuration)[1], "built-in")
			with open(os.path.join(environment.directory_configuration, "system.md"), "w") as handle:
				handle.write("from file")
			self.assertEqual(module_configuration.prompt_load(configuration), ("from file", os.path.join(environment.directory_configuration, "system.md")))
			configuration["system"] = "inline string"
			self.assertEqual(module_configuration.prompt_load(configuration)[0], "inline string")
			path_alternate = os.path.join(environment.directory_configuration, "alternate.md")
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

		with Environment():
			for override in ({"color": "pink"}, {"approvals": "nowhere"}, {"keep_alive": "soon"}, {"threads": -1}, {"think": "yes"}, {"host": ""}, {"host": "127.0.0.1:11434"}, {"host": "http://"}):
				with self.assertRaises(module_configuration.ConfigurationError, msg=override):
					module_configuration.configuration_load(None, override)

	def test_save_merges_lists(self):

		# use to check saving grows lists

		with Environment() as environment:
			file_configuration = os.path.join(environment.directory_configuration, "configuration.json")
			with open(file_configuration, "w") as handle:
				json.dump({"roots": ["/first"], "context": 1024}, handle)
			module_configuration.configuration_save({"roots": ["/first", "/second"], "context": 2048, "threads": 4})
			saved = jsonc.text_parse(file_read(file_configuration))
			self.assertEqual(saved, {"roots": ["/first", "/second"], "context": 2048, "threads": 4})

	def test_context_zero_and_output_limit(self):

		# use to check context and output limits

		with Environment():
			configuration, _ = module_configuration.configuration_load(None)
			self.assertTrue(configuration["context_auto"])
			self.assertEqual((configuration["context"], configuration["output"], configuration["step_limit"]), (16384, 4096, 50))
			configuration, _ = module_configuration.configuration_load(None, {"context": 4096})
			self.assertFalse(configuration["context_auto"])
			self.assertEqual(configuration["output"], 2048)
			with self.assertRaises(module_configuration.ConfigurationError):
				module_configuration.configuration_load(None, {"context": 100})

	def test_comments_and_trailing_commas_read(self):

		# use to check commented files load

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				handle.write('// header\n{\n\t// "context": 16384,\n\n\t"context": 4096,\n\t"model": "a // not a comment",\n\t"roots": ["/example",],\n}\n')
			configuration, _ = module_configuration.configuration_load(None)
			self.assertEqual(configuration["context"], 4096)
			self.assertEqual(configuration["model"], "a // not a comment")
			self.assertEqual(configuration["roots"], ["/example"])

	def test_save_keeps_comments(self):

		# use to check saving keeps comments

		with Environment() as environment:
			file_configuration = os.path.join(environment.directory_configuration, "configuration.json")
			text = '// header\n\n{\n\t// "roots": [],\n\n\t"roots": [\n\t\t"/first"\n\t],\n\n\t// "model": "m",\n\n\t"model": "a"\n\n\t// "context": 16384,\n\n}\n'
			with open(file_configuration, "w") as handle:
				handle.write(text)
			module_configuration.configuration_save({"context": 4096})
			module_configuration.root_add("/second")
			module_configuration.configuration_save({"threads": 2})
			saved = file_read(file_configuration)
			self.assertEqual(jsonc.text_parse(saved), {"model": "a", "context": 4096, "roots": ["/first", "/second"], "threads": 2})
			self.assertIn('// "context": 16384,\n\n\t"context": 4096,', saved)
			self.assertIn('"model": "a",', saved)
			self.assertTrue(saved.startswith("// header\n"))
			self.assertIn('\t"threads": 2,\n}', saved)

	def test_lower_limits(self):

		# use to check limits refuse zero

		with Environment():
			for name_setting in ("output", "shell_timeout", "request_timeout", "search_timeout"):
				with self.assertRaises(module_configuration.ConfigurationError, msg=name_setting):
					module_configuration.configuration_load(None, {name_setting: 0})

	def test_protected_paths_and_caps_validated(self):

		# use to check protection and caps validated

		with Environment():

			# protected paths must be strings

			for value in ("~/.bashrc", [1], [""]):
				with self.assertRaises(module_configuration.ConfigurationError, msg=repr(value)):
					module_configuration.configuration_load(None, {"protected_paths": value})

			# caps refuse negatives

			for name_setting in ("sandbox_memory_size", "sandbox_processes"):
				with self.assertRaises(module_configuration.ConfigurationError, msg=name_setting):
					module_configuration.configuration_load(None, {name_setting: -1})

	def test_configuration_directory_protected(self):

		# use to check configuration directory protected

		with Environment() as environment:

			# list holds the configuration directory

			self.assertIn(module_configuration.configuration_locate(), module_configuration.paths_protected_list(environment.configuration))

			# list holds it without settings

			self.assertIn(module_configuration.configuration_locate(), module_configuration.paths_protected_list({"protected_paths": []}))

	def test_sandbox_paths_refused_and_skipped(self):

		# use to check sandbox paths refuse home, private directories and skip missing ones

		with Environment() as environment:
			directory_tools = os.path.join(environment.directory_temporary.name, "tools")
			os.makedirs(directory_tools)
			configuration = dict(environment.configuration, sandbox_paths=[directory_tools, "~", "/", "~/.ssh", environment.directory_configuration, "/missing/directory"])
			paths_mounted, problems = module_configuration.sandbox_paths_list(configuration)
			self.assertEqual(paths_mounted, [directory_tools])
			self.assertEqual(len(problems), 4, problems)
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump({"sandbox_paths": ["~"], "roots": [environment.directory_root]}, handle)
			with self.assertRaises(module_configuration.ConfigurationError) as error_raised:
				module_configuration.configuration_load(None)
			self.assertIn("sandbox_paths", str(error_raised.exception))

			# a project cannot set it

			self.assertNotIn("sandbox_paths", module_configuration.KEYS_PROJECT)

if __name__ == "__main__":
	unittest.main()
