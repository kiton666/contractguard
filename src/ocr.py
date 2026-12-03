"""扫描件 OCR：只在 PDF 抽不出文本层时启用，依赖可选的 rapidocr-onnxruntime。

PyMuPDF 把每页渲染成 RGB 位图，RapidOCR 返回带坐标的文本框；同一行
（纵坐标相差不超过 RENDER_ZOOM × 4pt）的框按横坐标从左到右拼成一行，
输出 (页码, 行文本)，交给 pdf_parsing 走同一套条号切分与表格识别。

没装可选依赖、或依赖加载失败时返回空列表，调用方保留「扫描件直接报错」
的降级行为，不影响基础安装（requirements.txt 仍只有 PyMuPDF）。
"""

from __future__ import annotations

import pymupdf

# 2 倍缩放约合 144 DPI：中文小五号字识别稳定，单页 CPU 约 4–5 秒。
RENDER_ZOOM = 2.0
ROW_TOL = 8.0
MIN_SCORE = 0.3


def ocr_available() -> bool:
    """可选依赖是否可用；动态库加载失败也按不可用处理。"""
    try:
        import rapidocr_onnxruntime  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def _rows(results: list | None) -> list[str]:
    """把识别框按纵坐标归行，行内按横坐标从左到右拼接。"""
    entries = []
    for box, text, score in results or []:
        if not text or float(score) < MIN_SCORE:
            continue
        top = min(point[1] for point in box)
        left = min(point[0] for point in box)
        entries.append((top, left, text.strip()))
    entries.sort(key=lambda item: (item[0], item[1]))
    rows: list[list] = []
    for top, left, text in entries:
        if rows and abs(top - rows[-1][0]) <= ROW_TOL:
            rows[-1][1].append((left, text))
        else:
            rows.append((top, [(left, text)]))
    return [
        "".join(text for _, text in sorted(cells))
        for _, cells in rows
    ]


def _page_image(page: pymupdf.Page):
    import numpy as np

    pix = page.get_pixmap(
        matrix=pymupdf.Matrix(RENDER_ZOOM, RENDER_ZOOM), colorspace=pymupdf.csRGB
    )
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(
        pix.height, pix.width, pix.n
    )[:, :, :3]


def ocr_page_lines(doc: pymupdf.Document) -> list[tuple[int, str]]:
    """逐页 OCR，返回 (页码, 行文本)；不可用时返回空列表。"""
    if not ocr_available():
        return []
    from rapidocr_onnxruntime import RapidOCR

    engine = RapidOCR()
    lines: list[tuple[int, str]] = []
    for page_index, page in enumerate(doc, 1):
        results, _ = engine(_page_image(page))
        lines.extend((page_index, text) for text in _rows(results))
    return lines
