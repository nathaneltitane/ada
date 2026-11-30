import ast, os, py_compile, re, tempfile, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")

class SyntaxTests(unittest.TestCase):
	def test_all_python_sources_compile(self):

		# use to check all python sources compile

		paths_target = [os.path.join(ROOT, "ada")]
		for directory_base in ("source", "benchmarks"):
			for directory_path, _, names_entry in os.walk(os.path.join(ROOT, directory_base)):
				paths_target += [os.path.join(directory_path, name_entry) for name_entry in names_entry if name_entry.endswith(".py")]
		with tempfile.TemporaryDirectory() as directory_temporary:
			for index_target, path_source in enumerate(paths_target):
				py_compile.compile(path_source, cfile=os.path.join(directory_temporary, f"{index_target}.pyc"), doraise=True)
		self.assertGreater(len(paths_target), 15)

	def test_minimum_python_is_one_value(self):

		# use to check launcher installer and readme agree

		with open(os.path.join(ROOT, "ada")) as handle:
			version_launcher = tuple(int(number) for number in re.search(r"VERSION_PYTHON = \((\d+), (\d+)\)", handle.read()).groups())
		with open(os.path.join(ROOT, "install.sh")) as handle:
			text_installer = handle.read()
		version_installer = (int(re.search(r'version_python_major="(\d+)"', text_installer).group(1)), int(re.search(r'version_python_minor="(\d+)"', text_installer).group(1)))
		self.assertEqual(version_launcher, version_installer)
		text_version = f"Python {version_launcher[0]}.{version_launcher[1]}"
		for path_document in ("README.md", os.path.join("resources", "documentation", "USAGE.md")):
			with open(os.path.join(ROOT, path_document)) as handle:
				self.assertIn(text_version, handle.read(), path_document)

	def test_sources_parse_with_the_oldest_grammar(self):

		# use to check no newer syntax slips in

		with open(os.path.join(ROOT, "ada")) as handle:
			version_launcher = tuple(int(number) for number in re.search(r"VERSION_PYTHON = \((\d+), (\d+)\)", handle.read()).groups())
		paths_target = [os.path.join(ROOT, "ada")]
		for directory_base in ("source", "benchmarks"):
			for directory_path, _, names_entry in os.walk(os.path.join(ROOT, directory_base)):
				paths_target += [os.path.join(directory_path, name_entry) for name_entry in names_entry if name_entry.endswith(".py")]
		for path_source in paths_target:
			with open(path_source, encoding="utf-8") as handle:
				ast.parse(handle.read(), path_source, feature_version=version_launcher)

	def test_default_configuration_files_valid(self):

		# use to check default configuration files

		from helpers import module_configuration, module_permissions
		from ada_agent import jsonc
		file_configuration = os.path.join(ROOT, "resources", "configuration", "configuration.json")
		file_permissions = os.path.join(ROOT, "resources", "configuration", "permissions.json")
		with open(file_configuration) as handle:
			text_configuration = handle.read()
		with open(file_permissions) as handle:
			text_permissions = handle.read()
		configuration = jsonc.text_parse(text_configuration)
		merged = {**module_configuration.DEFAULTS, **configuration}
		self.assertEqual(module_configuration.configuration_validate(merged), [])
		permissions = jsonc.text_parse(text_permissions)
		self.assertEqual(set(permissions["defaults"]) - set(module_permissions.BUILTIN_DEFAULTS), set())

		# every setting is listed as a commented default with its built-in value

		for name_setting in module_configuration.DEFAULTS:
			self.assertIn(f'// "{name_setting}": ', text_configuration, name_setting)
		for name_setting, value_setting in module_permissions.BUILTIN_DEFAULTS.items():
			if name_setting != "verify.internal":
				self.assertIn(f'// "{name_setting}": "{value_setting}",', text_permissions, name_setting)

		# frame lines end at column 80

		for line_text in (text_configuration + text_permissions).splitlines():
			if "──" in line_text:
				self.assertEqual(len(line_text.expandtabs(4)), 80, line_text)

if __name__ == "__main__":
	unittest.main()
