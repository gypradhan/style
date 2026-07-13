#!/usr/bin/env python3
"""Fetch a URL and convert its primary content to Markdown."""

import sys
import re
import urllib.request
import urllib.error
import http.cookiejar
import html as html_mod

try:
    import html2text
except ImportError:
    print("Error: html2text not installed. Run: pip3 install html2text --break-system-packages", file=sys.stderr)
    sys.exit(1)

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


def fetch(url: str) -> tuple:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar),
        urllib.request.HTTPRedirectHandler(),
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener.open(req, timeout=60) as resp:
        return resp.read(), resp.headers.get("Content-Type", "text/html")


def get_page_title(raw_html: str) -> str:
    m = re.search(r'<title[^>]*>(.*?)</title>', raw_html, re.DOTALL | re.IGNORECASE)
    if m:
        return html_mod.unescape(re.sub(r'<[^>]+>', '', m.group(1)).strip())
    return ""


def extract_main_html(raw_html: str) -> str:
    """Extract the primary content block, stripping navigation and sidebars.

    Strategy: find the opening tag of the main content container, then take
    everything up to </body> — avoiding non-greedy regex that stops at the
    first nested </div>.
    """
    def from_open_tag_to_body_end(pattern: str) -> str | None:
        m = re.search(pattern, raw_html, re.DOTALL | re.IGNORECASE)
        if not m:
            return None
        content = raw_html[m.end():]
        # Strip trailing </body> and </html>
        content = re.sub(r'\s*</body>.*$', '', content, flags=re.DOTALL | re.IGNORECASE)
        return content

    # Prefer a conventional content root when present.
    result = from_open_tag_to_body_end(r'<div[^>]+id=["\']content["\'][^>]*>')
    if result:
        return result
    # Try <main>
    m = re.search(r'<main\b[^>]*>(.*?)</main>', raw_html, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1)
    # Try <article>
    m = re.search(r'<article\b[^>]*>(.*?)</article>', raw_html, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1)
    # Try common content wrappers (greedy to end of body)
    for pat in [
        r'<div[^>]+class=["\'][^"\']*\b(?:markdown-body|guide-body|devsite-article-body)[^"\']*["\'][^>]*>',
        r'<div[^>]+id=["\'][^"\']*\b(?:doc|guide|main|article)[^"\']*["\'][^>]*>',
    ]:
        result = from_open_tag_to_body_end(pat)
        if result:
            return result
    # Fall back to <body>
    m = re.search(r'<body\b[^>]*>(.*?)</body>', raw_html, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1)
    return raw_html


def make_converter(base_url: str = "") -> "html2text.HTML2Text":
    h = html2text.HTML2Text()
    h.ignore_links = False
    h.ignore_images = True
    h.body_width = 0
    h.unicode_snob = True
    h.mark_code = True
    h.wrap_links = False
    h.protect_links = False
    h.re_unescape = True
    if base_url:
        h.baseurl = base_url
    return h


def fix_code_blocks(md: str) -> str:
    """Convert html2text [code]...[/code] markers to fenced ``` blocks."""
    def replacer(m: re.Match) -> str:
        content = m.group(1)
        # Strip the 4-space indent html2text adds inside pre blocks
        lines = content.split('\n')
        dedented = [line[4:] if line.startswith('    ') else line for line in lines]
        code = '\n'.join(dedented).strip()
        return f'```\n{code}\n```'
    # Content may start on the same line as [code] or on the next line
    return re.sub(r'\[code\][ \t]*(.*?)\[/code\]', replacer, md, flags=re.DOTALL)


def clean_md(md: str) -> str:
    """Post-process markdown: fix code blocks, collapse blank lines, trim spaces."""
    md = fix_code_blocks(md)
    md = re.sub(r'[ \t]+\n', '\n', md)
    md = re.sub(r'\n{3,}', '\n\n', md)
    return md.strip() + '\n'


def html_to_md(raw_html: str, base_url: str = "", extract_main: bool = True) -> str:
    title = get_page_title(raw_html)
    content = extract_main_html(raw_html) if extract_main else raw_html
    h = make_converter(base_url)
    md = h.handle(content)
    md = clean_md(md)
    # Prepend title as H1 if page content doesn't already open with one
    if title and not re.match(r'^\s*#', md):
        md = f"# {title}\n\n{md}"
    return md


def xml_styleguide_to_md(xml_content: str, base_url: str = "") -> str:
    """Convert a GUIDE/CATEGORY/STYLEPOINT XML document to Markdown."""
    c = xml_content

    # Remove XML declaration and processing instructions
    c = re.sub(r'<\?[^>]*\?>', '', c)

    # Structural tags → HTML headings
    c = re.sub(r'<GUIDE\s+title="([^"]*)"[^>]*/?>',  r'<h1>\1</h1>', c, flags=re.IGNORECASE)
    c = re.sub(r'</GUIDE>',          '', c, flags=re.IGNORECASE)
    c = re.sub(r'<OVERVIEW[^>]*/?>',   '', c, flags=re.IGNORECASE)
    c = re.sub(r'</OVERVIEW>',        '', c, flags=re.IGNORECASE)
    c = re.sub(r'<CATEGORY\s+title="([^"]*)"[^>]*/?>',  r'\n<h2>\1</h2>\n', c, flags=re.IGNORECASE)
    c = re.sub(r'</CATEGORY>',        '', c, flags=re.IGNORECASE)
    c = re.sub(r'<STYLEPOINT\s+title="([^"]*)"[^>]*/?>',  r'\n<h3>\1</h3>\n', c, flags=re.IGNORECASE)
    c = re.sub(r'</STYLEPOINT>',      '', c, flags=re.IGNORECASE)
    c = re.sub(r'<SUMMARY>',  r'<p><strong>Summary:</strong> ', c, flags=re.IGNORECASE)
    c = re.sub(r'</SUMMARY>', r'</p>', c, flags=re.IGNORECASE)
    c = re.sub(r'<(?:BODY|INTRO)[^>]*/?>',   '', c, flags=re.IGNORECASE)
    c = re.sub(r'</(?:BODY|INTRO)>',  '', c, flags=re.IGNORECASE)
    c = re.sub(r'<CODE_SNIPPET>',  '<pre><code>', c, flags=re.IGNORECASE)
    c = re.sub(r'</CODE_SNIPPET>', '</code></pre>', c, flags=re.IGNORECASE)
    c = re.sub(r'<BAD_CODE_SNIPPET>',  '<pre><code class="bad">', c, flags=re.IGNORECASE)
    c = re.sub(r'</BAD_CODE_SNIPPET>', '</code></pre>', c, flags=re.IGNORECASE)

    wrapped = f'<html><body>{c}</body></html>'
    return html_to_md(wrapped, base_url=base_url, extract_main=False)


def convert(url: str) -> str:
    data, content_type = fetch(url)

    charset = 'utf-8'
    if 'charset=' in content_type:
        charset = content_type.split('charset=')[-1].split(';')[0].strip()
    try:
        text = data.decode(charset, errors='replace')
    except LookupError:
        text = data.decode('utf-8', errors='replace')

    url_lower = url.lower()
    ct_lower = content_type.lower()

    # Plain markdown / pre-formatted text (.md.txt URLs)
    if url_lower.endswith('.md.txt') or ('text/plain' in ct_lower and not url_lower.endswith('.xml')):
        return text

    # XML styleguide format
    if url_lower.endswith('.xml') or ('xml' in ct_lower and 'html' not in ct_lower):
        return xml_styleguide_to_md(text, base_url=url)

    # HTML (default)
    return html_to_md(text, base_url=url)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: convert_to_md.py <url>", file=sys.stderr)
        sys.exit(1)

    url = sys.argv[1]
    try:
        sys.stdout.write(convert(url))
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {url}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"Error fetching {url}: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error converting {url}: {e}", file=sys.stderr)
        sys.exit(1)
