# symbol index and repository map

from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import re
import stat
import time
import warnings
from typing import Callable

from .filesystem import PathError, Workspace, file_open
from .messages import (DETAIL_SYMBOL_SOME, MESSAGE_REPOSITORY_MAP, RESULT_MAP_INCOMPLETE, RESULT_SYMBOL_INCOMPLETE, RESULT_SYMBOL_MORE, RESULT_SYMBOL_MORE_FILES,
	RESULT_SYMBOL_NONE)
from .project import MANIFEST_NAMES, MANIFEST_SUFFIXES

# function keywords in signatures

SYNTAX_ASYNC_DEF = "async def"
SYNTAX_DEF = "def"

CACHE_VERSION = 2

# largest file the index reads

SIZE_FILE_MAXIMUM = 1_000_000

# most identifiers kept per file

COUNT_IDENTIFIERS_MAXIMUM = 3000

# seconds between progress reports while mapping

SECONDS_PROGRESS = 0.25

# languages by file extension

LANGUAGES = {
	".py": "python", ".pyi": "python", ".c": "c", ".h": "c", ".cc": "c", ".cpp": "c", ".cxx": "c", ".hpp": "c", ".hh": "c", ".hxx": "c", ".inl": "c",
	".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript", ".ts": "javascript", ".tsx": "javascript", ".mts": "javascript",
	".rs": "rust", ".go": "go", ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".cs": "csharp", ".swift": "swift",
	".sh": "shell", ".bash": "shell", ".zsh": "shell", ".lua": "lua", ".rb": "ruby", ".php": "php",
}

# words that look like names but are not

KEYWORDS = {
	"if", "else", "for", "while", "switch", "case", "return", "catch", "sizeof", "new", "delete", "do", "try", "throw", "elif", "def", "class",
	"function", "true", "false", "null", "none", "self", "this", "and", "not", "with", "from", "import", "static", "const", "void", "int",
	"char", "bool", "auto", "unsigned", "signed", "long", "short", "float", "double", "struct", "public", "private", "protected", "virtual",
	"inline", "typedef", "using", "namespace", "template", "typename", "include", "define", "endif", "ifdef", "ifndef", "pragma", "operator",
	"assert", "print", "lambda", "yield", "await", "async", "pass", "break", "continue", "raise", "except", "finally", "global", "let", "var",
	"func", "impl", "enum", "type", "interface", "extends", "implements", "package", "local", "end", "then", "elsif", "unless", "until",
	"defined", "foreach", "echo", "None", "True", "False", "export", "default", "string", "object", "super",
}

# definition patterns by language: kind, pattern

PATTERNS = {
	"c": [
		("macro", r"^\s*#\s*define\s+([A-Za-z_]\w*)"),
		("class", r"^\s*(?:template\s*<.*>\s*)?(?:class|struct|union)\s+(?:[A-Z_][A-Z0-9_]*\s+)?([A-Za-z_]\w*)\s*(?:final\s*)?(?::[^;]*|\{[^;]*)?$"),
		("enum", r"^\s*enum\s+(?:class\s+|struct\s+)?([A-Za-z_]\w*)\s*(?::\s*\w+\s*)?\{?\s*$"),
		("namespace", r"^\s*namespace\s+([A-Za-z_][\w:]*)\s*\{?\s*$"),
		("type", r"^\s*typedef\s+.*?\b([A-Za-z_]\w*)\s*;\s*$"),
		("type", r"^\s*using\s+([A-Za-z_]\w*)\s*=\s*[^;]+;"),
		("function", r"^(?!\s*:)(?!\s*(?:return|else|if|while|for|switch|case|delete|new|throw|using|typedef|goto|class|struct|enum|namespace)\b)\s*(?:[\w:<>,\*&~\[\]]+[\s\*&]+)+(~?[A-Za-z_]\w*(?:::~?[A-Za-z_]\w*)*|operator\s*[^\s(]+)\s*\([^;{}=]*(?:\)\s*(?:const|override|final|noexcept|volatile|\s)*(?:->\s*[\w:<>\*&]+\s*)?(?:=\s*(?:0|default|delete)\s*)?(?::[^;]*)?(?:\{.*|;)?|,)?\s*$"),
		("function", r"^([A-Za-z_]\w*(?:::~?[A-Za-z_]\w*)+)\s*\([^;{}=]*(?:\)\s*(?:const|noexcept|\s)*(?::.*)?(?:\{.*)?|,)?\s*$"),
	],
	"javascript": [
		("class", r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"),
		("interface", r"^\s*(?:export\s+)?(?:interface|enum)\s+([A-Za-z_$][\w$]*)"),
		("type", r"^\s*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*(?:<[^=]*>)?\s*="),
		("function", r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)"),
		("function", r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*(?::[^=]+)?=>|[A-Za-z_$][\w$]*\s*=>)"),
		("method", r"^\s+(?:(?:public|private|protected|static|async|get|set|override|readonly)\s+)*\*?([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*(?::\s*[^{]+)?\{\s*$"),
	],
	"rust": [
		("function", r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:const\s+|async\s+|unsafe\s+|extern\s+\"[^\"]*\"\s+)*fn\s+([A-Za-z_]\w*)"),
		("class", r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|union|trait)\s+([A-Za-z_]\w*)"),
		("type", r"^\s*(?:pub(?:\([^)]*\))?\s+)?type\s+([A-Za-z_]\w*)"),
		("module", r"^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+([A-Za-z_]\w*)"),
		("constant", r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:const|static)\s+(?:mut\s+)?([A-Z_][A-Z0-9_]*)\s*:"),
		("macro", r"^\s*macro_rules!\s*([A-Za-z_]\w*)"),
		("implementation", r"^\s*impl(?:<[^>]*>)?\s+(?:[\w:<>]+\s+for\s+)?([A-Za-z_]\w*)"),
	],
	"go": [
		("function", r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)"),
		("class", r"^type\s+([A-Za-z_]\w*)\s+(?:struct|interface)"),
		("type", r"^type\s+([A-Za-z_]\w*)\s+[^=]"),
	],
	"java": [
		("class", r"^\s*(?:(?:public|private|protected|static|final|abstract|sealed)\s+)*(?:class|interface|enum|record|@interface)\s+([A-Za-z_]\w*)"),
		("method", r"^\s*(?:(?:public|private|protected|static|final|abstract|synchronized|native|default)\s+)+(?:<[^>]*>\s*)?[\w<>\[\],.?\s]+\s+([A-Za-z_]\w*)\s*\([^;]*$"),
	],
	"kotlin": [
		("class", r"^\s*(?:(?:public|private|internal|protected|open|abstract|sealed|data|enum|inner|annotation)\s+)*(?:class|interface|object)\s+([A-Za-z_]\w*)"),
		("function", r"^\s*(?:(?:public|private|internal|protected|open|override|suspend|inline|operator|infix|abstract)\s+)*fun\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?([A-Za-z_]\w*)"),
	],
	"csharp": [
		("class", r"^\s*(?:(?:public|private|protected|internal|static|sealed|abstract|partial|readonly)\s+)*(?:class|interface|struct|enum|record)\s+([A-Za-z_]\w*)"),
		("method", r"^\s*(?:(?:public|private|protected|internal|static|virtual|override|abstract|async|sealed|extern)\s+)+[\w<>\[\],.?\s]+\s+([A-Za-z_]\w*)\s*\([^;]*$"),
	],
	"swift": [
		("class", r"^\s*(?:(?:public|private|internal|open|final|fileprivate)\s+)*(?:class|struct|enum|protocol|extension|actor)\s+([A-Za-z_]\w*)"),
		("function", r"^\s*(?:(?:public|private|internal|open|override|static|final|fileprivate|mutating)\s+)*func\s+([A-Za-z_]\w*)"),
	],
	"shell": [
		("function", r"^\s*function\s+([A-Za-z_][\w.:-]*)"),
		("function", r"^\s*([A-Za-z_][\w.:-]*)\s*\(\s*\)\s*\{?\s*$"),
	],
	"lua": [
		("function", r"^\s*(?:local\s+)?function\s+([A-Za-z_][\w.:]*)"),
		("function", r"^\s*(?:local\s+)?([A-Za-z_][\w.]*)\s*=\s*function\b"),
	],
	"ruby": [
		("class", r"^\s*(?:class|module)\s+([A-Z][\w:]*)"),
		("method", r"^\s*def\s+(?:self\.)?([A-Za-z_]\w*[?!=]?)"),
	],
	"php": [
		("class", r"^\s*(?:(?:abstract|final)\s+)?(?:class|interface|trait|enum)\s+([A-Za-z_]\w*)"),
		("function", r"^\s*(?:(?:public|private|protected|static|abstract|final)\s+)*function\s+&?\s*([A-Za-z_]\w*)"),
	],
}
PATTERNS_COMPILED = {language: [(kind, re.compile(pattern)) for kind, pattern in patterns] for language, patterns in PATTERNS.items()}
PATTERN_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")

# kinds the map shows at the top level

KINDS_MAP = {"class", "function", "enum", "interface", "type", "module", "namespace", "macro", "constant", "implementation"}

# role weights for the map

ROLE_WEIGHTS = {"source": 1.0, "integration": 0.6, "example": 0.4, "website": 0.4, "test": 0.3, "generated": 0.1, "vendored": 0.1}

def language_find(path_relative: str) -> str:

	# use to pick a language by extension

	return LANGUAGES.get(os.path.splitext(path_relative)[1].lower(), "")

def _python_symbols(text: str) -> list[list] | None:

	# use to index python with the parser

	try:
		with warnings.catch_warnings():
			warnings.simplefilter("ignore")
			tree = ast.parse(text)
	except (SyntaxError, ValueError, RecursionError):
		return None
	symbols = []

	def node_visit(node, parent: str) -> None:

		# use to record one level of definitions

		for child in ast.iter_child_nodes(node):

			# classes and their bases

			if isinstance(child, ast.ClassDef):
				bases = ", ".join(_unparse(base) for base in child.bases)
				symbols.append([child.name, "class", child.lineno, getattr(child, "end_lineno", 0) or 0, parent, f"class {child.name}" + (f"({bases})" if bases else "")])
				node_visit(child, child.name if not parent else f"{parent}.{child.name}")

			# functions, methods inside classes

			elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
				kind = "method" if parent and any(symbol[0] == parent.rsplit(".", 1)[-1] and symbol[1] == "class" for symbol in symbols) else "function"
				prefix = SYNTAX_ASYNC_DEF if isinstance(child, ast.AsyncFunctionDef) else SYNTAX_DEF
				symbols.append([child.name, kind, child.lineno, getattr(child, "end_lineno", 0) or 0, parent, f"{prefix} {child.name}({_unparse(child.args)})"])
				node_visit(child, child.name if not parent else f"{parent}.{child.name}")

			# module constants only

			elif isinstance(child, (ast.Assign, ast.AnnAssign)) and not parent:
				targets = child.targets if isinstance(child, ast.Assign) else [child.target]
				for target in targets:
					if isinstance(target, ast.Name) and target.id.isupper():
						symbols.append([target.id, "constant", child.lineno, getattr(child, "end_lineno", 0) or 0, "", target.id])

			# definitions inside conditions and guards

			elif isinstance(child, (ast.If, ast.Try, ast.With)) and not parent:
				node_visit(child, parent)

	node_visit(tree, "")
	return symbols

def _unparse(node) -> str:

	# use to print a node briefly

	try:
		return ast.unparse(node)[:120]
	except Exception:
		return "..."

def _c_symbols(text: str) -> list[list]:

	# use to index c and c++ by scope

	symbols = []
	patterns = PATTERNS_COMPILED["c"]

	# open braces: container name or none

	scopes: list[str | None] = []
	scopes_symbol: list[int | None] = []
	opener_pending: str | None = None
	index_pending: int | None = None
	is_comment = False
	for number_line, line in enumerate(text.splitlines(), 1):

		# drop block comments, line comments and strings

		line_code = line
		if is_comment:
			position_end = line_code.find("*/")
			if position_end < 0:
				continue
			line_code, is_comment = line_code[position_end + 2:], False
		line_code = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '""', line_code)
		line_code = re.sub(r"/\*.*?\*/", " ", line_code)
		if "/*" in line_code:
			line_code, is_comment = line_code[:line_code.index("/*")], True
		line_code = line_code.split("//", 1)[0]
		if not line_code.strip():
			continue

		# preprocessor lines keep braces out

		if line_code.lstrip().startswith("#"):
			match = patterns[0][1].match(line_code)
			if match and not scopes:
				symbols.append([match.group(1), "macro", number_line, 0, "", line.strip()[:120]])
			continue

		# definitions count only outside bodies

		is_open = all(scope is not None for scope in scopes)
		if is_open and len(line_code) <= 400:
			owner = next((scope for scope in reversed(scopes) if scope), "")
			for kind, pattern in patterns[1:]:
				match = pattern.match(line_code)
				if not match:
					continue
				name = match.group(1)
				parent = owner
				if "::" in name:
					parent, name = name.rsplit("::", 1)
				if name in KEYWORDS:
					break

				# a declaration ends in a semicolon

				is_declaration = line_code.rstrip().endswith(";")
				if kind in ("class", "enum") and is_declaration:
					break
				if kind == "function":
					kind = ("declaration" if is_declaration else "function") if not parent else ("method" if not is_declaration or owner else "declaration")
				symbols.append([name, kind, number_line, 0, parent, line.strip()[:120]])

				# the next brace opens this definition

				opener_pending = name if kind in ("class", "namespace") else None
				if kind in ("function", "method", "enum"):
					opener_pending = "!body"
				index_pending = len(symbols) - 1 if opener_pending else None
				break

		# follow the braces

		for character in line_code:
			if character == "{":
				scopes_symbol.append(index_pending if opener_pending else None)
				if opener_pending == "!body":
					scopes.append(None)
				elif opener_pending:
					scopes.append(opener_pending)
				elif is_open and re.search(r'\bextern\s+""\s*\{', line_code):
					scopes.append("")
				else:
					scopes.append(None)
				opener_pending, index_pending = None, None
			elif character == "}":
				if scopes:
					scopes.pop()

					# a closed body gives its end line

					index_closed = scopes_symbol.pop()
					if index_closed is not None:
						symbols[index_closed][3] = number_line

		# a finished statement clears the opener

		if line_code.rstrip().endswith(";") and "{" not in line_code:
			opener_pending, index_pending = None, None
	return symbols

def _pattern_symbols(text: str, language: str) -> list[list]:

	# use to index a file by patterns

	if language == "c":
		return _c_symbols(text)
	symbols = []
	patterns = PATTERNS_COMPILED.get(language, [])
	for number_line, line in enumerate(text.splitlines(), 1):

		# skip long lines and comments

		if len(line) > 400 or line.lstrip().startswith(("//", "/*", "*", "#")):
			continue
		for kind, pattern in patterns:
			match = pattern.match(line)
			if not match:
				continue
			name = match.group(1)

			if name in KEYWORDS:
				break
			symbols.append([name, kind, number_line, 0, "", line.strip()[:120]])
			break
	return symbols

def file_symbols(text: str, language: str) -> list[list]:

	# use to index one file

	if language == "python":
		symbols = _python_symbols(text)
		if symbols is not None:
			return symbols

		# broken python falls back to patterns

		return [
			[match.group(2), "class" if match.group(1) == "class" else "function", text.count("\n", 0, match.start()) + 1, 0, "", match.group(0).strip()[:120]]
			for match in re.finditer(r"^[ \t]*(class|def|async[ \t]+def)[ \t]+([A-Za-z_]\w*)", text, re.MULTILINE)
		]
	return _pattern_symbols(text, language)

def file_identifiers(text: str) -> list[str]:

	# use to list the names a file uses

	seen = {}
	for match in PATTERN_IDENTIFIER.finditer(text):
		name = match.group(0)
		if name not in seen and name not in KEYWORDS:
			seen[name] = True
			if len(seen) >= COUNT_IDENTIFIERS_MAXIMUM:
				break
	return list(seen)

# index of one workspace

KINDS_ENCLOSING = {"class", "function", "method", "struct", "interface", "trait", "impl", "module", "object"}

def _enclosing_mark(symbols: list[list], number_line: int) -> str:

	# use to name the body holding a line

	symbol_best = None
	for symbol in symbols:
		if symbol[1] in KINDS_ENCLOSING and symbol[2] < number_line <= (symbol[3] or 0):
			if symbol_best is None or symbol[2] > symbol_best[2]:
				symbol_best = symbol
	if symbol_best is None:
		return ""
	return f"  [in {symbol_best[4] + '.' if symbol_best[4] else ''}{symbol_best[0]}]"

class SymbolIndex:

	def __init__(self, workspace: Workspace, directory_data: str | None):

		# use to open the index

		self.workspace = workspace
		self.path_cache = os.path.join(directory_data, "cache", "symbols-" + hashlib.sha1(workspace.root.encode()).hexdigest()[:12] + ".json") if directory_data else ""

		# path to modified, size, symbols, identifiers

		self.files: dict[str, list] = {}
		self.is_complete = False
		self.count_pending = 0
		self._cache_load()

	def _cache_load(self) -> None:

		# use to read the saved index

		if not self.path_cache:
			return
		try:
			with open(self.path_cache, encoding="utf-8") as handle:
				cached = json.load(handle)
		except (OSError, ValueError):
			return
		if isinstance(cached, dict) and cached.get("version") == CACHE_VERSION and isinstance(cached.get("files"), dict):
			self.files = cached["files"]

	def _cache_save(self) -> None:

		# use to save the index

		if not self.path_cache:
			return
		try:
			from .session import file_write
			file_write(self.path_cache, json.dumps({"version": CACHE_VERSION, "files": self.files}, separators=(",", ":")))
		except OSError:
			pass

	def refresh(self, budget_seconds: float = 10.0, progress: Callable[[int], None] | None = None) -> None:

		# use to bring the index up to date, progress hears the files walked so far

		deadline = time.monotonic() + budget_seconds
		count_walked, time_reported = 0, 0.0

		# listing gets more time than parsing

		deadline_walk = deadline + 10
		paths_seen, is_changed, count_pending = set(), False, 0
		for path_relative, is_hidden in self.workspace.files_iterate(deadline=deadline_walk):

			count_walked += 1
			if progress and time.monotonic() - time_reported >= SECONDS_PROGRESS:
				time_reported = time.monotonic()
				progress(count_walked)

			# only known languages that are not ignored

			if is_hidden or not language_find(path_relative):
				continue
			paths_seen.add(path_relative)
			path_absolute = os.path.join(self.workspace.root, path_relative)

			# regular files of a sane size only

			try:
				metadata = os.lstat(path_absolute)
			except OSError:
				paths_seen.discard(path_relative)
				continue
			if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > SIZE_FILE_MAXIMUM:
				paths_seen.discard(path_relative)
				continue

			# unchanged files keep their entry

			entry = self.files.get(path_relative)
			if entry and entry[0] == metadata.st_mtime_ns and entry[1] == metadata.st_size:
				continue

			# stop parsing when time runs out

			if time.monotonic() > deadline:
				count_pending += 1
				continue
			text = self._file_read(path_relative)
			if text is None:
				paths_seen.discard(path_relative)
				continue
			self.files[path_relative] = [metadata.st_mtime_ns, metadata.st_size, file_symbols(text, language_find(path_relative)), file_identifiers(text)]
			is_changed = True

		if progress:
			progress(count_walked)

		# drop files that are gone, unless the walk stopped early

		is_walked = time.monotonic() <= deadline_walk
		if is_walked:
			for path_relative in [path_known for path_known in self.files if path_known not in paths_seen]:
				del self.files[path_relative]
				is_changed = True
		self.count_pending = count_pending
		self.is_complete = is_walked and not count_pending
		if is_changed:
			self._cache_save()

	def _file_read(self, path_relative: str) -> str | None:

		# use to read without following links

		try:
			descriptor = file_open(self.workspace.root, os.path.join(self.workspace.root, path_relative))
		except (OSError, PathError):
			return None
		with os.fdopen(descriptor, "rb") as handle:
			data = handle.read(SIZE_FILE_MAXIMUM + 1)

		# binary files are skipped

		if b"\x00" in data[:4096]:
			return None
		return data.decode("utf-8", "replace")

	def status_note(self) -> str:

		# use to say how complete the index is

		if self.is_complete:
			return ""
		return RESULT_SYMBOL_INCOMPLETE.format(self.count_pending or DETAIL_SYMBOL_SOME)

	# -- queries ------------------------------------------------------------

	def definitions_find(self, name: str) -> list[tuple[str, list]]:

		# use to find where a name is defined

		# owner.name and owner::name narrow by owner

		parts = re.split(r"\.|::", name.strip())
		name_last, owner = parts[-1], ".".join(parts[:-1])
		matches = []
		for path_relative, entry in sorted(self.files.items()):
			for symbol in entry[2]:
				if symbol[0] != name_last:
					continue
				if owner and not (symbol[4] == owner or symbol[4].endswith("." + owner) or symbol[4].replace("::", ".").endswith(owner)):
					continue
				matches.append((path_relative, symbol))
		return matches

	def names_similar(self, name: str, count: int = 8) -> list[str]:

		# use to suggest close names

		name_lower = re.split(r"\.|::", name.strip())[-1].lower()
		names = sorted({symbol[0] for entry in self.files.values() for symbol in entry[2]})
		similar = [candidate for candidate in names if name_lower and name_lower in candidate.lower()]
		return similar[:count]

	def references_find(self, name: str, limit: int) -> tuple[list[str], int, int]:

		# use to find uses of a name

		name_last = re.split(r"\.|::", name.strip())[-1]
		pattern = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name_last) + r"(?![A-Za-z0-9_])")
		lines_definition = {(path_relative, symbol[2]) for path_relative, symbol in self.definitions_find(name_last)}
		hits, count_files, count_total = [], 0, 0
		for path_relative, entry in sorted(self.files.items()):

			# the stored names rule files out quickly

			if len(name_last) >= 3 and len(entry[3]) < COUNT_IDENTIFIERS_MAXIMUM and name_last not in entry[3]:
				continue
			text = self._file_read(path_relative)
			if text is None:
				continue
			is_found = False
			for number_line, line in enumerate(text.splitlines(), 1):
				if not pattern.search(line):
					continue
				is_found = True
				count_total += 1
				if len(hits) < limit:
					mark = "  [definition]" if (path_relative, number_line) in lines_definition else _enclosing_mark(entry[2], number_line)
					hits.append(f"{path_relative}:{number_line}: {line.strip()[:200]}{mark}")
			count_files += is_found
		return hits, count_files, count_total

	def outline_render(self, path_relative: str, limit: int = 200) -> str:

		# use to list one file's symbols

		entry = self.files.get(path_relative)
		if entry is None:
			return ""
		lines = []
		for symbol in entry[2][:limit]:
			depth = symbol[4].count(".") + 1 if symbol[4] and language_find(path_relative) == "python" else 0
			span = f"{symbol[2]}-{symbol[3]}" if symbol[3] and symbol[3] != symbol[2] else str(symbol[2])
			lines.append("\t" * depth + f"{span} {symbol[1]} {symbol[5]}")
		if len(entry[2]) > limit:
			lines.append(RESULT_SYMBOL_MORE.format(len(entry[2]) - limit))
		return "\n".join(lines) or RESULT_SYMBOL_NONE

	def map_render(self, characters: int, prefix: str = "", paths_entry: list[str] | None = None) -> str:

		# use to rank files and their symbols

		from .project import path_classify
		prefix = prefix.strip("/")
		files = {path_relative: entry for path_relative, entry in self.files.items() if not prefix or path_relative == prefix or path_relative.startswith(prefix + "/")}
		if not files or characters <= 0:
			return ""

		# names defined in few files are distinctive

		files_defining: dict[str, set] = {}
		for path_relative, entry in files.items():
			for symbol in entry[2]:
				if symbol[1] in KINDS_MAP or symbol[1] in ("method", "declaration"):
					files_defining.setdefault(symbol[0], set()).add(path_relative)
		names_distinctive = {name for name, paths in files_defining.items() if len(paths) <= 3 and len(name) >= 4}

		# count other files using each name

		count_users: dict[str, int] = {}
		for path_relative, entry in files.items():
			for name in names_distinctive.intersection(entry[3]):
				if path_relative not in files_defining[name]:
					count_users[name] = count_users.get(name, 0) + 1

		# score files by use, entry points and role

		scores = {}
		for path_relative, entry in files.items():
			names_file = {symbol[0] for symbol in entry[2] if symbol[0] in names_distinctive}
			score = sum(math.log2(1 + count_users.get(name, 0)) for name in names_file) + 0.1 * len(entry[2])
			if paths_entry and path_relative in paths_entry:
				score += 10
			scores[path_relative] = score * ROLE_WEIGHTS.get(path_classify(path_relative), 1.0)
		paths_ranked = sorted(files, key=lambda path_relative: (-scores[path_relative], path_relative))

		# one line per file within the budget

		lines, count_used = [], 0
		for index_path, path_relative in enumerate(paths_ranked):
			entry = files[path_relative]
			symbols_top = [symbol for symbol in entry[2] if symbol[1] in KINDS_MAP and not symbol[4]]
			if not symbols_top:
				symbols_top = [symbol for symbol in entry[2] if symbol[1] in ("method", "declaration")]
			if not symbols_top:
				continue
			# used names first, constants last, overloads once

			symbols_top.sort(key=lambda symbol: (symbol[1] == "constant", -count_users.get(symbol[0], 0), symbol[2]))
			names_listed = set()
			symbols_top = [symbol for symbol in symbols_top if not (symbol[0] in names_listed or names_listed.add(symbol[0]))]
			labels = []
			for symbol in symbols_top[:8]:
				count_methods = len({other[0] for other in entry[2] if other[1] in ("method", "declaration", "function") and other[4] == symbol[0]}) if symbol[1] == "class" else 0
				label = f"class {symbol[0]}" if symbol[1] == "class" else (f"{symbol[0]}()" if symbol[1] in ("function", "method", "declaration", "macro") else f"{symbol[1]} {symbol[0]}")
				labels.append(label + (f" [{count_methods} methods]" if count_methods else ""))
			more = f", +{len(symbols_top) - 8}" if len(symbols_top) > 8 else ""
			line = f"{path_relative}: {', '.join(labels)}{more}"
			if count_used + len(line) + 1 > characters:
				lines.append(RESULT_SYMBOL_MORE_FILES.format(len(paths_ranked) - index_path))
				break
			lines.append(line)
			count_used += len(line) + 1
		return "\n".join(lines)

# indexes shared by workspace root

_indexes: dict[str, SymbolIndex] = {}

def index_get(workspace: Workspace, directory_data: str | None) -> SymbolIndex:

	# use to reuse one index per workspace

	index = _indexes.get(workspace.root)
	if index is None or index.workspace is not workspace:
		index = SymbolIndex(workspace, directory_data)
		_indexes[workspace.root] = index
	return index

def map_check(workspace: Workspace) -> bool:

	# use to tell a project directory, one with git or a manifest at its root

	if os.path.exists(os.path.join(workspace.root, ".git")):
		return True
	try:
		names = os.listdir(workspace.root)
	except OSError:
		return False
	return any(name in MANIFEST_NAMES or name.endswith(tuple(MANIFEST_SUFFIXES)) for name in names)

def map_build(workspace: Workspace, directory_data: str | None, characters: int, budget_seconds: float = 5.0, progress: Callable[[int], None] | None = None, is_any: bool = False) -> str:

	# use to build the map for the instructions

	if characters <= 0 or not (is_any or map_check(workspace)):
		return ""
	index = index_get(workspace, directory_data)
	index.refresh(budget_seconds, progress)

	# entry points from the cached project scan

	paths_entry = []
	try:
		from .project import project_identify
		paths_entry = [candidate["path"] for candidate in project_identify(workspace, directory_data, budget_seconds=2.0).get("entry_points", [])]
	except Exception:
		pass
	text_map = index.map_render(characters, paths_entry=paths_entry)
	if not text_map:
		return ""
	return MESSAGE_REPOSITORY_MAP.format(text_map, RESULT_MAP_INCOMPLETE if not index.is_complete else "")
