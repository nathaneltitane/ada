# Directories

What the installer creates and what removes it. Everything removed goes to the Trash through `gio trash`.

```text
/                                               created by          trashed by
├── home/<user>/
│   ├── .local/
│   │   ├── bin/
│   │   │   ├── frobulator                      install             kept
│   │   │   ├── ada                             install             --uninstall
│   │   │   └── ada-install                     install (online)    --uninstall
│   │   └── share/
│   │       ├── ada/
│   │       │   ├── library/                    install             --uninstall
│   │       │   ├── modelfile-ada[-vision]      --model [--vision]  --uninstall --purge
│   │       │   ├── backup/                     install (reinstall) --uninstall --purge
│   │       │   └── sessions/ logs/ cache/      runtime             --uninstall --purge
│   │       └── man/man1/ada.1                  install             --uninstall
│   └── .config/
│       ├── ada/                                install (missing)   --uninstall --purge
│       └── systemd/user/ada-preload.service    install             --uninstall
├── <project>/.ada/                             user-made           kept
├── <ollama models directory>/                  --model [--vision]  kept
└── <system>/                                   --server, as root   kept
```

| Label       | Meaning                                                                                 |
| ----------- | --------------------------------------------------------------------------------------- |
| install     | a plain run, no option                                                                  |
| (online)    | installed with `ada-install`                                                            |
| (reinstall) | an older install was present                                                            |
| (missing)   | only files you don't have yet; a changed default lands beside yours as `<name>.default` |
| runtime     | created by ADA while it runs                                                            |
| user-made   | created by you, read by ADA                                                             |
| as root     | Ollama and the requirements: Git, curl, Python, Bubblewrap                              |

`--dry-run` shows the steps and creates nothing.
