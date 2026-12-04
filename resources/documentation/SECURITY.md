# Security model and limitations

## Enforced boundaries
| Boundary | Mechanism |
|---|---|
| Filesystem scope | Workspace must be inside configured `roots` (realpath). All tools resolve paths with `realpath` and reject escapes, including via symlinked files or directories. |
| Protected paths | `.git/`, `.ssh`, `.aws`, `.gnupg`, `.kube`, `.ada/`, `.env*` (except `.env.example/.sample/.template`), `*.pem`, `*.key`, `id_*`, `.netrc`, `.npmrc`, `.pypirc`, credentials/secrets files, `git-credentials`, `git-token`, `.credentials.json`: rejected by read/edit/write/list/grep/glob/git; masked inside the sandbox. |
| Shell | Bubblewrap `--unshare-all` (network, pid, ipc, uts), `--clearenv`, `--die-with-parent`, `--new-session`, no home mount, `/usr` and system directories read-only, fresh `/tmp`, workspace read-only unless `write=true` (always asks), `.git` read-only even when writable and `.git/config` masked. No Bubblewrap or failed self-check: refuses to run (no unsandboxed fallback). |
| Execution limits | Wall-time timeout, bounded output (head+tail capture), process-group kill on every exit path; a systemd user scope caps memory (`sandbox_memory_megabytes`, 4096) and processes (`sandbox_processes`, 256), with a per-process memory limit when systemd is missing. |
| Protected locations | ADA's settings and data folders and `protected_paths` (shell startup files, autostart, systemd user units, `.config/claude`, `.config/ollama`, `.gitconfig`) can be read but never changed: edit, write and trash refuse them, writable sandbox runs mount them read-only. Compared under their real and link names. |
| Network | None inside the sandbox; `curl wget nc ssh scp ...` and `git push` are hard-denied before the sandbox, also when they appear as a word in a `bash -c` command line. |
| Web tools | `fetch` and `search` are off unless `"web": true`, and every call asks: `allow` is read as `ask`. Only http and https; every address the host resolves to, and every redirect target, must be public (no loopback, private, link-local or multicast), so Ollama and the local network cannot be reached. Text, JSON and XML only, at most 3 MB and 20 seconds a page. |
| Command lines | `shell` `command` runs as `bash -c` and always asks; rules cannot allow it. Each word is checked for refused programs and paths outside the workspace before the sandbox. |
| Background jobs | Each job runs in its own sandbox with the same limits as a command, at most 4 at once, stopped at its timeout (at most 3600 seconds) and when ADA exits. Output goes to files in a private temporary folder. |
| Language servers | `diagnostics` runs the server inside the read-only sandbox without network, stopped after `diagnostics_timeout`. Servers set in `language_servers` are your choice; a project file cannot set them. |
| Images | `image` reads a file with the same checks as `read` and sends it only to the local Ollama `host`. |
| Helpers | `task` helpers get read-only tools only, follow the same policy, cannot ask for approval (anything that asks is refused) and cannot start helpers. |
| Privilege | `sudo su doas pkexec chroot nsenter mount ...` hard-denied. |
| Removal | Nothing is ever deleted: `rm rmdir unlink shred srm wipe`, `truncate`, `dd of=`, `find -delete`, `git rm`, `git clean`, `gio remove`, `rsync --delete`, moves to `/dev/null`, `mv`/`cp`/`install` to a target outside the workspace (the sandbox `/tmp` is thrown away) and removals inside interpreter, `find -exec` and `xargs` commands are hard-denied, read-only or writable. The `trash` tool is the only removal: it moves paths to the trash with `gio trash` and asks by default. |
| Discarding changes | `git checkout -- …`/`.`/`-f`, `git restore` of the work tree, `git reset --hard`, `git stash drop`/`clear` and `git switch -f` always ask as destructive; an "always" answer for them warns and asks a second time before it is saved. `sed -i`/`perl -i` and interpreter commands with a `>` redirect ask with a reason that says so. Git subcommands are read from the subcommand position only. |
| Approved edits | The edit the user approves is the edit applied: the plan and a SHA-256 of the file are kept from the approval, and the edit is refused when the file changed in between. |
| Permissions | Hard denies are code and cannot be configured away; deny beats ask beats allow; project configuration can only tighten; model text is never authorization; tool/file content is data. |

## Known limitations (read these)
- **Python file tools run on the host, not in the sandbox.** `read`, `edit` and `write` open every directory from the workspace root down with
  `O_NOFOLLOW` and work through the held parent, so a directory or file swapped for a link between check and use is refused. `list`, `glob`, `grep`
  and `trash` still resolve by path. Reading a file with more than one hard link asks first, since the other link may be outside the workspace;
  `grep` does not check hard links. When `rg` is on the path it only picks which listed files match, run on the host with `--no-config`;
  the lines shown are always read by ADA itself. Edits replace the file atomically, which breaks a hard link instead of writing through it.
- A read-only workspace is not confidentiality: everything readable in the workspace is readable by approved commands. Protected files are masked only if found by a bounded scan
  (`sandbox_mask_limit`, default 50,000 entries; larger workspaces make the shell refuse to run). Files created during a command are not masked. Directories in the default excludes
  (`node_modules`, `build` ...) are not scanned for secrets. The scan is kept per folder by modification time and a folder is read again only when
  it changed; a change in the last 2 seconds is never trusted, so a file added during the same second is still found.
- Shell argument analysis is heuristic (path-looking tokens, interpreter flags). Allow rules match exact argv prefixes only, but a rule like `["make"]` allows whatever the Makefile does.
  Rules for interpreters (`bash`, `python3`, `env`, `find -exec`) with `-c`/`-e`/`-exec` are forced to ask. Removal detection inside interpreter code is a pattern match:
  an approved script file or obfuscated code could still remove files in a writable run, so read writable commands before approving them.
- Destructive-edit detection is a conservative heuristic (empty replacement, >=20 lines removed, or >50% of a file). It cannot classify semantic damage; use `git diff` and commits for recovery.
- `git` runs on the host with hooks, fsmonitor, pagers, external diff and textconv disabled. Filter drivers (`filter.*.clean`) configured in your own `.git/config` or global configuration could still
  run during `status`/`diff`; the agent cannot edit `.git`. `git commit` skips repository hooks by design.
- Sessions on disk (0600) contain tool outputs, which may include source code. Protected files are never read by tools, so their contents are not persisted via tools.
- The memory index goes into the instructions and the project file (`AGENTS.md`, or `CLAUDE.md` where there is none) joins with the first workspace call, both as the user's own words; one in a subfolder
  joins the conversation when the model first works there. A project file in a cloned repository
  is read only when its directory is trusted, is never followed through a link and is cut at `project_file_characters`; read every one before trusting a directory
  you did not write. Memory topics live in the settings folder (`~/.config/ada/memory/`); the memory tool asks before saving or forgetting one, and the file tools can read that folder but never change it, even when your home folder is a trusted directory.
- Approval prompts show a summary; always read the argv before approving. A `bash -c` command line is checked word by word, but a refused program
  can still be reached through a script or a variable; the sandbox keeps the network and home folder out either way.
- Web pages are untrusted text: a page can carry instructions aimed at the model. They come back as tool results, which the model is told are data,
  and anything they lead to still goes through the same approvals. A host that resolves to a public address when checked and a private one when
  connected (DNS rebinding) is not caught.
- `job` output files live in a private temporary folder until ADA exits.
- Not implemented: syntax highlighting, per-command network allowlists, processor time caps beyond the wall-time timeout, a network shared between a background job and later commands.
