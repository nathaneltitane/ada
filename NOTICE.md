### NOTICE

  <details open>
  <summary>2026-12-29</summary>

  - ADA says directory everywhere instead of mixing folder and directory: messages, help, the manual, the guides and the comments in configuration.json
  - ada --configuration names its locations Settings directory: and Data directory:, so a script that looks for Settings folder: or Data folder: needs the new words

  </details>

  <details>
  <summary>2026-12-14</summary>

  - Every question shows the answer as it is typed, even during a request: typing a for always at an approval showed nothing
  - A question drops keys pressed before it appeared, so an extra Enter no longer answers the next approval as a refusal
  - An empty or unknown answer asks again instead of counting as no
  - A new configuration.json lists its trusted directories as full paths, such as /home/you/Projects, instead of ~/Projects

  </details>

  <details>
  <summary>2026-12-11</summary>

  - The model is told the mounted drives with their labels, after the workspace, so "my internal drive" or a label finds its mount point; a drive that matches none is asked about
  - A directory listing ends with the number of protected entries it hides, such as [2 protected, not shown], and a summary names only the entries a result shows, with its marks: a home directory summary listed .ssh and called a plain file linked
  - A directory listing shows where each link points, such as shortcut@ -> notes.txt: every link read -> link, and a summary called a link's target "link"
  - New live benchmark H checks a directory summary against its listing

  </details>

  <details>
  <summary>2026-12-10</summary>

  - A model name can be given as a plain word: ada qwen3:8b is ada --model qwen3:8b, and a word after --resume that is no session id names the model
  - ADA draws its own screen on a terminal: the animated status line, the critter, the command sheet, the model, context, memory, processor, system, server and session values and the memory bar, above the session line and the conversation, so ada alone looks the way the Terminal function did; the environment variables ADA_ROW_SESSION and ADA_PID_PANELS are gone
  - New --panels true|false (panels in configuration.json, true by default) turns the screen off; --prompt, --preload, --unload, --sessions, --configuration, --optimize and piped runs stay plain
  - Values come from Ollama's API, /proc, /sys and the Ollama service log, and one that cannot be read stays empty
  - A threads value above the logical processors of the computer is refused, naming the setting and the range
  - The installer adds bash Tab completion for ada: directories after --root, files after --system-file, model and context after -o, json and text after -i, the options of ada --help, otherwise the installed models; uninstalling sends it to the Trash
  - New -c, --code opens the coding agent, the default; of --chat and --code the last one given wins
  - New -u, --unload unloads every model Ollama has loaded and reports each one, then exits
  - New --sessions lists the saved sessions of a directory (or the chats with --chat) and --configuration shows the settings in effect and the file locations, both then exit
  - -e is the short form of --threads
  - -j, --json-statistics is now -i, --statistics FORMAT with json or text: text prints the readable lines of /statistics
  - Only one of --preload, --unload, --sessions, --configuration and --optimize can be given at a time
  - New -o, --optimize [model|context] times the thread counts, or the thread counts then the context windows, in short trials of ADA itself, shows a table with the fastest marked, and offers to go on with them for this run (yes), keep them in the settings (always) or keep your settings
  - Closing the terminal window or stopping ADA runs its normal cleanup: temporary directories and background jobs went with a closed window only when ADA exited by itself
  - A request to read, list or check something calls the tool even when an earlier answer seems to cover it
  - The installer builds an ada model from the downloaded one, and ada is the default model: the model's own template and settings, a 1024 token batch, and no vision part, which kept most of the model off the graphics card
  - New --vision for the installer and ada-install: keeps the model's vision part and builds ada-vision instead, for models that read images; off by default
  - A missing ada model points to ada-install --model instead of ollama pull
  - New --model-upgrade for the installer and ada-install: pulls a newer model when one is published and rebuilds ada (and ada-vision) from it; unchanged weights keep the existing build

  </details>

  <details>
  <summary>2026-12-09</summary>

  - The default model is now Qwen3.6 35B-A3B Coding, qwen3.6:35b-a3b-coding, which writes about half again as fast as qwen3-coder:30b on the same machine
  - Thinking is off by default ("think": false); --think turns it on for one run, and "think": null lets the model decide
  - A shell command line of plain words, such as git status --short, runs as its words, so a rule that allows those words applies to it; command lines with pipes, redirects, quotes, globs or variables still run through bash and ask
  - The first request after a preload starts at once on models with recurrent layers such as Qwen3.6: preload reads only the start every request shares, so "hi" after a reload took 2.4 seconds instead of 16.7
  - Switching directory with /cd no longer rereads about 1,000 tokens of instructions on Qwen3.6: the first request in the new directory took 15 seconds longer before
  - ADA knows its own directories: asked where its settings are, it named another tool's directory before

  </details>

  <details>
  <summary>2026-12-07</summary>

  - The installer adds missing requirements in the same order the guides list them: Git, curl, Python, then Bubblewrap
  - The README lists Ollama among the requirements, the same as the site and the usage guide
  - New ada-install: downloads the latest release and runs its installer, passing every option on, for a one-line install with curl
  - The one-line install from get.ada-cli.run is the default in the README and on the site, and upgrades and uninstalls run through it too
  - Release and clone installs moved to the install details in the usage guide
  - --ollama is now --server, which takes the server's name and installs Ollama when none is given
  - --model takes a model name too, and without one downloads the default, qwen3-coder:30b
  - ada-install moves itself to ~/.local/bin after installing and keeps itself up to date, so upgrading is just ada-install from any directory; uninstalling trashes it too
  - Narration beside a tool call ("I see the issue. Let's…") no longer shows, and a closing offer of more help ("Is there anything else…", "Let me know if…") is dropped from the end of an answer; questions that ask for a decision stay
  - A path outside the workspace tells the model to say so and point to /cd, instead of quietly trying another directory
  - Closing offers are caught when the answer streams word by word too, so "Hello! How can I assist you today?" shows as "Hello!"
  - Tool results show on screen by default: verbosity 2 is the default and shows the first 20 lines of each result, then how many more
  - --preview-characters is now --preview-lines (preview_lines in configuration.json), counting lines instead of characters
  - When results are on screen the model is told so and adds only what they do not show, instead of repeating them; at verbosity 0 and 1 it gives the result itself

  </details>

  <details>
  <summary>2026-12-06</summary>

  - After each request ADA says how it ended, such as Done, Stopped, Interrupted or Failed, and the summary line shows the exit code in brackets, like Done [0]
  - The summary line no longer says Done when a request was stopped, interrupted or failed, and Interrupted and Failed requests show how long they took
  - Each early stop says what to do next: /reset when the context is full, raise output when the length limit is hit, a follow-up after the step limit, permissions.json when approval is needed
  - Changes left unchecked show as Done, not checked, and still exit with code 0
  - At verbosity 0 a finished request prints nothing, but stops and failures still say why
  - The manual's exit status section and the usage guide list every status with its code
  - The reason and the figures sit together as two faded summary lines, without a marker or a blank line between them
  - When the workspace is your home directory, the model is told so, and `~` in a path names your home directory
  - A path outside the workspace is refused with the workspace named, so the model corrects it in one step
  - The tool line shows the full directory when a tool works on the workspace itself, instead of `.`
  - Simple requests get a short answer: no narration between tool calls and no closing offer of more help
  - A tool call tag the model writes into its answer no longer shows on screen while the answer streams
  - With Terminal's `ada` function, the panels show the layers on the graphics card and the card memory in use, other programs' share of the card is its own part of the memory bar, and an orange `/unload` hint appears when other programs crowded the card as the model loaded

  </details>

  <details>
  <summary>2026-12-04</summary>

  - Without Bubblewrap, ADA now refuses to start and says how to install it, instead of starting and then refusing every command
  - The manual says ADA will not start without Bubblewrap
  - A one-request run (-p) stopped with Ctrl+C exits with code 130, so scripts and the Terminal wrapper's ada -o can tell a stop from a failure
  - A server address without http:// or https:// is refused with a message showing the expected form, instead of ending in a Python error
  - Live benchmark, small talk and graphics card placement results recorded in TESTING.md; Ollama's own placement stays, and the README hardware table shows it

  </details>

  <details>
  <summary>2026-12-03</summary>

  - Command outputs such as /context, /model, /sessions, /statistics and /configuration follow one layout: indented under the prompt, in their own color, as Label: value · value lines that wrap at the window width
  - /sessions shows how many messages each session holds
  - The Session panel line reads permanent instead of kept forever for a model kept loaded
  - Resizing, maximizing, restoring or tiling the window draws the conversation again for the new size, with the line you were typing and the cursor where you left it
  - Session lines and Done lines fit the new width instead of breaking across rows
  - The session line no longer covers a line of the conversation after a resize
  - Panel pieces no longer pile up in the terminal history after a resize
  - Answers streaming during a resize carry on at the new width
  - After an editor closes, the conversation comes back in place under the panels
  - Leaving ADA after a refused setting keeps the shell prompt under the last message instead of over the status line
  - Page Up or /history opens the whole conversation in a pager, since the terminal's own history cannot hold it under the panels; q brings you back to the line you were typing
  - The panels hold still while an editor or the pager has the screen, instead of drawing over it
  - The command panel shows /history and /memory, in a third view when coding
  - Closing the terminal while ADA runs ends its panels too, instead of leaving them running in the background
  - The README and the website cover every feature, chat mode, resuming a session, the conversation pager, strict and lenient paths and the quick start at login included
  - The website’s terminal demonstration answers every command, /context and the /stats, /info and /config short forms included
  - Keys typed while an answer streams stay out of the conversation and show up at the next prompt
  - The panel's memory figure holds steady under load instead of falling back to Ollama's smaller one
  - Panel drawing can no longer be split by an answer streaming at the same time
  - Every approval offers yes, no and always, and always keeps it for good: starting in a new directory asks yes for this session, no or always
  - Always for a command that deletes, writes or reaches the internet warns and asks a second yes before keeping it; no runs it this once
  - The session line keeps its own row and always shows what is happening: loading, waiting, thinking, answering, running a tool, waiting for an approval or unloading, with the seconds and a turning quarter circle
  - The session line no longer names the model, and a chat shows no directory in it
  - Changing directories updates the session line in place instead of adding a new one
  - The request after /unload shows the model loading again
  - Preload statuses read Preload requested, Preload in progress and Preload pending
  - Messages say server instead of naming the model server

  </details>

  <details>
  <summary>2026-12-02</summary>

  - The installer adds missing requirements (Git, curl, Python and Bubblewrap) through the system package manager, then asks you to run it again as your user
  - Add --ollama to install Ollama with its official installer when it is missing
  - Add --model to download the default model when Ollama does not have it yet
  - Without Ollama the installer stops and names --ollama, and without the model it warns and names --model
  - Bubblewrap is now required instead of optional
  - Uninstalling installs a missing gio first instead of stopping with an error
  - A dry run lists the requirements, Ollama and model it would install
  - Upgrades keep your edited system prompt and save the new default beside it
  - Each website footer link has a distinct ASCII icon for its section
  - The website footer marks the Hardware link with I/O
  - The website’s orbit tiles show 46 glyphs, including shell operators, math symbols and the digits 0 through 9

  </details>

  <details>
  <summary>2026-12-01</summary>

  - Narrow terminals keep the active preload step visible until the session is ready
  - Shorter workspace instructions and tool descriptions reduce how much Ollama reads during preload
  - Opening a terminal during a matching login preload shares the work and shows how long you have been waiting
  - Tool calls say so: each one shows as Tool · name · what it works on, and the Done line names the tools used
  - Room to read: tool results, approvals, questions and their answers each sit apart by a blank line
  - Quick directory changes: a cd no longer makes the model read everything again, so Ready comes back fast
  - Right directory: asking where you are gives the real path, and a directory full of projects is described as a directory, with the projects inside named
  - Questions directed at you pause the request, while a rhetorical question followed by a work step lets the tool run
  - The installer checks for running ADA sessions and starts preload in the background after a fresh install or upgrade
  - Project discovery skips hidden directories when scanning a plain directory, keeping tool caches out of the overview
  - Running the version helper by hand shows usage immediately
  - A standalone test prompt asks what to test, and a standalone capabilities question answers without opening the workspace
  - An explicitly named configured check stays in the edit-and-check workflow when the model tries a Python test through shell
  - Upgrades refresh the previous bundled system prompt when its contents still match the original
  - The CI smoke check uses a tool-capable model to read a fresh token from a file
  - Changing directories skips a new preload when the model and shared instructions stay the same
  - Startup shows the preload request, elapsed wait, and reported Ollama timings when it is ready
  - Faster start: ADA no longer maps the directory when it opens, and a plain chat leaves more room in the context
  - /unload frees the model's memory when you need it for something else, and the next request loads it again
  - Ctrl+C during the preload skips only the wait: the model keeps loading in the background and the first answer may wait for it

  </details>

  <details>
  <summary>2026-11-30</summary>

  - The project page covers setup, usage and features, with recent changes and animated critters
  - Conversation first: a greeting, a question or a typo gets an answer, not a look through your files; ADA reads the project's rules and map when it first works in it
  - Resize keeps your place: the conversation and the line you were typing stay when the window changes size
  - Searches that find: a search with symbols in it that finds nothing is tried again as plain text, and a search by file type finds scripts without an extension too
  - Session line stays: moving or resizing the window brings the session line back
  - Quieter Done line: the numbers are grey
  - Strict or lenient: strict (the default) takes paths exactly and maps only projects; lenient lets the model decide, fixes near-miss paths and maps any directory, your home too
  - Mapping you can follow: when reading a directory takes a while, ADA shows the directory, the files read so far and the seconds as it goes
  - Loading in the session line: the countdown sits in the line above the conversation and turns into the directory path when the model is ready
  - Honest start: Ready waits until the model can answer, including while the login preload is still running
  - Waiting shown: the Done line and /statistics say how long a request waited for a busy model
  - Bytes per token: how many bytes of prompt each token holds, in the Done line and /statistics
  - Readable Done line: dot separated
  - Short commands: /stats, /info and /config work, and so does any unique start of a command
  - Wrong path, right file: when the model asks for a file that is not there, ADA names the file it most likely meant instead of a bare "not found", and a read that is only off by its leading directories reads the right file and says so
  - Styled answers: headings, bold, lists, quotes and code blocks with colored keywords, text and comments, right in the terminal
  - Full diff on request: when a change is longer than what is shown, d shows all of it before you answer
  - Edit before applying: e opens the proposed file in your editor, and your version is what gets written
  - Known models only: /model lists the models you have and refuses a name Ollama does not know, and so does --model
  - Tidy sessions: the last 100 sessions are kept and older ones go to the Trash, set with sessions_keep
  - Faster session list: a small index means /sessions no longer opens every saved session
  - Clear requirements: ADA needs Python 3.10 or newer, says so plainly on older ones, and is tested on every version from 3.10 to 3.14
  - Real model check: every change is tried against a small real model before release
  - Sharper search: grep shows lines around each match, lists matching files or counts, filters by file type, and uses ripgrep when it is installed
  - Paging: long files and pages end with where to continue reading
  - More Git: show a commit, blame lines, compare against a branch or commit, list branches, and see a file's history with its changes
  - Command lines: one bash line with pipes and && runs after a single approval, and is checked word by word for refused programs
  - Kept shell settings: a working directory and variables set once stay for later commands
  - Background commands: long builds and servers run in the background, their output read or stopped with the job tool
  - Separate errors: a command's error output is shown apart from its normal output
  - Task list: the model keeps a visible plan for longer work
  - Questions: the model can ask you to choose when only you can decide
  - Helpers: a wide search can run in its own context and come back as a short report
  - Web, when turned on: the model can read public pages and search the web, asking each time
  - Images: a vision model of your choice describes screenshots and diagrams
  - Diagnostics: an installed language server reports errors and warnings in a file without running it
  - Code index: the model finds where a name is defined, every place it is used, and the outline of a file, and is pointed to it when it searches for a name
  - Repository map: a short summary of the most used files and their functions arrives with the first look at the project, so the model knows its way around
  - Ignore rules: '.gitignore' files are followed everywhere, with '!' to bring a file back and a leading '/' for the top directory only
  - Faster commands: the protected-file scan before each sandboxed command only looks again in directories that changed
  - Smarter method: the model explores, plans, edits, checks and reports in that order, and keeps its reasoning for the whole request
  - Checked changes: a change made without running a check gets a reminder, and ADA says so when it still went unchecked
  - Directory rules: an AGENTS.md or CLAUDE.md in a subdirectory applies as soon as the model works there
  - Exact context size: ADA counts the conversation from the size Ollama measured, so trimming starts at the right moment
  - Trimmed results remember: a tool result taken out of the context leaves a line with its file, lines, verdict and errors behind
  - Shorter paths: command and test output name files relative to your project
  - Your tools: commands can use what you installed in your home directory, such as Node from nvm, Rust and your own scripts, without seeing the rest of it
  - Your name: commands know who you are, so Git and other tools stop warning
  - Internet on request: a command can install dependencies from the internet, and ADA asks you every time
  - Real memory use: the panel shows the memory the model really holds, its share on the graphics card included, and draws its bar from that figure

  </details>

  <details>
  <summary>2026-11-29</summary>

  - Protected paths: ADA can read but never change its own settings, your shell startup files and other listed paths, even in a trusted home directory
  - Safer commands: emptying a file, moving files out of the workspace or discarding uncommitted Git changes is refused or always asks
  - Approved edits: the change you approve is exactly the change written, and it is refused if the file changed while you looked
  - Resource caps: each sandboxed command gets a memory and process cap, so one runaway build cannot freeze the machine
  - Hard links: reading a file with more than one hard link asks first, since it may point outside the workspace
  - No endless retries: something that failed three times is not tried again for the rest of the request
  - Your temperature: ADA's temperature setting wins over the model file, and the model file keeps its other sampling settings
  - Steadier tool use: a malformed or text-written tool call is caught and corrected instead of lost
  - Retries: a loading or briefly unreachable Ollama is tried again before a request fails
  - Unattended runs: a '-p' run stops and says what needs approval instead of running into its time limit
  - Longer work: answers may be 4096 tokens, a request may take 50 steps and ends with a report, and the context follows the model's own size
  - Project overview: the checks you configured are listed, so the model runs them after an edit
  - Clearer tools: each tool says when to use it and shows an example call
  - Sturdier edits: a file must be read before it is edited, tabs against spaces no longer break a match, and several changes go in one call
  - Whole-file rewrites: a file that was read can be replaced after you approve the diff
  - Full-word names: settings, options, commands and files are spelled out, so 'config.json' is now 'configuration.json' and older settings need the new names
  - Dated releases: each version is its release date, published on GitHub with a source archive and these notes
  - Git in the sandbox: Git commands work again inside the sandbox, with the repository settings still hidden
  - Tested live: benchmarks A to F were run on the real model, with the numbers in RESULTS.md

  </details>

  <details>
  <summary>2026-11-28</summary>

  - Chat: '--chat' talks to the model in the same interface as coding, only without tools, a workspace or instructions
  - Thinking: '--think' shows a thinking model's reasoning dimmed above its answer, and '--think false' turns it off
  - Spacing: a blank line now parts every prompt from its response, commands and directory switches included
  - Trash: ADA can no longer delete anything, a new trash tool moves files to the Trash and asks first
  - Approvals: answering 'always' is remembered in later sessions, in every directory or only the one it was given in
  - Options: every setting has its own option for one run, and '--save' keeps it
  - Settings: 'config.json' and 'permissions.json' explain every setting with its default and accepted values
  - Manual: 'man ada' opens a manual page with every option, command and file, installed and removed with ADA
  - Memory: ADA remembers your rules between sessions, offers to save new ones when you correct it, and reads the ones a request touches
  - Project instructions: ADA reads a project's 'AGENTS.md' when it first works in it, so each project's own rules apply

  </details>

  <details>
  <summary>2026-11-27</summary>

  - ADA 0.2: a rewrite as a small Python package that only needs Python itself
  - Tools: project, list, glob, grep, read, edit, write, git, shell and verify, each with clear limits on what they return
  - Safety: every action is allowed, asked about or refused by rules you can change, and commands run in a sandbox without network
  - Context: long sessions shrink older tool results first, then older turns, so the current task always fits
  - Sessions: saved per project directory and resumable
  - Installer: keeps your settings, backs up the previous version, and shows every step first with '--dry-run'
  - Uninstall: '--uninstall' moves the program to the Trash and keeps your settings, '--purge' takes those too
  - Trusted directories: starting in a new directory asks to add it to your trusted directories list, and a yes keeps it there for good
  - Directories: '/cd' or a plain 'cd' switches directory and starts a new session, without asking the model
  - Completion: Tab completes slash commands, and '/' then Tab lists them all
  - Messages: one marker per kind, like frobulator's, and one wording pattern throughout
  - Prompt: '[  >  ]' in place of 'ada>', with a blank line under the session line
  - Logo: the panel's critter on the open hexagon, like the other projects' logos
  - Session line: the session sits at the right edge, joined by a rule like the header's, and the path shortens first in a narrow window
  - Answers: indented under the message text, and long lines wrap at word boundaries with the same indent
  - Times: written in full seconds, and the loading countdown ends with '...'
  - Resizing: the trusted directory question comes back whole after the window is resized
  - Preload: a 30 second countdown at start loads the model and reads the instructions, so the first request is fast
  - Preload at login: a service loads the model for your last directory as soon as you log in
  - Flags: every option has a short and a long form
  - Checks: the built-in checks only run after something was changed
  - Statistics: cached tokens are estimated, so the figures show what was really processed

  </details>
