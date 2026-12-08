# ADA request diagram

One run of ADA from the launcher to the exit code: opening the folder or chat, the session, one request through the agent steps and tools, and how the result is reported. File and function names are those in `source/ada_agent`; [ARCHITECTURE.md](ARCHITECTURE.md) describes the modules.

```
 ada  (launcher)
  │
  ↓
 command_line.py ── main(): options, root and save checks, sandbox check
  │
  └─ CommandLine.run()
      │
      ├─ place_open() ──┬─ chat_open()  (no folder, no tools)
      │                 │
      │                 └─ workspace_open()
      │                      ├─ workspace_build()   trust_ask() if outside the roots
      │                      ├─ Policy              (permissions.py)
      │                      ├─ instructions_load   (instructions.py, memory.py)
      │                      ├─ Terminal            (terminal.py)
      │                      └─ Agent + Tools
      │
      ├─ session_start(): model check, --save, --preload, new or --resume session
      │
      ├─ prompt_run(): one --prompt ──────────────────────────────────┐
      │                                                               │
      └─ loop_run(): typed lines                                      │
           │                                                          │
           └─ line_handle()                                           │
                ├─ cd directory → workspace_switch()                  │
                ├─ /command     → command_run() → HANDLERS[/command]  │
                └─ text         → request_run() ←─────────────────────┘
                                   │
                                   │  status_start(): session line follows the request
                                   ↓
 agent.py ── Agent.turn_run(text), state kept in TurnState
  │
  ├─ _request_open(): user message, workspace context, direct answers (returned at once, done and checked)
  │
  ├─ step loop, up to the maximum steps: _step_run()
  │    │
  │    ├─ _context_fit(): trim old messages (context.py)
  │    ├─ ollama.py /api/chat, streamed → Terminal.stream, Terminal.thinking_stream
  │    ├─ _calls_read(): tool calls, structured, written in the text, or none
  │    │
  │    ├─ no calls → _answer_settle(): retry when empty, remind once, or stop
  │    │
  │    ├─ calls → _calls_run() → for each call: _call_run()
  │    │    │
  │    │    ├─ tools.call_preflight()   summary, difference, destructive flag
  │    │    ├─ _action_decide()         allow / ask / deny (policy)
  │    │    ├─ _approval_get()          yes / no / always / edit
  │    │    ├─ _tool_dispatch()
  │    │    │    ├─ ask  → question to the user
  │    │    │    ├─ task → helper agent (reading tools)
  │    │    │    └─ tools.tool_run()
  │    │    │         └─ tool_<name>.py call_run()
  │    │    │              ├─ filesystem.py   (workspace, protected paths)
  │    │    │              ├─ sandbox.py      (Bubblewrap shell, background jobs)
  │    │    │              ├─ symbols.py, project.py
  │    │    │              ├─ language.py     (diagnostics)
  │    │    │              ├─ web.py          (fetch, search)
  │    │    │              └─ memory.py
  │    │    ├─ _change_track()          changed → needs a verify
  │    │    └─ result shortened to the limit → back to the model → next step
  │    │
  │    └─ _refusals_stop(), _step_limit_reach()
  │
  ├─ finally: elapsed seconds set, last_turn kept, session statistics merged
  │
  ↓
 result {text, stop, kind, value, statistics, checked}
  │
  │  checked = a verify ran after the last change, or nothing changed
  ↓
 command_line.py ── request_run()
  │
  ├─ outcome_build(result)
  │    ├─ done and checked → status done, information, exit code 0
  │    ├─ done, unchecked  → status unchecked, warning, exit code 0
  │    └─ stopped early    → status stopped, warning, exit code 1
  │                          (context full, length, approval or step limit, with its value)
  ├─ Ctrl+C → status interrupted, warning, exit code 130
  ├─ error  → status failed, error, exit code 1, history kept for a retry
  ├─ status_stop(): session line back to the folder
  ├─ Terminal.stream_end(): last streamed line finished
  ├─ session_persist() → session.py session_save (messages, statistics, model)
  │
  ├─ summary_report()
  │    ├─ verbosity 0       → status and exit code lines, only for stops and failures
  │    └─ verbosity 1 to 3  → status line, then exit code line and figures_build():
  │                           seconds, passes, tools (names), generated tokens, inference seconds,
  │                           tool seconds, approval seconds, model waiting (1 second or more),
  │                           bytes per second
  │
  └─ back to the caller
       ├─ prompt_run() → Ctrl+C gives exit code 130
       │                 --json-statistics prints the result and session statistics as JSON
       │                 ADA exits with the request's exit code
       └─ loop_run()   → blank line, next prompt
                         /exit or end of input saves the session, exit code 0
```
