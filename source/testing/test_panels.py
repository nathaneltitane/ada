import json, os, re, shutil, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from helpers import Environment
from ada_agent import command_line, configuration as module_configuration, ollama as module_ollama, panels as module_panels, screen as module_screen
from ada_agent.messages import *  # noqa: F401,F403

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")

# stand-in machine files

TEXT_STAT_FIRST = "cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 1 1 1 1 1 1 1 1 0 0\n"
TEXT_STAT_SECOND = "cpu  200 0 200 750 150 0 0 0 0 0\ncpu0 1 1 1 1 1 1 1 1 0 0\n"
TEXT_MEMORY = "MemTotal:       32768000 kB\nMemFree:         1000000 kB\nMemAvailable:   16384000 kB\n"
TEXT_SERVER_STAT = "123 (ollama) S 1 123 123 0 -1 4194560 100 0 0 0 5 7 0 0 20 0 3 0 100 0 0"
TEXT_RUNNER_STAT = "456 (ollama runner) S 123 123 123 0 -1 4194560 100 0 0 0 3 4 0 0 20 0 3 0 100 0 0"
NAME_MODEL = "ada"

# stand-in server log lines

LINE_CACHE_SIZE = "1733841234.123456 host ollama[1]: llama_kv_cache: size = 1536.00 MiB ( 16384 cells,  36 layers,  1/1 seqs)"
LINES_CACHE_BUFFER = "llama_kv_cache:    Vulkan0 KV buffer size =  1024.00 MiB\nllama_kv_cache:        CPU KV buffer size =   512.00 MiB\n"
LINE_LAYERS = "load_tensors: offloaded 34/49 layers to GPU"
LINE_CARD_FREE = "ggml_vulkan: 0 = AMD (4096 MiB, 2000 MiB free)"
LINE_TOKENS = "slot update_slots: id  0 | task 5 | stop processing: n_tokens = 800, truncated = 0"

def file_write(path, text):

	# use to write a stand-in file

	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w", encoding="utf-8") as handle:
		handle.write(text)

def visible_text(text):

	# use to drop color codes

	return PATTERN_PANEL_ESCAPE.sub("", text)

def journal_make(lines=None):

	# use to make a stand-in command runner that answers the journal and the service manager

	lines = lines if lines is not None else {}
	calls = []

	def function_run(command):

		# use to answer one command

		calls.append(list(command))
		if list(command) == list(COMMAND_SERVICE_PID):
			return lines.get("pid", "123\n")
		if list(command) == list(COMMAND_SERVICE_ACTIVE):
			return lines.get("active", "inactive\n")
		if OPTION_JOURNAL_SINCE in command:
			return lines.get("buffer", LINES_CACHE_BUFFER)
		text_pattern = command[command.index(OPTION_JOURNAL_GREP) + 1]
		for text_grep, key in ((GREP_CACHE_SIZE, "size"), (GREP_LAYERS, "layers"), (GREP_CARD_FREE, "free"), (GREP_TOKENS, "tokens")):
			if text_pattern == text_grep:
				return lines.get(key, "")
		return ""

	function_run.calls = calls
	return function_run

class PanelsHarness:

	# use to build a screen with stand-in streams, files and commands

	def __init__(self, test, columns=120, rows=40, is_chat=False, lines=None, configuration=None):

		# use to lay out the stand-in machine

		self.directory = tempfile.mkdtemp()
		test.addCleanup(shutil.rmtree, self.directory, True)
		self.written = []
		self.size = (rows, columns)
		self.repaints = []
		directory_proc = os.path.join(self.directory, "proc")
		self.path_stat = os.path.join(self.directory, "stat")
		self.path_memory = os.path.join(self.directory, "meminfo")
		file_write(self.path_stat, TEXT_STAT_FIRST)
		file_write(self.path_memory, TEXT_MEMORY)
		file_write(os.path.join(directory_proc, "123", NAME_FILE_STAT), TEXT_SERVER_STAT)
		file_write(os.path.join(directory_proc, "123", NAME_DIRECTORY_TASKS, "123", NAME_FILE_CHILDREN), "456\n")
		file_write(os.path.join(directory_proc, "456", NAME_FILE_STAT), TEXT_RUNNER_STAT)
		file_write(os.path.join(directory_proc, "900", NAME_FILE_COMMAND_LINE), "ollama\0runner\0--model\0/blob\0")
		file_write(os.path.join(directory_proc, "900", NAME_FILE_PROCESS_STATUS), "Name:\tollama\nVmRSS:\t 3000000 kB\n")
		file_write(os.path.join(directory_proc, "901", NAME_FILE_COMMAND_LINE), "bash\0-c\0true\0")
		directory_thermal = os.path.join(self.directory, "thermal")
		file_write(os.path.join(directory_thermal, "thermal_zone0", NAME_ZONE_TYPE), "acpitz\n")
		file_write(os.path.join(directory_thermal, "thermal_zone0", NAME_ZONE_TEMPERATURE), "30000\n")
		file_write(os.path.join(directory_thermal, "thermal_zone1", NAME_ZONE_TYPE), NAME_ZONE_PACKAGE + "\n")
		file_write(os.path.join(directory_thermal, "thermal_zone1", NAME_ZONE_TEMPERATURE), "45500\n")
		directory_cards = os.path.join(self.directory, "drm")
		file_write(os.path.join(directory_cards, "card0", NAME_CARD_TOTAL), "4294967296\n")
		file_write(os.path.join(directory_cards, "card0", NAME_CARD_USED), "2684354560\n")
		self.function_run = journal_make(lines)
		self.configuration = {"model": NAME_MODEL, "host": "http://127.0.0.1:11434", "keep_alive": 600, "threads": 0, **(configuration or {})}
		self.panels = module_panels.Panels(self.configuration, is_chat, output=self.written.append, size_read=lambda: self.size, function_run=self.function_run,
			repaint_request=lambda: self.repaints.append(True), directory_processes=directory_proc, path_stat=self.path_stat, path_information=self.path_memory,
			directory_thermal=directory_thermal, directory_cards=directory_cards)

	def server_patch(self, test, entries=None, show=None, parents=None, version="0.12.3"):

		# use to answer the server calls without a server

		show = show if show is not None else {"details": {"parameter_size": "35B", "quantization_level": "Q4_K_M"}, "model_info": {KEY_ARCHITECTURE: "qwen3"}, "parameters": "num_thread 4\nstop x"}
		for name_function, value in (("model_show", lambda configuration, name, seconds=10: show), ("models_parents_list", lambda configuration, seconds=10: parents if parents is not None else {}),
				("models_running_read", lambda configuration, seconds: entries), ("version_read", lambda configuration, seconds: version)):
			patcher = mock.patch.object(module_ollama, name_function, side_effect=value)
			patcher.start()
			test.addCleanup(patcher.stop)

def entry_make(size=6_000_000_000, vram=4_000_000_000, context=16384, expires="9999-12-31T23:59:59Z"):

	# use to make one loaded model entry

	return {"name": NAME_MODEL + SUFFIX_LATEST, "size": size, "size_vram": vram, "context_length": context, "expires_at": expires}

class StatusLineTests(unittest.TestCase):
	def test_the_line_fills_the_width_with_the_label_and_model_in_text_color(self):

		# use to check the status line at 80 and 120 columns

		for count_columns in (COUNT_COLUMNS_MINIMUM, 120):
			text_line = module_panels.status_line_build(LABEL_PANEL_CODING, NAME_MODEL, count_columns)
			text_visible = visible_text(text_line)
			self.assertEqual(len(text_visible), count_columns)
			self.assertTrue(text_visible.startswith(FORMAT_MARKER_PANEL.format(TICKERS_WAIT[0]) + " " + LABEL_PANEL_CODING + " " + GLYPH_RULE_PANEL))
			self.assertTrue(text_visible.endswith(" " + FORMAT_MODEL_BRACKETS.format(NAME_MODEL)))
			self.assertTrue(text_line.startswith(module_panels.SEQUENCE_LAVENDER))
			self.assertIn(SEQUENCE_COLOR_RESET + LABEL_PANEL_CODING + module_panels.SEQUENCE_LAVENDER, text_line)
			self.assertIn("[ " + SEQUENCE_COLOR_RESET + NAME_MODEL + module_panels.SEQUENCE_LAVENDER + " ]", text_line)
			self.assertTrue(text_line.endswith(SEQUENCE_COLOR_RESET))

	def test_a_narrow_terminal_shortens_the_rule_to_fit(self):

		# use to check the fit under 80 columns

		for count_columns in (60, 70, 79):
			text_visible = visible_text(module_panels.status_line_build(LABEL_PANEL_CHATTING, NAME_MODEL, count_columns))
			self.assertEqual(len(text_visible), count_columns)
			self.assertIn(GLYPH_RULE_PANEL, text_visible)

	def test_a_long_model_name_is_cut_with_an_ellipsis(self):

		# use to check the cut name

		text_visible = visible_text(module_panels.status_line_build(LABEL_PANEL_LOADING, "m" * 90, COUNT_COLUMNS_MINIMUM))
		self.assertEqual(len(text_visible), COUNT_COLUMNS_MINIMUM)
		self.assertIn(MARKER_ELLIPSIS, text_visible)
		self.assertTrue(text_visible.endswith("m ]"))

	def test_the_label_follows_what_is_loaded_and_the_mode(self):

		# use to check the three labels

		self.assertEqual(module_panels.status_label_pick(False, True), LABEL_PANEL_LOADING)
		self.assertEqual(module_panels.status_label_pick(False, False), LABEL_PANEL_LOADING)
		self.assertEqual(module_panels.status_label_pick(True, True), LABEL_PANEL_CHATTING)
		self.assertEqual(module_panels.status_label_pick(True, False), LABEL_PANEL_CODING)

	def test_the_write_clears_the_gaps_and_sets_the_scroll_region(self):

		# use to check the status write

		text_write = module_panels.status_sequence_build(LABEL_PANEL_LOADING, NAME_MODEL, 40, 100)
		self.assertTrue(text_write.startswith(SEQUENCE_CURSOR_SAVE + SEQUENCE_WRAP_OFF + FORMAT_POSITION.format(COUNT_ROW_STATUS, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR))
		self.assertIn(FORMAT_POSITION.format(COUNT_ROW_GAP, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR + FORMAT_POSITION.format(COUNT_ROW_GAP_PANEL, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR, text_write)
		self.assertTrue(text_write.endswith(FORMAT_REGION.format(COUNT_ROW_REGION, 40) + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_RESTORE))

	def test_the_marker_frame_sits_in_the_first_cell_group(self):

		# use to check the animation write

		text_write = module_panels.marker_sequence_build(TICKERS_WORK[2])
		self.assertEqual(visible_text(text_write), SEQUENCE_CURSOR_SAVE + FORMAT_POSITION.format(COUNT_ROW_STATUS, COUNT_COLUMN_FIRST) + FORMAT_MARKER_PANEL.format(TICKERS_WORK[2]) + SEQUENCE_CURSOR_RESTORE)

class RetentionTests(unittest.TestCase):
	def test_the_wording_follows_the_keep_alive_value(self):

		# use to check the retention wording

		for value, text_expected in (
			(-1, LABEL_RETENTION_PERMANENT), ("-1", LABEL_RETENTION_PERMANENT), (0, LABEL_RETENTION_EACH), ("0s", LABEL_RETENTION_EACH),
			(1, f"{LABEL_RETENTION_UNLOADS} 1 second {LABEL_RETENTION_AFTER}"), (30, f"{LABEL_RETENTION_UNLOADS} 30 seconds {LABEL_RETENTION_AFTER}"),
			(300, f"{LABEL_RETENTION_UNLOADS} 5 minutes {LABEL_RETENTION_AFTER}"), ("10m", f"{LABEL_RETENTION_UNLOADS} 10 minutes {LABEL_RETENTION_AFTER}"),
			(3600, f"{LABEL_RETENTION_UNLOADS} 1 hour {LABEL_RETENTION_AFTER}"), ("1h30m", f"{LABEL_RETENTION_UNLOADS} 1 hour 30 minutes {LABEL_RETENTION_AFTER}"),
			(7261, f"{LABEL_RETENTION_UNLOADS} 2 hours 1 minute 1 second {LABEL_RETENTION_AFTER}"), ("1.5s", f"{LABEL_RETENTION_UNLOADS} 1 second {LABEL_RETENTION_AFTER}"),
			("soon", f"{LABEL_RETENTION_UNLOADS} soon {LABEL_RETENTION_AFTER}"),
		):
			self.assertEqual(module_panels.retention_describe(value), text_expected, value)

class LayoutTests(unittest.TestCase):
	def rows_get(self, count_columns, is_chat=False, lines=None, ticks=0):

		# use to build the panel rows of a full update

		harness = PanelsHarness(self, columns=count_columns, is_chat=is_chat, lines=lines)
		harness.server_patch(self, entries=[entry_make()])
		harness.panels.setup()
		harness.written.clear()
		harness.panels.count_ticks = ticks
		harness.panels.panel_draw()
		return harness.written

	def test_the_rows_at_120_columns_hold_critter_panel_and_bar(self):

		# use to check the wide layout

		list_rows = self.rows_get(120)
		self.assertEqual(len(list_rows), COUNT_HEIGHT_PANEL)
		for index_row, text_row in enumerate(list_rows):
			self.assertTrue(text_row.startswith(SEQUENCE_CURSOR_SAVE + SEQUENCE_WRAP_OFF + FORMAT_POSITION.format(COUNT_ROW_PANEL + index_row, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR))
			self.assertTrue(text_row.endswith(SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_RESTORE))
		text_all = "".join(list_rows)
		for text_label in LABELS_PANEL:
			self.assertIn(text_label, text_all)
		self.assertIn(FRAMES_PANEL[0][0] + SEQUENCE_COLOR_RESET, text_all)
		self.assertIn(FRAMES_PANEL[2][1], list_rows[-1])
		self.assertIn(FORMAT_POSITION.format(COUNT_ROW_PANEL, 120), list_rows[0])
		self.assertIn(GLYPHS_BAR[-1], text_all)

		# two bracket pairs in the top row, the panel and the bar, and no room for the sheet

		self.assertEqual(list_rows[0].count(FRAMES_PANEL[0][0]), 2)
		self.assertNotIn(SHEET_VIEWS_CODE[0][1][1], text_all)

	def test_the_rows_at_160_columns_add_the_command_sheet(self):

		# use to check the widest layout

		list_rows = self.rows_get(160)
		text_all = "".join(list_rows)
		for text_command, text_description in SHEET_VIEWS_CODE[0]:
			self.assertIn(text_command, text_all)
			self.assertIn(text_description, text_all)
		self.assertEqual(list_rows[0].count(FRAMES_PANEL[0][0]), 3)

	def test_the_rows_at_80_columns_keep_the_panel_alone_and_clip_its_lines(self):

		# use to check the standard layout

		list_rows = self.rows_get(COUNT_COLUMNS_MINIMUM)
		text_all = "".join(list_rows)
		self.assertNotIn(SHEET_VIEWS_CODE[0][1][1], text_all)
		self.assertNotIn(GLYPHS_BAR[-1], text_all)
		self.assertEqual(list_rows[0].count(FRAMES_PANEL[0][0]), 1)
		self.assertIn(FORMAT_POSITION.format(COUNT_ROW_PANEL, COUNT_COLUMNS_MINIMUM), list_rows[0])
		self.assertIn(LABELS_PANEL[0], text_all)
		self.assertNotIn(MARKER_ELLIPSIS, text_all)

		# spaces shrink first, then a long line is cut with an ellipsis

		self.assertIn(MARKER_ELLIPSIS, "".join(self.rows_get(50)))

	def test_a_narrow_terminal_keeps_the_critter_and_clips_the_panel(self):

		# use to check that narrow terminals fit

		for count_columns in (30, 40, 50, 60):
			for text_row in self.rows_get(count_columns):
				for match in re.finditer(r"\x1b\[(\d+);(\d+)H", text_row):
					self.assertLessEqual(int(match.group(2)), count_columns)
		list_rows_tiny = self.rows_get(COUNT_WIDTH_CRITTER + COUNT_GAP_CRITTER)
		for text_row in list_rows_tiny:
			self.assertEqual(len(re.findall(r"\x1b\[\d+;\d+H", text_row)), 1)

	def test_the_chat_sheet_has_two_views_and_the_code_sheet_three(self):

		# use to check the views change with the frames

		for is_chat, views in ((True, SHEET_VIEWS_CHAT), (False, SHEET_VIEWS_CODE)):
			list_seen = []
			for index_view in range(len(views) + 1):
				text_all = "".join(self.rows_get(160, is_chat=is_chat, ticks=index_view * COUNT_TICKS_VIEW))
				list_seen.append(tuple(text_command for text_command, _ in views[index_view % len(views)] if text_command in text_all))
			self.assertEqual(len(views), 2 if is_chat else 3)
			self.assertEqual(list_seen[0], list_seen[len(views)])
			self.assertNotEqual(list_seen[0], list_seen[1])
		self.assertEqual(module_panels.sheet_widths_find(SHEET_VIEWS_CODE), (len("/configuration") + COUNT_PADDING_COMMAND, len("context occupancy")))

	def test_a_busy_card_shows_the_hint_and_orange_layers(self):

		# use to check the warning

		text_all = "".join(self.rows_get(160, lines={"size": LINE_CACHE_SIZE, "layers": LINE_LAYERS, "free": LINE_CARD_FREE}))
		self.assertIn(module_panels.SEQUENCE_ORANGE + SHEET_HINT[0], text_all)
		self.assertIn(SHEET_HINT[1], text_all)
		self.assertIn(module_panels.SEQUENCE_ORANGE + "34/49 " + LABEL_LAYERS + SEQUENCE_COLOR_RESET, text_all)

	def test_values_are_right_aligned_and_widths_only_grow(self):

		# use to check the label column and the alignment

		list_lines = module_panels.panel_lines_build(["a", "bb", "ccc", "d", "e", "f", "g"], 10)
		self.assertTrue(all(len(text_line) == len(max(LABELS_PANEL, key=len)) + COUNT_PADDING_LABEL + 10 for text_line in list_lines))
		self.assertTrue(list_lines[2].endswith("ccc"))
		self.assertTrue(list_lines[0].startswith(LABELS_PANEL[0] + " " * (len(max(LABELS_PANEL, key=len)) + COUNT_PADDING_LABEL - len(LABELS_PANEL[0]))))
		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[entry_make()])
		harness.panels.setup()
		count_widest = harness.panels.width_value_widest
		harness.server_patch(self, entries=None)
		harness.panels.update()
		self.assertGreaterEqual(harness.panels.width_value_widest, count_widest)

	def test_the_memory_bar_fills_from_the_bottom_left_in_segment_order(self):

		# use to check the bar cells

		list_rows = module_panels.bar_build([100, 100, 0, 100, 0], 1000)
		self.assertEqual(len(list_rows), COUNT_HEIGHT_PANEL)
		self.assertTrue(all(len(visible_text(text_row)) == COUNT_BAR_COLUMNS for text_row in list_rows))
		self.assertTrue(all(text_row.endswith(SEQUENCE_COLOR_RESET) for text_row in list_rows))
		text_bottom = visible_text(list_rows[-1])
		self.assertEqual(text_bottom, GLYPHS_BAR[0] * 15 + GLYPHS_BAR[1] * 7)
		self.assertTrue(list_rows[-1].startswith(FORMAT_COLOR.format(COLORS_BAR[0])))

		# 100 of 1000 bytes is 15 cells of 154, then 15 more and 15 of the fourth segment after the empty third

		list_cells = "".join(visible_text(text_row) for text_row in reversed(list_rows))
		self.assertEqual(list_cells[:15], GLYPHS_BAR[0] * 15)
		self.assertEqual(list_cells[15:31], GLYPHS_BAR[1] * 16)
		self.assertEqual(list_cells[31:46], GLYPHS_BAR[3] * 15)
		self.assertTrue(set(list_cells[46:]) == {GLYPHS_BAR[5]})
		self.assertEqual(module_panels.bar_build([0, 0, 0, 0, 0], 0)[0], FORMAT_COLOR.format(COLORS_BAR[-1]) + GLYPHS_BAR[-1] * COUNT_BAR_COLUMNS + SEQUENCE_COLOR_RESET)

class ValueTests(unittest.TestCase):
	def test_processor_load_comes_from_two_reads_of_the_counters(self):

		# use to check the load share

		with tempfile.TemporaryDirectory() as directory:
			path_stat = os.path.join(directory, "stat")
			file_write(path_stat, TEXT_STAT_FIRST)
			count_total, count_idle = module_panels.processor_read(path_stat)
			self.assertEqual((count_total, count_idle), (1000, 800))
			self.assertEqual(module_panels.load_compute(count_total, count_idle, None, None), 0)
			file_write(path_stat, TEXT_STAT_SECOND)
			count_total_next, count_idle_next = module_panels.processor_read(path_stat)
			self.assertEqual(module_panels.load_compute(count_total_next, count_idle_next, count_total, count_idle), 66)
			self.assertEqual(module_panels.load_compute(count_total, count_idle, count_total, count_idle), 0)
			self.assertEqual(module_panels.processor_read(os.path.join(directory, "missing")), (0, 0))

	def test_memory_and_tenths(self):

		# use to check system memory

		with tempfile.TemporaryDirectory() as directory:
			path_memory = os.path.join(directory, "meminfo")
			file_write(path_memory, TEXT_MEMORY)
			self.assertEqual(module_panels.memory_read(path_memory), (32768000, 16384000))
			self.assertEqual(module_panels.tenths_format(312), "31.2")
			self.assertEqual(module_panels.tenths_format(5), "0.5")
			self.assertEqual(module_panels.memory_read(os.path.join(directory, "missing")), (0, 0))

	def test_sensors_are_found_in_the_stand_in_tree(self):

		# use to check the temperature and card files

		harness = PanelsHarness(self)
		self.assertEqual(module_panels.thermal_find(harness.panels.directory_thermal), os.path.join(harness.panels.directory_thermal, "thermal_zone1", NAME_ZONE_TEMPERATURE))
		self.assertEqual(module_panels.card_find(harness.panels.directory_cards), (os.path.join(harness.panels.directory_cards, "card0", NAME_CARD_TOTAL), os.path.join(harness.panels.directory_cards, "card0", NAME_CARD_USED)))
		self.assertEqual(module_panels.thermal_find(os.path.join(harness.directory, "none")), "")
		self.assertEqual(module_panels.card_find(os.path.join(harness.directory, "none")), ("", ""))

	def test_server_time_sums_the_server_and_its_runners(self):

		# use to check the activity counter

		harness = PanelsHarness(self)
		self.assertEqual(module_panels.server_time_read("123", harness.panels.directory_processes), 5 + 7 + 3 + 4)
		self.assertEqual(module_panels.server_time_read("", harness.panels.directory_processes), 0)
		self.assertEqual(module_panels.server_time_read("999", harness.panels.directory_processes), 0)

	def test_the_runner_is_found_by_its_model_argument_and_its_memory_read(self):

		# use to check the runner

		harness = PanelsHarness(self)
		self.assertEqual(module_panels.runner_find(harness.panels.directory_processes), "900")
		self.assertEqual(module_panels.resident_read(harness.panels.directory_processes, "900"), 3000000 * COUNT_BYTES_KIBIBYTE)
		self.assertEqual(module_panels.resident_read(harness.panels.directory_processes, "901"), 0)

	def test_the_server_log_gives_cache_layers_card_and_tokens(self):

		# use to check journal parsing

		function_run = journal_make({"size": LINE_CACHE_SIZE + "\n", "layers": LINE_LAYERS + "\n", "free": LINE_CARD_FREE + "\n", "tokens": LINE_TOKENS + "\n"})
		count_bytes, count_card, count_cells = module_panels.cache_read(function_run, 7_000_000_000)
		self.assertEqual((count_bytes, count_card, count_cells), (1536 * COUNT_BYTES_MEBIBYTE, 1024 * COUNT_BYTES_MEBIBYTE, 16384))
		command_range = [command for command in function_run.calls if OPTION_JOURNAL_SINCE in command][0]
		self.assertEqual(command_range[command_range.index(OPTION_JOURNAL_SINCE) + 1], FORMAT_JOURNAL_TIME.format(1733841234 - COUNT_SECONDS_BEFORE))
		self.assertEqual(command_range[command_range.index(OPTION_JOURNAL_UNTIL) + 1], FORMAT_JOURNAL_TIME.format(1733841234 + COUNT_SECONDS_AFTER))
		self.assertEqual(module_panels.layers_read(function_run), ("34", "49"))
		self.assertTrue(module_panels.card_busy_read(function_run))
		self.assertEqual(module_panels.tokens_read(function_run, 16384), 800)
		self.assertEqual(module_panels.tokens_read(function_run, 500), 500)

		# another model's cache is dropped, an unreadable log leaves everything empty

		self.assertEqual(module_panels.cache_read(function_run, 1_000_000_000)[:2], (0, 0))
		function_empty = journal_make()
		self.assertEqual(module_panels.cache_read(function_empty, 7_000_000_000), (0, 0, 0))
		self.assertEqual(module_panels.layers_read(function_empty), ("", ""))
		self.assertFalse(module_panels.card_busy_read(function_empty))
		self.assertEqual(module_panels.tokens_read(function_empty, 100), 0)
		function_free = journal_make({"free": "x (4096 MiB, 3000 MiB free)"})
		self.assertFalse(module_panels.card_busy_read(function_free))
		function_cache_line = journal_make({"tokens": LINE_CACHE_SIZE})
		self.assertEqual(module_panels.tokens_read(function_cache_line, 100), 0)

	def test_a_command_that_fails_reads_as_empty(self):

		# use to check the command runner

		self.assertEqual(module_panels.command_run(["this-command-does-not-exist-here"]), "")
		self.assertEqual(module_panels.command_run([sys.executable, "-c", "print('x')"]).strip(), "x")

	def test_the_running_models_answer_is_read(self):

		# use to check the ps parsing

		list_models = [entry_make(), {"name": "other", "size": 1}]
		self.assertEqual(module_panels.running_parse(list_models, NAME_MODEL), (2, 6_000_000_000, 4_000_000_000, 16384, COUNT_EXPIRY_PERMANENT))
		self.assertEqual(module_panels.running_parse(list_models, "missing"), (2, 0, 0, 0, 0))
		self.assertEqual(module_panels.running_parse([], NAME_MODEL), (0, 0, 0, 0, 0))
		self.assertEqual(module_panels.expiry_read("2026-12-10T10:00:00.123456789+00:00"), 1796896800)
		self.assertEqual(module_panels.expiry_read("not a date"), 0)
		self.assertEqual(module_panels.expiry_read(None), 0)

	def test_the_server_answers_are_read_over_http(self):

		# use to check the new server reads against a local stand-in

		class Handler(BaseHTTPRequestHandler):
			def log_message(self, *arguments):

				# use to keep requests quiet

				pass

			def do_GET(self):

				# use to answer the two paths

				if self.path == module_ollama.PATH_RUNNING:
					self.send_response(200)
					self.end_headers()
					self.wfile.write(json.dumps({"models": [entry_make()]}).encode())
				elif self.path == module_ollama.PATH_VERSION:
					self.send_response(200)
					self.end_headers()
					self.wfile.write(b'{"version":"0.12.3"}')
				else:
					self.send_response(404)
					self.end_headers()

		server = HTTPServer(("127.0.0.1", 0), Handler)
		threading.Thread(target=server.serve_forever, daemon=True).start()
		self.addCleanup(server.server_close)
		self.addCleanup(server.shutdown)
		configuration = {"host": f"http://127.0.0.1:{server.server_address[1]}"}
		self.assertEqual(module_ollama.models_running_read(configuration, 2), [entry_make()])
		self.assertEqual(module_ollama.version_read(configuration, 2), "0.12.3")
		self.assertIsNone(module_ollama.models_running_read({"host": "http://127.0.0.1:1"}, 1))
		self.assertEqual(module_ollama.version_read({"host": "http://127.0.0.1:1"}, 1), "")

class UpdateTests(unittest.TestCase):
	def panels_loaded(self, lines=None, entries=None, **options):

		# use to set up a screen with a loaded model

		harness = PanelsHarness(self, lines=lines, **options)
		harness.server_patch(self, entries=entries if entries is not None else [entry_make()])
		return harness

	def test_a_loaded_model_fills_every_row(self):

		# use to check the panel values from stand-in sources

		harness = self.panels_loaded({"size": LINE_CACHE_SIZE, "layers": LINE_LAYERS, "free": LINE_CARD_FREE, "tokens": LINE_TOKENS})
		harness.panels.setup()
		harness.panels.update()
		list_values = [text_line[len(max(LABELS_PANEL, key=len)) + COUNT_PADDING_LABEL:].strip() for text_line in harness.panels.list_panel]
		self.assertEqual(list_values[0], SEPARATOR_VALUES.join(["qwen3", "35B", "Q4_K_M"]))
		self.assertEqual(list_values[1], f"16384 {LABEL_TOKENS}{SEPARATOR_VALUES}4 {LABEL_THREADS}{SEPARATOR_VALUES}34/49 {LABEL_LAYERS}")

		# the runner's 3,072,000,000 bytes and the card's 4,000,000,000 make the size 7.1 GB

		self.assertEqual(list_values[2], SEPARATOR_VALUES.join([LABEL_LOADED, f"7.1 {UNIT_GIGABYTE}", f"43{UNIT_SHARE} {NAME_PROCESSOR}", f"57{UNIT_SHARE} {NAME_GRAPHICS}"]))
		self.assertEqual(list_values[3], f"0{UNIT_SHARE} {LABEL_LOAD}{SEPARATOR_VALUES}45{UNIT_TEMPERATURE}")
		self.assertEqual(list_values[4], f"15.6{SEPARATOR_MEMORY}31.2 {UNIT_GIGABYTE} {LABEL_MEMORY_USED}{SEPARATOR_VALUES}2.5{SEPARATOR_MEMORY}4.0 {UNIT_GIGABYTE} {LABEL_CARD}")
		self.assertEqual(list_values[5], f"{NAME_SERVER} 0.12.3{SEPARATOR_VALUES}127.0.0.1:11434")
		self.assertTrue(list_values[6].startswith(f"{module_panels.retention_describe(600)}{SEPARATOR_VALUES}{harness.panels.time_start}{SEPARATOR_VALUES}00:00:0"))
		self.assertTrue(harness.panels.state_loaded)
		self.assertTrue(harness.panels.state_card_busy)
		self.assertEqual(harness.panels.list_warnings, [f"34/49 {LABEL_LAYERS}"])
		self.assertEqual(len(harness.panels.list_bar), COUNT_HEIGHT_PANEL)

	def test_the_second_read_shows_the_load_since_the_first(self):

		# use to check the processor figure over two updates

		harness = self.panels_loaded()
		harness.panels.setup()
		file_write(harness.path_stat, TEXT_STAT_SECOND)
		harness.panels.update()
		self.assertIn(f"66{UNIT_SHARE} {LABEL_LOAD}", harness.panels.list_panel[3])

	def test_the_threads_setting_wins_over_the_model_file(self):

		# use to check the thread count shown

		harness = self.panels_loaded(configuration={"threads": 6})
		harness.panels.setup()
		self.assertIn(f"6 {LABEL_THREADS}", harness.panels.list_panel[1])
		harness_default = self.panels_loaded(entries=[])
		harness_default.server_patch(self, entries=[], show={"details": {}, "model_info": {}})
		harness_default.panels.setup()
		self.assertIn(f"{LABEL_THREADS_DEFAULT} {LABEL_THREADS}", harness_default.panels.list_panel[1])

	def test_no_model_loaded_and_no_server(self):

		# use to check the idle and down values

		harness = self.panels_loaded(entries=[])
		harness.panels.setup()
		self.assertIn(LABEL_NOT_LOADED, harness.panels.list_panel[2])
		self.assertFalse(harness.panels.state_loaded)
		harness.server_patch(self, entries=None)
		harness.panels.update()
		self.assertIn(LABEL_SERVER_DOWN, harness.panels.list_panel[2])
		self.assertEqual(harness.panels.list_warnings, [])

	def test_a_login_preload_in_progress_reads_as_preloading(self):

		# use to check the activating state

		harness = self.panels_loaded({"active": STATE_ACTIVATING + "\n"})
		harness.panels.setup()
		self.assertIn(LABEL_PRELOADING, harness.panels.list_panel[2])
		self.assertFalse(harness.panels.state_loaded)

	def test_the_log_is_read_once_for_each_load(self):

		# use to check that the cache lines come only when the load changes

		harness = self.panels_loaded({"size": LINE_CACHE_SIZE, "tokens": LINE_TOKENS})
		harness.panels.setup()
		harness.panels.update()
		count_size = sum(1 for command in harness.function_run.calls if command[-1] == GREP_CACHE_SIZE)
		count_tokens = sum(1 for command in harness.function_run.calls if command[-1] == GREP_TOKENS)
		self.assertEqual(count_size, 1)
		self.assertEqual(count_tokens, 2)

	def test_the_model_name_follows_the_downloaded_model_behind_a_build(self):

		# use to check the base name

		information = {"details": {}, "model_info": {KEY_ARCHITECTURE: "qwen3"}, "modelfile": "FROM /blobs/sha256-abc\nPARAMETER x 1"}
		parents = {"ada:latest": "qwen3.6:35b-a3b-coding", "qwen3.6:35b-a3b-coding": "", "other:1": ""}
		other_files = {"qwen3.6:35b-a3b-coding": "FROM /blobs/sha256-abc", "other:1": "FROM /blobs/sha256-zzz"}
		harness = self.panels_loaded()
		harness.server_patch(self, entries=[entry_make()], show=information, parents=parents)
		with mock.patch.object(module_ollama, "model_show", side_effect=lambda configuration, name, seconds=10: information if name == NAME_MODEL else {"modelfile": other_files[name]}):
			harness.panels.setup()
		self.assertTrue(harness.panels.text_model.startswith("qwen3.6:35b-a3b-coding"))

		# a downloaded model shows its own name without latest

		parents_own = {"plain:latest": ""}
		harness_own = self.panels_loaded()
		harness_own.configuration["model"] = "plain:latest"
		harness_own.server_patch(self, entries=[], show={"details": {}, "model_info": {KEY_ARCHITECTURE: "x"}, "modelfile": "FROM /blobs/sha256-abc"}, parents=parents_own)
		harness_own.panels.setup()
		self.assertEqual(harness_own.panels.text_model, "plain")

class TimingTests(unittest.TestCase):
	def test_values_refresh_every_2_seconds_while_busy_and_every_6_when_idle(self):

		# use to check the refresh cycle

		list_busy = [count_tick for count_tick in range(1, 49) if module_panels.refresh_remainder(count_tick, False, 0) == 0]
		list_working = [count_tick for count_tick in range(1, 49) if module_panels.refresh_remainder(count_tick, True, COUNT_TIME_WORKING + 1) == 0]
		list_idle = [count_tick for count_tick in range(1, 49) if module_panels.refresh_remainder(count_tick, True, COUNT_TIME_WORKING) == 0]
		self.assertEqual(list_busy, list(range(COUNT_FRAMES_STATUS, 49, COUNT_FRAMES_STATUS)))
		self.assertEqual(list_working, list_busy)
		self.assertEqual(list_idle, [COUNT_FRAMES_IDLE, 2 * COUNT_FRAMES_IDLE])
		self.assertAlmostEqual(COUNT_FRAMES_STATUS * SECONDS_PANEL_FRAME, 2)
		self.assertAlmostEqual(COUNT_FRAMES_IDLE * SECONDS_PANEL_FRAME, 6)

	def test_the_critter_walks_while_loading_talks_while_working_and_rests_while_idle(self):

		# use to check the poses

		self.assertEqual(module_panels.critter_state(2, False, 0, 0)[2], "left")
		self.assertEqual(module_panels.critter_state(3, False, 0, 0)[2], "right")
		index_talk = 0
		list_mouths = []
		for _ in range(len(PATTERN_MOUTH) + 1):
			_, _, _, index_mouth, index_talk = module_panels.critter_state(1, True, COUNT_TIME_WORKING + 1, index_talk)
			list_mouths.append(index_mouth)
		self.assertEqual(list_mouths[:len(PATTERN_MOUTH)], list(PATTERN_MOUTH))
		self.assertEqual(list_mouths[-1], PATTERN_MOUTH[0])
		self.assertEqual(module_panels.critter_state(COUNT_TICKS_BLINK, True, 0, 0)[:4], ("up" if COUNT_TICKS_BLINK % COUNT_TICKS_ANTENNA not in (0, COUNT_TICK_WIGGLE_LAST) else "wiggle", "shut", "stand", 0))
		self.assertEqual(module_panels.critter_state(COUNT_TICKS_ANTENNA, True, 0, 0)[0], "wiggle")
		self.assertEqual(module_panels.critter_state(COUNT_TICKS_ANTENNA + COUNT_TICK_WIGGLE_LAST, True, 0, 0)[0], "wiggle")
		self.assertEqual(module_panels.critter_state(COUNT_TICKS_ANTENNA + 1, True, 0, 0)[0], "up")

	def test_a_tick_updates_only_on_the_cycle_and_draws_the_marker_every_time(self):

		# use to check the tick

		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		harness.written.clear()
		with mock.patch.object(harness.panels, "update", wraps=harness.panels.update) as update_mock:
			for _ in range(COUNT_FRAMES_STATUS):
				harness.panels.tick()
		self.assertEqual(update_mock.call_count, 1)
		list_markers = [text_write for text_write in harness.written if text_write.startswith(SEQUENCE_CURSOR_SAVE + FORMAT_POSITION.format(COUNT_ROW_STATUS, COUNT_COLUMN_FIRST) + module_panels.SEQUENCE_LAVENDER + "[ ")]
		self.assertEqual(len(list_markers), COUNT_FRAMES_STATUS)
		self.assertIn(TICKERS_WAIT[0], list_markers[0])
		self.assertIn(TICKERS_WAIT[1], list_markers[1])

	def test_the_marker_runs_the_work_frames_while_the_server_time_grows(self):

		# use to check the activity

		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		harness.written.clear()
		file_write(os.path.join(harness.panels.directory_processes, "123", NAME_FILE_STAT), TEXT_SERVER_STAT.replace(" 5 7 ", " 55 7 "))
		harness.panels.tick()
		self.assertIn(TICKERS_WORK[0], harness.written[-1])

	def test_a_thread_runs_until_it_is_stopped(self):

		# use to check the drawing thread with stand-ins

		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[])
		with mock.patch.object(module_panels, "SECONDS_PANEL_FRAME", 0.01):
			harness.panels.thread = threading.Thread(target=harness.panels.run, daemon=True)
			harness.panels.thread.start()
			self.assertTrue(harness.panels.event_ready.wait(5))
			count_first = len(harness.written)
			harness.panels.stop(0)
		self.assertGreaterEqual(count_first, 1 + COUNT_HEIGHT_PANEL)
		self.assertFalse(harness.panels.thread.is_alive())
		self.assertTrue(harness.written[-1].startswith(SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET))

class ResizeTests(unittest.TestCase):
	def test_a_new_size_clears_the_rows_draws_again_and_asks_for_a_repaint(self):

		# use to check the resize handling

		harness = PanelsHarness(self, columns=120, rows=40)
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		harness.written.clear()
		harness.size = (30, 90)
		with mock.patch.object(module_panels, "SECONDS_PANEL_SETTLE", 0.01):
			harness.panels.tick()
		self.assertEqual(harness.panels.size_last, (30, 90))
		self.assertEqual(harness.repaints, [True])
		text_clear = SEQUENCE_CURSOR_SAVE + "".join(FORMAT_POSITION.format(count_row, COUNT_COLUMN_FIRST) + SEQUENCE_LINE_CLEAR for count_row in range(COUNT_ROW_STATUS, COUNT_ROW_SESSION)) + SEQUENCE_HISTORY_CLEAR + SEQUENCE_CURSOR_RESTORE
		self.assertEqual(harness.written[0], text_clear)
		self.assertIn(FORMAT_REGION.format(COUNT_ROW_REGION, 30), harness.written[1])
		self.assertEqual(len(visible_text(harness.written[1].split(SEQUENCE_LINE_CLEAR)[1].split(FORMAT_POSITION.format(COUNT_ROW_GAP, COUNT_COLUMN_FIRST))[0])), 90)
		text_rows = "".join(harness.written[2:])
		self.assertIn(FORMAT_POSITION.format(COUNT_ROW_PANEL, 90), text_rows)

	def test_the_size_must_settle_before_the_screen_follows(self):

		# use to check the settle wait

		harness = PanelsHarness(self, columns=120)
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		list_sizes = [(40, 100), (40, 90), (40, 80), (40, 80)]
		harness.panels.size_read = lambda: list_sizes.pop(0) if len(list_sizes) > 1 else list_sizes[0]
		with mock.patch.object(module_panels, "SECONDS_PANEL_SETTLE", 0.01):
			self.assertTrue(harness.panels.resize_handle())
		self.assertEqual(harness.panels.size_last, (40, 80))

	def test_an_unchanged_size_does_nothing(self):

		# use to check no resize

		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		harness.written.clear()
		self.assertFalse(harness.panels.resize_handle())
		self.assertEqual(harness.written, [])
		self.assertEqual(harness.repaints, [])

class WriteTests(unittest.TestCase):
	def test_every_write_goes_through_the_shared_lock(self):

		# use to check the lock

		harness = PanelsHarness(self)
		list_locked = []
		harness.panels.output = lambda text: list_locked.append(module_screen.LOCK_WRITE.locked())
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		harness.panels.tick()
		self.assertTrue(list_locked)
		self.assertTrue(all(list_locked))

	def test_a_write_waits_for_the_lock_holder(self):

		# use to check that the screen never writes inside another writer

		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[])
		module_screen.LOCK_WRITE.acquire()
		thread = threading.Thread(target=harness.panels.status_draw, daemon=True)
		thread.start()
		thread.join(0.2)
		self.assertTrue(thread.is_alive())
		self.assertEqual(harness.written, [])
		module_screen.LOCK_WRITE.release()
		thread.join(5)
		self.assertEqual(len(harness.written), 1)

	def test_held_panels_draw_nothing_and_come_back_whole(self):

		# use to check the pager hold

		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		harness.written.clear()
		harness.panels.hold()
		harness.panels.tick()
		harness.panels.status_draw()
		self.assertEqual(harness.written, [])
		harness.panels.release()
		harness.panels.tick()
		self.assertTrue(any(FORMAT_REGION.format(COUNT_ROW_REGION, 40) in text_write for text_write in harness.written))
		self.assertGreaterEqual(len(harness.written), COUNT_HEIGHT_PANEL + 2)

	def test_lending_the_screen_holds_and_releases_the_panels(self):

		# use to check the lend

		harness = PanelsHarness(self)
		state_previous = dict(module_screen.state_screen)
		self.addCleanup(module_screen.state_screen.update, state_previous)
		module_screen.state_screen["panels"] = harness.panels
		with module_screen.screen_lent():
			self.assertTrue(harness.panels.is_held)
		self.assertFalse(harness.panels.is_held)
		self.assertTrue(harness.panels.is_refresh_forced)

	def test_a_failing_read_never_ends_the_drawing(self):

		# use to check that errors stay inside the thread

		harness = PanelsHarness(self)
		harness.server_patch(self, entries=[])
		harness.panels.setup()
		with mock.patch.object(harness.panels, "update", side_effect=RuntimeError("broken")), mock.patch.object(module_panels, "SECONDS_PANEL_FRAME", 0.01):
			harness.panels.count_ticks = COUNT_FRAMES_STATUS - 1
			harness.panels.thread = threading.Thread(target=harness.panels.run, daemon=True)
			harness.panels.thread.start()
			harness.panels.event_ready.wait(5)
			harness.panels.stop(0)
		self.assertFalse(harness.panels.thread.is_alive())

class EndingTests(unittest.TestCase):
	def test_the_end_resets_the_region_and_clears_the_screen(self):

		# use to check a normal end

		harness = PanelsHarness(self)
		harness.panels.stop(0)
		self.assertEqual(harness.written, [SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET + SEQUENCE_CURSOR_RESTORE + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_SHOW + SEQUENCE_SCREEN_CLEAR])
		harness.panels.stop(0)
		self.assertEqual(len(harness.written), 1)

	def test_a_refusal_leaves_the_screen_readable(self):

		# use to check the refused start

		harness = PanelsHarness(self)
		harness.panels.stop(CODE_EXIT_REFUSED)
		self.assertEqual(harness.written, [SEQUENCE_CURSOR_SAVE + SEQUENCE_REGION_RESET + SEQUENCE_CURSOR_RESTORE + SEQUENCE_WRAP_ON + SEQUENCE_CURSOR_SHOW])

	def test_nothing_is_drawn_after_the_end(self):

		# use to check that a late draw is dropped

		harness = PanelsHarness(self)
		harness.panels.stop(0)
		harness.written.clear()
		harness.panels.status_draw()
		harness.panels.marker_draw()
		self.assertEqual(harness.written, [])

	def test_the_terminal_settings_come_back(self):

		# use to check the echo restore with stand-in streams

		harness = PanelsHarness(self)
		harness.panels.settings_terminal = ["saved"]
		with mock.patch.object(module_panels, "echo_restore") as restore_mock:
			harness.panels.stop(0)
		restore_mock.assert_called_once_with(["saved"])

	def test_the_screen_opens_clear_with_the_cursor_below_the_session_line(self):

		# use to check the first write

		harness = PanelsHarness(self, columns=100, rows=30)
		with mock.patch.object(sys, "stdin") as stdin_mock:
			stdin_mock.isatty.return_value = False
			harness.panels.screen_open()
		self.assertEqual(len(harness.written), 1)
		self.assertTrue(harness.written[0].startswith(SEQUENCE_SCREEN_CLEAR + SEQUENCE_CURSOR_SAVE))
		self.assertIn(LABEL_PANEL_LOADING, harness.written[0])
		self.assertTrue(harness.written[0].endswith(FORMAT_POSITION.format(COUNT_ROW_OUTPUT, COUNT_COLUMN_FIRST)))
		self.assertEqual(COUNT_ROW_OUTPUT, COUNT_ROW_SESSION + 2)

	def test_the_real_write_goes_to_the_terminal_descriptor_in_one_go(self):

		# use to check the terminal write

		list_writes = []
		with mock.patch("os.write", side_effect=lambda descriptor, data: list_writes.append(data) or len(data)), mock.patch.object(sys.__stdout__, "fileno", return_value=99):
			module_screen.terminal_write("a" + SEQUENCE_CURSOR_SAVE)
		self.assertEqual(list_writes, [("a" + SEQUENCE_CURSOR_SAVE).encode()])

class SettingTests(unittest.TestCase):
	def test_panels_default_to_on_and_the_option_turns_them_off(self):

		# use to check the setting and its option

		self.assertTrue(module_configuration.DEFAULTS["panels"])
		self.assertEqual(module_configuration.PROFILE_OPTIONS["panels"][0], "boolean")
		self.assertEqual(command_line.arguments_parse([]).panels, None)
		self.assertIs(command_line.arguments_parse(["--panels", "false"]).panels, False)
		self.assertIs(command_line.arguments_parse(["--panels", "true"]).panels, True)
		with Environment():
			self.assertTrue(module_configuration.configuration_load(None, command_line.overrides_collect(command_line.arguments_parse([])))[0]["panels"])
			self.assertFalse(module_configuration.configuration_load(None, command_line.overrides_collect(command_line.arguments_parse(["--panels", "false"])))[0]["panels"])
			with self.assertRaises(module_configuration.ConfigurationError) as context:
				module_configuration.configuration_load(None, {"panels": "yes"})
			self.assertIn(ERROR_SETTING_PANELS, str(context.exception))

	def test_the_settings_file_can_turn_the_panels_off(self):

		# use to check the file

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump({"panels": False}, handle)
			self.assertFalse(module_configuration.configuration_load()[0]["panels"])

	def test_threads_above_the_logical_processors_are_refused(self):

		# use to check the thread range

		with Environment(), mock.patch.object(module_configuration, "threads_limit_read", return_value=8):
			self.assertEqual(module_configuration.configuration_load(None, {"threads": 8})[0]["threads"], 8)
			self.assertEqual(module_configuration.configuration_load(None, {"threads": 0})[0]["threads"], 0)
			with self.assertRaises(module_configuration.ConfigurationError) as context:
				module_configuration.configuration_load(None, {"threads": 9})
			self.assertIn(ERROR_SETTING_THREADS.format(8), str(context.exception))
			self.assertIn("'threads'", str(context.exception))
		self.assertGreaterEqual(module_configuration.threads_limit_read(), 1)

class StartTests(unittest.TestCase):
	def arguments_get(self, *options):

		# use to parse a command line

		return command_line.arguments_parse(list(options))

	def test_plain_runs_never_start_the_panels(self):

		# use to check each plain case on a terminal

		with Environment(), mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.object(sys.stdout, "isatty", return_value=True), \
				mock.patch.object(command_line, "panels_start") as start_mock, mock.patch.object(command_line.CommandLine, "run", return_value=0):
			for options in (["-p", "hello"], ["--preload"], ["--unload"], ["--sessions"], ["--configuration"]):
				with mock.patch.object(command_line, "models_unload_run", return_value=0), mock.patch.object(command_line, "model_preload_wait", return_value=0), \
						mock.patch.object(command_line, "sessions_print", return_value=0), mock.patch.object(command_line, "configuration_print", return_value=0):
					command_line.main(options)
			start_mock.assert_not_called()
			command_line.main([])
			start_mock.assert_called_once()

	def test_the_start_needs_a_terminal_on_input_and_output(self):

		# use to check the terminal rule

		with Environment():
			arguments = self.arguments_get()
			overrides = command_line.overrides_collect(arguments)
			for is_input, is_output in ((False, True), (True, False), (False, False)):
				with mock.patch.object(sys.stdin, "isatty", return_value=is_input), mock.patch.object(sys.stdout, "isatty", return_value=is_output):
					self.assertIsNone(command_line.panels_start(arguments, overrides))

	def test_the_setting_optimize_and_a_small_terminal_keep_it_plain(self):

		# use to check the other plain cases

		with Environment(), mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.object(sys.stdout, "isatty", return_value=True), \
				mock.patch.object(command_line, "screen_redraw_setup", return_value=True) as setup_mock, mock.patch.object(module_panels.Panels, "start") as start_mock:
			arguments = self.arguments_get("--panels", "false")
			self.assertIsNone(command_line.panels_start(arguments, command_line.overrides_collect(arguments)))
			arguments = self.arguments_get("-o")
			self.assertIsNone(command_line.panels_start(arguments, command_line.overrides_collect(arguments)))
			arguments = self.arguments_get()
			with mock.patch.object(module_panels, "size_read_default", return_value=(COUNT_ROWS_MINIMUM - 1, 100)):
				self.assertIsNone(command_line.panels_start(arguments, command_line.overrides_collect(arguments)))
			with mock.patch.object(module_panels, "size_read_default", return_value=None):
				self.assertIsNone(command_line.panels_start(arguments, command_line.overrides_collect(arguments)))
			setup_mock.assert_not_called()
			start_mock.assert_not_called()
			with mock.patch.object(module_panels, "size_read_default", return_value=(COUNT_ROWS_MINIMUM, 100)):
				self.assertIsInstance(command_line.panels_start(arguments, command_line.overrides_collect(arguments)), module_panels.Panels)
			start_mock.assert_called_once()

	def test_a_broken_configuration_is_left_to_the_session_to_report(self):

		# use to check the unreadable file

		with Environment() as environment, mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.object(sys.stdout, "isatty", return_value=True):
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				handle.write("{broken")
			arguments = self.arguments_get()
			self.assertIsNone(command_line.panels_start(arguments, command_line.overrides_collect(arguments)))

	def test_the_screen_ends_even_when_the_session_fails(self):

		# use to check the end on an error and on a refusal

		for code_exit, error in ((0, None), (CODE_EXIT_REFUSED, None), (None, RuntimeError("boom"))):
			panels_mock = mock.Mock()
			with Environment(), mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.object(command_line, "panels_start", return_value=panels_mock), \
					mock.patch.object(command_line.CommandLine, "run", side_effect=error, return_value=code_exit):
				if error:
					with self.assertRaises(RuntimeError):
						command_line.main([])
					panels_mock.stop.assert_called_once_with(command_line.CODE_FAILED)
				else:
					self.assertEqual(command_line.main([]), code_exit)
					panels_mock.stop.assert_called_once_with(code_exit)

	def test_the_session_follows_a_new_place_in_the_panels(self):

		# use to check the configuration hand over

		panels_mock = mock.Mock()
		state_previous = dict(module_screen.state_screen)
		self.addCleanup(module_screen.state_screen.update, state_previous)
		module_screen.state_screen["panels"] = panels_mock
		with Environment() as environment:
			application = command_line.CommandLine(self.arguments_get(), {}, {}, mock.Mock(), environment.directory_workspace, True)
			application.place_set(({"model": "next"}, None, "", mock.Mock(), mock.Mock()))
		self.assertEqual(panels_mock.configuration, {"model": "next"})

class RemovedCooperationTests(unittest.TestCase):
	def test_no_environment_variable_cooperation_is_left(self):

		# use to check that the wrapper variables are gone

		for name_module in ("screen.py", "terminal.py", "terminal_input.py", "command_line.py", "panels.py"):
			with open(os.path.join(ROOT, "source", "ada_agent", name_module), encoding="utf-8") as handle:
				text_source = handle.read()
			self.assertNotIn("ADA_ROW_SESSION", text_source, name_module)
			self.assertNotIn("ADA_PID_PANELS", text_source, name_module)
		self.assertFalse(hasattr(module_screen, "NAME_ROW_SESSION"))
		self.assertFalse(hasattr(module_screen, "NAME_PID_PANELS"))
		self.assertFalse(hasattr(module_screen, "panels_signal"))

class CompletionTests(unittest.TestCase):
	FILE_COMPLETION = os.path.join(ROOT, "resources", "completion", "ada")

	def completion_run(self, text_line, files=None):

		# use to complete a line with stand-ins for ada, curl and ollama

		with tempfile.TemporaryDirectory() as directory:
			directory_bin = os.path.join(directory, "bin")
			os.makedirs(directory_bin)
			file_write(os.path.join(directory_bin, "ada"), "#!/bin/bash\nprintf '%s\\n' 'usage: ada' '  -h, --help  show help' '  --workspace WORKSPACE, -w WORKSPACE' '  --model MODEL, -m MODEL' '  --chat, -a  chat' '  --optimize [MODE], -o [MODE]' '  --system-file TEXT' '  --root DIRECTORY'\n")
			file_write(os.path.join(directory_bin, "curl"), "#!/bin/bash\nprintf '%s' '{\"models\":[{\"name\":\"ada:latest\",\"model\":\"ada:latest\"},{\"name\":\"qwen3.6:35b-a3b-coding\",\"model\":\"x\"}]}'\n")
			file_write(os.path.join(directory_bin, "ollama"), "#!/bin/bash\nprintf '%s\\n' 'NAME ID SIZE' 'listed:1 abc 1GB'\n")
			for name_file in ("ada", "curl", "ollama"):
				os.chmod(os.path.join(directory_bin, name_file), 0o755)
			os.makedirs(os.path.join(directory, "work", "directory_one"))
			file_write(os.path.join(directory, "work", "file_one.txt"), "x")
			for name_file in files or []:
				file_write(os.path.join(directory, "work", name_file), "x")
			text_script = f'source "{self.FILE_COMPLETION}"\nCOMP_LINE={text_line!r}\nCOMP_POINT=${{#COMP_LINE}}\n_ada_complete\nprintf "%s\\n" "${{COMPREPLY[@]}}"\n'
			result = subprocess.run(["bash", "-c", text_script], capture_output=True, text=True, cwd=os.path.join(directory, "work"), env={**os.environ, "PATH": directory_bin + os.pathsep + os.environ["PATH"]})
		self.assertEqual(result.returncode, 0, result.stderr)
		return result.stdout.split()

	def test_the_file_is_valid_bash(self):

		# use to check the syntax

		result = subprocess.run(["bash", "-n", self.FILE_COMPLETION], capture_output=True, text=True)
		self.assertEqual(result.returncode, 0, result.stderr)
		with open(self.FILE_COMPLETION) as handle:
			self.assertIn("complete -F _ada_complete ada", handle.read())

	def test_directories_after_root_and_files_after_system_file(self):

		# use to check the path words

		self.assertEqual(self.completion_run("ada --root directory"), ["directory_one"])
		self.assertEqual(self.completion_run("ada --system-file file"), ["file_one.txt"])

	def test_words_after_optimize_and_statistics(self):

		# use to check the fixed words

		self.assertEqual(self.completion_run("ada -o "), ["model", "context"])
		self.assertEqual(self.completion_run("ada --optimize co"), ["context"])
		self.assertEqual(self.completion_run("ada -i "), ["json", "text"])
		self.assertEqual(self.completion_run("ada --statistics j"), ["json"])

	def test_options_come_from_the_help(self):

		# use to check the option list

		self.assertEqual(self.completion_run("ada --m"), ["--model"])
		self.assertEqual(self.completion_run("ada --w"), ["--workspace"])
		self.assertEqual(sorted(self.completion_run("ada --")), ["--chat", "--help", "--model", "--optimize", "--root", "--system-file", "--workspace"])

	def test_models_come_from_the_api_and_the_colon_prefix_is_dropped(self):

		# use to check the model names

		self.assertEqual(self.completion_run("ada q"), ["qwen3.6:35b-a3b-coding"])
		self.assertEqual(self.completion_run("ada qwen3.6:35"), ["35b-a3b-coding"])
		self.assertEqual(sorted(self.completion_run("ada ")), ["ada:latest", "qwen3.6:35b-a3b-coding"])

	def test_models_come_from_the_command_when_the_server_does_not_answer(self):

		# use to check the fallback

		with tempfile.TemporaryDirectory() as directory:
			directory_bin = os.path.join(directory, "bin")
			os.makedirs(directory_bin)
			file_write(os.path.join(directory_bin, "curl"), "#!/bin/bash\nexit 7\n")
			file_write(os.path.join(directory_bin, "ollama"), "#!/bin/bash\nprintf '%s\\n' 'NAME ID SIZE' 'listed:1 abc 1GB'\n")
			for name_file in ("curl", "ollama"):
				os.chmod(os.path.join(directory_bin, name_file), 0o755)
			text_script = f'source "{self.FILE_COMPLETION}"\nCOMP_LINE="ada li"\nCOMP_POINT=${{#COMP_LINE}}\n_ada_complete\nprintf "%s\\n" "${{COMPREPLY[@]}}"\n'
			result = subprocess.run(["bash", "-c", text_script], capture_output=True, text=True, env={**os.environ, "PATH": directory_bin + os.pathsep + os.environ["PATH"]})
		self.assertEqual(result.stdout.split(), ["listed:1"])

class PlainScreenTests(unittest.TestCase):
	def test_run_in_a_pipe_draws_no_panels(self):

		# use to check a piped run with the setting on, no terminal on input or output

		with Environment() as environment:
			with open(os.path.join(environment.directory_configuration, "configuration.json"), "w") as handle:
				json.dump({"roots": [environment.directory_root], "host": "http://127.0.0.1:1", "color": "never", "preload_seconds": 0, "context": 4096}, handle)
			environment_variables = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": environment.directory_configuration, "ADA_DATA_DIRECTORY": environment.directory_data}
			result = subprocess.run([sys.executable, os.path.join(ROOT, "ada"), "-w", environment.directory_root], input="/exit\n", capture_output=True, text=True, env=environment_variables, timeout=60)
		self.assertNotIn(SEQUENCE_SCREEN_CLEAR, result.stdout + result.stderr)
		self.assertNotIn(FORMAT_REGION.format(COUNT_ROW_REGION, 24), result.stdout + result.stderr)
		self.assertNotIn(LABEL_PANEL_LOADING, result.stdout + result.stderr)

if __name__ == "__main__":
	unittest.main()
