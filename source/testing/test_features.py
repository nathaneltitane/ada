import os, shutil, sys, time, unittest
from unittest import mock
from helpers import *  # noqa
from ada_agent import sandbox as module_sandbox
from ada_agent import web as module_web
from ada_agent.agent import Agent
from ada_agent.context import ContextManager
from ada_agent.permissions import ALLOW, ASK, DENY

BUBBLEWRAP_AVAILABLE = module_sandbox.sandbox_check()[0]

# ripgrep shipped with a node package, when present

DIRECTORY_RIPGREP = os.path.expanduser("~/.nvm/versions/node/v20.20.2/lib/node_modules/@qwen-code/qwen-code/vendor/ripgrep/x64-linux")

# a minimal language server for tests

SERVER_FAKE = r'''import json, sys
def message_read():
	length = 0
	while True:
		line = sys.stdin.buffer.readline()
		if not line:
			sys.exit(0)
		if line in (b"\r\n", b"\n"):
			break
		name, _, value = line.decode().partition(":")
		if name.lower() == "content-length":
			length = int(value)
	return json.loads(sys.stdin.buffer.read(length))
def message_send(message):
	body = json.dumps({"jsonrpc": "2.0", **message}).encode()
	sys.stdout.buffer.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
	sys.stdout.buffer.flush()
while True:
	message = message_read()
	if message.get("method") == "initialize":
		message_send({"id": 900, "method": "workspace/configuration", "params": {"items": [{}]}})
		message_send({"id": message["id"], "result": {"capabilities": {}}})
	elif message.get("method") == "textDocument/didOpen":
		document = message["params"]["textDocument"]
		number = [index for index, line in enumerate(document["text"].splitlines()) if "bad" in line]
		message_send({"method": "textDocument/publishDiagnostics", "params": {"uri": document["uri"], "diagnostics": [
			{"range": {"start": {"line": index, "character": 4}}, "severity": 1, "message": "bad name", "source": "fake"} for index in number]}})
	elif message.get("method") == "shutdown":
		message_send({"id": message["id"], "result": None})
	elif message.get("method") == "exit":
		sys.exit(0)
'''

class GrepTests(unittest.TestCase):
	def test_context_modes_and_types(self):

		# use to check context lines, modes and types

		lines = "\n".join(f"line {number}" + (" target" if number in (5, 7, 30) else "") for number in range(1, 41)) + "\n"
		with Environment({"a.py": lines, "b.c": "target here\n", "notes.md": "target\n"}) as environment:
			output = environment.tools.tool_run("grep", {"pattern": "target", "path": "a.py", "context": 1})
			self.assertIn("a.py-4- line 4", output)
			self.assertIn("a.py:5: line 5 target", output)
			self.assertIn("a.py-6- line 6", output)
			self.assertIn("a.py:7: line 7 target", output)
			self.assertIn("--\na.py-29- line 29", output)
			self.assertEqual(output.count("line 6"), 1)
			output = environment.tools.tool_run("grep", {"pattern": "target", "mode": "files"})
			self.assertIn("3 files with matches", output)
			self.assertIn("b.c", output)
			output = environment.tools.tool_run("grep", {"pattern": "target", "mode": "count", "type": "py"})
			self.assertIn("a.py: 3", output)
			self.assertNotIn("b.c", output)
			output = environment.tools.tool_run("grep", {"pattern": "target", "type": "markdown,c", "mode": "files"})
			self.assertIn("notes.md", output)
			self.assertIn("b.c", output)
			self.assertNotIn("a.py", output)
			self.assertIn("unknown type", environment.tools.tool_run("grep", {"pattern": "x", "type": "cobol"}))
			self.assertIn("mode must be", environment.tools.tool_run("grep", {"pattern": "x", "mode": "all"}))

	def test_per_file_cap_is_reported(self):

		# use to check the cap note

		with Environment({"many.txt": "hit\n" * 25}) as environment:
			output = environment.tools.tool_run("grep", {"pattern": "hit"})
			self.assertIn("many.txt has 25 matches, 10 shown", output)
			self.assertEqual(output.count("many.txt:"), 10)

	@unittest.skipUnless(os.path.isfile(os.path.join(DIRECTORY_RIPGREP, "rg")), "ripgrep not found")
	def test_ripgrep_narrows_and_matches_python(self):

		# use to check ripgrep gives the same answer

		files = {f"source/file_{number}.py": ("needle\n" if number % 3 == 0 else "hay\n") for number in range(12)}
		with Environment(files) as environment:
			output_python = environment.tools.tool_run("grep", {"pattern": "need(le)?"})
			with mock.patch.dict(os.environ, {"PATH": DIRECTORY_RIPGREP + os.pathsep + os.environ["PATH"]}):
				output_ripgrep = environment.tools.tool_run("grep", {"pattern": "need(le)?"})

				# patterns ripgrep refuses fall back

				output_fallback = environment.tools.tool_run("grep", {"pattern": "(?<=nee)dle"})
			self.assertIn("files narrowed by ripgrep", output_ripgrep)
			lines_python = [line for line in output_python.splitlines()[1:] if not line.startswith("[")]
			lines_ripgrep = [line for line in output_ripgrep.splitlines()[1:] if not line.startswith("[")]
			self.assertEqual(len(lines_python), 4)
			self.assertEqual(lines_python, lines_ripgrep)
			self.assertIn("4 matches in 4 files", output_fallback)
			self.assertNotIn("ripgrep", output_fallback)

class ReadFooterTests(unittest.TestCase):
	def test_footer_says_where_to_continue(self):

		# use to check the paging footer

		with Environment({"long.txt": "x\n" * 300}) as environment:
			output = environment.tools.tool_run("read", {"path": "long.txt", "lines": 100})
			self.assertTrue(output.rstrip().endswith("[lines 1-100 of 300] more available, continue with start=101"))

class GitTests(unittest.TestCase):
	def test_show_blame_branch_and_references(self):

		# use to check the new git operations

		with Environment({"main.py": "one\ntwo\n"}, git=True) as environment:
			file_path = environment.path_join("main.py")
			with open(file_path, "a") as handle:
				handle.write("three\n")
			subprocess.run(["git", "-C", environment.directory_workspace, "commit", "-qam", "add three"], check=True,
						   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
			output = environment.tools.tool_run("git", {"operation": "show"})
			self.assertIn("add three", output)
			self.assertIn("+three", output)
			output = environment.tools.tool_run("git", {"operation": "diff", "ref": "HEAD~1"})
			self.assertIn("+three", output)
			output = environment.tools.tool_run("git", {"operation": "log", "path": "main.py", "patch": True})
			self.assertIn("add three", output)
			self.assertIn("+three", output)
			output = environment.tools.tool_run("git", {"operation": "blame", "path": "main.py", "start": 3, "lines": 1})
			self.assertIn("three", output)
			self.assertNotIn("one", output)
			self.assertIn("blame needs", environment.tools.tool_run("git", {"operation": "blame"}))
			self.assertIn("*", environment.tools.tool_run("git", {"operation": "branch"}))
			for reference in ("--output=/tmp/x", "HEAD:main.py", "a b"):
				self.assertIn("error: ref must be", environment.tools.tool_run("git", {"operation": "show", "ref": reference}), reference)
			for operation in ("show", "blame", "branch"):
				self.assertEqual(environment.policy.action_decide("git", {"operation": operation})[0], ALLOW)
			self.assertEqual(environment.policy.action_decide("git", {"operation": "push"})[0], DENY)

class ShellPolicyTests(unittest.TestCase):
	def test_command_lines_ask_and_are_checked(self):

		# use to check bash command lines

		with Environment() as environment:
			preflight = environment.tools.call_preflight("shell", {"command": "ls | wc -l"})
			self.assertEqual(preflight["policy_args"]["argv"], ["bash", "-c", "ls | wc -l"])
			self.assertEqual(environment.policy.action_decide("shell", preflight["policy_args"])[0], ASK)
			for command in ("ls && curl http://example.com", "git status; git push origin main", "cat ~/.ssh/id_rsa", "ls | xargs rm", "cat /etc/shadow"):
				arguments = environment.tools.call_preflight("shell", {"command": command})["policy_args"]
				self.assertEqual(environment.policy.action_decide("shell", arguments)[0], DENY, command)

	def test_plain_command_matches_argv_rule(self):

		# use to check plain command strings run as argv

		with Environment() as environment:
			environment.policy.permissions["rules"].append({"action": "allow", "tool": "shell", "argv": ["git", "status", "--short"]})
			arguments = environment.tools.call_preflight("shell", {"command": "git status --short"})["policy_args"]
			self.assertEqual(arguments["argv"], ["git", "status", "--short"])
			self.assertEqual(environment.policy.action_decide("shell", arguments)[0], ALLOW)
			for command in ("cd source", "FOO=1 ls", "ls *.py", "echo 'a b'", "ls ~"):
				self.assertEqual(environment.tools.call_preflight("shell", {"command": command})["policy_args"]["argv"][:2], ["bash", "-c"], command)

	def test_rules_cannot_allow_command_lines(self):

		# use to check a rule never skips the question

		with Environment(permissions_override={"rules": [{"action": "allow", "tool": "shell", "argv": ["bash"]}]}) as environment:
			arguments = environment.tools.call_preflight("shell", {"command": "ls"})["policy_args"]
			self.assertEqual(environment.policy.action_decide("shell", arguments)[0], ASK)

	def test_settings_are_checked(self):

		# use to check directory and environment values

		with Environment({"sub/file": "x"}) as environment:
			self.assertIn("not a directory", environment.tools.tool_run("shell", {"argv": ["true"], "directory": "missing"}).replace("not found", "not a directory"))
			self.assertIn("escapes", environment.tools.tool_run("shell", {"argv": ["true"], "directory": ".."}))
			self.assertIn("bad variable name", environment.tools.tool_run("shell", {"argv": ["true"], "environment": {"A=B": "1"}}))
			self.assertIn("give argv", environment.tools.tool_run("shell", {}))

@unittest.skipUnless(BUBBLEWRAP_AVAILABLE, "bubblewrap not available in this environment")
class ShellSandboxTests(unittest.TestCase):
	def test_pipes_directory_environment_and_errors(self):

		# use to check command lines and kept settings

		with Environment({"sub/a.txt": "alpha\nbeta\n"}) as environment:
			output = environment.tools.tool_run("shell", {"command": "cat sub/a.txt | grep -c a"})
			self.assertIn("2", output)
			output = environment.tools.tool_run("shell", {"argv": ["pwd"], "directory": "sub", "environment": {"GREETING": "hello"}})
			self.assertIn("\nsub", output)
			output = environment.tools.tool_run("shell", {"command": "echo $GREETING; ls"})
			self.assertIn("hello", output)
			self.assertIn("a.txt", output)
			self.assertTrue(output.startswith("[directory sub] exit=0"))
			output = environment.tools.tool_run("shell", {"command": "echo $GREETING", "environment": {"GREETING": None}, "directory": "."})
			self.assertNotIn("hello", output)
			output = environment.tools.tool_run("shell", {"command": "echo normal; echo broken >&2; exit 3"})
			self.assertIn("exit=3", output)
			self.assertLess(output.index("normal"), output.index("[standard error]"))
			self.assertLess(output.index("[standard error]"), output.index("broken"))
			self.assertEqual(environment.tools.tool_run("shell", {"argv": ["pwd"]}).splitlines()[-1], environment.workspace.root)

	def test_background_jobs(self):

		# use to check background jobs

		with Environment() as environment:
			output = environment.tools.tool_run("shell", {"command": "echo started; sleep 0.3; echo finished", "background": True})
			self.assertIn("started job 1", output)
			self.assertIn("1: running", environment.tools.tool_run("job", {}))
			for _ in range(50):
				output = environment.tools.tool_run("job", {"number": 1})
				if "exit=0" in output:
					break
				time.sleep(0.1)
			self.assertIn("exit=0", output)
			self.assertIn("finished", output)
			self.assertIn("(no new output)", environment.tools.tool_run("job", {"number": 1}))
			environment.tools.tool_run("shell", {"argv": ["sleep", "60"], "background": True})
			output = environment.tools.tool_run("job", {"number": 2, "stop": True})
			self.assertNotIn("running", output.splitlines()[0])
			self.assertIn("error: no background command 9; jobs:", environment.tools.tool_run("job", {"number": 9}))
			environment.tools.jobs.stop_all()

class PlanTests(unittest.TestCase):
	def test_plan_is_kept_and_rendered(self):

		# use to check the task list

		with Environment() as environment:
			self.assertEqual(environment.tools.tool_run("plan", {}), "(no plan yet)")
			output = environment.tools.tool_run("plan", {"items": [{"text": "find it", "status": "done"}, {"text": "fix it", "status": "active"}, {"text": "check", "status": "pending"}]})
			self.assertEqual(output, "plan, 1 of 3 done\n[x] find it\n[>] fix it\n[ ] check")
			self.assertEqual(environment.tools.tool_run("plan", {}), output)
			self.assertIn("error", environment.tools.tool_run("plan", {"items": [{"status": "done"}]}))

	def test_latest_plan_survives_pruning(self):

		# use to check pruning keeps the plan

		manager = ContextManager(4000, 500, 0.8, 0.5, [])
		plan_old, plan_new = "plan, 0 of 9 done\n" + "[ ] old step\n" * 20, "plan, 1 of 9 done\n" + "[ ] new step\n" * 20
		messages = [{"role": "user", "content": "task"},
					{"role": "tool", "tool_name": "plan", "content": plan_old}, {"role": "tool", "tool_name": "read", "content": "x" * 500},
					{"role": "tool", "tool_name": "plan", "content": plan_new}, {"role": "tool", "tool_name": "read", "content": "y" * 500},
					{"role": "tool", "tool_name": "read", "content": "z" * 500}]
		manager._results_stub(messages, 1)
		self.assertTrue(messages[1]["content"].startswith("[pruned"))
		self.assertEqual(messages[3]["content"], plan_new)
		self.assertTrue(messages[4]["content"].startswith("[pruned"))

class AnsweringInterface(StubInterface):
	interactive = True

	def __init__(self, answer):

		# use to answer questions in tests

		super().__init__()
		self.answer, self.questions = answer, []

	def question_answer(self, question, options):

		# use to record and answer

		self.questions.append((question, options))
		return self.answer

class AskAndTaskTests(unittest.TestCase):
	def test_questions_reach_the_user(self):

		# use to check the ask tool

		with Environment() as environment:
			server_mock = MockOllama([chunks_call(("ask", {"question": "Which one?", "options": ["red", "blue"]})), chunks_text("done")])
			environment.configuration["host"] = server_mock.url
			interface = AnsweringInterface("blue")
			agent = Agent(environment.configuration, environment.tools, environment.policy, interface, "SYSTEM")
			agent.turn_run("pick")
			server_mock.close()
			self.assertEqual(interface.questions, [("Which one?", ["red", "blue"])])
			self.assertEqual(server_mock.requests[1]["messages"][-1]["content"], "user answered: blue")

	def test_unattended_questions_return_guidance(self):

		# use to check unattended runs

		with Environment() as environment:
			server_mock = MockOllama([chunks_call(("ask", {"question": "Which one?"})), chunks_text("done")])
			environment.configuration["host"] = server_mock.url
			agent = Agent(environment.configuration, environment.tools, environment.policy, StubInterface(), "SYSTEM")
			agent.turn_run("pick")
			server_mock.close()
			self.assertIn("state the assumption", server_mock.requests[1]["messages"][-1]["content"])

	def test_helper_has_own_context_and_read_only_tools(self):

		# use to check the task tool

		with Environment({"config.py": "def settings_load():\n\tpass\n"}) as environment:
			script = [chunks_call(("task", {"prompt": "find settings_load"})),
					  chunks_call(("grep", {"pattern": "settings_load"})), chunks_text("config.py:1 defines settings_load", count_prompt=50, count_generated=7),
					  chunks_text("It is in config.py.")]
			server_mock = MockOllama(script)
			environment.configuration["host"] = server_mock.url
			agent = Agent(environment.configuration, environment.tools, environment.policy, StubInterface(), "SYSTEM")
			result = agent.turn_run("where is settings_load?")
			server_mock.close()
			request_helper = server_mock.requests[1]
			self.assertEqual(request_helper["messages"][-1], {"role": "user", "content": "find settings_load"})
			self.assertNotIn("SYSTEM", request_helper["messages"][0]["content"])
			names_helper = {tool["function"]["name"] for tool in request_helper["tools"]}
			self.assertTrue(names_helper <= {"project", "list", "glob", "grep", "symbol", "read", "git", "diagnostics"})
			self.assertNotIn("task", names_helper)
			self.assertIn("config.py:1", server_mock.requests[2]["messages"][-1]["content"])
			self.assertIn("helper report:\nconfig.py:1 defines settings_load", server_mock.requests[3]["messages"][-1]["content"])
			self.assertEqual(result["text"], "It is in config.py.")
			self.assertEqual(result["statistics"].passes, 4)

class WebTests(unittest.TestCase):
	def test_tools_off_by_default(self):

		# use to check web tools are optional

		with Environment() as environment:
			names = {tool["function"]["name"] for tool in environment.tools.definitions_available()}
			self.assertFalse(names & {"fetch", "search", "image"})
			self.assertIn("turned off", environment.tools.tool_run("fetch", {"url": "https://example.com"}))
			environment.configuration["web"] = True
			names = {tool["function"]["name"] for tool in environment.tools.definitions_available()}
			self.assertTrue({"fetch", "search"} <= names)

	def test_web_calls_always_ask(self):

		# use to check web permissions

		with Environment(permissions_override={"defaults": {"fetch": "allow", "search": "allow"}}) as environment:
			self.assertEqual(environment.policy.action_decide("fetch", {})[0], ASK)
			self.assertEqual(environment.policy.action_decide("search", {})[0], ASK)

	def test_local_addresses_refused(self):

		# use to check private addresses

		for url in ("http://127.0.0.1:11434/api/tags", "http://localhost/", "http://192.168.1.1/", "http://[::1]/", "file:///etc/passwd", "ftp://example.com/"):
			with self.assertRaises(module_web.WebError, msg=url):
				module_web.address_check(url)

	def test_pages_become_text(self):

		# use to check html reading

		page = "<html><head><title>Guide</title><style>p{}</style></head><body><h1>Intro</h1><script>bad()</script><p>First &amp; second.</p><ul><li>one</li><li>two</li></ul></body></html>"
		text, title = module_web.html_text(page)
		self.assertEqual(title, "Guide")
		self.assertIn("Intro", text)
		self.assertIn("First & second.", text)
		self.assertIn("- one", text)
		self.assertNotIn("bad()", text)
		with mock.patch("ada_agent.web.page_get", return_value=(page * 2000, "text/html", "https://example.org/guide")):
			output = module_web.page_fetch("https://example.org/guide")
			self.assertTrue(output.startswith("https://example.org/guide | Guide [text/html, characters 0-20000 of"))
			self.assertIn("more available, continue with start=20000", output)

	def test_search_results_are_read(self):

		# use to check search result parsing

		page = ('<div class="result"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.python.org%2F3%2F&amp;rut=x">Python <b>docs</b></a>'
				'<a class="result__snippet">The official documentation.</a></div>'
				'<div class="result"><a class="result__a" href="https://example.com/b">Second</a></div>')
		with mock.patch("ada_agent.web.page_get", return_value=(page, "text/html", "https://html.duckduckgo.com/")) as page_get:
			output = module_web.web_search("https://html.duckduckgo.com/html/?q={query}", "python docs", 5)
		self.assertEqual(page_get.call_args[0][0], "https://html.duckduckgo.com/html/?q=python+docs")
		self.assertIn("1. Python docs\n   https://docs.python.org/3/\n   The official documentation.", output)
		self.assertIn("2. Second\n   https://example.com/b", output)

class ImageTests(unittest.TestCase):
	def test_vision_model_describes_images(self):

		# use to check the image tool

		with Environment({"picture.png": "", "notes.txt": "text"}) as environment:
			with open(environment.path_join("picture.png"), "wb") as handle:
				handle.write(b"\x89PNG\r\n\x1a\nfake")
			self.assertNotIn("image", {tool["function"]["name"] for tool in environment.tools.definitions_available()})
			server_mock = MockOllama([(200, {"message": {"content": "A red square."}}), (404, {"error": "model not found"})])
			environment.configuration.update({"host": server_mock.url, "vision_model": "vision:test"})
			self.assertIn("image", {tool["function"]["name"] for tool in environment.tools.definitions_available()})
			output = environment.tools.tool_run("image", {"path": "picture.png", "question": "What colour?"})
			self.assertEqual(output, "vision:test on picture.png:\nA red square.")
			request = server_mock.requests[0]
			self.assertEqual(request["model"], "vision:test")
			self.assertEqual(request["keep_alive"], 0)
			self.assertEqual(request["messages"][0]["content"], "What colour?")
			self.assertEqual(request["messages"][0]["images"], ["iVBORw0KGgpmYWtl"])
			self.assertIn("Vision model not installed", environment.tools.tool_run("image", {"path": "picture.png"}))
			server_mock.close()
			self.assertIn("only png", environment.tools.tool_run("image", {"path": "notes.txt"}))

# system python, which the sandbox mounts

PYTHON_SYSTEM = shutil.which("python3", path="/usr/bin:/bin")

@unittest.skipUnless(BUBBLEWRAP_AVAILABLE and PYTHON_SYSTEM, "bubblewrap or system python not available in this environment")
class DiagnosticsTests(unittest.TestCase):
	def test_language_server_reports(self):

		# use to check diagnostics from a server

		with Environment({"server_fake.py": SERVER_FAKE, "code.py": "good = 1\nbad = 2\n", "clean.py": "fine = 1\n", "notes.xyz": "text\n"}) as environment:
			environment.configuration["language_servers"] = {".py": [PYTHON_SYSTEM, environment.path_join("server_fake.py")]}
			self.assertIn("diagnostics", {tool["function"]["name"] for tool in environment.tools.definitions_available()})
			output = environment.tools.tool_run("diagnostics", {"path": "code.py"})
			self.assertIn("1 error", output)
			self.assertIn("code.py:2:5: error: bad name [fake]", output)
			self.assertIn("clean.py: no problems reported", environment.tools.tool_run("diagnostics", {"path": "clean.py"}))
			self.assertIn("no language server for .xyz files", environment.tools.tool_run("diagnostics", {"path": "notes.xyz"}))

if __name__ == "__main__":
	unittest.main()
