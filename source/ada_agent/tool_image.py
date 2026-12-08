# image tool

from __future__ import annotations

import base64
import os

from . import ollama as module_ollama
from .filesystem import file_open
from .messages import (DESCRIPTION_TOOL_IMAGE, ERROR_IMAGE_LARGE, ERROR_IMAGE_MODEL, ERROR_IMAGE_NOT_FILE, ERROR_IMAGE_TYPE, ERROR_RUN_FAILED, PROMPT_IMAGE_DESCRIBE, RESULT_IMAGE,
	RESULT_IMAGE_EMPTY)
from .tools_shared import PARAMETER_STRING, schema_function, summary_brief

NAME = "image"

# image kinds and size the vision model takes

EXTENSIONS_IMAGE = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
BYTES_IMAGE_MAXIMUM = 20_000_000

SCHEMA = schema_function(NAME, DESCRIPTION_TOOL_IMAGE, {"path": PARAMETER_STRING, "question": PARAMETER_STRING}, ["path"])

def tool_available(tools) -> bool:

	# use to offer the tool only with a vision model

	return bool(tools.configuration.get("vision_model"))

def call_preflight(tools, arguments: dict, result_preflight: dict) -> None:

	# use to summarize the call

	result_preflight["summary"] = summary_brief(NAME, arguments)

def call_run(tools, arguments: dict) -> str:

	# use to describe an image

	model = tools.configuration.get("vision_model")
	if not model:
		return ERROR_IMAGE_MODEL
	path = tools.workspace.path_resolve(arguments.get("path"))
	if not os.path.isfile(path):
		return ERROR_IMAGE_NOT_FILE.format(arguments.get('path'))
	if os.path.splitext(path)[1].lower() not in EXTENSIONS_IMAGE:
		return ERROR_IMAGE_TYPE
	if os.path.getsize(path) > BYTES_IMAGE_MAXIMUM:
		return ERROR_IMAGE_LARGE
	with os.fdopen(file_open(tools.workspace.root, path), "rb") as handle:
		bytes_image = handle.read()
	question = arguments.get("question") if isinstance(arguments.get("question"), str) and arguments.get("question").strip() else PROMPT_IMAGE_DESCRIBE
	try:
		answer = module_ollama.image_describe(tools.configuration, model, question, base64.b64encode(bytes_image).decode("ascii"))
	except module_ollama.OllamaError as error:
		return ERROR_RUN_FAILED.format(error)
	return RESULT_IMAGE.format(model, tools.workspace.path_relativize(path), answer or RESULT_IMAGE_EMPTY)
