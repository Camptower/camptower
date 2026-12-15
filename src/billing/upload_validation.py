"""Bounded structural validation for uploaded PDF and raster documents."""

import warnings
from io import BytesIO

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_FRAMES = 1
MAX_PDF_PAGES = 100


def validate_document_bytes(data: bytes, extension: str, *, max_pixels: int = MAX_IMAGE_PIXELS) -> None:
    """Reject malformed PDF/JPEG/PNG bytes without executing or rendering them."""
    if extension == "pdf":
        try:
            reader = PdfReader(BytesIO(data), strict=True)
            if reader.is_encrypted or len(reader.pages) > MAX_PDF_PAGES:
                raise ValidationError("PDF ist verschlüsselt oder überschreitet die Seitenbegrenzung.")
        except (PdfReadError, ValueError, OSError) as error:
            raise ValidationError("Die PDF-Datei ist beschädigt oder ungültig.") from error
        return
    if extension not in {"jpg", "jpeg", "png"}:
        raise ValidationError("Dieses Dateiformat kann nicht decodiert werden.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format not in ({"JPEG"} if extension in {"jpg", "jpeg"} else {"PNG"}):
                    raise ValidationError("Der Dateiinhalt passt nicht zum Dateityp.")
                if image.width * image.height > max_pixels or getattr(image, "n_frames", 1) > MAX_IMAGE_FRAMES:
                    raise ValidationError("Das Bild überschreitet die zulässigen Abmessungen.")
                image.verify()
            with Image.open(BytesIO(data)) as image:
                image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ValidationError("Das Bild ist beschädigt oder überschreitet sichere Decodiergrenzen.") from error
