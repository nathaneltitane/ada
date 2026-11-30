import json, os, shutil, subprocess, tempfile, unittest, hashlib

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
FROBULATOR = os.path.expanduser("~/.local/bin/frobulator")

def installer_run(home, *arguments):

	# use to run the installer

	# the trash stays inside the test home

	env = {**os.environ, "ADA_INSTALL_HOME": home, "HOME": home, "XDG_DATA_HOME": os.path.join(home, ".local/share"), "GIO_USE_VFS": "local"}
	env.pop("DBUS_SESSION_BUS_ADDRESS", None)
	return subprocess.run(["bash", os.path.join(ROOT, "install.sh"), *arguments], capture_output=True, text=True, env=env)

def home_make(home):

	# use to prepare a test home

	os.makedirs(os.path.join(home, ".local/bin"))

	# local frobulator avoids a download

	if os.path.exists(FROBULATOR):
		shutil.copy2(FROBULATOR, os.path.join(home, ".local/bin/frobulator"))

class InstallTests(unittest.TestCase):
	def test_fresh_install_upgrade_and_preservation(self):

		# use to check fresh install upgrade and preservation

		with tempfile.TemporaryDirectory() as home:
			home_make(home)
			open(os.path.join(home, ".bashrc"), "w").write("ada() { echo mine; }\n")
			hash_bashrc = hashlib.sha1(open(os.path.join(home, ".bashrc"), "rb").read()).hexdigest()
			open(os.path.join(home, ".local/bin/ada"), "w").write("#!/usr/bin/env python3\nprint('old 0.1')\n")
			os.makedirs(os.path.join(home, ".local/share/ada/lib/ada_agent"))
			json.dump({"messages": [{"role": "user", "content": "legacy"}]}, open(os.path.join(home, ".local/share/ada/session.json"), "w"))
			result = installer_run(home, "--dry-run")
			self.assertEqual(result.returncode, 0, result.stderr)

			# dry run changed nothing

			self.assertIn("old 0.1", open(os.path.join(home, ".local/bin/ada")).read())
			result = installer_run(home)
			self.assertEqual(result.returncode, 0, result.stderr)
			path_ada = os.path.join(home, ".local/bin/ada")
			self.assertTrue(os.access(path_ada, os.X_OK))
			backups = os.listdir(os.path.join(home, ".local/share/ada/backup"))
			self.assertEqual(len(backups), 1)
			self.assertIn("old 0.1", open(os.path.join(home, ".local/share/ada/backup", backups[0], "ada")).read())

			# library folder of older versions moved aside

			self.assertTrue(os.path.isdir(os.path.join(home, ".local/share/ada/backup", backups[0], "lib", "ada_agent")))
			self.assertFalse(os.path.exists(os.path.join(home, ".local/share/ada/lib")))
			self.assertTrue(os.path.isdir(os.path.join(home, ".local/share/ada/library/ada_agent")))
			out = subprocess.run([path_ada, "--version"], capture_output=True, text=True, env={**os.environ, "HOME": home})
			self.assertEqual(out.stdout.strip(), "ada 0.2.1", out.stderr)
			for name in ("configuration.json", "system.md", "permissions.json", "ignore", "memory/MEMORY.md"):
				self.assertTrue(os.path.exists(os.path.join(home, ".config/ada", name)), name)
			sessions = os.listdir(os.path.join(home, ".local/share/ada/sessions"))
			self.assertTrue(any(session.startswith("legacy-") for session in sessions), result.stdout)
			self.assertTrue(os.path.exists(os.path.join(home, ".local/share/ada/session.json")))
			self.assertEqual(oct(os.stat(os.path.join(home, ".local/share/ada/sessions")).st_mode & 0o777), "0o700")
			self.assertEqual(hashlib.sha1(open(os.path.join(home, ".bashrc"), "rb").read()).hexdigest(), hash_bashrc)

			# warm-up service enabled at login

			path_link = os.path.join(home, ".config/systemd/user/default.target.wants/ada-warm-up.service")
			self.assertEqual(os.readlink(path_link), "../ada-warm-up.service")
			self.assertIn("ada --warm-up", open(path_link).read())

			# manual page installed

			self.assertIn(".TH ADA 1", open(os.path.join(home, ".local/share/man/man1/ada.1")).read())

			# user customization survives a re-install

			configuration = os.path.join(home, ".config/ada/configuration.json")
			open(configuration, "w").write('{"model": "custom:1"}')
			file_index = os.path.join(home, ".config/ada/memory/MEMORY.md")
			open(file_index, "w").write("- [mine](mine.md): kept\n")
			result = installer_run(home)
			self.assertEqual(open(file_index).read(), "- [mine](mine.md): kept\n")
			self.assertFalse(os.path.exists(file_index + ".default"))
			self.assertEqual(open(configuration).read(), '{"model": "custom:1"}')
			self.assertTrue(os.path.exists(configuration + ".default"))
			self.assertIn("Kept your configuration.json", result.stdout)
			self.assertIn("Session already migrated", result.stdout)
			self.assertEqual(len(os.listdir(os.path.join(home, ".local/share/ada/sessions"))), len(sessions))

	@unittest.skipUnless(shutil.which("gio"), "needs gio to move files to the trash")
	def test_uninstall_and_purge_use_the_trash(self):

		# use to check uninstall and purge

		with tempfile.TemporaryDirectory() as home:
			home_make(home)
			path_ada = os.path.join(home, ".local/bin/ada")
			directory_library = os.path.join(home, ".local/share/ada/library")
			directory_configuration = os.path.join(home, ".config/ada")
			directory_share = os.path.join(home, ".local/share/ada")
			directory_trash = os.path.join(home, ".local/share/Trash/files")
			self.assertEqual(installer_run(home).returncode, 0)

			# purge alone is refused

			result = installer_run(home, "--purge")
			self.assertEqual(result.returncode, 1)
			self.assertIn("needs '--uninstall'", result.stdout)
			self.assertTrue(os.path.exists(path_ada))

			# dry run changes nothing

			result = installer_run(home, "--uninstall", "--dry-run")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn("Would run", result.stdout)
			self.assertTrue(os.path.exists(path_ada))
			self.assertTrue(os.path.isdir(directory_library))

			# uninstall keeps settings and sessions

			result = installer_run(home, "--uninstall")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertFalse(os.path.exists(path_ada))
			self.assertFalse(os.path.exists(directory_library))
			self.assertFalse(os.path.lexists(os.path.join(home, ".config/systemd/user/default.target.wants/ada-warm-up.service")))
			self.assertFalse(os.path.exists(os.path.join(home, ".config/systemd/user/ada-warm-up.service")))
			self.assertTrue(os.path.exists(os.path.join(directory_configuration, "configuration.json")))
			self.assertTrue(os.path.isdir(os.path.join(directory_share, "sessions")))
			self.assertIn("ada", os.listdir(directory_trash))
			self.assertIn("library", os.listdir(directory_trash))
			self.assertIn("ada.1", os.listdir(directory_trash))
			self.assertFalse(os.path.exists(os.path.join(home, ".local/share/man/man1/ada.1")))
			self.assertIn("Kept your settings and sessions", result.stdout)

			# purge moves the rest to the trash

			result = installer_run(home, "--uninstall", "--purge")
			self.assertEqual(result.returncode, 0, result.stdout)
			self.assertIn("Not installed", result.stdout)
			self.assertFalse(os.path.exists(directory_configuration))
			self.assertFalse(os.path.exists(directory_share))
			self.assertIn("Purged settings and sessions", result.stdout)
			self.assertEqual(len(os.listdir(directory_trash)), 7, os.listdir(directory_trash))

if __name__ == "__main__":
	unittest.main()
