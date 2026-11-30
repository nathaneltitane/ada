# allow ask deny policy

from __future__ import annotations

import json
import os
import re
import shlex

from . import jsonc as module_jsonc
from .filesystem import Workspace, protected_check
from .messages import detail_format

ALLOW, ASK, DENY = "allow", "ask", "deny"
_ORDER = {ALLOW: 0, ASK: 1, DENY: 2}

BUILTIN_DEFAULTS = {
	"project": ALLOW, "list": ALLOW, "glob": ALLOW, "grep": ALLOW, "symbol": ALLOW, "read": ALLOW,
	"write": ALLOW, "edit": ALLOW, "trash": ASK, "git.status": ALLOW, "git.diff": ALLOW, "git.log": ALLOW,
	"git.commit": ASK, "shell": ASK, "shell.write": ASK, "verify": ASK, "verify.write": ASK,
	"destructive": ASK, "verify.internal": ALLOW,
	"memory.list": ALLOW, "memory.read": ALLOW, "memory.save": ASK, "memory.forget": ASK,
	"git.show": ALLOW, "git.blame": ALLOW, "git.branch": ALLOW, "job": ALLOW, "plan": ALLOW, "ask": ALLOW, "task": ALLOW,
	"diagnostics": ALLOW, "image": ALLOW, "fetch": ASK, "search": ASK, "network": ASK,
}

# defaults never loosened to allow

NEVER_ALLOW = {"shell.write", "destructive", "git.commit", "verify.write", "fetch", "search", "network"}

DENIED_EXECUTABLES = {
	"sudo", "su", "doas", "pkexec", "chroot", "nsenter", "unshare", "mount", "umount",
	"curl", "wget", "nc", "ncat", "netcat", "socat", "ssh", "scp", "sftp", "ftp", "telnet",
}

# removal commands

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

# git push inside a command line

PATTERN_PUSH = re.compile(r"\bgit\b[^;&|]*\spush\b")

def command_words(command: str) -> list[str]:

	# use to split a command line into words

	try:
		lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
		lexer.whitespace_split = True
		return list(lexer)
	except ValueError:
		return command.split()

def git_subcommand_find(argv: list) -> tuple[str, list]:

	# use to find the subcommand

	# skip the executable name

	index_argument = 1

	# walk the arguments

	while index_argument < len(argv):
		argument = argv[index_argument]

		# skip options with values

		if argument in GIT_OPTIONS_VALUED:
			index_argument += 2
			continue

		# skip plain flags

		if argument.startswith("-"):
			index_argument += 1
			continue

		# first word is the subcommand

		return argument, list(argv[index_argument + 1:])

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

class PermissionsError(Exception):
	pass

def permissions_load(directory_configuration: str, workspace_root: str | None = None) -> dict:

	# use to read the permission rules

	permissions = {"version": 1, "autonomy": "guided", "defaults": {}, "rules": []}
	path_permissions = os.path.join(directory_configuration, "permissions.json")
	try:
		with open(path_permissions, encoding="utf-8") as handle:
			loaded = module_jsonc.text_parse(handle.read())
		if not isinstance(loaded, dict):
			raise ValueError("it must hold a JSON object")
		permissions.update(loaded)
	except FileNotFoundError:
		pass
	except (OSError, ValueError) as error:
		raise PermissionsError(f"Permissions unreadable: {path_permissions}, {detail_format(error)}.")

	# project rules can only tighten

	if workspace_root:
		path_project = os.path.join(workspace_root, ".ada", "permissions.json")
		try:
			with open(path_project, encoding="utf-8") as handle:
				permissions_project = module_jsonc.text_parse(handle.read())
			for rule in permissions_project.get("rules", []):
				if isinstance(rule, dict) and rule.get("action") in (ASK, DENY):
					permissions["rules"].append(rule)
		except (OSError, ValueError, AttributeError):
			pass
	for rule in permissions["rules"]:
		if rule.get("action") not in _ORDER:
			raise PermissionsError("Permissions invalid: unknown action in rule. Use 'allow', 'ask' or 'deny'.")
	if permissions.get("autonomy") not in ("guided", "strict"):
		raise PermissionsError("Permissions invalid: 'autonomy' must be 'guided' or 'strict'.")
	return permissions

# approvals kept between sessions

APPROVALS_HEADER = (
	"// ADA approvals: written by ADA each time you answer \"always\"\n"
	"// \"calls\" count in every directory, \"workspaces\" only in the directory they name.\n"
	"// The approvals setting in configuration.json picks the list that is read: general or directory.\n"
	"// Delete a line to be asked again; ADA rewrites this file and keeps these lines.\n"
	"\n"
)

def approvals_read(path: str) -> dict:

	# use to read the saved approvals

	approvals = {"version": 2, "calls": [], "workspaces": {}}
	try:
		with open(path, encoding="utf-8") as handle:
			loaded = module_jsonc.text_parse(handle.read())
	except (OSError, ValueError):
		return approvals
	if not isinstance(loaded, dict):
		return approvals
	if isinstance(loaded.get("calls"), list):
		approvals["calls"] = [call for call in loaded["calls"] if isinstance(call, str)]
	if isinstance(loaded.get("workspaces"), dict):
		approvals["workspaces"] = {root: [call for call in calls_list if isinstance(call, str)] for root, calls_list in loaded["workspaces"].items() if isinstance(calls_list, list)}
	return approvals

# permission policy

class Policy:
	def __init__(self, permissions: dict, workspace: Workspace, directory_configuration: str | None = None, mode_approvals: str = "general"):

		# use to set up the policy

		self.permissions = permissions
		self.workspace = workspace
		self.path_approvals = os.path.join(directory_configuration, "approvals.json") if directory_configuration else None
		self.mode_approvals = mode_approvals

	def _approvals_list(self, approvals: dict) -> list[str]:

		# use to pick the list the mode reads and writes

		if self.mode_approvals == "directory":
			return approvals["workspaces"].setdefault(self.workspace.root, [])
		return approvals["calls"]

	def approvals_load(self) -> set[str]:

		# use to load the allowed calls

		return set(self._approvals_list(approvals_read(self.path_approvals))) if self.path_approvals else set()

	def approval_save(self, key_approval: str) -> None:

		# use to save an always answer

		if not self.path_approvals:
			return
		approvals = approvals_read(self.path_approvals)
		keys_approval = self._approvals_list(approvals)
		if key_approval in keys_approval:
			return
		keys_approval.append(key_approval)
		os.makedirs(os.path.dirname(self.path_approvals), exist_ok=True)
		path_temporary = f"{self.path_approvals}.{os.getpid()}.tmp"
		with open(path_temporary, "w", encoding="utf-8") as handle:
			handle.write(APPROVALS_HEADER + json.dumps(approvals, indent="\t", ensure_ascii=False) + "\n")
		os.replace(path_temporary, self.path_approvals)

	# -- helpers ------------------------------------------------------------

	def _action_default_find(self, category: str) -> str:

		# use to find the default action

		value = self.permissions.get("defaults", {}).get(category, BUILTIN_DEFAULTS.get(category, ASK))
		if value not in _ORDER:
			value = ASK
		if category in NEVER_ALLOW and value == ALLOW:
			value = ASK
		if self.permissions.get("autonomy") == "strict" and category in ("write", "edit"):
			value = max(value, ASK, key=_ORDER.get)
		return value

	@staticmethod
	def _argv_match(rule_argv: list, argv: list) -> bool:

		# use to match argv against a rule

		return bool(rule_argv) and argv[:len(rule_argv)] == rule_argv

	def _rules_match(self, tool: str, argv: list | None, path: str | None) -> list[str]:

		# use to collect matching rule actions

		actions_matched = []
		for rule in self.permissions.get("rules", []):
			if rule.get("tool") not in (tool, "*"):
				continue
			if "argv" in rule:
				if argv is None or not self._argv_match(rule["argv"], argv):
					continue
			if "path" in rule:
				from .filesystem import glob_match
				if path is None or not glob_match(rule["path"], path):
					continue
			actions_matched.append(rule["action"])
		return actions_matched

	def _actions_combine(self, action_base: str, actions_matched: list[str]) -> str:

		# use to pick the strictest action

		if not actions_matched:
			return action_base
		action_strictest = max(actions_matched, key=_ORDER.get)
		if action_base == DENY:
			return DENY
		if action_strictest == ALLOW:
			return ALLOW
		return action_strictest

	# shell argv analysis

	def argv_judge(self, argv: list) -> tuple[str, str] | None:

		# use to check argv for hard denies

		if not argv or not all(isinstance(argument, str) for argument in argv):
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

		# interpreters are read for removals

		if executable in INTERPRETERS or executable == "find":
			if any(os.path.basename(argument) in DELETING_EXECUTABLES for argument in argv[1:]) or any(PATTERN_DELETING.search(argument) for argument in argv[1:]):
				return DENY, "removal is denied; use the trash tool"
		for token in argv[1:]:
			text_refusal = self._token_path_check(token)
			if text_refusal:
				return DENY, text_refusal

		# command lines are read word by word

		if executable in INTERPRETERS and "-c" in argv[1:-1]:
			command = argv[argv.index("-c") + 1]
			if PATTERN_PUSH.search(command):
				return DENY, "git push is denied"
			for word in command_words(command):
				if os.path.basename(word) in DENIED_EXECUTABLES:
					return DENY, f"'{os.path.basename(word)}' is not permitted (privilege escalation / network)"
				text_refusal = self._token_path_check(word)
				if text_refusal:
					return DENY, text_refusal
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
			path_full = os.path.normpath(piece if os.path.isabs(piece) else os.path.join(self.workspace.root, piece))
			path_real = os.path.realpath(path_full)
			if not Workspace.inside_check(path_real, self.workspace.root):
				prefixes = SYSTEM_READ_PREFIXES

				# keep temporary workspaces narrow

				if self.workspace.root.startswith("/tmp/"):
					prefixes = tuple(prefix for prefix in prefixes if prefix != "/tmp")
				if path_real.startswith(prefixes):
					continue
				return f"path outside workspace denied: {piece}"
			if protected_check(self.workspace.path_relativize(path_real)) or protected_check(self.workspace.path_relativize(path_full)):
				return f"protected path denied: {piece}"
		return None

	# -- main entry ---------------------------------------------------------

	def action_decide(self, tool: str, arguments: dict) -> tuple[str, str]:

		# use to decide allow ask or deny

		# network always asks, after every other check

		if tool in ("shell", "verify") and (arguments or {}).get("network"):
			action, reason = self.action_decide(tool, {**arguments, "network": False})
			if action == DENY:
				return action, reason
			if self._action_default_find("network") == DENY:
				return DENY, "network access is turned off in permissions.json"
			return ASK, "network access: the command can reach the internet and services on this machine"
		if tool in ("shell", "verify"):
			argv = arguments.get("argv")
			if tool == "shell":
				verdict = self.argv_judge(argv)
				if verdict and verdict[0] == DENY:
					return verdict
				category = "shell.write" if arguments.get("write") else "shell"

				# forced ask beats rules

				if verdict:
					actions_matched = [action_matched for action_matched in self._rules_match(tool, argv, None) if action_matched != ALLOW]
					return (DENY if DENY in actions_matched else ASK), verdict[1]
				action_base = self._action_default_find(category)
				if category == "shell.write":
					# writable commands ask

					actions_matched = [action_matched for action_matched in self._rules_match(tool, argv, None) if action_matched != ALLOW]
					return self._actions_combine(action_base, actions_matched), "writable workspace requested"
				return self._actions_combine(action_base, self._rules_match(tool, argv, None)), "arbitrary command"
			if arguments.get("internal"):
				return ALLOW, "built-in read-only check"
			category = "verify.write" if arguments.get("write") else "verify"
			actions_matched = self._rules_match(tool, argv, None)
			if category == "verify.write":
				actions_matched = [action_matched for action_matched in actions_matched if action_matched != ALLOW]
			return self._actions_combine(self._action_default_find(category), actions_matched), "configured validation command"
		if tool == "git":
			operation = arguments.get("operation")
			if operation == "push":
				return DENY, "git push is denied"
			category = f"git.{operation}"
			if category not in BUILTIN_DEFAULTS:
				return DENY, f"unsupported git operation: {operation}"
			actions_matched = self._rules_match("git", None, None)
			if category == "git.commit":
				# commits always ask

				actions_matched = [action_matched for action_matched in actions_matched if action_matched != ALLOW]
			return self._actions_combine(self._action_default_find(category), actions_matched), "git"
		if tool == "memory":
			category = f"memory.{arguments.get('operation')}"
			if category not in BUILTIN_DEFAULTS:
				return DENY, f"unsupported memory operation: {arguments.get('operation')}"
			reason = "changes your memory" if category in ("memory.save", "memory.forget") else "reads your memory"
			return self._actions_combine(self._action_default_find(category), self._rules_match("memory", None, None)), reason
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
			actions_matched = [action_matched for path_item in paths if isinstance(path_item, str) for action_matched in self._rules_match(tool, None, path_item)]
			return self._actions_combine(self._action_default_find(tool), actions_matched), "moves files to the trash"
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
			actions_matched = self._rules_match(tool, None, path_relative)
			return self._actions_combine(self._action_default_find(tool), actions_matched), "file modification"
		if tool in ("fetch", "search"):
			return self._actions_combine(self._action_default_find(tool), self._rules_match(tool, None, None)), "reads the web"
		if tool in BUILTIN_DEFAULTS:
			path = arguments.get("path") or ""
			return self._actions_combine(self._action_default_find(tool), self._rules_match(tool, None, path)), "read-only"
		return DENY, f"unknown tool: {tool}"
