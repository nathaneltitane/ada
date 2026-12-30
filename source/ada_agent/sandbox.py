# bubblewrap command sandbox

from __future__ import annotations

import atexit
import grp
import os
import pwd
import resource
import selectors
import shutil
import signal
import subprocess
import tempfile
import time

from .filesystem import DEFAULT_EXCLUDES, PROTECTED_DIRECTORIES, protected_check
from .messages import (DETAIL_JOB_RUNNING, DETAIL_JOB_STOPPED, DETAIL_JOB_TIMEOUT, ERROR_COMMAND_START, ERROR_JOB_LIMIT, ERROR_JOB_UNKNOWN, ERROR_SANDBOX_MASK, ERROR_SANDBOX_MISSING,
	ERROR_SANDBOX_UNAVAILABLE, RESULT_BYTES_OMITTED, RESULT_BYTES_OMITTED_EARLIER, RESULT_JOBS_NONE)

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

def bounded_run(argv: list[str], directory_working: str, environment: dict, timeout: float, bytes_maximum: int, bytes_tail: int = 4000, function_preexecute=None,
				is_separated: bool = False) -> dict:

	# use to run a process with limits

	time_start = time.monotonic()
	try:

		# start with optional limits

		process = subprocess.Popen(argv, cwd=directory_working, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
								stderr=subprocess.PIPE if is_separated else subprocess.STDOUT, start_new_session=True, preexec_fn=function_preexecute)
	except OSError as error:
		return {"returncode": None, "output": "", "errors": "", "error": ERROR_COMMAND_START.format(argv[0], error), "timed_out": False,
				"omitted": 0, "duration": 0.0}

	# one head and tail per stream

	streams = {process.stdout: {"head": bytearray(), "tail": bytearray(), "total": 0}}
	if is_separated:
		streams[process.stderr] = {"head": bytearray(), "tail": bytearray(), "total": 0}
	count_total, timed_out = 0, False
	selector = selectors.DefaultSelector()
	for pipe in streams:
		selector.register(pipe, selectors.EVENT_READ)
	count_open = len(streams)
	try:
		while count_open:
			seconds_remaining = timeout - (time.monotonic() - time_start)
			if seconds_remaining <= 0:
				timed_out = True
				break
			events_ready = selector.select(min(seconds_remaining, 0.5))
			for key_event, _ in events_ready:
				bytes_chunk = os.read(key_event.fileobj.fileno(), 65536)

				# a closed stream stops being watched

				if not bytes_chunk:
					selector.unregister(key_event.fileobj)
					count_open -= 1
					continue
				state = streams[key_event.fileobj]
				count_total += len(bytes_chunk)
				state["total"] += len(bytes_chunk)
				count_room = bytes_maximum - len(state["head"])
				if count_room > 0:
					state["head"] += bytes_chunk[:count_room]
					bytes_chunk = bytes_chunk[count_room:]
				if bytes_chunk:
					state["tail"] += bytes_chunk
					if len(state["tail"]) > bytes_tail:
						del state["tail"][:-bytes_tail]

			# stop runaway output

			if count_total > HARD_DRAIN_CAP:
				timed_out = True
				break

			# drain output after exit

			if not events_ready and process.poll() is not None and not selector.select(0):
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
		for pipe in streams:
			pipe.close()

	# join head and tail per stream

	texts, count_omitted = [], 0
	for state in streams.values():
		count_kept = len(state["head"]) + len(state["tail"]) if state["total"] > bytes_maximum else len(state["head"])
		count_missing = max(0, state["total"] - count_kept)
		count_omitted += count_missing
		text = state["head"].decode("utf-8", "replace")
		if count_missing:
			text += RESULT_BYTES_OMITTED.format(count_missing) + state["tail"].decode("utf-8", "replace")
		texts.append(text)
	return {"returncode": None if timed_out else process.returncode, "output": texts[0], "errors": texts[1] if is_separated else "", "timed_out": timed_out,
			"omitted": count_omitted, "duration": time.monotonic() - time_start, "error": ""}

def files_identity_paths() -> tuple[str, str]:

	# use to get passwd and group files naming only the user

	# tools that look the user up warn without them

	paths = _sandbox_state.get("files_identity")
	if paths and all(os.path.isfile(path) for path in paths):
		return paths
	directory_identity = os.path.dirname(file_empty_path())
	identifier_user, identifier_group = os.getuid(), os.getgid()
	try:
		name_user = pwd.getpwuid(identifier_user).pw_name
	except KeyError:
		name_user = "user"
	try:
		name_group = grp.getgrgid(identifier_group).gr_name
	except KeyError:
		name_group = name_user
	home = os.path.expanduser("~")
	texts = (f"{name_user}:x:{identifier_user}:{identifier_group}::{home}:/bin/sh\nnobody:x:65534:65534::/nonexistent:/usr/sbin/nologin\n",
			 f"{name_group}:x:{identifier_group}:\nnogroup:x:65534:\n")
	paths = (os.path.join(directory_identity, "passwd"), os.path.join(directory_identity, "group"))
	for path, text in zip(paths, texts):
		with open(path, "w", encoding="utf-8") as handle:
			handle.write(text)
		os.chmod(path, 0o444)
	_sandbox_state["files_identity"] = paths
	return paths

def directories_binary_find(paths_mounted: list[str]) -> list[str]:

	# use to find program directories in mounted paths

	directories = []
	for path_mounted in paths_mounted:
		candidates = [path_mounted] if os.path.basename(path_mounted) == "bin" else [os.path.join(path_mounted, "bin")]

		# node versions installed by nvm, newest first

		directory_node = os.path.join(path_mounted, "versions", "node")
		if os.path.isdir(directory_node):
			versions = sorted(os.listdir(directory_node), key=lambda name: [int(part) if part.isdigit() else 0 for part in name.lstrip("v").split(".")], reverse=True)
			candidates += [os.path.join(directory_node, version, "bin") for version in versions[:1]]
		directories += [candidate for candidate in candidates if os.path.isdir(candidate) and candidate not in directories]
	return directories

def search_path_build(paths_mounted: list[str] | None = None) -> str:

	# use to build the program search path inside the sandbox

	return ":".join(directories_binary_find(paths_mounted or []) + ["/usr/local/bin", "/usr/bin", "/bin"])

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
		result = (False, ERROR_SANDBOX_MISSING)
	except (OSError, subprocess.SubprocessError) as error:
		result = (False, str(error))
	_sandbox_state["result"] = result
	return result

def _masks_directory_scan(path_directory: str, directory_relative: str, names_skip: set[str]) -> dict:

	# use to scan one directory for masks

	entry_scan = {"files": [], "directories": [], "subdirectories": [], "count": 0}
	try:
		with os.scandir(path_directory) as iterator_entries:
			entries = sorted(iterator_entries, key=lambda directory_entry: directory_entry.name)
	except OSError:
		return entry_scan
	for entry in entries:
		path_relative = f"{directory_relative}/{entry.name}".lstrip("/")
		try:
			is_directory = entry.is_dir()
			is_link = entry.is_symlink()
		except OSError:
			continue
		if is_directory:

			# git directory handled separately

			if entry.name == ".git" and not directory_relative:
				continue

			# protected directories are masked whole

			if entry.name in PROTECTED_DIRECTORIES:
				entry_scan["directories"].append(entry.name)
				continue

			# skipped and linked directories count

			entry_scan["count"] += 1
			if entry.name in names_skip or is_link:
				continue
			entry_scan["subdirectories"].append(entry.name)
			continue

		# protected files are masked unless linked

		entry_scan["count"] += 1
		if protected_check(path_relative) and not is_link:
			entry_scan["files"].append(entry.name)
	return entry_scan

def masks_find(root: str, count_limit: int) -> tuple[list[str], list[str], bool]:

	# use to find protected paths to hide

	files_masked, directories_masked, count_seen, is_truncated = [], [], 0, False
	names_skip = {directory_name.strip("/") for directory_name in DEFAULT_EXCLUDES} - {".git"}

	# directory scans kept by modification time

	caches = _sandbox_state.setdefault("masks", {})
	cache_previous = caches.get(root, {})
	cache_next = {}
	stack = [""]
	while stack:
		directory_relative = stack.pop()
		path_directory = os.path.join(root, directory_relative) if directory_relative else root

		# a directory that changed is scanned again

		try:
			time_modified = os.lstat(path_directory).st_mtime_ns
		except OSError:
			continue
		entry_scan = cache_previous.get(directory_relative)
		if not entry_scan or entry_scan["modified"] != time_modified or not entry_scan["settled"]:
			entry_scan = _masks_directory_scan(path_directory, directory_relative, names_skip)
			entry_scan["modified"] = time_modified

			# recent changes may share a timestamp

			entry_scan["settled"] = time.time_ns() - time_modified > 2_000_000_000
		cache_next[directory_relative] = entry_scan

		# collect the masks of this directory

		files_masked += [os.path.join(path_directory, name_file) for name_file in entry_scan["files"]]
		directories_masked += [os.path.join(path_directory, name_directory) for name_directory in entry_scan["directories"]]
		count_seen += entry_scan["count"]
		if count_seen > count_limit:
			is_truncated = True
			break
		stack += [f"{directory_relative}/{name_directory}".lstrip("/") for name_directory in reversed(entry_scan["subdirectories"])]

	# keep complete scans for a few roots

	if not is_truncated:
		caches.pop(root, None)
		caches[root] = cache_next
		while len(caches) > 8:
			caches.pop(next(iter(caches)))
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

FILES_NETWORK = ("/etc/resolv.conf", "/etc/hosts", "/etc/host.conf", "/etc/nsswitch.conf", "/etc/gai.conf", "/etc/services", "/etc/protocols",
				 "/etc/ssl", "/etc/ca-certificates", "/etc/pki", "/etc/crypto-policies")

def bubblewrap_argv_build(root: str, write: bool, argv: list[str], files_mask: list[str], directories_mask: list[str],
						  paths_readonly: list[str] | None = None, directory_working: str | None = None, environment: dict | None = None,
						  paths_mounted: list[str] | None = None, network: bool = False) -> list[str]:

	# use to build the bubblewrap command

	home = os.path.realpath(os.path.expanduser("~"))
	command = ["bwrap", "--unshare-all"] + (["--share-net"] if network else []) + ["--die-with-parent", "--new-session", "--clearenv",
		   "--setenv", "PATH", search_path_build(paths_mounted), "--setenv", "HOME", home,
		   "--setenv", "LANG", "C.UTF-8", "--setenv", "TERM", "dumb", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
		   "--ro-bind", "/usr", "/usr"]

	# variables the model set

	for name_variable, value_variable in (environment or {}).items():
		command += ["--setenv", name_variable, value_variable]
	for path_top in ("/bin", "/sbin", "/lib", "/lib32", "/lib64"):
		if os.path.islink(path_top):
			command += ["--symlink", os.readlink(path_top), path_top]
		elif os.path.isdir(path_top):
			command += ["--ro-bind", path_top, path_top]
	for path_system in ("/etc/alternatives", "/etc/ld.so.cache", "/etc/ld.so.conf", "/etc/ld.so.conf.d"):
		if os.path.exists(path_system):
			command += ["--ro-bind", path_system, path_system]

	# the user's name for tools that look it up

	path_passwd, path_group = files_identity_paths()
	command += ["--ro-bind", path_passwd, "/etc/passwd", "--ro-bind", path_group, "/etc/group"]

	# name lookup and certificates only with network

	if network:
		for path_network in FILES_NETWORK:
			if os.path.exists(path_network):
				command += ["--ro-bind", os.path.realpath(path_network), path_network]
	command += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]

	# a throwaway home with tool directories read only

	command += ["--tmpfs", home]
	for path_mounted in paths_mounted or []:
		command += ["--ro-bind", os.path.realpath(path_mounted), path_mounted]

		# credentials directly inside stay hidden

		try:
			names_child = os.listdir(path_mounted)
		except OSError:
			names_child = []
		for name_child in names_child:
			path_child = os.path.join(path_mounted, name_child)
			if protected_check(name_child):
				command += ["--tmpfs", path_child] if os.path.isdir(path_child) and not os.path.islink(path_child) else ["--ro-bind", file_empty_path(), path_child]
	command += ["--bind" if write else "--ro-bind", root, root]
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
	command += ["--chdir", directory_working or root, "--"] + list(argv)
	return command

def sandbox_prepare(root: str, argv: list[str], write: bool, limit_mask: int, paths_readonly: list[str] | None = None, memory_megabytes: int = 0, processes: int = 0,
					directory_working: str | None = None, environment: dict | None = None, paths_mounted: list[str] | None = None, network: bool = False) -> dict:

	# use to build a sandboxed command

	is_available, text_reason = sandbox_check()
	if not is_available:
		return {"error": ERROR_SANDBOX_UNAVAILABLE.format(text_reason)}
	files_masked, directories_masked, is_truncated = masks_find(root, limit_mask)
	if is_truncated:
		return {"error": ERROR_SANDBOX_MASK.format(limit_mask)}

	# build the sandbox command

	command = bubblewrap_argv_build(root, write, argv, files_masked, directories_masked, paths_readonly, directory_working, environment, paths_mounted, network)

	# choose the resource limits

	prefix, function_preexecute = limits_apply(memory_megabytes, processes)

	# pick the environment

	environment_host = scope_environment_create() if prefix else {"PATH": "/usr/bin:/bin"}
	return {"error": "", "command": prefix + command, "environment": environment_host, "function_preexecute": function_preexecute}

def sandboxed_run(root: str, argv: list[str], write: bool, timeout: float, bytes_maximum: int, limit_mask: int,
				  paths_readonly: list[str] | None = None, memory_megabytes: int = 0, processes: int = 0,
				  directory_working: str | None = None, environment: dict | None = None, is_separated: bool = False,
				  paths_mounted: list[str] | None = None, network: bool = False) -> dict:

	# use to run argv in the sandbox

	prepared = sandbox_prepare(root, argv, write, limit_mask, paths_readonly, memory_megabytes, processes, directory_working, environment, paths_mounted, network)
	if prepared["error"]:
		return {"returncode": None, "output": "", "errors": "", "error": prepared["error"], "timed_out": False, "omitted": 0, "duration": 0.0}

	# run with limits applied

	return bounded_run(prepared["command"], "/", prepared["environment"], timeout, bytes_maximum, function_preexecute=prepared["function_preexecute"], is_separated=is_separated)

# background jobs

class Jobs:
	def __init__(self, count_limit: int = 4):

		# use to hold background commands

		self.count_limit = count_limit
		self.jobs: dict[int, dict] = {}
		self.number_next = 1
		self.directory = ""
		atexit.register(self.stop_all)

	def _directory_make(self) -> str:

		# use to keep job output files

		if not self.directory or not os.path.isdir(self.directory):
			self.directory = tempfile.mkdtemp(prefix="ada-jobs-")
			atexit.register(shutil.rmtree, self.directory, True)
		return self.directory

	def running_count(self) -> int:

		# use to count live jobs

		return sum(1 for job in self.jobs.values() if job["process"].poll() is None)

	def start(self, prepared: dict, label: str, timeout: float) -> dict:

		# use to start one background command

		if self.running_count() >= self.count_limit:
			return {"error": ERROR_JOB_LIMIT.format(self.count_limit)}
		number = self.number_next
		self.number_next += 1
		directory = self._directory_make()
		paths = {name_stream: os.path.join(directory, f"job-{number}.{name_stream}") for name_stream in ("output", "errors")}

		# output goes to private files

		handle_output, handle_errors = open(paths["output"], "wb"), open(paths["errors"], "wb")
		try:
			process = subprocess.Popen(prepared["command"], cwd="/", env=prepared["environment"], stdin=subprocess.DEVNULL, stdout=handle_output, stderr=handle_errors,
									start_new_session=True, preexec_fn=prepared["function_preexecute"])
		except OSError as error:
			return {"error": ERROR_COMMAND_START.format(label, error)}
		finally:
			handle_output.close()
			handle_errors.close()
		job = {"number": number, "label": label, "process": process, "paths": paths, "offsets": {"output": 0, "errors": 0},
			   "started": time.monotonic(), "timeout": timeout, "stopped": ""}
		self.jobs[number] = job
		return {"error": "", "number": number}

	def _timeout_enforce(self, job: dict) -> None:

		# use to kill a job past its limit

		if job["process"].poll() is None and time.monotonic() - job["started"] > job["timeout"]:
			self._kill(job)
			job["stopped"] = DETAIL_JOB_TIMEOUT

	@staticmethod
	def _kill(job: dict) -> None:

		# use to kill a job group

		try:
			os.killpg(job["process"].pid, signal.SIGKILL)
		except (ProcessLookupError, PermissionError):
			pass
		try:
			job["process"].wait(timeout=5)
		except subprocess.TimeoutExpired:  # pragma: no cover
			pass

	def read(self, number: int, bytes_maximum: int) -> dict:

		# use to read new job output

		job = self.jobs.get(number)
		if job is None:
			return {"error": ERROR_JOB_UNKNOWN.format(number)}
		self._timeout_enforce(job)
		texts = {}
		for name_stream, path in job["paths"].items():
			try:
				with open(path, "rb") as handle:
					handle.seek(job["offsets"][name_stream])
					bytes_new = handle.read()
			except OSError:
				bytes_new = b""
			job["offsets"][name_stream] += len(bytes_new)

			# keep the newest output

			if len(bytes_new) > bytes_maximum:
				bytes_new = RESULT_BYTES_OMITTED_EARLIER.format(len(bytes_new) - bytes_maximum).encode() + bytes_new[-bytes_maximum:]
			texts[name_stream] = bytes_new.decode("utf-8", "replace")
		code = job["process"].poll()
		return {"error": "", "label": job["label"], "returncode": code, "stopped": job["stopped"], "output": texts["output"], "errors": texts["errors"],
				"duration": time.monotonic() - job["started"]}

	def stop(self, number: int) -> dict:

		# use to stop one job

		job = self.jobs.get(number)
		if job is None:
			return {"error": ERROR_JOB_UNKNOWN.format(number)}
		if job["process"].poll() is None:
			self._kill(job)
			job["stopped"] = DETAIL_JOB_STOPPED
		return {"error": ""}

	def list_render(self) -> str:

		# use to list the jobs

		lines = []
		for job in self.jobs.values():
			self._timeout_enforce(job)
			code = job["process"].poll()
			status = DETAIL_JOB_RUNNING if code is None else (job["stopped"] or f"exit={code}")
			lines.append(f"{job['number']}: {status}, {job['label']}")
		return "\n".join(lines) or RESULT_JOBS_NONE

	def stop_all(self) -> None:

		# use to stop every job

		for job in self.jobs.values():
			if job["process"].poll() is None:
				self._kill(job)
