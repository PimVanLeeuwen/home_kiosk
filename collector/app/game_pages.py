"""A manual's pages as pictures (plan.md M42), since a phone shows only the first page of an
embedded PDF. Typst draws them (it already lays out the invoices), one page at a time.

A page is drawn when it is first asked for and then kept beside the PDF, so an upload does not
wait for a long manual; only the first page is drawn at once, to refuse a PDF nobody can read.
"""

from __future__ import annotations

import io
import secrets
import tempfile
from pathlib import Path
from typing import Literal

import typst
from PIL import Image
from pypdf import PdfReader

from .games import Manual

Size = Literal["page", "zoom"]

# The longest the picture's sides may be: a page on the phone, and one zoomed in (a fold-out
# leaflet has to stay sharp).
WIDTH = {"page": 1200, "zoom": 3200}
MAX_HEIGHT = {"page": 2400, "zoom": 4800}
WEBP_QUALITY = 82
MAX_PAGES = 200
MAX_RATIO = 20  # a page longer than this is not one to read

# The page number and the width come in as inputs, so nothing is pasted into the markup.
TEMPLATE = b"""#set page(width: auto, height: auto, margin: 0pt, fill: white)
#image("/manual.pdf", page: int(sys.inputs.page), width: float(sys.inputs.width) * 1pt)"""


class Unreadable(ValueError):
    """Why a manual is not taken; the message is for the page."""


def _pixels(page: tuple[float, float], size: Size) -> int:
    """How wide to draw a page of this size in points."""
    width, height = page
    return max(1, round(min(WIDTH[size], MAX_HEIGHT[size] * width / height)))


def _draw(folder: Path, n: int, width: int) -> bytes:
    # At 72 ppi a point is a pixel.
    png = typst.compile(TEMPLATE, root=str(folder), format="png", ppi=72,
                        sys_inputs={"page": str(n), "width": str(width)})
    out = io.BytesIO()
    with Image.open(io.BytesIO(png)) as picture:
        picture.convert("RGB").save(out, "WEBP", quality=WEBP_QUALITY)
    return out.getvalue()


def _page_sizes(data: bytes) -> list[tuple[float, float]]:
    """Every page as it is shown: its crop box, turned the way the page says."""
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > MAX_PAGES:
        raise Unreadable(f"A manual can have at most {MAX_PAGES} pages.")
    sizes = []
    for page in reader.pages:
        width, height = float(page.cropbox.width), float(page.cropbox.height)
        if page.rotation % 180:
            width, height = height, width
        if min(width, height) <= 0 or max(width, height) > MAX_RATIO * min(width, height):
            raise Unreadable("A page of this PDF has a size the hub cannot show.")
        sizes.append((round(width, 1), round(height, 1)))
    return sizes


def read(data: bytes) -> Manual:
    """Checks a PDF by drawing its first page; raises Unreadable with what is wrong."""
    if not data.startswith(b"%PDF-"):
        raise Unreadable("The manual is not a PDF.")
    try:
        pages = _page_sizes(data)
        if not pages:
            raise Unreadable("This PDF has no pages.")
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "manual.pdf").write_bytes(data)
            _draw(Path(folder), 1, 200)
    except Unreadable:
        raise
    except Exception as exc:  # a broken PDF fails in many ways, in pypdf and in Typst
        raise Unreadable("The hub cannot read this PDF; it may be damaged or locked with a "
                         "password.") from exc
    return Manual(data, pages)


def picture(folder: Path, page: tuple[float, float], n: int, size: Size) -> Path:
    """The file of page `n` (from 1), drawn now when it was not yet."""
    path = folder / f"{n}-{size}.webp"
    if not path.is_file():
        drawn = _draw(folder, n, _pixels(page, size))
        # Written aside first: a second request never reads half a picture.
        part = folder / f"{n}-{size}.{secrets.token_hex(4)}.part"
        part.write_bytes(drawn)
        part.replace(path)
    return path
