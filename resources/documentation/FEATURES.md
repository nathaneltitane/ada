# ADA features

ADA is a coding agent for the terminal that runs on a local model. No subscription, no account, and it runs well on low to mid tier hardware: tested with Qwen3.6 35B-A3B Coding (`qwen3.6:35b-a3b-coding`) on an Intel NUC 8 from 2018 (Core i7-8809G, Radeon RX Vega M GH with 4 GB, 32 GB of memory) with Ollama through Vulkan.

### Explore a project

- **Talk first.** Questions get answers. Your project opens only for real work.
- **Find the right code.** Text, definitions, references and a project map.
- **Follow a change through Git.** Diffs, past commits and file history.
- **Catch errors as you read.** Language server errors and warnings, when one is installed.
- **Hand off a wide search.** A helper searches and reports back short.
- **Strict or lenient paths.** Exact by default, near misses fixed with lenient.

### Make and check changes

- **Follow a plan.** Long tasks show what's pending, in progress and done.
- **Edit related lines together.** One operation per file. See the full diff or fix it in your editor first.
- **Run the checks.** Tests after a change, or a plain "not checked".
- **Keep long commands going.** Builds and tests run in the background.

### Set workspace boundaries

- **Choose what needs approval.** Allow, ask or deny, per action.
- **Yes, no or always.** Every permission prompt. Always means for good.
- **Run commands in a sandbox.** Bubblewrap, read-only project unless you approve a write.
- **Move files to the Trash.** After asking, never deleted.
- **Protect your settings.** ADA's settings, shell files and other tools' settings stay read-only.

### Keep context between requests

- **Use project notes.** `AGENTS.md` at the start, directory notes as work reaches them.
- **Save preferences.** Rules kept as memory topics.
- **Resume a session.** Old results trimmed to fit, summaries kept.
- **Move between directories.** `cd` starts a fresh session there.
- **Read back the conversation.** Page Up or /history. Resizes redraw it.
- **See what happened.** One line per tool call, and after each answer how it ended with its exit code.
- **Watch the status.** On a terminal, ADA draws it above the conversation (`--panels false` turns it off): model, memory split and GPU layers, processor, card memory, server and session, live, with a hint when other programs crowded the card as the model loaded.
- **Complete with Tab.** Commands inside ADA. Options, models and directories in the shell.
- **Stop any time.** Ctrl+C stops the answer and keeps the conversation.

### Work with a local model

- **Start in a second.** Loads at login for your last session, chat or code. /unload frees memory.
- **Run on modest hardware.** Tested with Qwen3.6 35B-A3B Coding on 4 GB of graphics memory.
- **Choose a model you have.** Installed models only, or chat mode without project tools.
- **Read answers in the terminal.** Headings, lists and highlighted code as it streams.
- **Run one request in a script.** `-p` answers once, with optional statistics.
- **Adjust settings per run.** Any setting as an option, `--save` keeps it.
- **Ask about an image.** With a local vision model.
- **Read the web when enabled.** Off by default, each request asks.
