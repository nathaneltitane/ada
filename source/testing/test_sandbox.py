import os, subprocess, sys, time, unittest
from helpers import *  # noqa
from ada_agent import sandbox as module_sandbox

HAVE_BWRAP = module_sandbox.sandbox_check()[0]
ENV = {"PATH": "/usr/bin:/bin"}

class BoundedRunTests(unittest.TestCase):
	def test_truncation_keeps_head_and_tail_and_reports(self):

		# use to check head and tail truncation

		result = module_sandbox.bounded_run([sys.executable, "-c", "print('H'*10); print('x'*500000); print('TAIL')"], "/", ENV, 20, 1000)
		self.assertEqual(result["returncode"], 0)
		self.assertTrue(result["output"].startswith("HHHHHHHHHH"))
		self.assertIn("TAIL", result["output"])
		self.assertGreater(result["omitted"], 400000)
		self.assertLess(len(result["output"]), 6000)
		self.assertIn("bytes omitted", result["output"])

	def test_timeout_kills_process_group(self):

		# use to check timeout kills process group

		code = "import subprocess,sys,time;p=subprocess.Popen(['sleep','60']);print(p.pid,flush=True);time.sleep(60)"
		start = time.monotonic()
		result = module_sandbox.bounded_run([sys.executable, "-c", code], "/", ENV, 1.5, 10000)
		self.assertTrue(result["timed_out"])
		self.assertLess(time.monotonic() - start, 6)
		child = int(result["output"].split()[0])
		time.sleep(0.3)
		with self.assertRaises(ProcessLookupError):
			os.kill(child, 0) if not self._zombie_check(child) else (_ for _ in ()).throw(ProcessLookupError())

	@staticmethod
	def _zombie_check(pid):

		# use to check for leftover processes

		try:
			return "Z" in open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0]
		except OSError:
			return False

	def test_background_child_cleaned_after_normal_exit(self):

		# use to check background child cleanup

		code = "import subprocess;p=subprocess.Popen(['sleep','60'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);print(p.pid)"
		result = module_sandbox.bounded_run([sys.executable, "-c", code], "/", ENV, 10, 10000)
		child = int(result["output"].split()[0])
		time.sleep(0.3)
		alive = os.path.exists(f"/proc/{child}") and not self._zombie_check(child)
		self.assertFalse(alive)

	def test_nonzero_exit_and_missing_binary(self):

		# use to check nonzero exit and missing binary

		self.assertEqual(module_sandbox.bounded_run([sys.executable, "-c", "import sys;sys.exit(3)"], "/", ENV, 10, 100)["returncode"], 3)
		result = module_sandbox.bounded_run(["/nonexistent/bin"], "/", ENV, 5, 100)
		self.assertIn("cannot start", result["error"])

	def test_stderr_is_merged(self):

		# use to check stderr is merged

		result = module_sandbox.bounded_run([sys.executable, "-c", "import sys;sys.stderr.write('ERR')"], "/", ENV, 10, 100)
		self.assertIn("ERR", result["output"])

class BubblewrapArgvTests(unittest.TestCase):
	def test_read_only_default_and_hardening_flags(self):

		# use to check hardening flags

		command = module_sandbox.bubblewrap_argv_build("/w", False, ["ls"], [], [])
		self.assertIn("--unshare-all", command)
		self.assertIn("--clearenv", command)
		self.assertIn("--die-with-parent", command)
		position = command.index("/w")
		self.assertEqual(command[position - 1], "--ro-bind")
		self.assertNotIn("/home", command)
		self.assertEqual(command[-1], "ls")

	def test_writable_still_protects_git_and_masks(self):

		# use to check writable protections

		with Environment({"a.py": "x", ".env": "S=1", "sub/.env.local": "x", ".ssh/k": "x"}, git=True) as environment:
			files, directories, trunc = module_sandbox.masks_find(environment.directory_workspace, 1000)
			self.assertFalse(trunc)
			self.assertEqual(sorted(os.path.basename(file_path) for file_path in files), [".env", ".env.local"])
			self.assertEqual([os.path.basename(directory_path) for directory_path in directories], [".ssh"])
			command = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, True, ["sh"], files, directories)
			self.assertEqual(command[command.index(environment.directory_workspace) - 1], "--bind")
			git = os.path.join(environment.directory_workspace, ".git")
			self.assertEqual(command[command.index(git) - 1], "--ro-bind")
			self.assertIn(os.path.join(git, "config"), command)
			self.assertIn("--tmpfs", command)

	def test_mask_scan_truncation_fails_closed(self):

		# use to check mask scan truncation fails closed

		with Environment({f"d/f{position}": "x" for position in range(50)}) as environment:
			_, _, trunc = module_sandbox.masks_find(environment.directory_workspace, 10)
			self.assertTrue(trunc)
			if HAVE_BWRAP:
				result = module_sandbox.sandboxed_run(environment.directory_workspace, ["true"], False, 5, 1000, 10)
				self.assertIn("too large", result["error"])

class FailClosedTests(unittest.TestCase):
	@unittest.skipIf(HAVE_BWRAP, "bwrap present")
	def test_no_bubblewrap_means_no_execution(self):

		# use to check missing bubblewrap

		with Environment({"a": "b"}) as environment:
			out = environment.tools.tool_run("shell", {"argv": ["touch", "pwned"]})
			self.assertIn("refusing to run unsandboxed", out)
			self.assertFalse(os.path.exists(environment.path_join("pwned")))

@unittest.skipUnless(HAVE_BWRAP, "bubblewrap not available in this environment")
class RealSandboxTests(unittest.TestCase):
	def test_initialization_and_readonly(self):

		# use to check initialization and readonly

		with Environment({"a.txt": "hi"}) as environment:
			self.assertIn("hi", environment.tools.tool_run("shell", {"argv": ["cat", "a.txt"]}))
			self.assertIn("exit=1", environment.tools.tool_run("shell", {"argv": ["touch", "new"]}))
			self.assertFalse(os.path.exists(environment.path_join("new")))
			self.assertIn("exit=0", environment.tools.tool_run("shell", {"argv": ["touch", "new"], "write": True}))
			self.assertTrue(os.path.exists(environment.path_join("new")))

	def test_network_isolated(self):

		# use to check network isolated

		with Environment({"a": "b"}) as environment:
			code = "import socket;s=socket.socket();s.settimeout(3)\ntry:\n s.connect(('1.1.1.1',53));print('CONNECTED')\nexcept Exception as x:\n print('BLOCKED',x)"
			out = environment.tools.tool_run("shell", {"argv": ["python3", "-c", code]})
			self.assertIn("BLOCKED", out)

	def test_secrets_home_and_env_hidden(self):

		# use to check secrets home and environment hidden

		os.environ["ADA_TEST_SECRET"] = "leak"
		with Environment({".env": "TOKEN=abc", "a": "b"}, git=True) as environment:
			out = environment.tools.tool_run("shell", {"argv": ["sh", "-c", "cat .env; env; ls /home /root; cat .git/config"]})
			self.assertNotIn("TOKEN=abc", out)
			self.assertNotIn("leak", out)

	def test_git_directory_not_writable_even_with_write(self):

		# use to check git directory protection

		with Environment({"a": "b"}, git=True) as environment:
			out = environment.tools.tool_run("shell", {"argv": ["sh", "-c", "echo x > .git/hooks/evil"], "write": True})
			self.assertNotIn("exit=0", out)

	def test_timeout_and_output_cap(self):

		# use to check timeout and output cap

		with Environment({"a": "b"}, configuration_override={"shell_output_bytes": 2000}) as environment:
			out = environment.tools.tool_run("shell", {"argv": ["sh", "-c", "yes | head -c 1000000"]})
			self.assertIn("omitted", out)
			out = environment.tools.tool_run("shell", {"argv": ["sleep", "30"], "timeout": 2})
			self.assertIn("TIMED OUT", out)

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

		with Environment({"keep.txt": "x"}) as environment:
			path = environment.path_join("keep.txt")

			# writable run adds the bind

			command = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, True, ["sh"], [], [], paths_readonly=[path])
			position = command.index("--ro-bind", command.index("--bind"))
			self.assertEqual(command[position:position + 3], ["--ro-bind", path, path])

			# readonly run adds none

			command = module_sandbox.bubblewrap_argv_build(environment.directory_workspace, False, ["sh"], [], [], paths_readonly=[path])
			self.assertNotIn(["--ro-bind", path, path], [command[index:index + 3] for index in range(len(command) - 2)])

	@unittest.skipUnless(HAVE_BWRAP and module_sandbox.scope_check(), "bubblewrap or scope not available")
	def test_memory_cap_enforced(self):

		# use to check memory cap enforced

		with Environment({"a": "b"}) as environment:

			# allocate more than the cap

			result = module_sandbox.sandboxed_run(environment.directory_workspace, ["python3", "-c", "x = bytearray(300 * 1024 * 1024); print(len(x))"],
									 False, 30, 10000, 1000, memory_megabytes=128)

			# the command must fail - swap and scope limits explain a pass

			swap = [line for line in open("/proc/meminfo") if line.startswith("SwapTotal")]
			probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", "MemoryMax=128M", "-p", "MemorySwapMax=0", "--",
									"sh", "-c", "cat /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.max /sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.swap.max"],
								   capture_output=True, text=True)
			self.assertNotEqual(result["returncode"], 0, f"{result} {swap} scope limits: {probe.stdout.split()} {probe.stderr.strip()}")

	@unittest.skipUnless(HAVE_BWRAP, "bubblewrap not available")
	def test_memory_cap_without_scope(self):

		# use to check the address space fallback caps memory

		state_saved = dict(module_sandbox._sandbox_state)
		module_sandbox._sandbox_state["scope"] = False
		try:
			with Environment({"a": "b"}) as environment:
				result = module_sandbox.sandboxed_run(environment.directory_workspace, ["python3", "-c", "x = bytearray(300 * 1024 * 1024); print(len(x))"],
										 False, 30, 10000, 1000, memory_megabytes=128)
				self.assertNotEqual(result["returncode"], 0, result)
		finally:
			module_sandbox._sandbox_state.clear()
			module_sandbox._sandbox_state.update(state_saved)

if __name__ == "__main__":
	unittest.main()
