"""Turns the map into a PDF with the browser that is installed. The text in it stays text, to search and copy."""
import html
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import system

PAGE = """<!doctype html><html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title}</title><style>@page {{ size: A4 {turn}; margin: 12mm }} :root {{ color-scheme: light }}
html, body {{ margin: 0; height: 100%; print-color-adjust: exact; font: 10pt -apple-system, system-ui, sans-serif; color: #17211e }}
body {{ display: flex; flex-direction: column; height: 100vh; overflow: hidden }} header {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 4mm }}
h1 {{ font-size: 15pt; margin: 0 }} svg {{ flex: 1; min-height: 0; width: 100% }}</style>
<header><h1>{title}</h1><span>{note}</span></header>{svg}</html>"""


def find_browser():
    if path := system.browser():
        return path
    raise ValueError("The PDF export needs Chrome, Edge or Brave on this Mac. Save the map as SVG instead.")


def finished(file):
    """On Windows the browser may hand the work to another process and end before the file is complete."""
    for _ in range(50 if system.WINDOWS else 1):
        data = file.read_bytes() if file.exists() else b""
        if data.startswith(b"%PDF") and b"%%EOF" in data[-32:]:
            return data
        time.sleep(0.2)
    raise ValueError("The browser could not make the PDF. Save the map as SVG instead.")


def make(svg, title, note, wide):
    if not svg.startswith("<svg"):
        raise ValueError("There is no map to export.")
    browser = find_browser()
    folder = tempfile.mkdtemp(dir=system.work_folder(browser))
    try:
        page, out = Path(folder, "map.html"), Path(folder, "map.pdf")
        page.write_text(PAGE.format(title=html.escape(title), note=html.escape(note), svg=svg, turn="landscape" if wide else "portrait"), encoding="utf-8")
        try:        # with a profile of its own, apart from the owner's browser
            subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run", "--disable-background-networking", "--disable-extensions", "--use-mock-keychain",
                            f"--user-data-dir={folder}/profile", "--no-pdf-header-footer", f"--print-to-pdf={out}", page.as_uri()],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        except subprocess.TimeoutExpired:
            pass        # it may have written the file and only failed to quit
        return finished(out)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
