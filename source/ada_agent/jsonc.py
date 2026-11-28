# json with comments and trailing commas

from __future__ import annotations

import json
import re

# a top-level setting written as a comment: tab, //, then the quoted key

PATTERN_COMMENTED = '^\t//\\s*"{key}"\\s*:'

def text_clean(text: str, is_comma_kept: bool = False) -> str:

	# use to blank out comments and trailing commas - same length, so positions still match the original text

	list_characters = list(text)
	is_string = False
	is_escaped = False
	index = 0
	index_comma = -1
	while index < len(list_characters):
		character = list_characters[index]
		if is_string:
			if is_escaped:
				is_escaped = False
			elif character == "\\":
				is_escaped = True
			elif character == '"':
				is_string = False
		elif character == '"':
			is_string = True
			index_comma = -1
		elif character == "/" and index + 1 < len(list_characters) and list_characters[index + 1] == "/":

			# a comment runs to the end of its line

			while index < len(list_characters) and list_characters[index] != "\n":
				list_characters[index] = " "
				index += 1
			continue
		elif character == ",":
			index_comma = index
		elif character in "}]":

			# a comma with only blanks before the closing bracket is dropped

			if index_comma >= 0 and not is_comma_kept:
				list_characters[index_comma] = " "
			index_comma = -1
		elif not character.isspace():
			index_comma = -1
		index += 1
	return "".join(list_characters)

def text_parse(text: str):

	# use to read json that may hold comments and trailing commas

	return json.loads(text_clean(text))

def value_format(value, depth: int = 1) -> str:

	# use to write a value with tabs, lined up under its key

	return json.dumps(value, indent="\t", ensure_ascii=False).replace("\n", "\n" + "\t" * depth)

def _span_find(text_clean_: str, key: str) -> tuple[int, int] | None:

	# use to find where a top-level value starts and ends

	decoder = json.JSONDecoder()
	depth = 0
	index = 0
	while index < len(text_clean_):
		character = text_clean_[index]
		if character == '"':
			name, index_end = decoder.raw_decode(text_clean_, index)
			if depth == 1:
				match = re.compile(r"\s*:\s*").match(text_clean_, index_end)
				if match:
					value, index_value_end = decoder.raw_decode(text_clean_, match.end())
					if name == key:
						return match.end(), index_value_end
					index = index_value_end
					continue
			index = index_end
			continue
		if character in "{[":
			depth += 1
		elif character in "}]":
			depth -= 1
		index += 1
	return None

def value_set(text: str, key: str, value) -> str:

	# use to change one top-level setting and keep every comment around it

	text_clean_ = text_clean(text)
	span = _span_find(text_clean_, key)
	text_value = value_format(value)

	# a written value is replaced where it stands

	if span:
		return text[:span[0]] + text_value + text[span[1]:]

	# a commented default gets the value under it, after a blank line

	text_commas = text_clean(text, True)
	match = re.compile(PATTERN_COMMENTED.format(key=re.escape(key)), re.MULTILINE).search(text)
	if match:
		index_line_end = text.find("\n", match.start())
		index_line_end = len(text) if index_line_end < 0 else index_line_end

		# the value written before it needs a comma to stay valid

		index_last = len(text_commas[:match.start()].rstrip()) - 1
		if index_last >= 0 and text_commas[index_last] not in "{,":
			text = text[:index_last + 1] + "," + text[index_last + 1:]
			index_line_end += 1
		return text[:index_line_end] + f"\n\n\t\"{key}\": {text_value}," + text[index_line_end:]

	# anything else goes last, after a comma when the value before has none

	index_close = text_commas.rfind("}")
	if index_close < 0:
		return "{\n" + f"\t\"{key}\": {text_value},\n" + "}\n"
	index_last = len(text_commas[:index_close].rstrip()) - 1
	text_comma = "," if index_last >= 0 and text_commas[index_last] not in "{," else ""
	text_before = text[:index_last + 1] + text_comma + text[index_last + 1:index_close].rstrip(" \t")
	if not text_before.endswith("\n"):
		text_before += "\n"
	return text_before + f"\t\"{key}\": {text_value},\n" + text[index_close:]
