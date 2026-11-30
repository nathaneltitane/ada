### RELEASES

ADA publishes a release on GitHub, built and published by `.github/workflows/tests.yml` on every push to `main`.

- The `release` job runs once the `unittest` job passes.
- The version is the release date, read from `__version__` in `source/ada_agent/__init__.py`, moved by hand with `tools/ada-version --date` and bumped by the same script as the pre-push hook.
- The bump moves the date in `source/ada_agent/__init__.py`, the `ada.1` manual page header, a new open notice in `NOTICE.md` and a new section in `CHANGELOG.md`.
- On a push of `main` with code changed since the released date, the hook moves the version to today, uses the notice already written for today or writes one from the changes, then commits and pushes the bump instead.
- The release notes are that version's notice in `NOTICE.md`; `CHANGELOG.md` keeps the detailed record under the same date.
- One release carries the latest `main`: each push replaces the release and its tag at the pushed commit, and earlier date versions are removed with their tags.
- Package: `ada-<version>.tar.gz`, the repository at that commit; unpack it and run `install.sh`.
- Enable the hook in a clone with `ln -s ../../tools/ada-version .git/hooks/pre-push`.
