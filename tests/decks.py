"""Build small PowerPoint and PDF decks for tests, with python-pptx and Pillow."""
import io

from PIL import Image
from pptx import Presentation
from pptx.util import Inches

LONG = "Stage {n} validates incoming records before loading, quarantines failures and keeps the job idempotent"


def png(size=(200, 120), color=(90, 140, 200)) -> io.BytesIO:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    buf.seek(0)
    return buf


def add_text_slide(prs, title, bullets, notes=None):
    slide = prs.slides.add_slide(prs.slide_layouts[1])      # title + content
    slide.shapes.title.text = title
    body = slide.placeholders[1].text_frame
    body.text = bullets[0] if bullets else ""
    for b in bullets[1:]:
        body.add_paragraph().text = b
    if notes:
        slide.notes_slide.notes_text_frame.text = notes
    return slide


def add_image_slide(prs, title=None):
    slide = prs.slides.add_slide(prs.slide_layouts[5])      # title only
    if title:
        slide.shapes.title.text = title
    slide.shapes.add_picture(png(), Inches(1), Inches(2))
    return slide


def deck(path, n_text=0, n_image=0, extra=None):
    """A deck with `n_text` slides of ordinary text and `n_image` image-only slides."""
    prs = Presentation()
    for i in range(1, n_text + 1):
        add_text_slide(prs, f"Pipeline stage {i}", [LONG.format(n=i), "Failures are quarantined, not dropped"])
    for i in range(n_image):
        add_image_slide(prs)
    if extra:
        extra(prs)
    prs.save(path)
    return path
