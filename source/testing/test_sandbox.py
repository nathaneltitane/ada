import contextlib, io, os, subprocess, sys, time, unittest
from unittest import mock
from helpers import *  # noqa
from ada_agent import sandbox as module_sandbox

BUBBLEWRAP_AVAILABLE = module_sandbox.sandbox_check()[0]
ENVIRONMENT_VARIABLES = {"PATH": "/usr/bin:/bin"}

class BoundedRunTests(unittest.TestCase):
	def test_truncation_keeps_head_and_tail_and_reports(self):

		# use to check head and tail truncation

		result = module_sandbox.bounded_run([sys.executable, "-c", "print('H'*10); print('x'*500000); print('TAIL')"], "/", ENVIRONMENT_VARIABLES, 20, 1000)
		self.assertEqual(result["returncode"], 0)
		self.assertTrue(result["output"].startswith("HHHHHHHHHH"))
		self.assertIn("TAIL", result["output"])
		self.assertGreater(result["omitted"], 400000)
		self.assertLess(len(result["output"]), 6000)
		self.assertIn("bytes omitted", result["output"])

	def test_timeout_kills_process_group(self):

		# use to check timeout kills process group

		code_source = "import subprocess,sys,time;child=subprocess.Popen(['sleep','60']);print(child.pid,flush=True);time.sleep(60)"
		time_start = time.monotonic()
		result = module_sandbox.bounded_run([sys.executable, "-c", code_source], "/", ENVIRONMENT_VARIABLES, 1.5, 10000)
		self.assertTrue(result["timed_out"])
		self.assertLess(time.monotonic() - time_start, 6)
		pid_child = int(result["output"].split()[0])
		time.sleep(0.3)
		with self.assertRaises(ProcessLookupError):
			os.kill(pid_child, 0) if not self._zombie_check(pid_child) else (_ for _ in ()).throw(ProcessLookupError())

	@staticmethod
	def _zombie_check(pid):

		# use to check for leftover processes

		try:
			with open(f"/proc/{pid}/stat") as handle:
				return "Z" in handle.read().rsplit(")", 1)[1].split()[0]
		except OSError:
			return False

	def test_background_child_cleaned_after_normal_exit(self):

		# use to check background child cleanup

		code_source = "import subprocess;child=subprocess.Popen(['sleep','60'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);print(child.pid)"
		result = module_sandbox.bounded_run([sys.executable, "-c", code_source], "/", ENVIRONMENT_VARIABLES, 10, 10000)
		pid_child = int(result["output"].split()[0])
		time.sleep(0.3)
		is_alive = os.path.exists(f"/proc/{pid_child}") and not self._zombie_check(pid_child)
		self.assertFalse(is_alive)

	def test_nonzero_exit_and_missing_binary(self):

		# use to check nonzero exit and missing binary

		self.assertEqual(module_sandbox.bounded_run([sys.executable, "-c", "import sys;sys.exit(3)"], "/", ENVIRONMENT_VARIABLES, 10, 100)["returncode"], 3)
		result = module_sandbox.bounded_run(["/nonexistent/bin"], "/", ENVIRONMENT_VARIABLES, 5, 100)
		self.assertIn("cannot start", result["error"])

	def test_stderr_is_merged(self):

		# use to check stderr is merged

		result = module_sandbox.bounded_run([sys.executable, "-c", "import sys;sys.stderr.write('ERR')"], "/", ENVIRONMENT_VARIABLES, 10, 100)
		self.assertIn("ERR", result["output"])

class BubblewrapArgvTests(unittest.TestCase):
	def test_read_only_default_and_hardening_flags(self):

		# use to check hardening flags

		command = module_sandbox.bubblewrap_argv_build("/w", False, ["ls"], [], [])
		self.assertIn("--unshare-all", command)
		self.assertIn("--clearenv", command)
		self.assertIn("--die-with-parent", command)
		index_command = command.index("/w")
		self.assertEqual(command[index_command - 1], "--ro-bind")
		self.assertNotIn("/home", command)
		self.assertEqual(command[-1], "ls")

	def test_writable_still_protects_git_and_masks(self):

		# use to check writable protections

		with Environment({"first.py": "content", ".env": "SECRET=1", "sub/.env.local": "content", ".ssh/key": "content"}, git=True) as environment:
			files_masked, directories_masked, truncated = module_sandbox.masks_find(environment.directory_workspace, 1000)
			self.assertFalse(truncated)
			self.assertEqual(sorted(os.path.basename(file_path) for file_path in files_masked), [".env", ".env.local"])
			self.assertEqual([os.path.basename(directory_path) for directory_path in directories_masked], [".ssh"])
			command = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, True, ["sh"], files_masked, directories_masked)
			self.assertEqual(command[command.index(environment.directory_workspace) - 1], "--bind")
			path_git = os.path.join(environment.directory_workspace, ".git")
			self.assertEqual(command[command.index(path_git) - 1], "--ro-bind")
			self.assertIn(os.path.join(path_git, "config"), command)
			self.assertIn("--tmpfs", command)

	def test_mask_scan_truncation_fails_closed(self):

		# use to check mask scan truncation fails closed

		with Environment({f"directory/file{index_file}": "content" for index_file in range(50)}) as environment:
			_, _, truncated = module_sandbox.masks_find(environment.directory_workspace, 10)
			self.assertTrue(truncated)
			if BUBBLEWRAP_AVAILABLE:
				result = module_sandbox.sandboxed_run(environment.directory_workspace, ["true"], False, 5, 1000, 10)
				self.assertIn("too large", result["error"])

class FailClosedTests(unittest.TestCase):
	def test_no_bubblewrap_means_no_start(self):

		# use to check ADA refuses to start without its sandbox

		from ada_agent import command_line as module_command_line
		from ada_agent.messages import ERROR_SANDBOX_MISSING
		stream = io.StringIO()
		with Environment({"file": "content"}) as environment:
			with mock.patch.dict(module_sandbox._sandbox_state, {"result": (False, ERROR_SANDBOX_MISSING)}), contextlib.redirect_stderr(stream):
				code = module_command_line.main(["-p", "touch pwned", "-w", environment.directory_workspace])
			self.assertEqual(code, 2)
			self.assertIn(ERROR_SANDBOX_MISSING, " ".join(stream.getvalue().split()))
			self.assertFalse(os.path.exists(environment.path_join("pwned")))

	def test_prompt_interrupted_exits_130(self):

		# use to check Ctrl+C during a one-off request exits 130, not as a failure

		from ada_agent import command_line as module_command_line
		from ada_agent import agent as module_agent
		stream = io.StringIO()
		with Environment({"file": "content"}) as environment:
			with mock.patch.dict(module_sandbox._sandbox_state, {"result": (True, "")}), mock.patch.object(module_agent.Agent, "turn_run", side_effect=KeyboardInterrupt), contextlib.redirect_stderr(stream), contextlib.redirect_stdout(io.StringIO()):
				code = module_command_line.main(["-p", "count", "-w", environment.directory_workspace, "--root", environment.directory_workspace, "--no-session"])
			self.assertEqual(code, module_command_line.CODE_INTERRUPTED)

	def test_no_bubblewrap_means_no_execution(self):

		# use to check a sandbox lost after start still runs nothing

		with Environment({"file": "content"}) as environment:
			with mock.patch.dict(module_sandbox._sandbox_state, {"result": (False, "lost")}):
				output = environment.tools.tool_run("shell", {"argv": ["touch", "pwned"]})
			self.assertIn("refusing to run unsandboxed", output)
			self.assertFalse(os.path.exists(environment.path_join("pwned")))

@unittest.skipUnless(BUBBLEWRAP_AVAILABLE, "bubblewrap not available in this environment")
class RealSandboxTests(unittest.TestCase):
	def test_initialization_and_readonly(self):

		# use to check initialization and readonly

		with Environment({"note.txt": "hi"}) as environment:
			self.assertIn("hi", environment.tools.tool_run("shell", {"argv": ["cat", "note.txt"]}))
			self.assertIn("exit=1", environment.tools.tool_run("shell", {"argv": ["touch", "new"]}))
			self.assertFalse(os.path.exists(environment.path_join("new")))
			self.assertIn("exit=0", environment.tools.tool_run("shell", {"argv": ["touch", "new"], "write": True}))
			self.assertTrue(os.path.exists(environment.path_join("new")))

	def test_network_isolated(self):

		# use to check network isolated

		with Environment({"file": "content"}) as environment:
			code_source = "import socket;connection=socket.socket();connection.settimeout(3)\ntry:\n connection.connect(('1.1.1.1',53));print('CONNECTED')\nexcept Exception as error:\n print('BLOCKED',error)"
			output = environment.tools.tool_run("shell", {"argv": ["python3", "-c", code_source]})
			self.assertIn("BLOCKED", output)

	def test_secrets_home_and_environment_hidden(self):

		# use to check secrets home and environment hidden

		os.environ["ADA_TEST_SECRET"] = "leak"
		with Environment({".env": "TOKEN=abc", "file": "content"}, git=True) as environment:
			output = environment.tools.tool_run("shell", {"argv": ["sh", "-c", "cat .env; env; ls /home /root; cat .git/config"]})
			self.assertNotIn("TOKEN=abc", output)
			self.assertNotIn("leak", output)

	def test_git_reads_and_masks_read_empty(self):

		# use to check git works with its configuration masked

		with Environment({".env": "TOKEN=abc", "file": "content"}, git=True) as environment:
			output = environment.tools.tool_run("shell", {"argv": ["git", "status", "--short"]})
			self.assertIn("exit=0", output)
			self.assertNotIn("Permission denied", output)
			output = environment.tools.tool_run("shell", {"argv": ["cat", ".env", ".git/config"]})
			self.assertIn("exit=0", output)
			self.assertNotIn("TOKEN=abc", output)

	def test_git_directory_not_writable_even_with_write(self):

		# use to check git directory protection

		with Environment({"file": "content"}, git=True) as environment:
			output = environment.tools.tool_run("shell", {"argv": ["sh", "-c", "echo content > .git/hooks/evil"], "write": True})
			self.assertNotIn("exit=0", output)

	def test_timeout_and_output_cap(self):

		# use to check timeout and output cap

		with Environment({"file": "content"}, configuration_override={"shell_output_bytes": 2000}) as environment:
			output = environment.tools.tool_run("shell", {"argv": ["sh", "-c", "yes | head -c 1000000"]})
			self.assertIn("omitted", output)
			output = environment.tools.tool_run("shell", {"argv": ["sleep", "30"], "timeout": 2})
			self.assertIn("TIMED OUT", output)

class ResourceLimitTests(unittest.TestCase):
	def setUp(self):

		# use to keep the sandbox state

		self.state_saved = dict(module_sandbox._sandbox_state)

	def tearDown(self):

		# use to restore the sandbox state

		module_sandbox._sandbox_state.clear()
		module_sandbox._sandbox_state.update(self.state_saved)

	def test_limits_off_when_zero(self):

		# use to check zero limits off

		self.assertEqual(module_sandbox.limits_apply(0, 0), ([], None))

	def test_limits_with_scope(self):

		# use to check scope limits prefix

		# force a working scope

		module_sandbox._sandbox_state["scope"] = True

		# prefix holds both caps

		prefix, preexec = module_sandbox.limits_apply(512, 32)
		self.assertIsNone(preexec)
		self.assertIn("MemoryMax=512M", prefix)
		self.assertIn("MemorySwapMax=0", prefix)
		self.assertIn("TasksMax=32", prefix)
		self.assertEqual(prefix[-1], "--")

	def test_limits_without_scope(self):

		# use to check fallback limits

		# force a missing scope

		module_sandbox._sandbox_state["scope"] = False

		# fallback is a callable

		prefix, preexec = module_sandbox.limits_apply(512, 32)
		self.assertEqual(prefix, [])
		self.assertTrue(callable(preexec))

	def test_readonly_paths_bound(self):

		# use to check readonly path binds

		with Environment({"keep.txt": "content"}) as environment:
			path_keep = environment.path_join("keep.txt")

			# writable run adds the bind

			command = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, True, ["sh"], [], [], paths_readonly=[path_keep])
			index_command = command.index("--ro-bind", command.index("--bind"))
			self.assertEqual(command[index_command:index_command + 3], ["--ro-bind", path_keep, path_keep])

			# readonly run adds none

			command = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, False, ["sh"], [], [], paths_readonly=[path_keep])
			self.assertNotIn(["--ro-bind", path_keep, path_keep], [command[index:index + 3] for index in range(len(command) - 2)])

	@unittest.skipUnless(BUBBLEWRAP_AVAILABLE and module_sandbox.scope_check(), "bubblewrap or scope not available")
	def test_memory_cap_enforced(self):

		# use to check memory cap enforced

		with Environment({"file": "content"}) as environment:

			# allocate more than the cap

			result = module_sandbox.sandboxed_run(environment.directory_workspace, ["python3", "-c", "block = bytearray(300 * 1024 * 1024); print(len(block))"],
									 False, 30, 10000, 1000, memory_megabytes=128)

			# the command must fail - swap and scope limits explain a pass

			with open("/proc/meminfo") as handle:
				lines_swap = [line for line in handle if line.startswith("SwapTotal")]
			result_probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", "MemoryMax=128M", "-p", "MemorySwapMax=0", "--",
									"sh", "-c", "cat /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.max /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.swap.max"],
								   capture_output=True, text=True)
			self.assertNotEqual(result["returncode"], 0, f"{result} {lines_swap} scope limits: {result_probe.stdout.split()} {result_probe.stderr.strip()}")

	@unittest.skipUnless(BUBBLEWRAP_AVAILABLE, "bubblewrap not available")
	def test_memory_cap_without_scope(self):

		# use to check the address space fallback caps memory

		state_saved = dict(module_sandbox._sandbox_state)
		module_sandbox._sandbox_state["scope"] = False
		try:
			with Environment({"file": "content"}) as environment:
				result = module_sandbox.sandboxed_run(environment.directory_workspace, ["python3", "-c", "block = bytearray(300 * 1024 * 1024); print(len(block))"],
										 False, 30, 10000, 1000, memory_megabytes=128)
				self.assertNotEqual(result["returncode"], 0, result)
		finally:
			module_sandbox._sandbox_state.clear()
			module_sandbox._sandbox_state.update(state_saved)

class SandboxHomeTests(unittest.TestCase):
	@unittest.skipUnless(BUBBLEWRAP_AVAILABLE, "bubblewrap not available")
	def test_tool_directories_user_and_network(self):

		# use to check mounted tool directories, the user lookup and network

		with Environment({"file": "content"}) as environment:
			directory_tools = os.path.join(environment.directory_temporary.name, "tools")
			tree_make(directory_tools, {"bin/tool_sample": "#!/bin/sh\necho sample ran\n", "credentials.toml": "token", "lib/data": "kept"})
			os.chmod(os.path.join(directory_tools, "bin", "tool_sample"), 0o755)
			home = os.path.realpath(os.path.expanduser("~"))
			script = (f"tool_sample; cat {directory_tools}/lib/data; echo; cat {directory_tools}/credentials.toml; echo [$?]; "
					  f"touch {directory_tools}/new 2>/dev/null || echo read only; whoami; echo $HOME; ls -A {home} | wc -l; getent hosts localhost >/dev/null; echo lookup $?")
			result = module_sandbox.sandboxed_run(environment.directory_workspace, ["bash", "-c", script], False, 30, 10000, 1000, paths_mounted=[directory_tools])
			lines = result["output"].splitlines()

			# the tool runs by name, credentials read empty, nothing is written

			self.assertEqual(lines[:4], ["sample ran", "kept", "[0]", "read only"], result)

			# the user has a name, home is real but empty apart from mounts

			import pwd
			self.assertEqual(lines[4], pwd.getpwuid(os.getuid()).pw_name)
			self.assertEqual(lines[5], home)
			self.assertEqual(lines[6], "0")

			# network files are only there with network

			command_plain = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, False, ["true"], [], [])
			command_network = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, False, ["true"], [], [], network=True)
			self.assertNotIn("--share-net", command_plain)
			self.assertNotIn("/etc/resolv.conf", command_plain)
			self.assertIn("--share-net", command_network)
			self.assertEqual("/etc/resolv.conf" in command_network, os.path.exists("/etc/resolv.conf"))

	def test_search_path_finds_bin_and_newest_node(self):

		# use to check program directories and the newest node come first

		with Environment() as environment:
			directory_base = environment.directory_temporary.name
			tree_make(directory_base, {"cargo/bin/cargo": "", "local/bin/tool": "", "nvm/versions/node/v9.1.0/bin/node": "", "nvm/versions/node/v20.2.0/bin/node": "", "plain/data": ""})
			paths = [os.path.join(directory_base, name) for name in ("cargo", "local/bin", "nvm", "plain")]
			self.assertEqual(module_sandbox.search_path_build(paths).split(":"), [os.path.join(directory_base, "cargo/bin"), os.path.join(directory_base, "local/bin"),
							 os.path.join(directory_base, "nvm/versions/node/v20.2.0/bin"), "/usr/local/bin", "/usr/bin", "/bin"])

if __name__ == "__main__":
	unittest.main()
