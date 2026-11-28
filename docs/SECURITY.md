# Security model and limitations

## Enforced boundaries
| Boundary | Mechanism |
|---|---|
| Filesystem scope | Workspace must be inside configured `roots` (realpath). All tools resolve paths with `realpath` and reject escapes, including via symlinked files or directories. |
| Protected paths | `.git/`, `.ssh`, `.aws`, `.gnupg`, `.kube`, `.ada/`, `.env*` (except `.env.example/.sample/.template`), `*.pem`, `*.key`, `id_*`, `.netrc`, `.npmrc`, `.pypirc`, credentials/secrets files, `git-credentials`, `git-token`, `.credentials.json`: rejected by read/edit/write/list/grep/glob/git; masked inside the sandbox. |
| Shell | Bubblewrap `--unshare-all` (network, pid, ipc, uts), `--clearenv`, `--die-with-parent`, `--new-session`, no home mount, `/usr` and system dirs read-only, fresh `/tmp`, workspace read-only unless `write=true` (always asks), `.git` read-only even when writable and `.git/config` masked. No bwrap or failed self-check: refuses to run (no unsandboxed fallback). |
| Execution limits | Wall-time timeout, bounded memory (head+tail capture), process-group kill on every exit path. |
| Network | None inside the sandbox; `curl wget nc ssh scp ...` and `git push` are hard-denied before the sandbox. |
| Privilege | `sudo su doas pkexec chroot nsenter mount ...` hard-denied. |
| Removal | Nothing is ever deleted: `rm rmdir unlink shred srm wipe`, `find -delete`, `git rm`, `git clean`, `gio remove`, `rsync --delete`, moves to `/dev/null` and removals inside interpreter, `find -exec` and `xargs` commands are hard-denied, read-only or writable. The `trash` tool is the only removal: it moves paths to the trash with `gio trash` and asks by default. |
| Permissions | Hard denies are code and cannot be configured away; deny beats ask beats allow; project config can only tighten; model text is never authorization; tool/file content is data. |

## Known limitations (read these)
- **Python file tools run on the host, not in the sandbox.** They validate with `realpath` and use `O_NOFOLLOW`/atomic replace, but a race
  where a parent directory is swapped for a symlink between check and use is not fully closed. A hard link inside the workspace to a file elsewhere is not detected.
  Moving file tools into a helper process under bwrap is future work, not done.
- A read-only workspace is not confidentiality: everything readable in the workspace is readable by approved commands. Protected files are masked only if found by a bounded scan
  (`sandbox_mask_limit`, default 50,000 entries; larger workspaces make the shell refuse to run). Files created during a command are not masked. Directories in the default excludes
  (`node_modules`, `build` ...) are not scanned for secrets.
- Shell argument analysis is heuristic (path-looking tokens, interpreter flags). Allow rules match exact argv prefixes only, but a rule like `["make"]` allows whatever the Makefile does.
  Rules for interpreters (`bash`, `python3`, `env`, `find -exec`) with `-c`/`-e`/`-exec` are forced to ask. Removal detection inside interpreter code is a pattern match:
  an approved script file or obfuscated code could still remove files in a writable run, so read writable commands before approving them.
- Destructive-edit detection is a conservative heuristic (empty replacement, >=20 lines removed, or >50% of a file). It cannot classify semantic damage; use `git diff` and commits for recovery.
- `git` runs on the host with hooks, fsmonitor, pagers, external diff and textconv disabled. Filter drivers (`filter.*.clean`) configured in your own `.git/config` or global config could still
  run during `status`/`diff`; the agent cannot edit `.git`. `git commit` skips repository hooks by design.
- Sessions on disk (0600) contain tool outputs, which may include source code. Protected files are never read by tools, so their contents are not persisted via tools.
- The memory index and the project file (`AGENTS.md`) go into the instructions as the user's own words. A project file in a cloned repository
  is read only when its directory is trusted, is never followed through a link and is cut at `project_file_chars`; read it before trusting a directory
  you did not write. Memory topics live in the settings folder (`~/.config/ada/memory/`); the memory tool asks before saving or forgetting one, but when your home folder is a trusted directory the file tools can reach that folder like any other file.
- Approval prompts show a summary; always read the argv before approving.
- Not implemented: syntax highlighting, per-command network allowlists, resource (CPU/memory) cgroup limits for sandboxed commands.
