# ADA features

ADA is a coding agent for the terminal that runs on a local model. No subscription, no account, and it runs well on low to mid tier hardware: tested with Qwen3 Coder 30B (`qwen3-coder:30b`) on an Intel NUC 8 from 2018 (Core i7-8809G, Radeon RX Vega M GH with 4 GB, 32 GB of memory) with Ollama through Vulkan.

### Explore a project

- **Talk first.** A greeting or a question gets an answer. ADA opens the project only when you ask for real work.
- **Find the right code.** Search for text, definitions and references. ADA can map the project when the work calls for it.
- **Follow a change through Git.** Look at diffs, past commits and a file’s history to see when its behavior changed.
- **Check for errors as you read.** If a language server is available, ADA can show its errors and warnings for a file.
- **Hand off a wide search.** A read-only helper can return a short report while the main conversation stays focused.
- **Strict or lenient paths.** Strict, the default, takes paths exactly and maps projects only. Lenient fixes near paths and maps any folder.

### Make and check changes

- **Follow a plan.** Longer tasks can show what’s pending, in progress and done. ADA can ask you to choose when it needs a decision.
- **Edit related lines together.** Changes to one file can be applied as one operation. When approval is needed, you can view the full diff or open the proposed file in your editor.
- **Run the checks.** ADA can run project tests after a change and report the result or say when verification was skipped.
- **Keep long commands going.** Builds and tests can run in the background while ADA continues with other work.

### Set workspace boundaries

- **Choose what needs approval.** Set rules for allowed, denied and approval-required actions. A command that requests network access asks first; always keeps it for good after a second yes.
- **Run project commands in a sandbox.** Bubblewrap limits what commands can see and change. The workspace is read-only unless a writable run is approved.
- **Move files to the Trash.** Use the Trash action to remove a file with approval and recover it later if needed.
- **Protect your settings.** ADA’s own settings, shell startup files and other tools’ settings can be read but never changed.
- **Yes, no or always.** Every permission question offers yes, no or always. Always keeps the answer for good, and a new folder can be trusted until ADA exits or for good.

### Keep context between requests

- **Use project instructions.** ADA reads project notes when it starts working in the workspace and reads folder notes as work reaches them.
- **Save preferences.** Keep recurring rules as memory topics and review proposed changes before saving them.
- **Resume a session.** Reopen a saved conversation in its workspace. ADA trims old results to fit the model’s context and keeps summaries for later steps.
- **Move between folders.** `cd` or `/cd` carries on in another folder with a fresh session, after asking to trust it.
- **Read back the conversation.** Page Up or /history opens the whole conversation in a pager. A resized window draws it again with your typed line in place.
- **See what happened.** Each tool call shows on its own line, and the Done line gives the time, tools and tokens of each answer.
- **Watch the status.** With the `ada` function from Terminal, panels show the model, its context, how its memory splits between processor and graphics card, processor load and temperature, system memory, the server and the session. The session line shows the current step with a running time.
- **Complete with Tab.** Tab completes slash commands, and `/` then Tab lists them all. With the `ada` function, Tab after `ada` completes options, installed models and folders.
- **Stop any time.** Ctrl+C stops the answer in progress and keeps the conversation. At start it skips the wait while the model keeps loading.

### Work with a local model

- **Start in a second.** The model loads in the background at login, for the kind of session you used last, chat or code, a folder change keeps what it already read, and /unload frees its memory.
- **Run on modest hardware.** ADA sizes its work to the model’s context. It is tested daily with Qwen3 Coder 30B on a 2018 computer with 4 GB of graphics memory.
- **Choose a model you have.** Switch between installed Ollama models, or use chat mode for a conversation without project tools.
- **Read responses in the terminal.** Headings, lists and highlighted code appear as the answer streams.
- **Run one request in a script.** Pass a prompt and get the answer before ADA exits. Optional statistics report time, tokens and checks.
- **Adjust settings per run.** Every setting is also an option for one run, and `--save` keeps it. `--think` lets a reasoning model think first, `--verbosity` sets the tool output and `/configuration` shows every setting and its file.
- **Ask about an image.** Configure a local vision model to describe a screenshot or diagram.
- **Read public web pages when enabled.** Web search and reading are optional. ADA asks before each request.
