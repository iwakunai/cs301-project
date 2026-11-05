"""Bounded page dimensions from the verified original; no local OCR or network."""
import io
import warnings
from .media import MediaError, MAX_PAGES, MAX_PIXELS


def dimensions(data, mime):
    try:
        if mime in {"image/jpeg", "image/png"} and len(data) > 10_000_000:
            raise MediaError("DOCUMENT_LIMIT", "Cloud PNG/JPEG documents are limited to 10 MB.")
        if mime == "application/pdf":
            import pypdfium2 as pdfium
            with pdfium.PdfDocument(data) as pdf:
                if not 1 <= len(pdf) <= MAX_PAGES:
                    raise MediaError("DOCUMENT_LIMIT", "Use a PDF with 1–10 pages.")
                result = {}
                for n in range(len(pdf)):
                    page = pdf[n]
                    try:
                        width, height = page.get_size()
                        result[n + 1] = [int(width * 2.5), int(height * 2.5)]
                    finally:
                        page.close()
        else:
            from PIL import Image
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as image:
                    expected = {"image/png": "PNG", "image/jpeg": "JPEG", "image/tiff": "TIFF"}.get(mime)
                    count = getattr(image, "n_frames", 1)
                    if not expected or image.format != expected or not 1 <= count <= MAX_PAGES:
                        raise MediaError("INVALID_DOCUMENT", "Document format or page count is unsupported.")
                    result = {}
                    for n in range(count):
                        image.seek(n)
                        if image.width * image.height > MAX_PIXELS:
                            raise MediaError("DOCUMENT_LIMIT", "Document page exceeds 20 million pixels.")
                        image.load()
                        result[n + 1] = [image.width, image.height]
        if any(min(size) <= 0 or size[0] * size[1] > MAX_PIXELS for size in result.values()):
            raise MediaError("DOCUMENT_LIMIT", "Document page exceeds its render bounds.")
        return result
    except MediaError:
        raise
    except Exception as error:
        raise MediaError("INVALID_DOCUMENT", "Document is corrupt, encrypted or unsupported. Use a clearer original.") from error
