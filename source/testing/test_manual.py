import os, re, unittest
from helpers import *  # noqa
from ada_agent import __version__, command_line

FILE_MANUAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "resources", "documentation", "ada.1")

def manual_read():

	# use to read the manual without roff escapes

	return open(FILE_MANUAL, encoding="utf-8").read().replace("\\-", "-")

class ManualTests(unittest.TestCase):
	def test_every_option_is_in_the_manual(self):

		# use to catch an option missing from the manual

		text_manual = manual_read()
		list_missing = []
		for action in command_line.parser_build()._actions:
			for option in action.option_strings:
				if not re.search(r"(?<![\w-])" + re.escape(option) + r"(?![\w-])", text_manual):
					list_missing.append(option)
		self.assertEqual(list_missing, [], "add these options to resources/documentation/ada.1")

	def test_every_slash_command_is_in_the_manual(self):

		# use to catch a slash command missing from the manual

		text_manual = manual_read()
		list_commands = [line.split()[0] for line in command_line.HELP.splitlines() if line.startswith("/")]
		self.assertTrue(list_commands)
		list_missing = [command for command in list_commands if not re.search(r"\.BR? " + re.escape(command) + r"\b", text_manual)]
		self.assertEqual(list_missing, [], "add these slash commands to resources/documentation/ada.1")

	def test_manual_version_matches(self):

		# use to keep the manual version with the program

		self.assertIn(f'"ADA {__version__}"', manual_read().splitlines()[0])

if __name__ == "__main__":
	unittest.main()
