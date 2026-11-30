# project discovery and summary

from __future__ import annotations

import hashlib
import json
import os
import re
import time

from .filesystem import Workspace, binary_check

try:
	# python 3.11 and newer

	import tomllib
except ImportError:  # pragma: no cover
	tomllib = None

MANIFEST_NAMES = {
	"CMakeLists.txt": "cmake", "meson.build": "meson", "Makefile": "make", "makefile": "make", "GNUmakefile": "make",
	"Cargo.toml": "cargo", "pyproject.toml": "python", "setup.py": "python", "setup.cfg": "python",
	"package.json": "node", "go.mod": "go", "pom.xml": "maven", "build.gradle": "gradle",
	"build.gradle.kts": "gradle", "settings.gradle": "gradle", "configure.ac": "autotools",
	"Package.swift": "swift", "composer.json": "composer", "Gemfile": "bundler", "mix.exs": "mix",
}
MANIFEST_SUFFIXES = {".pro": "qmake", ".sln": "dotnet", ".csproj": "dotnet", ".vcxproj": "msbuild", ".pri": None}

EXT_LANG = {
	".c": "C", ".cc": "C++", ".cpp": "C++", ".cxx": "C++", ".h": "hdr", ".hh": "hdr", ".hpp": "hdr", ".hxx": "hdr",
	".py": "Python", ".rs": "Rust", ".go": "Go", ".java": "Java", ".kt": "Kotlin", ".cs": "C#",
	".js": "JavaScript", ".mjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
	".rb": "Ruby", ".php": "PHP", ".swift": "Swift", ".lua": "Lua", ".zig": "Zig",
}
MAIN_PATTERNS = {
	"C": r"^\s*(?:int|void)\s+(?:w?main|WinMain)\s*\(", "C++": r"^\s*(?:int|void)\s+(?:w?main|WinMain)\s*\(",
	"Rust": r"^\s*(?:pub\s+)?fn\s+main\s*\(", "Go": r"^func\s+main\s*\(\s*\)",
	"Java": r"public\s+static\s+void\s+main\s*\(", "Kotlin": r"^\s*fun\s+main\s*\(",
	"C#": r"static\s+(?:async\s+)?(?:void|int|Task(?:<int>)?)\s+Main\s*\(",
	"Python": r"""if\s+__name__\s*==\s*['"]__main__['"]""",
	"Swift": r"@main|^\s*func\s+main\s*\(", "Zig": r"pub\s+fn\s+main\s*\(",
}
ROLE_TOKENS = {
	"test": {"test", "tests", "testing", "unittest", "unittests", "spec", "specs", "e2e", "benchmarks", "benchmark", "fuzz"},
	"website": {"website", "www", "web", "site", "docs", "doc", "documentation", "public", "static", "html"},
	"integration": {"blender", "addon", "addons", "plugin", "plugins", "bindings", "binding", "wrapper", "wrappers", "scripts", "contrib"},
	"vendored": {"vendor", "vendored", "third_party", "thirdparty", "3rdparty", "extern", "external", "deps", "submodules", "node_modules"},
	"example": {"example", "examples", "sample", "samples", "demo", "demos", "tutorial", "tutorials"},
	"generated": {"build", "builds", "dist", "out", "target", "debug", "release", "generated", "gen", "cmake-build-debug"},
}
ROLE_PENALTY = {"test": 50, "vendored": 50, "generated": 40, "website": 40, "integration": 30, "example": 30}
SKIP_LANG_ROLES = {"vendored", "generated"}
CACHE_VERSION = 3

def path_classify(path_relative: str) -> str:

	# use to classify a path by role

	parts = [re.sub(r"[-\s]", "_", part.lower()) for part in path_relative.split("/")[:-1]]
	name = os.path.splitext(os.path.basename(path_relative).lower())[0]
	for role, tokens in ROLE_TOKENS.items():
		if any(part in tokens for part in parts):
			return role
		if role == "test" and (name.startswith("test_") or name.endswith("_test") or name.endswith("tests")):
			return "test"
	return "source"

def _file_read(workspace: Workspace, path_relative: str, limit: int = 200_000) -> str:

	# use to read a small text file

	try:
		with open(os.path.join(workspace.root, path_relative), "rb") as handle:
			return handle.read(limit).decode("utf-8", "replace")
	except OSError:
		return ""

# -- qmake ------------------------------------------------------------------

def qmake_parse(workspace: Workspace, path_relative: str, depth: int = 0) -> dict:

	# use to read qmake targets

	base = os.path.dirname(path_relative)
	text = _file_read(workspace, path_relative).replace("\\\r\n", " ").replace("\\\n", " ")
	information = {"template": "app", "target": None, "sources": [], "subdirs": [], "config": []}
	for raw in text.splitlines():
		line = raw.split("#", 1)[0].strip()
		match = re.match(r"^([A-Za-z_][\w.]*)\s*([+*-]?=|~=)\s*(.*)$", line)
		if match:
			variable, value = match.group(1), match.group(3).split()
			if variable == "TEMPLATE" and value:
				information["template"] = value[0].strip('"')
			elif variable == "TARGET" and value:
				information["target"] = value[0].strip('"')
			elif variable == "SOURCES":
				information["sources"] += [_qt_path_resolve(base, field_value) for field_value in value]
			elif variable == "SUBDIRS":
				information["subdirs"] += [_qt_path_resolve(base, field_value) for field_value in value]
			elif variable == "CONFIG":
				information["config"] += value
			elif variable.endswith(".subdir") and value:
				information["subdirs"].append(_qt_path_resolve(base, value[0]))
			continue
		inc = re.match(r"^include\(\s*([^)]+?)\s*\)", line)
		if inc and depth < 5:
			target = _qt_path_resolve(base, inc.group(1).strip('"'))
			if target and os.path.isfile(os.path.join(workspace.root, target)):
				sub = qmake_parse(workspace, target, depth + 1)
				information["sources"] += sub["sources"]
				information["subdirs"] += sub["subdirs"]
	information["sources"] = [source_path for source_path in information["sources"] if source_path]
	return information

def _qt_path_resolve(base: str, value: str) -> str:

	# use to resolve a qmake path

	value = value.strip('"')
	if "$$" in value:
		value = value.replace("$$PWD/", "").replace("$${PWD}/", "")
		if "$$" in value:
			return ""
	return os.path.normpath(os.path.join(base, value)).replace(os.sep, "/")

# -- other manifests --------------------------------------------------------

def cmake_parse(workspace: Workspace, path_relative: str) -> dict:

	# use to read cmake targets

	text = re.sub(r"#.*", "", _file_read(workspace, path_relative))
	base = os.path.dirname(path_relative)
	executables_found = []
	for match in re.finditer(r"add_executable\s*\(\s*([^\s)]+)([^)]*)\)", text, re.I):
		sources = [source_path for source_path in match.group(2).split() if not source_path.startswith(("$", "WIN32", "MACOSX", "EXCLUDE", "IMPORTED", "ALIAS"))]
		executables_found.append({"name": match.group(1), "sources": [os.path.normpath(os.path.join(base, source_path)).replace(os.sep, "/") for source_path in sources]})
	return {
		"project": (re.search(r"project\s*\(\s*([^\s)]+)", text, re.I) or [None, None])[1],
		"executables": executables_found,
		"libraries": re.findall(r"add_library\s*\(\s*([^\s)]+)", text, re.I),
		"tests": bool(re.search(r"add_test\s*\(|enable_testing\s*\(|gtest_discover_tests", text, re.I)),
		"qt": bool(re.search(r"find_package\s*\(\s*Qt", text, re.I)),
		"subdirs": re.findall(r"add_subdirectory\s*\(\s*([^\s)]+)", text, re.I),
	}

def meson_parse(workspace: Workspace, path_relative: str) -> dict:

	# use to read meson targets

	text = _file_read(workspace, path_relative)
	base = os.path.dirname(path_relative)
	executables_found = []
	for match in re.finditer(r"executable\s*\(\s*'([^']+)'\s*,([^)]*)\)", text, re.S):
		sources = re.findall(r"'([^']+\.(?:c|cc|cpp|cxx|rs|vala))'", match.group(2))
		executables_found.append({"name": match.group(1), "sources": [os.path.normpath(os.path.join(base, source_path)).replace(os.sep, "/") for source_path in sources]})
	return {"executables": executables_found}

def toml_parse(workspace: Workspace, path_relative: str) -> dict:

	# use to read a toml file

	if tomllib is None:
		return {}
	try:
		return tomllib.loads(_file_read(workspace, path_relative))
	except Exception:
		return {}

def package_json_parse(workspace: Workspace, path_relative: str) -> dict:

	# use to read a package json file

	try:
		return json.loads(_file_read(workspace, path_relative))
	except ValueError:
		return {}

def makefile_parse(workspace: Workspace, path_relative: str) -> dict:

	# use to read makefile targets

	text = _file_read(workspace, path_relative)
	targets = re.findall(r"^([A-Za-z][\w.-]*)\s*:(?!=)", text, re.M)
	return {"targets": [target_name for target_name in dict.fromkeys(targets)][:12]}

# -- main discovery ---------------------------------------------------------

def project_fingerprint(workspace: Workspace) -> dict:

	# use to fingerprint the project files

	fp = {}
	try:
		fp["root_mtime"] = os.stat(workspace.root).st_mtime_ns
		with os.scandir(workspace.root) as iterator:
			for entry in iterator:
				if entry.name in MANIFEST_NAMES or os.path.splitext(entry.name)[1] in MANIFEST_SUFFIXES:
					stats = entry.stat()
					fp[entry.name] = [stats.st_mtime_ns, stats.st_size]
		index = os.path.join(workspace.root, ".git", "index")
		if os.path.exists(index):
			fp["git_index"] = os.stat(index).st_mtime_ns
	except OSError:
		pass
	return fp

def project_identify(workspace: Workspace, directory_data: str | None = None, budget_seconds: float = 8.0) -> dict:

	# use to identify the project cached

	cache_path = None
	fp = project_fingerprint(workspace)
	if directory_data:
		cache_path = os.path.join(directory_data, "cache", "project-" + hashlib.sha1(workspace.root.encode()).hexdigest()[:12] + ".json")
		try:
			with open(cache_path, encoding="utf-8") as handle:
				cached = json.load(handle)
			if cached.get("v") == CACHE_VERSION and cached.get("fp") == fp:
				cached["result"]["cached"] = True
				return cached["result"]
		except (OSError, ValueError):
			pass
	result = _project_identify(workspace, budget_seconds)
	result["cached"] = False
	if cache_path:
		try:
			from .session import file_write
			file_write(cache_path, json.dumps({"v": CACHE_VERSION, "fp": fp, "result": result}))
		except OSError:
			pass
	return result

def _project_identify(workspace: Workspace, budget_seconds: float) -> dict:

	# use to identify the project

	deadline = time.monotonic() + budget_seconds
	files, manifests, lang_count, truncated = [], [], {}, False
	for path_relative, hidden in workspace.files_iterate(deadline=deadline):
		if hidden:
			continue
		files.append(path_relative)
		if len(files) >= 40_000:
			truncated = True
			break
	if time.monotonic() > deadline:
		truncated = True
	role_of = {}
	for path_relative in files:
		name = os.path.basename(path_relative)
		extension = os.path.splitext(name)[1].lower()
		role = role_of[path_relative] = path_classify(path_relative)
		if name in MANIFEST_NAMES or extension in MANIFEST_SUFFIXES:
			if path_relative.count("/") <= 4 and extension != ".pri":
				manifests.append(path_relative)
		language = EXT_LANG.get(extension)
		if language and role not in SKIP_LANG_ROLES:
			lang_count[language] = lang_count.get(language, 0) + 1

	# merge headers into c family

	hdr = lang_count.pop("hdr", 0)
	if hdr:
		family = "C++" if lang_count.get("C++", 0) >= lang_count.get("C", 0) and lang_count.get("C++", 0) else ("C" if lang_count.get("C") else None)
		if family:
			lang_count[family] = lang_count.get(family, 0) + hdr
	languages = sorted(lang_count.items(), key=lambda kv: -kv[1])
	primary = languages[0][0] if languages else None
	manifests.sort(key=lambda found: (found.count("/"), found))

	builds, entry_sources, tests = [], {}, []
	app_names = set()
	name_repository = re.sub(r"[^a-z0-9]", "", os.path.basename(workspace.root).lower())

	def reference_add(source: str, depth: int, kind: str, name: str | None, via: str):

		# use to record an entry point

		entry_sources.setdefault(source, []).append((depth, kind, name, via))

	for path_relative in manifests[:60]:
		name, extension = os.path.basename(path_relative), os.path.splitext(path_relative)[1]
		depth = path_relative.count("/")
		kind = MANIFEST_NAMES.get(name) or MANIFEST_SUFFIXES.get(extension)
		entry = {"manifest": path_relative, "system": kind, "role": role_of.get(path_relative, "source")}
		if kind == "qmake":
			information = qmake_parse(workspace, path_relative)
			entry.update(template=information["template"], target=information["target"], subdirectories=information["subdirs"][:10])
			if information["template"] == "app":
				app_names.add((information["target"] or os.path.splitext(os.path.basename(path_relative))[0]).lower())
				for source in information["sources"]:
					reference_add(source, depth, "qmake app", information["target"] or os.path.splitext(os.path.basename(path_relative))[0], path_relative)
			if "testcase" in information["config"] or "qtestlib" in information["config"]:
				entry["tests"] = True
		elif kind == "cmake":
			information = cmake_parse(workspace, path_relative)
			entry.update(project=information["project"], executables=[executable_entry["name"] for executable_entry in information["executables"]][:8], qt=information["qt"])
			for executable in information["executables"]:
				app_names.add(executable["name"].lower())
				for source in executable["sources"]:
					reference_add(source, depth, "cmake executable", executable["name"], path_relative)
			if information["tests"]:
				entry["tests"] = True
		elif kind == "meson":
			information = meson_parse(workspace, path_relative)
			entry["executables"] = [executable_entry["name"] for executable_entry in information["executables"]][:8]
			for executable in information["executables"]:
				for source in executable["sources"]:
					reference_add(source, depth, "meson executable", executable["name"], path_relative)
		elif kind == "cargo":
			information = toml_parse(workspace, path_relative)
			base = os.path.dirname(path_relative)
			entry["package"] = (information.get("package") or {}).get("name")
			if information.get("workspace"):
				entry["workspace_members"] = (information["workspace"].get("members") or [])[:10]
			bins = information.get("bin") or []
			for build_entry in bins:
				if build_entry.get("path"):
					reference_add(os.path.normpath(os.path.join(base, build_entry["path"])).replace(os.sep, "/"), depth, "cargo bin", build_entry.get("name"), path_relative)
			if os.path.isfile(os.path.join(workspace.root, base, "src", "main.rs")):
				reference_add(os.path.normpath(os.path.join(base, "src", "main.rs")).replace(os.sep, "/"), depth, "cargo bin", entry["package"], path_relative)
		elif kind == "python":
			if name == "pyproject.toml":
				information = toml_parse(workspace, path_relative)
				entry["package"] = (information.get("project") or {}).get("name")
				scripts = (information.get("project") or {}).get("scripts") or {}
				entry["scripts"] = {field_name: field_value for field_name, field_value in list(scripts.items())[:6]}
		elif kind == "node":
			information = package_json_parse(workspace, path_relative)
			entry.update(package=information.get("name"), main=information.get("main"), scripts=sorted((information.get("scripts") or {}))[:8])
			base = os.path.dirname(path_relative)
			if isinstance(information.get("main"), str):
				reference_add(os.path.normpath(os.path.join(base, information["main"])).replace(os.sep, "/"), depth, "package.json main", information.get("name"), path_relative)
			if "test" in (information.get("scripts") or {}):
				entry["tests"] = True
		elif kind == "go":
			found = re.search(r"^module\s+(\S+)", _file_read(workspace, path_relative), re.M)
			entry["module"] = found.group(1) if found else None
		elif kind == "make":
			entry["targets"] = makefile_parse(workspace, path_relative)["targets"]
		builds.append(entry)
		if entry.get("tests"):
			tests.append(path_relative)

	# candidate entry points from source scan

	scan_budget = time.monotonic() + 4.0
	candidates = []
	scanned = 0
	for path_relative in files:
		extension = os.path.splitext(path_relative)[1].lower()
		language = EXT_LANG.get(extension)
		if language not in MAIN_PATTERNS or role_of.get(path_relative) in SKIP_LANG_ROLES:
			continue
		scanned += 1
		if scanned > 4000 or time.monotonic() > scan_budget:
			truncated = True
			break
		path = os.path.join(workspace.root, path_relative)
		try:
			if os.path.getsize(path) > 1_000_000 or binary_check(path):
				continue
		except OSError:
			continue
		text = _file_read(workspace, path_relative, 120_000)
		if language == "Go" and not re.search(r"^package\s+main\b", text, re.M):
			continue
		if not re.search(MAIN_PATTERNS[language], text, re.M):
			continue
		if language == "Python" and os.path.basename(path_relative) != "__main__.py" and not re.search(r"^if\s+__name__", text, re.M):
			continue
		candidates.append((path_relative, language))

	# scan unguarded entry files

	for path_relative in files:
		if os.path.basename(path_relative) == "__main__.py" and (path_relative, "Python") not in candidates and role_of.get(path_relative) not in SKIP_LANG_ROLES:
			candidates.append((path_relative, "Python"))

	ranked = []
	for path_relative, language in candidates:
		score, why = 0, []
		refs = entry_sources.get(path_relative, [])
		if refs:
			depth, kind, name, via = min(refs, key=lambda reference: reference[0])
			if depth == 0:
				score += 45
				why.append(f"listed in root {os.path.basename(via)} ({kind}" + (f" '{name}'" if name else "") + ")")
			else:
				score += 22
				why.append(f"listed in {via} ({kind}" + (f" '{name}'" if name else "") + ")")
			if name and name_repository and (re.sub(r"[^a-z0-9]", "", name.lower()) in name_repository or name_repository in re.sub(r"[^a-z0-9]", "", name.lower())):
				score += 15
				why.append("target name matches repository name")
		if language == primary or (primary == "C++" and language == "C") or (primary == "C" and language == "C++"):
			score += 15
			why.append(f"primary language {primary}")
		role = role_of.get(path_relative, "source")
		if role in ROLE_PENALTY:
			score -= ROLE_PENALTY[role]
			why.append(f"role: {role}")
		base = os.path.basename(path_relative).lower()
		if "main" in base:
			score += 5
		score -= max(0, path_relative.count("/") - 3)
		ranked.append({"path": path_relative, "language": language, "score": score, "role": role, "evidence": why})
	ranked.sort(key=lambda candidate_entry: (-candidate_entry["score"], candidate_entry["path"]))

	# fall back to static site

	if not ranked:
		for path_relative in files:
			if os.path.basename(path_relative) == "index.html" and path_relative.count("/") <= 1:
				ranked.append({"path": path_relative, "language": "HTML", "score": 0, "role": role_of.get(path_relative, "source"),
							   "evidence": ["no code entry point found; static page"]})
				break
	confidence = "none"
	if ranked:
		gap = ranked[0]["score"] - (ranked[1]["score"] if len(ranked) > 1 else -100)
		confidence = "high" if ranked[0]["score"] >= 40 and gap >= 15 else "medium" if gap >= 5 else "low"

	# validation commands

	names = []
	if lang_count.get("Python"):
		names.append("py_syntax")

	# python test files anywhere, build file or not

	if lang_count.get("Python") and any(re.match(r"(test_.*|.*_test)\.py$", os.path.basename(path_relative)) or path_relative.startswith(("tests/", "test/")) for path_relative in files):
		names.append("pytest")
	if any(build_entry["system"] == "cargo" for build_entry in builds):
		names += ["cargo_check", "cargo_test"]
	if any(build_entry["system"] == "go" for build_entry in builds):
		names += ["go_vet", "go_test"]
	if any(build_entry["system"] == "node" and build_entry.get("tests") for build_entry in builds):
		names.append("npm_test")
	names.append("git_diff")
	return {
		"root": workspace.root, "git": workspace.is_git, "files_scanned": len(files), "truncated": truncated,
		"languages": languages[:6], "primary_language": primary, "builds": builds[:12],
		"entry_points": ranked[:5], "confidence": confidence, "tests": tests[:5], "verify": names,
	}

def summary_render(information: dict) -> str:

	# use to describe the project

	lines = [f"root: {os.path.basename(information['root'])} ({'git' if information['git'] else 'no git'}), files scanned: {information['files_scanned']}"
			 + (" (truncated)" if information.get("truncated") else "")]
	lines.append("languages: " + ", ".join(f"{language_name} {candidate_entry}" for language_name, candidate_entry in information["languages"]) if information["languages"] else "languages: none detected")
	for build in information["builds"]:
		parts_build = [f"{field_name}={field_value}" for field_name, field_value in build.items() if field_name not in ("manifest", "system", "role") and field_value not in (None, [], "")]
		lines.append(f"build: {build['manifest']} [{build['system']}, {build['role']}] " + " ".join(parts_build)[:160])
	lines.append(f"entry points (confidence {information['confidence']}):")
	for rank, candidate in enumerate(information["entry_points"], 1):
		lines.append(f" {rank}. {candidate['path']} score={candidate['score']} [{'; '.join(candidate['evidence'])}]")
	if information["tests"]:
		lines.append("test manifests: " + ", ".join(information["tests"]))

	# configured checks are marked

	configured = information.get("verify_configured") or []
	lines.append("verify names: " + ", ".join(name + (" (configured)" if name in configured else "") for name in information["verify"]))
	return "\n".join(lines)
