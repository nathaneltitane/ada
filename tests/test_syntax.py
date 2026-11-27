import os, py_compile, tempfile, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

class SyntaxTests(unittest.TestCase):
	def test_all_python_sources_compile(self):

		# use to check all python sources compile

		targets = [os.path.join(ROOT, "ada")]
		for base in ("src", "tests", "benchmarks"):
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
		configuration = json.load(open(os.path.join(ROOT, "config", "config.json")))
		merged = {**module_configuration.DEFAULTS, **configuration}
		self.assertEqual(module_configuration.configuration_validate(merged), [])
		permissions = json.load(open(os.path.join(ROOT, "config", "permissions.json")))
		self.assertEqual(permissions["defaults"]["shell"], "ask")
		self.assertEqual(set(permissions["defaults"]) - set(module_permissions.BUILTIN_DEFAULTS), set())

if __name__ == "__main__":
	unittest.main()
