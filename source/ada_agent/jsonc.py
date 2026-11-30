# json with comments and trailing commas

from __future__ import annotations

import json
import re

# pattern of a commented setting

PATTERN_COMMENTED = '^\t//\\s*"{name_setting}"\\s*:'

def text_clean(text: str, is_comma_kept: bool = False) -> str:

	# use to blank out comments and trailing commas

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

			# blank out the comment line

			while index < len(list_characters) and list_characters[index] != "\n":
				list_characters[index] = " "
				index += 1
			continue
		elif character == ",":
			index_comma = index
		elif character in "}]":

			# blank a trailing comma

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

	# use to write a value with tabs

	return json.dumps(value, indent="\t", ensure_ascii=False).replace("\n", "\n" + "\t" * depth)

def _span_find(text_cleaned: str, name_setting: str) -> tuple[int, int] | None:

	# use to find where a top-level value starts and ends

	decoder = json.JSONDecoder()
	depth = 0
	index = 0
	while index < len(text_cleaned):
		character = text_cleaned[index]
		if character == '"':
			name_found, index_end = decoder.raw_decode(text_cleaned, index)
			if depth == 1:
				match_separator = re.compile(r"\s*:\s*").match(text_cleaned, index_end)
				if match_separator:
					_, index_value_end = decoder.raw_decode(text_cleaned, match_separator.end())
					if name_found == name_setting:
						return match_separator.end(), index_value_end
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

def value_set(text: str, name_setting: str, value) -> str:

	# use to change one top-level setting and keep every comment around it

	text_cleaned = text_clean(text)
	span_value = _span_find(text_cleaned, name_setting)
	text_value = value_format(value)

	# replace a written value

	if span_value:
		return text[:span_value[0]] + text_value + text[span_value[1]:]

	# add after a commented default

	text_commas = text_clean(text, True)
	match_commented = re.compile(PATTERN_COMMENTED.format(name_setting=re.escape(name_setting)), re.MULTILINE).search(text)
	if match_commented:
		index_line_end = text.find("\n", match_commented.start())
		index_line_end = len(text) if index_line_end < 0 else index_line_end

		# add the comma before it

		index_last = len(text_commas[:match_commented.start()].rstrip()) - 1
		if index_last >= 0 and text_commas[index_last] not in "{,":
			text = text[:index_last + 1] + "," + text[index_last + 1:]
			index_line_end += 1
		return text[:index_line_end] + f"\n\n\t\"{name_setting}\": {text_value}," + text[index_line_end:]

	# add the setting last

	index_close = text_commas.rfind("}")
	if index_close < 0:
		return "{\n" + f"\t\"{name_setting}\": {text_value},\n" + "}\n"
	index_last = len(text_commas[:index_close].rstrip()) - 1
	text_comma = "," if index_last >= 0 and text_commas[index_last] not in "{," else ""
	text_before = text[:index_last + 1] + text_comma + text[index_last + 1:index_close].rstrip(" \t")
	if not text_before.endswith("\n"):
		text_before += "\n"
	return text_before + f"\t\"{name_setting}\": {text_value},\n" + text[index_close:]
