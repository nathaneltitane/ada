# web page fetching and search

from __future__ import annotations

import html
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from . import __version__
from .messages import (DETAIL_WEB_BARE_NAME, DETAIL_WEB_RANGE, ERROR_WEB_HOST_UNKNOWN, ERROR_WEB_NOT_TEXT, ERROR_WEB_NO_HOST, ERROR_WEB_PRIVATE, ERROR_WEB_SCHEME,
	ERROR_WEB_STATUS, ERROR_WEB_TIMEOUT, ERROR_WEB_UNREACHABLE, MESSAGE_WEB_MORE, RESULT_SEARCH_NO_LINKS, RESULT_WEB_EMPTY)

# largest page read

BYTES_PAGE = 3_000_000

# seconds for one request

SECONDS_TIMEOUT = 20

# most redirects followed

COUNT_REDIRECTS = 5

# characters of text per call

CHARACTERS_PAGE = 20_000

NAMES_BLOCK = {"p", "div", "br", "li", "ul", "ol", "tr", "table", "section", "article", "header", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote", "dd", "dt", "hr"}
NAMES_SKIP = {"script", "style", "noscript", "template", "svg", "head"}

# refused web request

class WebError(Exception):
	pass

def address_check(url: str) -> None:

	# use to refuse local and private addresses

	parsed = urllib.parse.urlparse(url)
	if parsed.scheme not in ("http", "https"):
		raise WebError(ERROR_WEB_SCHEME.format(parsed.scheme or DETAIL_WEB_BARE_NAME))
	if not parsed.hostname:
		raise WebError(ERROR_WEB_NO_HOST)
	try:
		addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
	except socket.gaierror as error:
		raise WebError(ERROR_WEB_HOST_UNKNOWN.format(parsed.hostname, error.strerror))

	# every resolved address must be public

	for entry in addresses:
		address = ipaddress.ip_address(entry[4][0].split("%")[0])
		if not address.is_global or address.is_multicast:
			raise WebError(ERROR_WEB_PRIVATE.format(parsed.hostname, address))

# redirects checked hop by hop

class RedirectChecked(urllib.request.HTTPRedirectHandler):
	max_redirections = COUNT_REDIRECTS

	def redirect_request(self, request, handle, code, message, headers, url_new):

		# use to check each redirect target

		address_check(url_new)
		return super().redirect_request(request, handle, code, message, headers, url_new)

def page_get(url: str) -> tuple[str, str, str]:

	# use to download one page

	address_check(url)
	opener = urllib.request.build_opener(RedirectChecked())
	request = urllib.request.Request(url, headers={"User-Agent": f"ADA/{__version__}", "Accept": "text/html, text/plain, application/json;q=0.9, */*;q=0.1"})
	try:
		with opener.open(request, timeout=SECONDS_TIMEOUT) as response:
			bytes_body = response.read(BYTES_PAGE + 1)
			type_content = response.headers.get_content_type()
			charset = response.headers.get_content_charset() or "utf-8"
			url_final = response.geturl()
	except urllib.error.HTTPError as error:
		raise WebError(ERROR_WEB_STATUS.format(error.code, error.reason))
	except urllib.error.URLError as error:
		reason = error.reason
		if isinstance(reason, WebError):
			raise reason
		raise WebError(ERROR_WEB_UNREACHABLE.format(reason))
	except (TimeoutError, socket.timeout):
		raise WebError(ERROR_WEB_TIMEOUT.format(SECONDS_TIMEOUT))
	if len(bytes_body) > BYTES_PAGE:
		bytes_body = bytes_body[:BYTES_PAGE]

	# only text is returned

	if not (type_content.startswith("text/") or type_content in ("application/json", "application/xml", "application/xhtml+xml")):
		raise WebError(ERROR_WEB_NOT_TEXT.format(type_content))
	try:
		text = bytes_body.decode(charset, "replace")
	except LookupError:
		text = bytes_body.decode("utf-8", "replace")
	return text, type_content, url_final

# html to plain text

class TextExtractor(HTMLParser):
	def __init__(self):

		# use to collect readable text

		super().__init__(convert_charrefs=True)
		self.parts: list[str] = []
		self.depth_skip = 0
		self.title = ""
		self.is_title = False

	def handle_starttag(self, tag, attributes):

		# use to track skipped and block tags

		if tag in NAMES_SKIP:
			self.depth_skip += 1
		if tag == "title" and not self.title:
			self.is_title = True
		if tag in NAMES_BLOCK:
			self.parts.append("\n")
		if tag == "li":
			self.parts.append("- ")

	def handle_endtag(self, tag):

		# use to close skipped and block tags

		if tag in NAMES_SKIP and self.depth_skip:
			self.depth_skip -= 1
		if tag == "title":
			self.is_title = False
		if tag in NAMES_BLOCK:
			self.parts.append("\n")

	def handle_data(self, data):

		# use to keep visible text

		if self.is_title:
			self.title += data
		if not self.depth_skip:
			self.parts.append(data)

def html_text(text_html: str) -> tuple[str, str]:

	# use to turn a page into text

	extractor = TextExtractor()
	try:
		extractor.feed(text_html)
		extractor.close()
	except Exception:
		pass

	# squeeze blank runs

	lines = [" ".join(line.split()) for line in "".join(extractor.parts).splitlines()]
	text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
	return text, " ".join(extractor.title.split())

def page_fetch(url: str, start: int = 0) -> str:

	# use to fetch a page as text

	text, type_content, url_final = page_get(url)
	title = ""
	if "html" in type_content:
		text, title = html_text(text)
	count_total = len(text)
	start = max(0, min(start, count_total))
	part = text[start:start + CHARACTERS_PAGE]
	header = f"{url_final}" + (f" | {title}" if title else "") + DETAIL_WEB_RANGE.format(type_content, start, start + len(part), count_total)
	footer = "\n" + MESSAGE_WEB_MORE.format(start + len(part)) if start + len(part) < count_total else ""
	return header + "\n\n" + (part or RESULT_WEB_EMPTY) + footer

# search result links

class ResultExtractor(HTMLParser):
	def __init__(self):

		# use to collect result titles and snippets

		super().__init__(convert_charrefs=True)
		self.results: list[dict] = []
		self.field = ""

	def handle_starttag(self, tag, attributes):

		# use to spot result links and snippets

		attributes = dict(attributes)
		classes = (attributes.get("class") or "").split()
		if tag == "a" and "result__a" in classes:
			self.results.append({"title": "", "url": link_clean(attributes.get("href") or ""), "snippet": ""})
			self.field = "title"
		elif "result__snippet" in classes and self.results:
			self.field = "snippet"

	def handle_endtag(self, tag):

		# use to end a field

		if tag in ("a", "td", "div"):
			self.field = ""

	def handle_data(self, data):

		# use to fill the open field

		if self.field and self.results:
			self.results[-1][self.field] += data

def link_clean(href: str) -> str:

	# use to unwrap a redirect link

	href = html.unescape(href)
	if href.startswith("//"):
		href = "https:" + href
	parsed = urllib.parse.urlparse(href)
	target = urllib.parse.parse_qs(parsed.query).get("uddg")
	return target[0] if target else href

def web_search(url_template: str, query: str, count: int) -> str:

	# use to search the web

	url = url_template.replace("{query}", urllib.parse.quote_plus(query))
	text, type_content, _ = page_get(url)
	extractor = ResultExtractor()
	try:
		extractor.feed(text)
	except Exception:
		pass
	results = [result for result in extractor.results if result["url"].startswith(("http://", "https://")) and "duckduckgo.com/y.js" not in result["url"]][:count]

	# other engines return their page

	if not results:
		text_plain, _ = html_text(text) if "html" in type_content else (text, "")
		return RESULT_SEARCH_NO_LINKS.format(urllib.parse.urlparse(url).hostname, text_plain[:4000])
	lines = []
	for number, result in enumerate(results, 1):
		lines.append(f"{number}. {' '.join(result['title'].split())}\n   {result['url']}" + (f"\n   {' '.join(result['snippet'].split())[:300]}" if result["snippet"].strip() else ""))
	return "\n".join(lines)
