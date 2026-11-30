import os, py_compile, tempfile, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")

class SyntaxTests(unittest.TestCase):
	def test_all_python_sources_compile(self):

		# use to check all python sources compile

		targets = [os.path.join(ROOT, "ada")]
		for base in ("source", "benchmarks"):
			for dirpath, _, names in os.walk(os.path.join(ROOT, base)):
				targets += [os.path.join(dirpath, name) for name in names if name.endswith(".py")]
		with tempfile.TemporaryDirectory() as temporary:
			for index, path in enumerate(targets):
				py_compile.compile(path, cfile=os.path.join(temporary, f"{index}.pyc"), doraise=True)
		self.assertGreater(len(targets), 15)

	def test_default_config_files_valid(self):

		# use to check default config files valid

		import json
		from helpers import module_configuration, module_permissions
		from ada_agent import jsonc
		configuration = jsonc.text_parse(open(os.path.join(ROOT, "resources", "configuration", "configuration.json")).read())
		merged = {**module_configuration.DEFAULTS, **configuration}
		self.assertEqual(module_configuration.configuration_validate(merged), [])
		permissions = jsonc.text_parse(open(os.path.join(ROOT, "resources", "configuration", "permissions.json")).read())
		self.assertEqual(set(permissions["defaults"]) - set(module_permissions.BUILTIN_DEFAULTS), set())

		# every setting is listed as a commented default with its built-in value

		text_configuration = open(os.path.join(ROOT, "resources", "configuration", "configuration.json")).read()
		for key, value in module_configuration.DEFAULTS.items():
			self.assertIn(f'// "{key}": ', text_configuration, key)
		text_permissions = open(os.path.join(ROOT, "resources", "configuration", "permissions.json")).read()
		for key, value in module_permissions.BUILTIN_DEFAULTS.items():
			if key != "verify.internal":
				self.assertIn(f'// "{key}": "{value}",', text_permissions, key)

		# frame lines end at column 80

		for line in (text_configuration + text_permissions).splitlines():
			if "──" in line:
				self.assertEqual(len(line.expandtabs(4)), 80, line)

if __name__ == "__main__":
	unittest.main()
