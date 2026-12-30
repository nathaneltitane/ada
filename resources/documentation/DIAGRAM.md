# ADA request diagram

One run of ADA from the launcher to the exit code: opening the directory or chat, the session, one request through the agent steps and tools, and how the result is reported. [ARCHITECTURE.md](ARCHITECTURE.md) names the modules and functions behind each part.

```
 ADA launcher
  │
  ↓
 Command line ── read the options, refuse the whole system as a root, check the sandbox
  │
  └─ One run
      │
      ├─ Open the place ──┬─ Chat: no directory, no tools
      │                   │
      │                   └─ Directory
      │                        ├─ Trust: ask when the directory is outside the roots
      │                        ├─ Permissions: rules and defaults
      │                        ├─ Instructions: system prompt, memory, project file
      │                        ├─ Terminal display
      │                        └─ Agent and tools
      │
      ├─ Start the session: model check, save settings, preload, new or resumed session
      │
      ├─ One prompt from the command line ────────────────────────────┐
      │                                                               │
      └─ Interactive session: typed lines                             │
           │                                                          │
           └─ Each line                                               │
                ├─ cd directory → switch directory, new session          │
                ├─ /command     → slash command handler               │
                └─ text         → run the request ────────────────────┘
                                   │
                                   │  session line follows the request
                                   ↓
 Agent ── one request, its state kept until it ends
  │
  ├─ Open the request: user message, workspace context, direct answers (returned at once, done and checked)
  │
  ├─ Steps, up to the maximum
  │    │
  │    ├─ Fit the context: trim old messages
  │    ├─ Ask the model, streamed → answer and thinking shown as they come
  │    ├─ Read the tool calls: structured, written in the text, or none
  │    │
  │    ├─ No calls → settle the answer: retry when empty, remind once, or stop
  │    │
  │    ├─ Calls → run each call
  │    │    │
  │    │    ├─ Preview: summary, difference, destructive flag
  │    │    ├─ Decide: allow, ask or deny by the permissions
  │    │    ├─ Approval: yes, no, always or edit
  │    │    ├─ Run
  │    │    │    ├─ ask  → question to the user
  │    │    │    ├─ task → helper agent with reading tools
  │    │    │    └─ tool
  │    │    │         └─ one module per tool
  │    │    │              ├─ files: workspace, protected paths
  │    │    │              ├─ sandbox: Bubblewrap shell, background jobs
  │    │    │              ├─ symbols and project information
  │    │    │              ├─ language server diagnostics
  │    │    │              ├─ web: fetch, search
  │    │    │              └─ memory
  │    │    ├─ Track changes: a change needs a verify
  │    │    └─ Result shortened to the limit → back to the model → next step
  │    │
  │    └─ Stop on repeated refusals or at the step limit
  │
  ├─ Finish: elapsed time, last request and session statistics kept
  │
  ↓
 Result: text, stop, kind, value, statistics, checked
  │
  │  checked = a verify ran after the last change, or nothing changed
  ↓
 Command line ── report the request
  │
  ├─ Outcome
  │    ├─ done and checked → status done, information, exit code 0
  │    ├─ done, unchecked  → status unchecked, warning, exit code 0
  │    └─ stopped early    → status stopped, warning, exit code 1
  │                          (context full, length, approval or step limit, with its value)
  ├─ Ctrl+C → status interrupted, warning, exit code 130
  ├─ error  → status failed, error, exit code 1, history kept for a retry
  ├─ Session line back to the directory
  ├─ Last streamed line finished
  ├─ Session saved: messages, statistics, model
  │
  ├─ Summary
  │    ├─ verbosity 0       → status and exit code lines, only for stops and failures
  │    └─ verbosity 1 to 3  → status line, then exit code line and figures:
  │                           seconds, passes, tools (names), generated tokens, inference seconds,
  │                           tool seconds, approval seconds, model waiting (1 second or more),
  │                           bytes per second
  │
  └─ Back to where the request came from
       ├─ One prompt          → Ctrl+C gives exit code 130
       │                        statistics as JSON when asked
       │                        ADA exits with the request's exit code
       └─ Interactive session → blank line, next prompt
                                /exit or end of input saves the session, exit code 0
```
