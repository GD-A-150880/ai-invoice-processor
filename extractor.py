"""Read an invoice (PDF or photo) with AI and return structured data.

Run it on files:   python extractor.py samples\\invoice_1001.pdf
Or on every sample: python extractor.py
"""
import base64
import io
import json
import os
import sys
from pathlib import Path

import pypdfium2 as pdfium
from dotenv import load_dotenv
from openai import OpenAI

from schema import Invoice

load_dotenv(Path(__file__).with_name(".env"))
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
MAX_PAGES = 3  # ponytail: invoices are short; raise for long statements

PROMPT = """You read invoices for an accounts payable team.
Extract the fields exactly as printed. Do not fix, round or recalculate any numbers, even if they look wrong,
because a later check compares them. Dates must be YYYY-MM-DD. If a field is missing or hard to read,
use null where allowed and add the field name to uncertain_fields."""


def to_images(path: Path) -> list[bytes]:
    """PDF pages become PNG images; photos are used as they are."""
    if path.suffix.lower() == ".pdf":
        pdf = pdfium.PdfDocument(path)
        images = []
        for i in range(min(len(pdf), MAX_PAGES)):
            buffer = io.BytesIO()
            pdf[i].render(scale=150 / 72).to_pil().save(buffer, format="PNG")
            images.append(buffer.getvalue())
        pdf.close()
        return images
    return [path.read_bytes()]


def extract(path: str | Path) -> Invoice:
    path = Path(path)
    mime = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    images = [{"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(img).decode()}"}}
              for img in to_images(path)]
    response = OpenAI().chat.completions.parse(
        model=MODEL,
        messages=[{"role": "system", "content": PROMPT},
                  {"role": "user", "content": [{"type": "text", "text": "Extract this invoice."}, *images]}],
        response_format=Invoice,
    )
    return response.choices[0].message.parsed


if __name__ == "__main__":
    files = sys.argv[1:] or sorted(str(p) for p in Path(__file__).with_name("samples").iterdir())
    for f in files:
        print(f"\n=== {Path(f).name} ===")
        print(json.dumps(extract(f).model_dump(), indent=2))
