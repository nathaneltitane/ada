import subprocess, sys, unittest
from helpers import *  # noqa
from test_agent import agent_make

class DevelopmentTaskTests(unittest.TestCase):
	def test_fix_defect_and_verify(self):

		# use to check defect fix and verify

		files = {"package/__init__.py": "", "package/calculator.py": "def average(values):\n    return sum(values) / (len(values) + 1)\n",
				 "test_calculator.py": "import unittest\nfrom package.calculator import average\nclass CalculatorTests(unittest.TestCase):\n    def test_average(self):\n        self.assertEqual(average([2,4,6]), 4)\n"}
		with Environment(files, git=True) as environment:
			code_before = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], cwd=environment.directory_workspace, capture_output=True).returncode
			self.assertNotEqual(code_before, 0)
			script = [chunks_call(("grep", {"pattern": "def average"})),
					  chunks_call(("read", {"path": "package/calculator.py"})),
					  chunks_call(("edit", {"path": "package/calculator.py", "old": "len(values) + 1", "new": "len(values)"})),
					  chunks_call(("verify", {"name": "py_syntax"}), ("git", {"operation": "diff"})),
					  chunks_text("Fixed off-by-one in average().")]
			agent, server_mock, interface = agent_make(environment, script)
			result = agent.turn_run("fix average")
			server_mock.close()
			self.assertEqual(interface.asked, [])
			self.assertEqual(subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], cwd=environment.directory_workspace, capture_output=True).returncode, 0)
			contents_tool = [message["content"] for message in agent.messages if message["role"] == "tool"]
			self.assertIn("package/calculator.py:1:", contents_tool[0])
			self.assertIn("edited package/calculator.py: +1 -1", contents_tool[2])
			self.assertTrue(contents_tool[3].startswith("PASS py_syntax"))
			self.assertIn("-    return sum(values) / (len(values) + 1)", contents_tool[4])
			self.assertEqual(result["statistics"].passes, 5)
			self.assertEqual(result["statistics"].tool_calls, 5)

	def test_failed_verification_is_reported_as_failure(self):

		# use to check failed verification

		with Environment({"module.py": "value = 1\n"}) as environment:
			script = [chunks_call(("read", {"path": "module.py"}), ("edit", {"path": "module.py", "old": "value = 1", "new": "value = ("})), chunks_call(("verify", {"name": "py_syntax"})), chunks_text("broken")]
			agent, server_mock, interface = agent_make(environment, script)
			agent.turn_run("break it")
			server_mock.close()
			self.assertTrue([message["content"] for message in agent.messages if message["role"] == "tool"][2].startswith("FAIL py_syntax"))

if __name__ == "__main__":
	unittest.main()
