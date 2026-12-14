### RELEASES

ADA publishes a release on GitHub, built and published by `.github/workflows/tests.yml` on every push to `main`.

- The `release` job runs once the `unittest` and `smoke` jobs pass; `unittest` runs `tools/ada-release --test`, which fails on any failed test, a failed offline benchmark or a run where no test ran.
- The version is the release date, read from `__version__` in `source/ada_agent/__init__.py`, moved by hand with `tools/ada-version --date` and bumped by the same script as the pre-push hook.
- The bump moves the date in `source/ada_agent/__init__.py`, the `ada.1` manual page header and a new open notice in `NOTICE.md`.
- Before anything else the hook runs `tools/ada-release --check` on the pushed commit: the push is refused unless `tools/ada-release --test` recorded a pass for that exact tree (tracked and untracked files, ignored ones left out) and the `## Open` section of `TASKS.md` lists nothing. The record lives in `.git/ada-release/`, outside the candidate.
- On a push of `main` with code changed since the released date, the hook moves the version to today, uses the notice already written for today or writes one from the changes, then commits and pushes the bump instead. That push skips the hook; the bump changes only the version and the notice, and CI tests the bumped commit before the release job.
- The release notes are that version's notice in `NOTICE.md`.
- One release carries the latest `main`: each push replaces the release and its tag at the pushed commit, and earlier date versions are removed with their tags.
- Package: `ada-<version>.tar.gz`, the repository at that commit; unpack it and run `install`.
- Enable the hook in a clone with `ln -s ../../tools/ada-version .git/hooks/pre-push`.
