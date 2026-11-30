import json, os, shutil, subprocess, tempfile, unittest, hashlib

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
	return subprocess.run(["bash", os.path.join(ROOT, "install.sh"), *arguments], capture_output=True, text=True, env=environment_install)

def home_make(directory_home):

	# use to prepare a test home

	os.makedirs(os.path.join(directory_home, ".local/bin"))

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
			file_write(os.path.join(directory_home, ".local/bin/ada"), "#!/usr/bin/env python3\nprint('old 0.1')\n")
			os.makedirs(os.path.join(directory_home, ".local/share/ada/lib/ada_agent"))
			with open(os.path.join(directory_home, ".local/share/ada/session.json"), "w") as handle:
				json.dump({"messages": [{"role": "user", "content": "legacy"}]}, handle)
			result = installer_run(directory_home, "--dry-run")
			self.assertEqual(result.returncode, 0, result.stderr)

			# dry run changed nothing

			self.assertIn("old 0.1", file_read(os.path.join(directory_home, ".local/bin/ada")))
			result = installer_run(directory_home)
			self.assertEqual(result.returncode, 0, result.stderr)
			path_ada = os.path.join(directory_home, ".local/bin/ada")
			self.assertTrue(os.access(path_ada, os.X_OK))
			backups = os.listdir(os.path.join(directory_home, ".local/share/ada/backup"))
			self.assertEqual(len(backups), 1)
			self.assertIn("old 0.1", file_read(os.path.join(directory_home, ".local/share/ada/backup", backups[0], "ada")))

			# library folder of older versions moved aside

			self.assertTrue(os.path.isdir(os.path.join(directory_home, ".local/share/ada/backup", backups[0], "lib", "ada_agent")))
			self.assertFalse(os.path.exists(os.path.join(directory_home, ".local/share/ada/lib")))
			self.assertTrue(os.path.isdir(os.path.join(directory_home, ".local/share/ada/library/ada_agent")))
			result_version = subprocess.run([path_ada, "--version"], capture_output=True, text=True, env={**os.environ, "HOME": directory_home})
			self.assertEqual(result_version.stdout.strip(), f"ada {__version__}", result_version.stderr)
			for name_file in ("configuration.json", "system.md", "permissions.json", "ignore", "memory/MEMORY.md"):
				self.assertTrue(os.path.exists(os.path.join(directory_home, ".config/ada", name_file)), name_file)
			names_session = os.listdir(os.path.join(directory_home, ".local/share/ada/sessions"))
			self.assertTrue(any(name_session.startswith("legacy-") for name_session in names_session), result.stdout)
			self.assertTrue(os.path.exists(os.path.join(directory_home, ".local/share/ada/session.json")))
			self.assertEqual(oct(os.stat(os.path.join(directory_home, ".local/share/ada/sessions")).st_mode & 0o777), "0o700")
			self.assertEqual(hashlib.sha1(file_read(os.path.join(directory_home, ".bashrc"), "rb")).hexdigest(), hash_bashrc)

			# warm-up service enabled at login

			path_link = os.path.join(directory_home, ".config/systemd/user/default.target.wants/ada-warm-up.service")
			self.assertEqual(os.readlink(path_link), "../ada-warm-up.service")
			self.assertIn("ada --warm-up", file_read(path_link))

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
			self.assertIn("Session already migrated", result.stdout)
			self.assertEqual(len(os.listdir(os.path.join(directory_home, ".local/share/ada/sessions"))), len(names_session))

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
			self.assertFalse(os.path.lexists(os.path.join(directory_home, ".config/systemd/user/default.target.wants/ada-warm-up.service")))
			self.assertFalse(os.path.exists(os.path.join(directory_home, ".config/systemd/user/ada-warm-up.service")))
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

if __name__ == "__main__":
	unittest.main()
