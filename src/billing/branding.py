"""Public, installation-local branding. Asset paths never select an installation."""

from hashlib import sha256
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from PIL import Image, ImageOps

from .models import InstanceBranding

VARIANTS = {"192": "small", "512": "large", "maskable": "maskable"}


def current() -> InstanceBranding:
    return InstanceBranding.objects.defer(*VARIANTS.values()).filter(pk=1).first() or InstanceBranding(pk=1)


def _png(image: Image.Image, size: int, maskable: bool = False) -> bytes:
    # A square of side 0.56 fits inside the maskable safe circle (diameter 0.8).
    edge = int(size * (0.56 if maskable else 0.94))
    fitted = ImageOps.contain(image, (edge, edge), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), "#f7f7f5" if maskable else None)
    canvas.alpha_composite(fitted, ((size - fitted.width) // 2, (size - fitted.height) // 2))
    output = BytesIO()
    canvas.save(output, "PNG")
    return output.getvalue()


def prepare_logo(upload: UploadedFile) -> tuple[bytes, bytes, bytes]:
    if not upload.size or upload.size > 2 * 1024 * 1024:
        raise ValidationError("Das Logo darf höchstens 2 MiB groß sein.")
    try:
        with Image.open(upload, formats=["PNG", "JPEG"]) as source:
            if (
                min(source.size) * 100 < max(source.size)
                or max(source.size) > 4096
                or source.width * source.height > 4_194_304
                or getattr(source, "is_animated", False)
            ):
                raise ValueError
            image = ImageOps.exif_transpose(source).convert("RGBA")
            if not image.getbbox():
                raise ValueError
            return _png(image, 192), _png(image, 512), _png(image, 512, True)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValidationError("Bitte ein gültiges, sichtbares PNG oder JPEG bis 4 Megapixel verwenden.") from exc


def save_branding(brand: InstanceBranding, name: str, logo: tuple[bytes, bytes, bytes] | None, reset: bool) -> None:
    if reset:
        brand = InstanceBranding(pk=1, revision=brand.revision)
    else:
        brand.display_name = name
        if logo:
            brand.small, brand.large, brand.maskable = logo
            brand.digest = sha256(b"".join(logo)).hexdigest()
    brand.revision += 1
    brand.save()


def icon_url(brand: InstanceBranding, variant: str = "192") -> str:
    return reverse("branding-icon", args=[brand.digest, variant])


def template_branding(request: HttpRequest | None = None) -> dict[str, str]:
    # Generic errors and unrouted templates must render without a branding query.
    route = request.resolver_match if request else None
    brand = current() if route and route.url_name != "page-not-found" else InstanceBranding()
    return {
        "name": str(brand),
        "custom_name": brand.display_name,
        "logo": icon_url(brand) if brand.digest else static("billing/camptower-logo.svg"),
        "custom_logo": brand.digest,
    }


@never_cache
@require_safe
def icon(request: HttpRequest, digest: str, variant: str) -> HttpResponse:
    field = VARIANTS[variant]
    data = InstanceBranding.objects.filter(pk=1, digest=digest).values_list(field, flat=True).first()
    if not data:
        size = 192 if variant == "192" else 512
        return redirect(static(f"billing/icons/camptower-icon-{size}.png"))
    return HttpResponse(bytes(data), content_type="image/png")
