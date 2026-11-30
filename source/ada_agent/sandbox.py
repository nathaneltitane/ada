# bubblewrap command sandbox

from __future__ import annotations

import atexit
import os
import resource
import selectors
import shutil
import signal
import subprocess
import tempfile
import time

from .filesystem import DEFAULT_EXCLUDES, PROTECTED_DIRECTORIES, protected_check

HARD_DRAIN_CAP = 64 * 1024 * 1024
_sandbox_state: dict = {}

def file_empty_path() -> str:

	# use to get an empty read-only file for masks

	# bubblewrap binds without devices, so /dev/null would read as permission denied

	path_empty = _sandbox_state.get("file_empty")
	if path_empty and os.path.isfile(path_empty):
		return path_empty
	directory_mask = tempfile.mkdtemp(prefix="ada-mask-")
	atexit.register(shutil.rmtree, directory_mask, True)
	path_empty = os.path.join(directory_mask, "empty")
	with open(path_empty, "w"):
		pass
	os.chmod(path_empty, 0o444)
	_sandbox_state["file_empty"] = path_empty
	return path_empty

def bounded_run(argv: list[str], directory_working: str, environment: dict, timeout: float, bytes_maximum: int, bytes_tail: int = 4000, function_preexecute=None) -> dict:

	# use to run a process with limits

	time_start = time.monotonic()
	try:

		# start with optional limits

		process = subprocess.Popen(argv, cwd=directory_working, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
								stderr=subprocess.STDOUT, start_new_session=True, preexec_fn=function_preexecute)
	except OSError as error:
		return {"returncode": None, "output": "", "error": f"cannot start {argv[0]}: {error}", "timed_out": False,
				"omitted": 0, "duration": 0.0}
	buffer_head, buffer_tail, count_total, timed_out = bytearray(), bytearray(), 0, False
	selector = selectors.DefaultSelector()
	selector.register(process.stdout, selectors.EVENT_READ)
	try:
		while True:
			seconds_remaining = timeout - (time.monotonic() - time_start)
			if seconds_remaining <= 0:
				timed_out = True
				break
			events_ready = selector.select(min(seconds_remaining, 0.5))
			if events_ready:
				bytes_chunk = os.read(process.stdout.fileno(), 65536)
				if not bytes_chunk:
					break
				count_total += len(bytes_chunk)
				count_room = bytes_maximum - len(buffer_head)
				if count_room > 0:
					buffer_head += bytes_chunk[:count_room]
					bytes_chunk = bytes_chunk[count_room:]
				if bytes_chunk:
					buffer_tail += bytes_chunk
					if len(buffer_tail) > bytes_tail:
						del buffer_tail[:-bytes_tail]
				if count_total > HARD_DRAIN_CAP:
					# stop runaway output

					timed_out = True
					break
			elif process.poll() is not None:
				# drain output after exit

				events_remaining = selector.select(0)
				if not events_remaining:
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
	count_kept = len(buffer_head) + len(buffer_tail) if count_total > bytes_maximum else len(buffer_head)
	count_omitted = max(0, count_total - count_kept)
	text = buffer_head.decode("utf-8", "replace")
	if count_omitted:
		text += f"\n[... {count_omitted} bytes omitted ...]\n" + buffer_tail.decode("utf-8", "replace")
	return {"returncode": None if timed_out else process.returncode, "output": text, "timed_out": timed_out,
			"omitted": count_omitted, "duration": time.monotonic() - time_start, "error": ""}

def sandbox_check() -> tuple[bool, str]:

	# use to check that bubblewrap works

	if "result" in _sandbox_state:
		return _sandbox_state["result"]
	result: tuple[bool, str]
	try:
		result_process = subprocess.run(["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/usr", "/usr", "--proc", "/proc",
							  "--dev", "/dev", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
							  "--symlink", "usr/lib64", "/lib64", "/usr/bin/true"],
							 capture_output=True, timeout=10)
		result = (True, "ok") if result_process.returncode == 0 else (False, result_process.stderr.decode("utf-8", "replace").strip()[:200])
	except FileNotFoundError:
		result = (False, "bubblewrap (bwrap) is not installed: sudo apt install bubblewrap")
	except (OSError, subprocess.SubprocessError) as error:
		result = (False, str(error))
	_sandbox_state["result"] = result
	return result

def masks_find(root: str, count_limit: int) -> tuple[list[str], list[str], bool]:

	# use to find protected paths to hide

	files_masked, directories_masked, count_seen, is_truncated = [], [], 0, False
	names_skip = {directory_name.strip("/") for directory_name in DEFAULT_EXCLUDES} - {".git"}
	for directory_base, directory_names, file_names in os.walk(root, followlinks=False):
		directory_base_relative = os.path.relpath(directory_base, root)
		directory_base_relative = "" if directory_base_relative == "." else directory_base_relative
		names_keep = []
		for directory_name in directory_names:
			path_relative = f"{directory_base_relative}/{directory_name}".lstrip("/")
			if directory_name == ".git" and not directory_base_relative:
				# git directory handled separately

				continue
			if directory_name in PROTECTED_DIRECTORIES:
				directories_masked.append(os.path.join(root, path_relative))
				continue
			if directory_name in names_skip or os.path.islink(os.path.join(directory_base, directory_name)):
				continue
			names_keep.append(directory_name)
		directory_names[:] = names_keep
		for file_name in file_names:
			count_seen += 1
			if protected_check(f"{directory_base_relative}/{file_name}".lstrip("/")) and not os.path.islink(os.path.join(directory_base, file_name)):
				files_masked.append(os.path.join(directory_base, file_name))
		count_seen += len(directory_names)
		if count_seen > count_limit:
			is_truncated = True
			break
	return files_masked, directories_masked, is_truncated

def scope_environment_create() -> dict:

	# use to build scope environment

	# start with a minimal path

	environment = {"PATH": "/usr/bin:/bin"}

	# pass session variables

	for name_variable in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):

		# copy when present

		if os.environ.get(name_variable):
			environment[name_variable] = os.environ[name_variable]

	# return the environment

	return environment

def scope_check() -> bool:

	# use to check resource scopes

	# reuse the cached answer

	if "scope" in _sandbox_state:
		return _sandbox_state["scope"]
	try:

		# try a throwaway scope

		result_process = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", "MemoryMax=64M", "-p", "TasksMax=8", "--", "/usr/bin/true"],
							 capture_output=True, timeout=10, env=scope_environment_create())

		# success means it works

		result = result_process.returncode == 0
	except (OSError, subprocess.SubprocessError):

		# treat errors as unavailable

		result = False

	# cache the answer

	_sandbox_state["scope"] = result
	return result

def limits_apply(memory_megabytes: int, processes: int) -> tuple[list[str], object]:

	# use to cap memory and processes

	# nothing to limit

	if memory_megabytes <= 0 and processes <= 0:
		return [], None

	# prefer a systemd scope

	if scope_check():

		# build the scope command

		prefix = ["systemd-run", "--user", "--scope", "--quiet", "--collect"]

		# add the memory cap

		if memory_megabytes > 0:
			prefix += ["-p", f"MemoryMax={memory_megabytes}M", "-p", "MemorySwapMax=0"]

		# add the process cap

		if processes > 0:
			prefix += ["-p", f"TasksMax={processes}"]

		# run through the scope

		return prefix + ["--"], None

	# fall back to process limits

	if memory_megabytes <= 0:
		return [], None

	def limit_memory_set():

		# use to cap child memory

		# cap address space

		resource.setrlimit(resource.RLIMIT_AS, (memory_megabytes * 1024 * 1024, memory_megabytes * 1024 * 1024))

	# apply the cap in the child

	return [], limit_memory_set

def bubblewrap_argv_build(root: str, write: bool, argv: list[str], files_mask: list[str], directories_mask: list[str],
						  paths_readonly: list[str] | None = None) -> list[str]:

	# use to build the bubblewrap command

	command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
		   "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin", "--setenv", "HOME", "/tmp",
		   "--setenv", "LANG", "C.UTF-8", "--setenv", "TERM", "dumb", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
		   "--ro-bind", "/usr", "/usr"]
	for path_top in ("/bin", "/sbin", "/lib", "/lib32", "/lib64"):
		if os.path.islink(path_top):
			command += ["--symlink", os.readlink(path_top), path_top]
		elif os.path.isdir(path_top):
			command += ["--ro-bind", path_top, path_top]
	for path_system in ("/etc/alternatives", "/etc/ld.so.cache", "/etc/ld.so.conf", "/etc/ld.so.conf.d"):
		if os.path.exists(path_system):
			command += ["--ro-bind", path_system, path_system]
	command += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
			"--bind" if write else "--ro-bind", root, root]
	directory_git = os.path.join(root, ".git")
	if os.path.isdir(directory_git):
		# git directory read only

		command += ["--ro-bind", directory_git, directory_git]
		file_configuration = os.path.join(directory_git, "config")
		if os.path.exists(file_configuration):
			# hide remotes and credential helpers

			command += ["--ro-bind", file_empty_path(), file_configuration]
	for path_directory in directories_mask:
		command += ["--tmpfs", path_directory]
	for path_file in files_mask:
		command += ["--ro-bind", file_empty_path(), path_file]

	# protected locations stay read only

	if write:

		# visit each protected path

		for path_readonly in paths_readonly or []:

			# bind only existing paths

			if os.path.exists(path_readonly):

				# bind it read only

				command += ["--ro-bind", path_readonly, path_readonly]
	command += ["--chdir", root, "--"] + list(argv)
	return command

def sandboxed_run(root: str, argv: list[str], write: bool, timeout: float, bytes_maximum: int, limit_mask: int,
				  paths_readonly: list[str] | None = None, memory_megabytes: int = 0, processes: int = 0) -> dict:

	# use to run argv in the sandbox

	is_available, text_reason = sandbox_check()
	if not is_available:
		return {"returncode": None, "output": "", "error": f"sandbox unavailable, refusing to run unsandboxed: {text_reason}",
				"timed_out": False, "omitted": 0, "duration": 0.0}
	files_masked, directories_masked, is_truncated = masks_find(root, limit_mask)
	if is_truncated:
		return {"returncode": None, "output": "", "error": "workspace too large to mask protected files safely; "
				f"raise sandbox_mask_limit (now {limit_mask}) or narrow the workspace", "timed_out": False,
				"omitted": 0, "duration": 0.0}

	# build the sandbox command

	command = bubblewrap_argv_build(root, write, argv, files_masked, directories_masked, paths_readonly)

	# choose the resource limits

	prefix, function_preexecute = limits_apply(memory_megabytes, processes)

	# pick the environment

	environment = scope_environment_create() if prefix else {"PATH": "/usr/bin:/bin"}

	# run with limits applied

	return bounded_run(prefix + command, "/", environment, timeout, bytes_maximum, function_preexecute=function_preexecute)
