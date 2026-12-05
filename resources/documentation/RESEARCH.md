# Existing agents: evaluation and decision

**Limitation of this evaluation:** the environment this revision was built in had no network access. The Aider, mini-SWE-agent, OpenCode and Pi sources were **not inspected**,
and no code or licensed material was borrowed or copied. Everything below is a design decision informed by the specification's own measurements and general knowledge of those
tools' public designs, and it is **unverified against their source**. Revisit with the actual repositories before claiming parity.

| Mechanism                                              | Decision                                                                                                                          |
| ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| Repo map (Aider-style, injected into prompts)          | Not adopted: spec forbids per-request repository metadata and the 8k context. Replaced by the on-demand `project` tool.           |
| Minimal single-loop agent (mini-SWE-agent-style)       | Matches ADA's existing loop; kept. Differences: structured native tool calls, dedicated tools instead of bash only.               |
| Rule-based allow/ask/deny permissions (OpenCode-style) | Re-implemented from the spec with stricter precedence and non-overridable hard denies.                                            |
| Git-aware file discovery                               | Implemented with `git ls-files --cached --others --exclude-standard`.                                                             |
| Edit formats (search/replace, diffs)                   | Exact unique-match replacement; ambiguity returns an error, never a guess.                                                        |
| Adopting a framework wholesale                         | Rejected: the spec's measured OpenCode overhead (5922 against 603 initial tokens) and the "no heavyweight framework" requirement. |
