# allow ask deny policy

from __future__ import annotations

import json
import os
import re

from . import jsonc as module_jsonc
from .filesystem import Workspace, protected_check
from .messages import detail_format

ALLOW, ASK, DENY = "allow", "ask", "deny"
_ORDER = {ALLOW: 0, ASK: 1, DENY: 2}

BUILTIN_DEFAULTS = {
	"project": ALLOW, "list": ALLOW, "glob": ALLOW, "grep": ALLOW, "read": ALLOW,
	"write": ALLOW, "edit": ALLOW, "trash": ASK, "git.status": ALLOW, "git.diff": ALLOW, "git.log": ALLOW,
	"git.commit": ASK, "shell": ASK, "shell.write": ASK, "verify": ASK, "verify.write": ASK,
	"destructive": ASK, "verify.internal": ALLOW,
	"memory.list": ALLOW, "memory.read": ALLOW, "memory.save": ASK, "memory.forget": ASK,
}

# defaults never loosened to allow

NEVER_ALLOW = {"shell.write", "destructive", "git.commit", "verify.write"}

DENIED_EXECUTABLES = {
	"sudo", "su", "doas", "pkexec", "chroot", "nsenter", "unshare", "mount", "umount",
	"curl", "wget", "nc", "ncat", "netcat", "socat", "ssh", "scp", "sftp", "ftp", "telnet",
}
# removal commands - files only ever go to the trash

DELETING_EXECUTABLES = {"rm", "rmdir", "unlink", "shred", "srm", "wipe", "trash-empty", "trash-rm"}
DELETING_SUBCOMMANDS = {"git": {"rm", "clean"}, "gio": {"remove", "rm"}}
DELETING_FLAGS = {"-delete", "--delete", "--delete-before", "--delete-during", "--delete-after", "--delete-excluded", "--remove-source-files", "--empty"}
PATTERN_DELETING = re.compile(r"(^|[\s;&|(`'\"/])(rm|rmdir|unlink|shred|srm|wipe)(\s|$|[;&|)`'\"])|os\.(remove|unlink|rmdir|removedirs)|shutil\.rmtree|\.unlink\(|\.rmdir\(|fs\.(rm|unlink|rmdir)|File\.delete|-delete\b|git\s+(rm|clean)\b")
INTERPRETERS = {"sh", "bash", "dash", "zsh", "fish", "ksh", "python", "python3", "perl", "ruby", "node", "env", "xargs", "eval", "busybox"}
INTERPRETER_FLAGS = {"-c", "-e", "-E", "--eval", "-exec", "-execdir", "-x"}
SYSTEM_READ_PREFIXES = ("/usr", "/bin", "/lib", "/lib64", "/sbin", "/dev/null", "/tmp", "/proc/self")

# git options taking a value

GIT_OPTIONS_VALUED = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--exec-path"}

# in-place rewrites and redirects

PATTERN_IN_PLACE = re.compile(r"^(-[A-Za-z]*i|--in-place)")
PATTERN_REDIRECT = re.compile(r"(?<![>&0-9])[0-9]?>(?![>&])\|?\s*(?!/dev/null\b)\S")

def git_subcommand_find(argv: list) -> tuple[str, list]:

	# use to find the subcommand

	# skip the executable name

	index = 1

	# walk the arguments

	while index < len(argv):
		argument = argv[index]

		# skip options with values

		if argument in GIT_OPTIONS_VALUED:
			index += 2
			continue

		# skip plain flags

		if argument.startswith("-"):
			index += 1
			continue

		# first word is the subcommand

		return argument, list(argv[index + 1:])

	# report no subcommand

	return "", []

def argv_destructive(argv) -> str | None:

	# use to spot discarding commands

	# ignore malformed commands

	if not isinstance(argv, list) or not argv or not all(isinstance(argument, str) for argument in argv):
		return None

	# only git is checked

	if os.path.basename(argv[0]) != "git":
		return None

	# find the subcommand

	subcommand, arguments = git_subcommand_find(argv)

	# checkout can discard work

	if subcommand == "checkout" and ("--" in arguments or "." in arguments or set(arguments) & {"-f", "--force"}):

		# report the reason

		return "it discards uncommitted changes"

	# restore can discard work

	if subcommand == "restore" and ("--staged" not in arguments and "-S" not in arguments or set(arguments) & {"--worktree", "-W"}):

		# report the reason

		return "it discards uncommitted changes"

	# hard reset discards work

	if subcommand == "reset" and "--hard" in arguments:

		# report the reason

		return "it discards uncommitted changes"

	# dropping stashes loses work

	if subcommand == "stash" and arguments[:1] in (["drop"], ["clear"]):

		# report the reason

		return "it discards stashed changes"

	# forced switch discards work

	if subcommand == "switch" and set(arguments) & {"-f", "--force", "--discard-changes"}:

		# report the reason

		return "it discards uncommitted changes"

	# anything else is fine

	return None

# permission failure

class PermissionError_(Exception):
	pass

def permissions_load(directory_configuration: str, workspace_root: str | None = None) -> dict:

	# use to read the permission rules

	data = {"version": 1, "autonomy": "guided", "defaults": {}, "rules": []}
	path = os.path.join(directory_configuration, "permissions.json")
	try:
		with open(path, encoding="utf-8") as handle:
			loaded = module_jsonc.text_parse(handle.read())
		if not isinstance(loaded, dict):
			raise ValueError("it must hold a JSON object")
		data.update(loaded)
	except FileNotFoundError:
		pass
	except (OSError, ValueError) as error:
		raise PermissionError_(f"Permissions unreadable: {path}, {detail_format(error)}.")

	# project rules can only tighten

	if workspace_root:
		proj = os.path.join(workspace_root, ".ada", "permissions.json")
		try:
			with open(proj, encoding="utf-8") as handle:
				extra = module_jsonc.text_parse(handle.read())
			for rule in extra.get("rules", []):
				if isinstance(rule, dict) and rule.get("action") in (ASK, DENY):
					data["rules"].append(rule)
		except (OSError, ValueError, AttributeError):
			pass
	for rule in data["rules"]:
		if rule.get("action") not in _ORDER:
			raise PermissionError_("Permissions invalid: unknown action in rule. Use 'allow', 'ask' or 'deny'.")
	if data.get("autonomy") not in ("guided", "strict"):
		raise PermissionError_("Permissions invalid: 'autonomy' must be 'guided' or 'strict'.")
	return data

# approvals kept between sessions

APPROVALS_HEADER = (
	"// ADA approvals: written by ADA each time you answer \"always\"\n"
	"// \"calls\" count in every directory, \"workspaces\" only in the directory they name.\n"
	"// The approvals setting in configuration.json picks the list that is read: general or directory.\n"
	"// Delete a line to be asked again; ADA rewrites this file and keeps these lines.\n"
	"\n"
)

def approvals_read(path: str) -> dict:

	# use to read the saved approvals - general calls count everywhere, workspace calls in their directory only, an unreadable file counts as none

	data = {"version": 2, "calls": [], "workspaces": {}}
	try:
		with open(path, encoding="utf-8") as handle:
			loaded = module_jsonc.text_parse(handle.read())
	except (OSError, ValueError):
		return data
	if not isinstance(loaded, dict):
		return data
	if isinstance(loaded.get("calls"), list):
		data["calls"] = [key for key in loaded["calls"] if isinstance(key, str)]
	if isinstance(loaded.get("workspaces"), dict):
		data["workspaces"] = {root: [key for key in keys if isinstance(key, str)] for root, keys in loaded["workspaces"].items() if isinstance(keys, list)}
	return data

# permission policy

class Policy:
	def __init__(self, data: dict, workspace: Workspace, directory_configuration: str | None = None, mode_approvals: str = "general"):

		# use to set up the policy - approvals are saved only with a configuration directory

		self.data = data
		self.workspace = workspace
		self.path_approvals = os.path.join(directory_configuration, "approvals.json") if directory_configuration else None
		self.mode_approvals = mode_approvals

	def _approvals_list(self, data: dict) -> list[str]:

		# use to pick the list the mode reads and writes

		if self.mode_approvals == "directory":
			return data["workspaces"].setdefault(self.workspace.root, [])
		return data["calls"]

	def approvals_load(self) -> set[str]:

		# use to load the calls always allowed - path checks still apply first

		return set(self._approvals_list(approvals_read(self.path_approvals))) if self.path_approvals else set()

	def approval_save(self, key: str) -> None:

		# use to keep an always answer for later sessions - written whole, then swapped in

		if not self.path_approvals:
			return
		data = approvals_read(self.path_approvals)
		keys = self._approvals_list(data)
		if key in keys:
			return
		keys.append(key)
		os.makedirs(os.path.dirname(self.path_approvals), exist_ok=True)
		path_temporary = f"{self.path_approvals}.{os.getpid()}.tmp"
		with open(path_temporary, "w", encoding="utf-8") as handle:
			handle.write(APPROVALS_HEADER + json.dumps(data, indent="\t", ensure_ascii=False) + "\n")
		os.replace(path_temporary, self.path_approvals)

	# -- helpers ------------------------------------------------------------

	def _default_find(self, category: str) -> str:

		# use to find the default action

		value = self.data.get("defaults", {}).get(category, BUILTIN_DEFAULTS.get(category, ASK))
		if value not in _ORDER:
			value = ASK
		if category in NEVER_ALLOW and value == ALLOW:
			value = ASK
		if self.data.get("autonomy") == "strict" and category in ("write", "edit"):
			value = max(value, ASK, key=_ORDER.get)
		return value

	@staticmethod
	def _argv_match(rule_argv: list, argv: list) -> bool:

		# use to match argv against a rule

		return bool(rule_argv) and argv[:len(rule_argv)] == rule_argv

	def _rules_match(self, tool: str, argv: list | None, path: str | None) -> list[str]:

		# use to collect matching rule actions

		hits = []
		for rule in self.data.get("rules", []):
			if rule.get("tool") not in (tool, "*"):
				continue
			if "argv" in rule:
				if argv is None or not self._argv_match(rule["argv"], argv):
					continue
			if "path" in rule:
				from .filesystem import glob_match
				if path is None or not glob_match(rule["path"], path):
					continue
			hits.append(rule["action"])
		return hits

	def _actions_combine(self, base: str, hits: list[str]) -> str:

		# use to pick the strictest action

		if not hits:
			return base
		worst = max(hits, key=_ORDER.get)
		if base == DENY:
			return DENY
		if worst == ALLOW:
			return ALLOW
		return worst

	# shell argv analysis

	def argv_judge(self, argv: list) -> tuple[str, str] | None:

		# use to check argv for hard denies

		if not argv or not all(isinstance(a, str) for a in argv):
			return DENY, "argv must be a non-empty list of strings"
		executable = os.path.basename(argv[0])
		if executable in DENIED_EXECUTABLES:
			return DENY, f"'{executable}' is not permitted (privilege escalation / network)"

		# find the git subcommand

		subcommand = git_subcommand_find(argv)[0] if executable == "git" else ""

		# refuse git push

		if subcommand == "push":

			# report the denial

			return DENY, "git push is denied"

		# git deletes by subcommand

		if executable == "git":
			is_deleting = subcommand in DELETING_SUBCOMMANDS["git"]
		else:

			# others delete by argument

			is_deleting = bool(set(argv[1:]) & DELETING_SUBCOMMANDS.get(executable, set()))

		# refuse any removal

		if executable in DELETING_EXECUTABLES or is_deleting or set(argv[1:]) & DELETING_FLAGS:

			# point to the trash tool

			return DENY, "removal is denied; use the trash tool"
		if executable in ("mv", "cp", "install", "ln") and "/dev/null" in argv[1:]:
			return DENY, "removal is denied; use the trash tool"

		# emptying files counts as removal

		if executable == "truncate" or executable == "dd" and any(argument.startswith("of=") for argument in argv[1:]):

			# point to edit or trash

			return DENY, "emptying or overwriting files is denied; use the edit or trash tool"

		# targets outside the workspace

		if executable in ("mv", "cp", "install"):

			# find the destination

			target = self._target_find(argv)

			# check destination is inside

			if target and not Workspace.inside_check(os.path.realpath(os.path.join(self.workspace.root, target)), self.workspace.root):

				# moves out lose files

				if executable == "mv":

					# refuse the move

					return DENY, "moving files out of the workspace loses them; use the trash tool"

				# refuse the copy

				return DENY, "copies outside the workspace are lost when the command ends; copy inside it"

		# commands run by interpreters, find and xargs are read for removals too

		if executable in INTERPRETERS or executable == "find":
			if any(os.path.basename(argument) in DELETING_EXECUTABLES for argument in argv[1:]) or any(PATTERN_DELETING.search(argument) for argument in argv[1:]):
				return DENY, "removal is denied; use the trash tool"
		for token in argv[1:] if executable != "git" else argv[1:]:
			bad = self._token_path_check(token)
			if bad:
				return DENY, bad
		if executable in INTERPRETERS and (executable == "env" or any(argument in INTERPRETER_FLAGS for argument in argv[1:])):

			# redirects may overwrite files

			if any(PATTERN_REDIRECT.search(argument) for argument in argv[1:]):

				# ask about overwrites

				return ASK, "it runs a command interpreter and may overwrite files"
			return ASK, "it runs a command interpreter"

		# in place rewrites ask

		if executable in ("sed", "perl") and any(PATTERN_IN_PLACE.match(argument) for argument in argv[1:]):

			# ask about rewrites

			return ASK, "it rewrites files in place"
		if executable in ("find",) and any(argument in ("-exec", "-execdir", "-ok", "-okdir") for argument in argv):
			return ASK, "find can execute commands"
		return None

	@staticmethod
	def _target_find(argv: list) -> str | None:

		# use to find the copy target

		# collect positional words

		list_words = []

		# skip the command name

		index = 1

		# walk the arguments

		while index < len(argv):
			argument = argv[index]

			# explicit target flag

			if argument in ("-t", "--target-directory"):

				# use the next argument

				return argv[index + 1] if index + 1 < len(argv) else None

			# explicit target value

			if argument.startswith("--target-directory="):

				# use the value

				return argument.split("=", 1)[1]

			# everything after is positional

			if argument == "--":
				list_words += argv[index + 1:]
				break

			# keep positional words

			if not argument.startswith("-"):
				list_words.append(argument)
			index += 1

		# last word is the target

		return list_words[-1] if len(list_words) >= 2 else None

	def _token_path_check(self, token: str) -> str | None:

		# use to check a path argument

		for piece in (token.split("=", 1)[1:] or []) + [token]:
			if not piece or piece.startswith("-") and "/" not in piece:
				continue
			if not (piece.startswith(("/", "~", ".")) or "/" in piece):
				continue
			if piece.startswith("~"):
				return f"home-directory path denied: {piece}"
			full = os.path.normpath(piece if os.path.isabs(piece) else os.path.join(self.workspace.root, piece))
			real = os.path.realpath(full)
			if not Workspace.inside_check(real, self.workspace.root):
				prefixes = SYSTEM_READ_PREFIXES

				# temporary workspace stays narrow

				if self.workspace.root.startswith("/tmp/"):
					prefixes = tuple(prefix for prefix in prefixes if prefix != "/tmp")
				if real.startswith(prefixes):
					continue
				return f"path outside workspace denied: {piece}"
			if protected_check(self.workspace.path_relativize(real)) or protected_check(self.workspace.path_relativize(full)):
				return f"protected path denied: {piece}"
		return None

	# -- main entry ---------------------------------------------------------

	def action_decide(self, tool: str, arguments: dict) -> tuple[str, str]:

		# use to decide allow ask or deny

		if tool in ("shell", "verify"):
			argv = arguments.get("argv")
			if tool == "shell":
				verdict = self.argv_judge(argv)
				if verdict and verdict[0] == DENY:
					return verdict
				category = "shell.write" if arguments.get("write") else "shell"

				# forced ask beats rules

				if verdict:
					hits = [hit for hit in self._rules_match(tool, argv, None) if hit != ALLOW]
					return (DENY if DENY in hits else ASK), verdict[1]
				base = self._default_find(category)
				if category == "shell.write":
					# writable commands never allowed

					hits = [hit for hit in self._rules_match(tool, argv, None) if hit != ALLOW]
					return self._actions_combine(base, hits), "writable workspace requested"
				return self._actions_combine(base, self._rules_match(tool, argv, None)), "arbitrary command"
			if arguments.get("internal"):
				return ALLOW, "built-in read-only check"
			category = "verify.write" if arguments.get("write") else "verify"
			hits = self._rules_match(tool, argv, None)
			if category == "verify.write":
				hits = [hit for hit in hits if hit != ALLOW]
			return self._actions_combine(self._default_find(category), hits), "configured validation command"
		if tool == "git":
			operation = arguments.get("operation")
			if operation == "push":
				return DENY, "git push is denied"
			category = f"git.{operation}"
			if category not in BUILTIN_DEFAULTS:
				return DENY, f"unsupported git operation: {operation}"
			hits = self._rules_match("git", None, None)
			if category == "git.commit":
				# commits always ask

				hits = [hit for hit in hits if hit != ALLOW]
			return self._actions_combine(self._default_find(category), hits), "git"
		if tool == "memory":
			category = f"memory.{arguments.get('operation')}"
			if category not in BUILTIN_DEFAULTS:
				return DENY, f"unsupported memory operation: {arguments.get('operation')}"
			reason = "changes your memory" if category in ("memory.save", "memory.forget") else "reads your memory"
			return self._actions_combine(self._default_find(category), self._rules_match("memory", None, None)), reason
		if tool == "trash":
			paths = arguments.get("paths")
			paths = paths if isinstance(paths, list) else []

			# check each trashed path

			for path_item in paths:

				# look for protected targets

				refusal = self.workspace.change_check(path_item) if isinstance(path_item, str) and path_item else None

				# refuse protected paths

				if refusal:

					# report the refusal

					return DENY, f"{refusal}; change it yourself outside ADA"
			hits = [hit for path_item in paths if isinstance(path_item, str) for hit in self._rules_match(tool, None, path_item)]
			return self._actions_combine(self._default_find(tool), hits), "moves files to the trash"
		if tool in ("write", "edit"):
			path = arguments.get("path") or ""

			# look for protected target

			refusal = self.workspace.change_check(path) if isinstance(path, str) and path else None

			# refuse protected paths

			if refusal:

				# report the refusal

				return DENY, f"{refusal}; change it yourself outside ADA"
			path_relative = path
			try:
				path_relative = self.workspace.path_relativize(self.workspace.path_resolve(path, must_exist=(tool == "edit")))
			except Exception:
				pass
			hits = self._rules_match(tool, None, path_relative)
			return self._actions_combine(self._default_find(tool), hits), "file modification"
		if tool in BUILTIN_DEFAULTS:
			path = arguments.get("path") or ""
			return self._actions_combine(self._default_find(tool), self._rules_match(tool, None, path)), "read-only"
		return DENY, f"unknown tool: {tool}"
