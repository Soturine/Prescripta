"""Digitalizações sintéticas: um PDF com texto vira imagem, com os defeitos de um scanner comum."""

from __future__ import annotations

import zlib

import numpy as np
import pypdfium2 as pdfium

from app.reports.pdf_renderer import SimplePDFRenderer


def _tilt(image: np.ndarray, degrees: float) -> np.ndarray:
    height, width = image.shape
    angle = np.deg2rad(degrees)
    rows, columns = np.mgrid[0:height, 0:width]
    x, y = columns - width / 2, rows - height / 2
    source_x = (np.cos(angle) * x + np.sin(angle) * y + width / 2).round().astype(int)
    source_y = (np.cos(angle) * y - np.sin(angle) * x + height / 2).round().astype(int)
    inside = (source_x >= 0) & (source_x < width) & (source_y >= 0) & (source_y < height)
    result = np.full_like(image, 255)
    result[inside] = image[source_y[inside], source_x[inside]]
    return result


def scan(
    pdf: bytes, *, dpi: int = 200, noise: float = 0, tilt: float = 0, turn: int = 0, seed: int = 7
) -> bytes:
    """PDF só de imagens a partir das páginas de outro PDF."""

    source = pdfium.PdfDocument(pdf)
    objects = [b"", b""]
    kids = []
    random = np.random.default_rng(seed)
    for page in source:
        bitmap = page.render(scale=dpi / 72, grayscale=True, rotation=turn)
        image = bitmap.to_numpy().reshape(bitmap.height, -1)[:, : bitmap.width].copy()
        if tilt:
            image = _tilt(image, tilt)
        if noise:
            dirty = image * 0.85 + 20 + random.normal(0, noise, image.shape)
            image = np.clip(dirty, 0, 255).astype(np.uint8)
        height, width = image.shape
        packed = zlib.compress(image.tobytes())
        first = len(objects) + 1
        kids.append(f"{first} 0 R")
        size = f"{width * 72 / dpi:.2f} {height * 72 / dpi:.2f}"
        draw = f"q {size.split()[0]} 0 0 {size.split()[1]} 0 0 cm /Im1 Do Q".encode()
        objects += [
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {size}] /Resources << /XObject "
            f"<< /Im1 {first + 1} 0 R >> >> /Contents {first + 2} 0 R >>".encode(),
            f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace "
            f"/DeviceGray /BitsPerComponent 8 /Filter /FlateDecode /Length {len(packed)} >>\n"
            "stream\n".encode() + packed + b"\nendstream",
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(draw), draw),
        ]
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    return SimplePDFRenderer()._build_pdf(objects)
