# allow ask deny policy

from __future__ import annotations

import json
import os

from .filesystem import Workspace, protected_check
from .messages import detail_format

ALLOW, ASK, DENY = "allow", "ask", "deny"
_ORDER = {ALLOW: 0, ASK: 1, DENY: 2}

BUILTIN_DEFAULTS = {
	"project": ALLOW, "list": ALLOW, "glob": ALLOW, "grep": ALLOW, "read": ALLOW,
	"write": ALLOW, "edit": ALLOW, "git.status": ALLOW, "git.diff": ALLOW, "git.log": ALLOW,
	"git.commit": ASK, "shell": ASK, "shell.write": ASK, "verify": ASK, "verify.write": ASK,
	"destructive": ASK, "verify.internal": ALLOW,
}

# defaults never loosened to allow

NEVER_ALLOW = {"shell.write", "destructive", "git.commit", "verify.write"}

DENIED_EXECUTABLES = {
	"sudo", "su", "doas", "pkexec", "chroot", "nsenter", "unshare", "mount", "umount",
	"curl", "wget", "nc", "ncat", "netcat", "socat", "ssh", "scp", "sftp", "ftp", "telnet",
}
INTERPRETERS = {"sh", "bash", "dash", "zsh", "fish", "ksh", "python", "python3", "perl", "ruby", "node", "env", "xargs", "eval", "busybox"}
INTERPRETER_FLAGS = {"-c", "-e", "-E", "--eval", "-exec", "-execdir", "-x"}
SYSTEM_READ_PREFIXES = ("/usr", "/bin", "/lib", "/lib64", "/sbin", "/dev/null", "/tmp", "/proc/self")

# permission failure

class PermissionError_(Exception):
	pass

def permissions_load(directory_configuration: str, workspace_root: str | None = None) -> dict:

	# use to read the permission rules

	data = {"version": 1, "autonomy": "guided", "defaults": {}, "rules": []}
	path = os.path.join(directory_configuration, "permissions.json")
	try:
		with open(path, encoding="utf-8") as handle:
			loaded = json.load(handle)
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
				extra = json.load(handle)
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

def approvals_read(path: str) -> list[str]:

	# use to read the saved approvals - an unreadable file counts as none, older per-directory lists are merged in

	try:
		with open(path, encoding="utf-8") as handle:
			loaded = json.load(handle)
	except (OSError, ValueError):
		return []
	if not isinstance(loaded, dict):
		return []
	keys = loaded.get("calls") if isinstance(loaded.get("calls"), list) else []
	workspaces = loaded.get("workspaces") if isinstance(loaded.get("workspaces"), dict) else {}
	for keys_workspace in workspaces.values():
		if isinstance(keys_workspace, list):
			keys = keys + [key for key in keys_workspace if key not in keys]
	return [key for key in keys if isinstance(key, str)]

# permission policy

class Policy:
	def __init__(self, data: dict, workspace: Workspace, directory_configuration: str | None = None):

		# use to set up the policy - approvals are saved only with a configuration directory

		self.data = data
		self.workspace = workspace
		self.path_approvals = os.path.join(directory_configuration, "approvals.json") if directory_configuration else None

	def approvals_load(self) -> set[str]:

		# use to load the calls always allowed - in every directory, path checks still apply first

		return set(approvals_read(self.path_approvals)) if self.path_approvals else set()

	def approval_save(self, key: str) -> None:

		# use to keep an always answer for later sessions - written whole, then swapped in

		if not self.path_approvals:
			return
		keys = approvals_read(self.path_approvals)
		if key in keys:
			return
		os.makedirs(os.path.dirname(self.path_approvals), exist_ok=True)
		path_temporary = f"{self.path_approvals}.{os.getpid()}.tmp"
		with open(path_temporary, "w", encoding="utf-8") as handle:
			json.dump({"version": 2, "calls": keys + [key]}, handle, indent="\t")
			handle.write("\n")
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
		if executable == "git" and "push" in argv[1:]:
			return DENY, "git push is denied"
		for token in argv[1:] if executable != "git" else argv[1:]:
			bad = self._token_path_check(token)
			if bad:
				return DENY, bad
		if executable in INTERPRETERS and (executable == "env" or any(argument in INTERPRETER_FLAGS for argument in argv[1:])):
			return ASK, "it runs a command interpreter"
		if executable in ("find",) and any(argument in ("-exec", "-execdir", "-delete", "-ok") for argument in argv):
			return ASK, "find can execute or delete"
		return None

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
			operation = arguments.get("op")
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
		if tool in ("write", "edit"):
			path = arguments.get("path") or ""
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
