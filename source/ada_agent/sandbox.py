# bubblewrap command sandbox

from __future__ import annotations

import os
import resource
import selectors
import signal
import subprocess
import time

from .filesystem import DEFAULT_EXCLUDES, PROTECTED_DIRS, protected_check

HARD_DRAIN_CAP = 64 * 1024 * 1024
_sandbox_state: dict = {}

def bounded_run(argv: list[str], cwd: str, env: dict, timeout: float, max_bytes: int, tail_bytes: int = 4000, preexec=None) -> dict:

	# use to run a process with limits

	start = time.monotonic()
	try:

		# start with optional limits

		process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
								stderr=subprocess.STDOUT, start_new_session=True, preexec_fn=preexec)
	except OSError as error:
		return {"returncode": None, "output": "", "error": f"cannot start {argv[0]}: {error}", "timed_out": False,
				"omitted": 0, "duration": 0.0}
	head, tail, total, timed_out = bytearray(), bytearray(), 0, False
	selector = selectors.DefaultSelector()
	selector.register(process.stdout, selectors.EVENT_READ)
	try:
		while True:
			remaining = timeout - (time.monotonic() - start)
			if remaining <= 0:
				timed_out = True
				break
			events = selector.select(min(remaining, 0.5))
			if events:
				chunk = os.read(process.stdout.fileno(), 65536)
				if not chunk:
					break
				total += len(chunk)
				room = max_bytes - len(head)
				if room > 0:
					head += chunk[:room]
					chunk = chunk[room:]
				if chunk:
					tail += chunk
					if len(tail) > tail_bytes:
						del tail[:-tail_bytes]
				if total > HARD_DRAIN_CAP:
					# stop runaway output

					timed_out = True
					break
			elif process.poll() is not None:
				# drain output after exit

				continue_reading = selector.select(0)
				if not continue_reading:
					break
	finally:
		selector.close()
		try:
			# kill the whole process group

			os.killpg(process.pid, signal.SIGKILL)
		except (ProcessLookupError, PermissionError):
			pass
		try:
			process.wait(timeout=5)
		except subprocess.TimeoutExpired:  # pragma: no cover
			pass
		process.stdout.close()
	kept = len(head) + len(tail) if total > max_bytes else len(head)
	omitted = max(0, total - kept)
	text = head.decode("utf-8", "replace")
	if omitted:
		text += f"\n[... {omitted} bytes omitted ...]\n" + tail.decode("utf-8", "replace")
	return {"returncode": None if timed_out else process.returncode, "output": text, "timed_out": timed_out,
			"omitted": omitted, "duration": time.monotonic() - start, "error": ""}

def sandbox_check() -> tuple[bool, str]:

	# use to check that bubblewrap works

	if "result" in _sandbox_state:
		return _sandbox_state["result"]
	result: tuple[bool, str]
	try:
		out = subprocess.run(["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/usr", "/usr", "--proc", "/proc",
							  "--dev", "/dev", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
							  "--symlink", "usr/lib64", "/lib64", "/usr/bin/true"],
							 capture_output=True, timeout=10)
		result = (True, "ok") if out.returncode == 0 else (False, out.stderr.decode("utf-8", "replace").strip()[:200])
	except FileNotFoundError:
		result = (False, "bubblewrap (bwrap) is not installed: sudo apt install bubblewrap")
	except (OSError, subprocess.SubprocessError) as error:
		result = (False, str(error))
	_sandbox_state["result"] = result
	return result

def masks_find(root: str, limit: int) -> tuple[list[str], list[str], bool]:

	# use to find protected paths to hide

	files, directories, seen, truncated = [], [], 0, False
	skip = {directory_name.strip("/") for directory_name in DEFAULT_EXCLUDES} - {".git"}
	for base, directory_names, file_names in os.walk(root, followlinks=False):
		base_relative = os.path.relpath(base, root)
		base_relative = "" if base_relative == "." else base_relative
		keep = []
		for directory_name in directory_names:
			path_relative = f"{base_relative}/{directory_name}".lstrip("/")
			if directory_name == ".git" and not base_relative:
				# git directory handled separately

				continue
			if directory_name in PROTECTED_DIRS:
				directories.append(os.path.join(root, path_relative))
				continue
			if directory_name in skip or os.path.islink(os.path.join(base, directory_name)):
				continue
			keep.append(directory_name)
		directory_names[:] = keep
		for file_name in file_names:
			seen += 1
			if protected_check(f"{base_relative}/{file_name}".lstrip("/")) and not os.path.islink(os.path.join(base, file_name)):
				files.append(os.path.join(base, file_name))
		seen += len(directory_names)
		if seen > limit:
			truncated = True
			break
	return files, directories, truncated

def scope_environment_create() -> dict:

	# use to build scope environment

	# start with a minimal path

	env = {"PATH": "/usr/bin:/bin"}

	# pass session variables

	for name in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):

		# copy when present

		if os.environ.get(name):
			env[name] = os.environ[name]

	# return the environment

	return env

def controllers_delegated() -> bool:

	# use to check memory and process control reach user scopes

	identifier = os.getuid()
	path = f"/sys/fs/cgroup/user.slice/user-{identifier}.slice/user@{identifier}.service/cgroup.controllers"
	try:
		with open(path) as handle:
			controllers = handle.read().split()
	except OSError:

		# no unified hierarchy means no scope caps

		return False
	return "memory" in controllers and "pids" in controllers

def scope_check() -> bool:

	# use to check resource scopes

	# reuse the cached answer

	if "scope" in _sandbox_state:
		return _sandbox_state["scope"]

	# a scope without delegated controllers ignores its caps

	if not controllers_delegated():
		_sandbox_state["scope"] = False
		return False
	try:

		# try a throwaway scope

		out = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", "MemoryMax=64M", "-p", "TasksMax=8", "--", "/usr/bin/true"],
							 capture_output=True, timeout=10, env=scope_environment_create())

		# success means it works

		result = out.returncode == 0
	except (OSError, subprocess.SubprocessError):

		# treat errors as unavailable

		result = False

	# cache the answer

	_sandbox_state["scope"] = result
	return result

def limits_apply(memory_mb: int, processes: int) -> tuple[list[str], object]:

	# use to cap memory and processes

	# nothing to limit

	if memory_mb <= 0 and processes <= 0:
		return [], None

	# prefer a systemd scope

	if scope_check():

		# build the scope command

		prefix = ["systemd-run", "--user", "--scope", "--quiet", "--collect"]

		# add the memory cap

		if memory_mb > 0:
			prefix += ["-p", f"MemoryMax={memory_mb}M"]

		# add the process cap

		if processes > 0:
			prefix += ["-p", f"TasksMax={processes}"]

		# run through the scope

		return prefix + ["--"], None

	# fall back to process limits

	if memory_mb <= 0:
		return [], None

	def limits_set():

		# use to cap child memory

		# cap address space

		resource.setrlimit(resource.RLIMIT_AS, (memory_mb * 1024 * 1024, memory_mb * 1024 * 1024))

	# apply the cap in the child

	return [], limits_set

def bubblewrap_argv_build(root: str, write: bool, argv: list[str], mask_files: list[str], directories_mask: list[str],
						  paths_readonly: list[str] | None = None) -> list[str]:

	# use to build the bubblewrap command

	command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
		   "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin", "--setenv", "HOME", "/tmp",
		   "--setenv", "LANG", "C.UTF-8", "--setenv", "TERM", "dumb", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
		   "--ro-bind", "/usr", "/usr"]
	for top in ("/bin", "/sbin", "/lib", "/lib32", "/lib64"):
		if os.path.islink(top):
			command += ["--symlink", os.readlink(top), top]
		elif os.path.isdir(top):
			command += ["--ro-bind", top, top]
	for etc in ("/etc/alternatives", "/etc/ld.so.cache", "/etc/ld.so.conf", "/etc/ld.so.conf.d"):
		if os.path.exists(etc):
			command += ["--ro-bind", etc, etc]
	command += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
			"--bind" if write else "--ro-bind", root, root]
	git = os.path.join(root, ".git")
	if os.path.isdir(git):
		# git directory read only

		command += ["--ro-bind", git, git]
		configuration = os.path.join(git, "config")
		if os.path.exists(configuration):
			# hide remotes and credential helpers

			command += ["--ro-bind", "/dev/null", configuration]
	for path in directories_mask:
		command += ["--tmpfs", path]
	for path in mask_files:
		command += ["--ro-bind", "/dev/null", path]

	# protected locations stay read only

	if write:

		# visit each protected path

		for path in paths_readonly or []:

			# bind only existing paths

			if os.path.exists(path):

				# bind it read only

				command += ["--ro-bind", path, path]
	command += ["--chdir", root, "--"] + list(argv)
	return command

def sandboxed_run(root: str, argv: list[str], write: bool, timeout: float, max_bytes: int, mask_limit: int,
				  paths_readonly: list[str] | None = None, memory_mb: int = 0, processes: int = 0) -> dict:

	# use to run argv in the sandbox

	ok, why = sandbox_check()
	if not ok:
		return {"returncode": None, "output": "", "error": f"sandbox unavailable, refusing to run unsandboxed: {why}",
				"timed_out": False, "omitted": 0, "duration": 0.0}
	files, directories, truncated = masks_find(root, mask_limit)
	if truncated:
		return {"returncode": None, "output": "", "error": "workspace too large to mask protected files safely; "
				f"raise sandbox_mask_limit (now {mask_limit}) or narrow the workspace", "timed_out": False,
				"omitted": 0, "duration": 0.0}

	# build the sandbox command

	command = bubblewrap_argv_build(root, write, argv, files, directories, paths_readonly)

	# choose the resource limits

	prefix, preexec = limits_apply(memory_mb, processes)

	# pick the environment

	env = scope_environment_create() if prefix else {"PATH": "/usr/bin:/bin"}

	# run with limits applied

	return bounded_run(prefix + command, "/", env, timeout, max_bytes, preexec=preexec)
