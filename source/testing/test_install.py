import os, re, shutil, subprocess, tempfile, unittest, hashlib

from helpers import *  # noqa: F401,F403
from ada_agent import __version__

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
FILE_FROBULATOR = os.path.expanduser("~/.local/bin/frobulator")

def file_read(path, mode="r"):

	# use to read a whole file

	with open(path, mode) as handle:
		return handle.read()

def file_write(path, content):

	# use to write a whole file

	with open(path, "w") as handle:
		handle.write(content)

def installer_run(directory_home, *arguments):

	# use to run the installer

	# keep the trash inside the test home

	environment_install = {**os.environ, "ADA_INSTALL_HOME": directory_home, "HOME": directory_home, "XDG_DATA_HOME": os.path.join(directory_home, ".local/share"), "GIO_USE_VFS": "local"}
	environment_install.pop("DBUS_SESSION_BUS_ADDRESS", None)

	# test home commands first

	environment_install["PATH"] = os.pathsep.join([os.path.join(directory_home, ".local/bin"), *path_without_ollama()])
	return subprocess.run(["bash", os.path.join(ROOT, "install"), *arguments], capture_output=True, text=True, env=environment_install)

def path_without_ollama():

	# use to drop directories holding ollama

	return [directory for directory in os.environ.get("PATH", "").split(os.pathsep) if directory and not os.path.exists(os.path.join(directory, "ollama"))]

def home_make(directory_home, ollama=True):

	# use to prepare a test home

	os.makedirs(os.path.join(directory_home, ".local/bin"))

	# stand-in ollama command

	if ollama:
		path_ollama = os.path.join(directory_home, ".local/bin/ollama")
		file_write(path_ollama, "#!/bin/sh\nexit 0\n")
		os.chmod(path_ollama, 0o755)

	# local frobulator avoids a download

	if os.path.exists(FILE_FROBULATOR):
		shutil.copy2(FILE_FROBULATOR, os.path.join(directory_home, ".local/bin/frobulator"))

class InstallTests(unittest.TestCase):
	def test_fresh_install_upgrade_and_preservation(self):

		# use to check fresh install upgrade and preservation

		with tempfile.TemporaryDirectory() as directory_home:
			home_make(directory_home)
			file_write(os.path.join(directory_home, ".bashrc"), "ada() { echo mine; }\n")
			hash_bashrc = hashlib.sha1(file_read(os.path.join(directory_home, ".bashrc"), "rb")).hexdigest()
			file_write(os.path.join(directory_home, ".local/bin/ada"), "#!/usr/bin/env python3\nprint('previous')\n")
			result = installer_run(directory_home, "--dry-run")
			self.assertEqual(result.returncode, 0, result.stderr)

			# dry run changed nothing

			self.assertIn("previous", file_read(os.path.join(directory_home, ".local/bin/ada")))
			result = installer_run(directory_home)
			self.assertEqual(result.returncode, 0, result.stderr)
			path_ada = os.path.join(directory_home, ".local/bin/ada")
			self.assertTrue(os.access(path_ada, os.X_OK))
			backups = os.listdir(os.path.join(directory_home, ".local/share/ada/backup"))
			self.assertEqual(len(backups), 1)
			self.assertIn("previous", file_read(os.path.join(directory_home, ".local/share/ada/backup", backups[0], "ada")))
			self.assertTrue(os.path.isdir(os.path.join(directory_home, ".local/share/ada/library/ada_agent")))
			result_version = subprocess.run([path_ada, "--version"], capture_output=True, text=True, env={**os.environ, "HOME": directory_home})
			self.assertEqual(result_version.stdout.strip(), f"ada {__version__}", result_version.stderr)
			for name_file in ("configuration.json", "system.md", "permissions.json", "ignore", "memory/MEMORY.md"):
				self.assertTrue(os.path.exists(os.path.join(directory_home, ".config/ada", name_file)), name_file)
			self.assertEqual(oct(os.stat(os.path.join(directory_home, ".local/share/ada/sessions")).st_mode & 0o777), "0o700")
			self.assertEqual(hashlib.sha1(file_read(os.path.join(directory_home, ".bashrc"), "rb")).hexdigest(), hash_bashrc)

			# preload service enabled at login

			path_link = os.path.join(directory_home, ".config/systemd/user/default.target.wants/ada-preload.service")
			self.assertEqual(os.readlink(path_link), "../ada-preload.service")
			self.assertIn("ada --preload", file_read(path_link))

			# another home never starts the real user service

			self.assertIn("Preload starts at next login", result.stdout + result.stderr)

			# manual page installed

			self.assertIn(".TH ADA 1", file_read(os.path.join(directory_home, ".local/share/man/man1/ada.1")))

			# user customization survives a re-install

			configuration = os.path.join(directory_home, ".config/ada/configuration.json")
			file_write(configuration, '{"model": "custom:1"}')
			file_index = os.path.join(directory_home, ".config/ada/memory/MEMORY.md")
			file_write(file_index, "- [mine](mine.md): kept\n")
			result = installer_run(directory_home)
			self.assertEqual(file_read(file_index), "- [mine](mine.md): kept\n")
			self.assertFalse(os.path.exists(file_index + ".default"))
			self.assertEqual(file_read(configuration), '{"model": "custom:1"}')
			self.assertTrue(os.path.exists(configuration + ".default"))
			self.assertIn("Kept your configuration.json", result.stdout)

	@unittest.skipUnless(shutil.which("gio"), "needs gio to move files to the trash")
	def test_uninstall_and_purge_use_the_trash(self):

		# use to check uninstall and purge

		with tempfile.TemporaryDirectory() as directory_home:
			home_make(directory_home)
			path_ada = os.path.join(directory_home, ".local/bin/ada")
			directory_library = os.path.join(directory_home, ".local/share/ada/library")
			directory_configuration = os.path.join(directory_home, ".config/ada")
			directory_share = os.path.join(directory_home, ".local/share/ada")
			directory_trash = os.path.join(directory_home, ".local/share/Trash/files")
			self.assertEqual(installer_run(directory_home).returncode, 0)

			# purge alone is refused

			result = installer_run(directory_home, "--purge")
			self.assertEqual(result.returncode, 1)
			self.assertIn("needs '--uninstall'", result.stdout)
			self.assertTrue(os.path.exists(path_ada))

			# dry run changes nothing

			result = installer_run(directory_home, "--uninstall", "--dry-run")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn("Would run", result.stdout)
			self.assertTrue(os.path.exists(path_ada))
			self.assertTrue(os.path.isdir(directory_library))

			# uninstall keeps settings and sessions

			result = installer_run(directory_home, "--uninstall")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertFalse(os.path.exists(path_ada))
			self.assertFalse(os.path.exists(directory_library))
			self.assertFalse(os.path.lexists(os.path.join(directory_home, ".config/systemd/user/default.target.wants/ada-preload.service")))
			self.assertFalse(os.path.exists(os.path.join(directory_home, ".config/systemd/user/ada-preload.service")))
			self.assertTrue(os.path.exists(os.path.join(directory_configuration, "configuration.json")))
			self.assertTrue(os.path.isdir(os.path.join(directory_share, "sessions")))
			self.assertIn("ada", os.listdir(directory_trash))
			self.assertIn("library", os.listdir(directory_trash))
			self.assertIn("ada.1", os.listdir(directory_trash))
			self.assertFalse(os.path.exists(os.path.join(directory_home, ".local/share/man/man1/ada.1")))
			self.assertIn("Kept your settings and sessions", result.stdout)

			# purge moves the rest to the trash

			result = installer_run(directory_home, "--uninstall", "--purge")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn("Not installed", result.stdout)
			self.assertFalse(os.path.exists(directory_configuration))
			self.assertFalse(os.path.exists(directory_share))
			self.assertIn("Purged settings and sessions", result.stdout)
			self.assertEqual(len(os.listdir(directory_trash)), 7, os.listdir(directory_trash))

	def test_ollama_is_required(self):

		# use to check the missing ollama refusal

		with tempfile.TemporaryDirectory() as directory_home:
			home_make(directory_home, ollama=False)
			result = installer_run(directory_home)
			self.assertEqual(result.returncode, 1, result.stdout)
			self.assertIn("run again with --server ollama", result.stdout)
			self.assertFalse(os.path.exists(os.path.join(directory_home, ".local/bin/ada")))

			# preview of a pending install passes

			result = installer_run(directory_home, "--dry-run", "--server", "ollama", "--model")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn("Would install Ollama", result.stdout)
			self.assertIn("Would download when missing", result.stdout)

	def test_vision_names_the_build(self):

		# use to check the build name with and without vision

		with tempfile.TemporaryDirectory() as directory_home:
			home_make(directory_home)
			result = installer_run(directory_home, "--dry-run", "--model")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn("[ ada ", result.stdout)
			self.assertIn("vision off", result.stdout)
			result = installer_run(directory_home, "--dry-run", "--model", "--vision")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn("[ ada-vision ", result.stdout)
			self.assertIn("vision on", result.stdout)
			result = installer_run(directory_home, "--help")
			self.assertIn("-i, --vision", result.stdout)

	def test_help_names_the_default_model(self):

		# use to check help and source agree

		text_settings = file_read(os.path.join(ROOT, "source", "ada_agent", "ollama.py"))
		name_model = re.search(r'^MODEL_BASE = "([^"]+)"', text_settings, re.MULTILINE).group(1)
		with tempfile.TemporaryDirectory() as directory_home:
			home_make(directory_home)
			result = installer_run(directory_home, "--help")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn(f"[ Default - {name_model} ]", result.stdout)
			self.assertIn("--server", result.stdout)
			self.assertIn("[ Default - ollama ]", result.stdout)

		# bootstrap help names the same default

		text_bootstrap = file_read(os.path.join(ROOT, "ada-install"))
		self.assertIn(f'name_model_default="{name_model}"', text_bootstrap)

if __name__ == "__main__":
	unittest.main()
