<p align="center"><img src="https://raw.githubusercontent.com/nathaneltitane/ada/main/resources/logo/logo-github.svg" alt="ADA"><br><b>Local Autonomous Development Agent</b><br>YOUR CODE, YOUR MACHINE.</p>

---

[![Donate](https://img.shields.io/badge/Paypal-2f343f.svg?style=for-the-badge&logo=paypal&label=Donate)](https://www.paypal.com/donate?hosted_button_id=ZW3CDCANHJCWJ)<br>
Show your appreciation with a PayPal donation!

---

[![Star](https://img.shields.io/github/stars/nathaneltitane/ada.svg?style=for-the-badge&logo=github&label=Star&color=2f343f)](https://github.com/nathaneltitane/ada)<br>
Useful? Star the repository - it helps others find it.

---

### Welcome to [ADA](https://github.com/nathaneltitane/ada)

ADA is an autonomous coding agent for the terminal that runs on a local [Ollama](https://ollama.com) model, so your code never leaves your machine.
It plans the work, then searches, edits, runs and checks your project on its own in a sandbox, and asks before anything risky - news in 'NOTICE.md'.

---

### TL:DR

**Install ↴**

Download the [latest release](https://github.com/nathaneltitane/ada/releases/latest) and unpack it, or get the repository, then run the installer, it never touches your settings - releases are listed in [RELEASES.md](RELEASES.md):

```
git clone https://github.com/nathaneltitane/ada.git
```

```
bash ada/install.sh
```

**Use ↴**

Start it inside the project directory you want to work on:

```
ada
```

**Learn ↴**

Type `/help` once it runs, open the manual with `man ada`, or read the [usage reference](resources/documentation/USAGE.md).

---

### What's New:

**It plans ahead ↴**

For longer jobs ADA writes a short task list and ticks items off as it goes, so you can see where it stands.

**It asks when it should ↴**

When only you can decide, ADA stops and asks, with numbered answers to pick from, instead of guessing.

**Helpers for big searches ↴**

A wide search can go to a helper that works in its own space and comes back with a short report, so the main conversation stays clear.

**Long jobs in the background ↴**

Builds, servers and test runs can keep going in the background while ADA carries on, and it checks on them when it needs to.

**Command lines that make sense ↴**

ADA can run a whole command line with pipes in one go, after one question. A folder or setting it picks stays put for the next command, and errors show apart from the normal output.

**Sharper search ↴**

Searches show the lines around each match, can list just the files or count matches, and get faster when ripgrep is installed.

**Knows its way around your code ↴**

ADA keeps an index of your project, so it can jump to where something is defined, find every place it is used and start each session with a short map of the files that matter most.

**More from Git ↴**

ADA can look at a past commit, see who changed a line, compare against another branch and read a file's history with its changes.

**Finds mistakes without running code ↴**

When a language server is installed, ADA asks it for errors and warnings in a file before it reports back.

**Reads pictures ↴**

Point ADA at a vision model and it can describe screenshots and diagrams in your project.

**Reads the web, when you allow it ↴**

Turn on `web` and ADA can search and read public pages, asking you each time. It stays off until you do.

**It remembers your rules ↴**

Tell ADA how you like things done once, and it keeps that rule for every later session. Type `/memory` to see them.

**Nothing gets deleted ↴**

ADA can never erase files. When something has to go, it moves it to the Trash and asks you first, so you can always get it back.

---

### Note:

ADA needs Python 3.9 or newer, Git and Ollama. Commands it runs for you go through [Bubblewrap](https://github.com/containers/bubblewrap), without it ADA still reads and edits but refuses to run commands.

---

### Credits:

ADA is written in [Python](https://www.python.org) and talks to [Ollama](https://ollama.com), with commands sandboxed by [Bubblewrap](https://github.com/containers/bubblewrap).

ADA is related to [Terminal](https://github.com/nathaneltitane/terminal), shell scripts, templates, dotfiles and utilities, where the `ada` shell function opens it for chatting and `ada --code` for coding, and [Frobulator](https://github.com/nathaneltitane/frobulator), the shell scripting library its installer uses.

---

### License:

ADA is free software released under the GNU General Public License version 3 - see 'LICENSE.md'.

Linux is a registered trademark of Linus Torvalds, who does not sponsor, authorize or endorse this project.

---

### Reports:

[Submit bug report or feature request](https://github.com/nathaneltitane/ada/issues)

---

### Projects:

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/dextop?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=DEXTOP)](https://github.com/nathaneltitane/dextop)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/frobulator?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=FROBULATOR)](https://github.com/nathaneltitane/frobulator)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/l2cu?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=L²CU)](https://github.com/nathaneltitane/l2cu)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/terminal?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=TERMINAL)](https://github.com/nathaneltitane/terminal)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/mechablocks?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=MECHA%20//%20BLOCKS)](https://github.com/nathaneltitane/mechablocks)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/studworx?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=STUDWORX)](https://github.com/nathaneltitane/studworx)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/nathaneltitane?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=NATHANEL%20%2b%20TITANE)](https://github.com/nathaneltitane/nathaneltitane)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/pewpewprints?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=PEW%21%20PEW%21%20PRINTS)](https://github.com/nathaneltitane/pewpewprints)

---

[![Donate](https://img.shields.io/badge/Paypal-2f343f.svg?style=for-the-badge&logo=paypal&label=Donate)](https://www.paypal.com/donate?hosted_button_id=ZW3CDCANHJCWJ)<br>
Show your appreciation with a PayPal donation!

---

[![Star](https://img.shields.io/github/stars/nathaneltitane/ada.svg?style=for-the-badge&logo=github&label=Star&color=2f343f)](https://github.com/nathaneltitane/ada)<br>
Useful? Star the repository - it helps others find it.
