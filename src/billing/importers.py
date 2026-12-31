import base64
import csv
import datetime
import json
import secrets
import time
import zlib
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from io import BytesIO, TextIOWrapper
from itertools import chain
from typing import BinaryIO
from zipfile import BadZipFile, ZipFile

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .models import Camp, Gender, KjfpRole, Participant
from .secret_settings import get_configured_secret_keys

XLSX_MAGIC = b"PK\x03\x04"
MAX_IMPORT_ROWS = 5000
MAX_XLSX_COMPRESSED_BYTES = 5 * 1024 * 1024
MAX_XLSX_UNCOMPRESSED_BYTES = 32 * 1024 * 1024
MAX_XLSX_EXPANSION_RATIO = 100
MAX_XLSX_ARCHIVE_ENTRIES = 1000
XLSX_ARCHIVE_READ_CHUNK = 64 * 1024
REQUIRED_PARTICIPANT_COLUMNS = {
    "first_name": "Vorname",
    "last_name": "Nachname",
    "arrival_date": "Anreise",
    "departure_date": "Abreise",
    "hilfssatz": "Hilfssatz",
    "berufssatz": "Berufssatz",
}
PARTICIPANT_COLUMNS = [
    *REQUIRED_PARTICIPANT_COLUMNS,
    "email",
    "phone",
    "birth_date",
    "postal_code",
    "gender",
    "kjfp_role",
    "status",
    "is_child",
    "is_youth_group",
    "is_companion",
    "booked_nights",
    "actual_nights",
    "notes",
]
_TEXT_COLUMNS = {
    "first_name": REQUIRED_PARTICIPANT_COLUMNS["first_name"],
    "last_name": REQUIRED_PARTICIPANT_COLUMNS["last_name"],
    "email": "E-Mail",
    "phone": "Telefon",
    "postal_code": "PLZ",
    "notes": "Notizen",
}
_COLUMN_ALIASES = {
    **{column: column for column in PARTICIPANT_COLUMNS},
    **{label.lower(): column for column, label in REQUIRED_PARTICIPANT_COLUMNS.items()},
    **{label.lower(): column for column, label in _TEXT_COLUMNS.items()},
    "geburtsdatum": "birth_date",
    "postleitzahl": "postal_code",
    "geschlecht": "gender",
    "kjfp_rolle": "kjfp_role",
    "kjfp-rolle": "kjfp_role",
    "kind": "is_child",
    "jugendgruppe": "is_youth_group",
    "begleitperson": "is_companion",
    "gebuchte_nächte": "booked_nights",
    "ist_nächte": "actual_nights",
}


def parse_date(value, field_name, errors):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if value is None or not str(value).strip():
        return None
    val_str = str(value).strip()

    # Try different date formats
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(val_str, fmt).date()
        except ValueError:
            pass
    errors.append(f"{field_name}: ungültiges Datumsformat (erwartet TT.MM.JJJJ)")
    return None


@dataclass
class ImportRow:
    row_number: int
    data: dict
    errors: list[str] = field(default_factory=list)
    provided_fields: list[str] = field(default_factory=list)

    @property
    def valid(self):
        return not self.errors

    @property
    def name_key(self) -> tuple[str, str]:
        return self.data["first_name"], self.data["last_name"]


@dataclass(frozen=True)
class ImportPreview:
    entries: list[tuple[ImportRow, str]]
    person_count: int
    has_updates: bool
    has_archived: bool


def describe_import(camp: Camp, rows: list[ImportRow]) -> ImportPreview:
    """Describe the existing exact-name upsert without adding database state to the token."""
    last_line = {row.name_key: row.row_number for row in rows if row.valid}
    existing = set()
    archived = set()
    if last_line:
        names = camp.participants.order_by().values_list("first_name", "last_name", "archived_at")
        for first_name, last_name, archived_at in names.iterator():
            key = (first_name, last_name)
            if key not in last_line:
                continue
            if archived_at is not None:
                archived.add(key)
            else:
                existing.add(key)

    entries = []
    for row in rows:
        if not row.valid:
            status = ", ".join(row.errors)
        elif row.name_key in archived:
            status = "Archiviert"
        elif last_line[row.name_key] != row.row_number:
            status = f"Gleicher Name in Zeile {last_line[row.name_key]}"
        elif row.name_key in existing:
            status = "Wird aktualisiert"
        else:
            status = "In Ordnung · Neu"
        entries.append((row, status))
    return ImportPreview(entries, len(last_line), has_updates=bool(existing), has_archived=bool(archived))


def parse_bool(value):
    if value in (True, False):
        return bool(value)
    if value is None or value == "":
        return False
    return str(value).strip().lower() in {"1", "true", "ja", "yes", "x"}


def parse_int(value, field_name, errors):
    if value in (None, ""):
        return 0
    try:
        number = Decimal(str(value).replace(",", "."))
        # Both night counts must fit a PositiveIntegerField on PostgreSQL as well as SQLite.
        if number.is_finite() and 0 <= number < 2**31:
            return int(number)
    except (InvalidOperation, ValueError):
        pass
    errors.append(f"{field_name}: keine gültige Zahl")
    return 0


def parse_decimal(value, field_name, errors, default="1"):
    if value in (None, ""):
        return Decimal(default)
    try:
        return Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        errors.append(f"{field_name}: keine gültige Zahl")
        return Decimal(default)


def _column_field(header: str) -> str | None:
    return _COLUMN_ALIASES.get(header.lower().replace("*", "").strip())


def normalize_row(raw, row_number):
    """Normalize and validate one raw CSV or XLSX participant import row."""
    errors = []

    data = {}
    extra_notes = []
    provided_fields: set[str] = set()

    for k, v in raw.items():
        if k is None:
            continue
        mapped_field = _column_field(str(k))
        # Convert None to empty string for string/text fields
        if v is None:
            v = ""
        if mapped_field:
            provided_fields.add(mapped_field)
            data[mapped_field] = v
        else:
            if str(v).strip():
                extra_notes.append(f"{k}: {v}")

    for column in PARTICIPANT_COLUMNS:
        data.setdefault(column, "")

    for column, label in REQUIRED_PARTICIPANT_COLUMNS.items():
        if not str(data[column]).strip():
            errors.append(f"{label}: Pflichtfeld fehlt")

    for column in ("arrival_date", "departure_date"):
        data[column] = parse_date(data[column], REQUIRED_PARTICIPANT_COLUMNS[column], errors)

    birth_date = parse_date(data.get("birth_date"), "Geburtsdatum", errors)
    if birth_date is not None and birth_date > timezone.localdate():
        errors.append("Geburtsdatum: darf nicht in der Zukunft liegen")
    data["birth_date"] = birth_date

    raw_postal = data.get("postal_code", "")
    if isinstance(raw_postal, float) and raw_postal.is_integer():
        postal_code = str(int(raw_postal))
    elif isinstance(raw_postal, int) and not isinstance(raw_postal, bool):
        postal_code = str(raw_postal)
    else:
        postal_code = str(raw_postal).strip()
    data["postal_code"] = postal_code

    if extra_notes:
        data["notes"] = "\n".join(filter(None, [str(data["notes"]), *extra_notes]))

    # One invalid text value would roll back the whole batch on PostgreSQL.
    for column, label in _TEXT_COLUMNS.items():
        value = str(data[column])
        limit = Participant._meta.get_field(column).max_length
        if limit and len(value) > limit:
            errors.append(f"{label}: darf höchstens {limit} Zeichen lang sein")
        if "\x00" in value:
            errors.append(f"{label}: enthält ein unzulässiges Nullzeichen")
        data[column] = value

    gender_map = {
        "": "",
        "m": Gender.MALE.value,
        "männlich": Gender.MALE.value,
        "maennlich": Gender.MALE.value,
        "w": Gender.FEMALE.value,
        "weiblich": Gender.FEMALE.value,
        "d": Gender.DIVERSE.value,
        "divers": Gender.DIVERSE.value,
    }
    raw_gender = str(data.get("gender", "")).strip()
    normalized_gender = gender_map.get(raw_gender.lower())
    if normalized_gender is None:
        errors.append(f"Geschlecht: Ungültiger Wert '{raw_gender}' (erlaubt: m, w, d oder leer)")
    else:
        data["gender"] = normalized_gender

    kjfp_role_map = {
        "": "",
        "tn": "",
        "teilnehmer": "",
        "teilnehmerin": "",
        "teilnehmer/in": "",
        "l": KjfpRole.LEADER.value,
        "leiter": KjfpRole.LEADER.value,
        "leiterin": KjfpRole.LEADER.value,
        "leiter/in": KjfpRole.LEADER.value,
        "m": KjfpRole.STAFF.value,
        "mitarbeiter": KjfpRole.STAFF.value,
        "mitarbeiterin": KjfpRole.STAFF.value,
        "mitarbeiter/in": KjfpRole.STAFF.value,
        "h": KjfpRole.INTERN.value,
        "hospitant": KjfpRole.INTERN.value,
        "hospitantin": KjfpRole.INTERN.value,
        "hospitant/in": KjfpRole.INTERN.value,
    }
    raw_kjfp_role = str(data.get("kjfp_role", "")).strip()
    normalized_kjfp_role = kjfp_role_map.get(raw_kjfp_role.lower())
    if normalized_kjfp_role is None:
        errors.append(f"KJFP-Rolle: Ungültiger Wert '{raw_kjfp_role}' (erlaubt: L, M, H oder leer)")
    else:
        data["kjfp_role"] = normalized_kjfp_role

    for column in ["booked_nights", "actual_nights"]:
        data[column] = parse_int(data.get(column), column, errors)

    for column in ["hilfssatz", "berufssatz"]:
        label = REQUIRED_PARTICIPANT_COLUMNS[column]
        val = parse_decimal(data[column], label, errors)
        if not val.is_finite() or not 0 <= val <= 1:
            errors.append(f"{label}: Wert muss zwischen 0 und 1 liegen")
        data[column] = val

    for column in ["is_child", "is_youth_group", "is_companion"]:
        data[column] = parse_bool(data.get(column))

    raw_status = str(data.get("status", "")).strip()
    if raw_status:
        valid_choices = Participant.Status.choices
        matched_status = next(
            (c[0] for c in valid_choices if c[0] == raw_status or str(c[1]).lower() == raw_status.lower()),
            None,
        )
        if matched_status is None:
            errors.append(f"Status: Ungültiger Status '{raw_status}'")
        else:
            data["status"] = matched_status

    return ImportRow(
        row_number=row_number,
        data=data,
        errors=errors,
        provided_fields=sorted(provided_fields),
    )


def _validate_headers(headers: list[str]) -> None:
    """Check before constructing a dict, where later columns would silently win."""
    seen: dict[str, int] = {}
    for position, header in enumerate(headers, 1):
        key = _column_field(header) or header.strip()
        if not key:
            continue
        if key in seen:
            raise ValidationError(
                f"Die Spalten {seen[key]} und {position} bezeichnen dasselbe Feld. "
                "Verwende pro Feld nur eine Spalte und lade die Datei erneut hoch."
            )
        seen[key] = position


def _participant_row(headers: list[str], values: Sequence[object], number: int) -> ImportRow:
    # Short records still explicitly supply their trailing fields, as in csv.DictReader.
    raw = {key: values[i] if i < len(values) else None for i, key in enumerate(headers) if key.strip()}
    row = normalize_row(raw, number)
    for i, value in enumerate(values):
        if i >= len(headers) or (not headers[i].strip() and value not in (None, "")):
            row.errors.append(f"Spalte {i + 1} hat keine Überschrift. Prüfe die Kopfzeile und die Trennzeichen.")
            break
    return row


def _csv_delimiter(first_line: str) -> str:
    """Match known headings rather than guessing from decimal commas in the data."""

    def matches(delimiter: str) -> int:
        headers = next(csv.reader([first_line], delimiter=delimiter))
        return sum(_column_field(header) is not None for header in headers)

    return max((",", ";"), key=matches)


def read_csv(file_obj: BinaryIO) -> list[ImportRow]:
    number = 1
    try:
        wrapper = TextIOWrapper(file_obj, encoding="utf-8-sig")
        first_line = wrapper.readline()
        reader = csv.reader(chain([first_line], wrapper), delimiter=_csv_delimiter(first_line), strict=True)
        headers = next(reader)
        _validate_headers(headers)
        rows: list[ImportRow] = []
        while True:
            number = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                return rows
            if not values:
                continue
            if len(rows) >= MAX_IMPORT_ROWS:
                raise ValidationError(f"Die Importdatei darf höchstens {MAX_IMPORT_ROWS} Datenzeilen enthalten.")
            rows.append(_participant_row(headers, values, number))
    except UnicodeDecodeError as error:
        raise ValidationError("Die CSV-Datei muss UTF-8-kodiert sein.") from error
    except csv.Error as error:
        raise ValidationError(
            f"Die CSV-Datei ist ab Zeile {number} nicht lesbar. Prüfe Anführungszeichen und Feldlängen."
        ) from error


def _validate_xlsx_archive(payload: bytes) -> None:
    """Reject encrypted or highly expanding OOXML archives before openpyxl reads them."""
    try:
        with ZipFile(BytesIO(payload)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_XLSX_ARCHIVE_ENTRIES:
                raise ValidationError("Die XLSX-Datei enthält zu viele Einträge.")
            declared_total_uncompressed = 0
            actual_total_uncompressed = 0
            for entry in entries:
                if entry.flag_bits & 0x1:
                    raise ValidationError("Die XLSX-Datei darf nicht verschlüsselt sein.")

                declared_total_uncompressed += entry.file_size
                if declared_total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                    raise ValidationError("Die XLSX-Datei überschreitet das erlaubte Dekompressionslimit.")

                if entry.file_size and entry.compress_size == 0:
                    raise ValidationError("Die XLSX-Datei hat eine unzulässige Kompressionsrate.")
                if entry.compress_size and entry.file_size / entry.compress_size > MAX_XLSX_EXPANSION_RATIO:
                    raise ValidationError("Die XLSX-Datei hat eine unzulässige Kompressionsrate.")
                if entry.is_dir():
                    continue
                entry_uncompressed = 0
                try:
                    with archive.open(entry) as stream:
                        while chunk := stream.read(XLSX_ARCHIVE_READ_CHUNK):
                            entry_uncompressed += len(chunk)
                            actual_total_uncompressed += len(chunk)
                            if actual_total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                                raise ValidationError("Die XLSX-Datei überschreitet das erlaubte Dekompressionslimit.")
                except (
                    BadZipFile,
                    EOFError,
                    NotImplementedError,
                    OSError,
                    RuntimeError,
                    ValueError,
                    zlib.error,
                ) as error:
                    raise ValidationError("Die XLSX-Datei konnte nicht sicher gelesen werden.") from error
                if entry_uncompressed and not entry.compress_size:
                    raise ValidationError("Die XLSX-Datei hat eine unzulässige Kompressionsrate.")
                if entry.compress_size and entry_uncompressed > entry.compress_size * MAX_XLSX_EXPANSION_RATIO:
                    raise ValidationError("Die XLSX-Datei hat eine unzulässige Kompressionsrate.")
    except BadZipFile as error:
        raise ValidationError("Die XLSX-Datei konnte nicht sicher gelesen werden.") from error


def read_xlsx(file_obj):
    payload = file_obj.read(MAX_XLSX_COMPRESSED_BYTES + 1)
    if len(payload) > MAX_XLSX_COMPRESSED_BYTES:
        raise ValidationError("Die XLSX-Datei darf höchstens 5 MB groß sein.")
    _validate_xlsx_archive(payload)
    try:
        workbook = load_workbook(BytesIO(payload), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, OSError) as error:
        raise ValidationError("Die XLSX-Datei konnte nicht sicher gelesen werden.") from error
    try:
        sheet = workbook.active
        rows = sheet.iter_rows(values_only=True)
        try:
            header_row = next(rows)
        except StopIteration:
            return []
        headers = [str(value).strip() if value is not None else "" for value in header_row]
        _validate_headers(headers)
        parsed = []
        for index, values in enumerate(rows, start=2):
            if len(parsed) >= MAX_IMPORT_ROWS:
                raise ValidationError(f"Die Importdatei darf höchstens {MAX_IMPORT_ROWS} Datenzeilen enthalten.")
            parsed.append(_participant_row(headers, values, index))
        return parsed
    finally:
        workbook.close()


def _peek(file_obj, size=4):
    position = file_obj.tell() if file_obj.seekable() else None
    header = file_obj.read(size)
    if position is not None:
        file_obj.seek(position)
    return header


def preview_participants(file_obj, filename):
    normalized_name = filename.lower()
    header = _peek(file_obj)
    if normalized_name.endswith(".xlsx"):
        if not header.startswith(XLSX_MAGIC):
            raise ValidationError("Die XLSX-Datei hat kein gültiges Excel-Dateiformat.")
        return read_xlsx(file_obj)
    if header.startswith(XLSX_MAGIC):
        raise ValidationError("Die Datei ist eine Excel-Datei, hat aber nicht die Endung .xlsx.")
    return read_csv(file_obj)


def rows_to_payload(rows):
    return [asdict(row) for row in rows]


def rows_from_payload(payload):
    """Restore typed date and Decimal values from a signed JSON import payload."""
    rows = []
    for row in payload:
        data = row["data"]
        # Deserialize date strings back to date objects
        for field_name in ["arrival_date", "departure_date", "birth_date"]:
            if data.get(field_name) and isinstance(data[field_name], str):
                try:
                    data[field_name] = datetime.date.fromisoformat(data[field_name])
                except ValueError:
                    pass

        # Decimal fields might also be strings or floats, though JSON handles floats.
        # For precision, let's leave them if Django ORM handles them, or parse them to Decimal.
        for field_name in ["hilfssatz", "berufssatz", "quantity", "unit_price", "amount"]:
            if field_name in data and data[field_name] is not None:
                data[field_name] = Decimal(str(data[field_name]))

        rows.append(
            ImportRow(
                row_number=row["row_number"],
                data=data,
                errors=row.get("errors", []),
                provided_fields=list(row.get("provided_fields", [])),
            )
        )
    return rows


IMPORT_PREVIEW_TOKEN_TTL_SECONDS = 3600
_IMPORT_PREVIEW_V2_PREFIX = "v2:"
_IMPORT_PREVIEW_NONCE_SIZE = 12
_IMPORT_PREVIEW_GCM_TAG_SIZE = 16
_IMPORT_PREVIEW_V2_MIN_BYTES = _IMPORT_PREVIEW_NONCE_SIZE + _IMPORT_PREVIEW_GCM_TAG_SIZE
_IMPORT_PREVIEW_V2_HKDF_SALT = b"camptower-participant-import-preview-v2"
_IMPORT_PREVIEW_V2_HKDF_INFO = b"participant-import-preview-aes256gcm"
_IMPORT_PREVIEW_MAX_CLOCK_SKEW_SECONDS = 60
_LEGACY_IMPORT_PREVIEW_HKDF_SALT = b"camptower-participant-import-preview-v1"
_LEGACY_IMPORT_PREVIEW_HKDF_INFO = b"participant-import-preview"


class ImportPreviewTokenError(ValueError):
    """Report an expired, tampered, or context-mismatched import preview token."""


def _derive_import_preview_v2_key(secret: str) -> bytes:
    """Derive a 256-bit AES key for v2 import preview tokens via HKDF-SHA256."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_IMPORT_PREVIEW_V2_HKDF_SALT,
        info=_IMPORT_PREVIEW_V2_HKDF_INFO,
    ).derive(secret.encode("utf-8"))


def _import_preview_v2_aad(*, camp_id: int, user_id: int) -> bytes:
    """Bind v2 import preview ciphertext to camp and user context via AAD."""
    return f"camptower-import-preview-v2:{camp_id}:{user_id}".encode("ascii")


def _decode_import_preview_b64(encoded: str) -> bytes:
    """Strictly decode an ASCII base64url payload without ignoring invalid characters."""
    if not encoded or "+" in encoded or "/" in encoded:
        raise ValueError("Invalid base64url token")
    return base64.b64decode(
        encoded.replace("-", "+").replace("_", "/").encode("ascii"),
        validate=True,
    )


def _legacy_import_preview_cipher() -> MultiFernet:
    """Build a legacy v1 MultiFernet cipher for decrypting in-flight preview tokens."""
    primary, fallbacks = get_configured_secret_keys()
    fernets: list[Fernet] = []
    for secret in (primary, *fallbacks):
        derived_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=_LEGACY_IMPORT_PREVIEW_HKDF_SALT,
            info=_LEGACY_IMPORT_PREVIEW_HKDF_INFO,
        ).derive(secret.encode("utf-8"))
        fernets.append(Fernet(base64.urlsafe_b64encode(derived_key)))
    return MultiFernet(fernets)


def encode_import_preview_token(rows: list[ImportRow], *, camp_id: int, user_id: int) -> str:
    """Encrypt and bind parsed participant import preview rows to a camp and user."""
    primary, _fallbacks = get_configured_secret_keys()
    envelope = {
        "v": 2,
        "iat": int(time.time()),
        "camp_id": camp_id,
        "user_id": user_id,
        "rows": rows_to_payload(rows),
    }
    serialized = json.dumps(envelope, cls=DjangoJSONEncoder, ensure_ascii=False).encode("utf-8")
    nonce = secrets.token_bytes(_IMPORT_PREVIEW_NONCE_SIZE)
    aad = _import_preview_v2_aad(camp_id=camp_id, user_id=user_id)
    ciphertext = AESGCM(_derive_import_preview_v2_key(primary)).encrypt(nonce, serialized, aad)
    return _IMPORT_PREVIEW_V2_PREFIX + base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decode_import_preview_token(
    token: str,
    *,
    camp_id: int,
    user_id: int,
    ttl_seconds: int = IMPORT_PREVIEW_TOKEN_TTL_SECONDS,
) -> list[ImportRow]:
    """Decrypt and validate a scoped, expiring participant import preview token.

    Raises:
        ImportPreviewTokenError: If the token is missing, expired, corrupted,
            tampered with, or bound to a different camp or user.
    """
    if not isinstance(token, str) or not token:
        raise ImportPreviewTokenError("Kein Importvorschau-Token vorhanden.")

    if token.startswith(_IMPORT_PREVIEW_V2_PREFIX):
        encoded = token[len(_IMPORT_PREVIEW_V2_PREFIX) :]
        try:
            raw = _decode_import_preview_b64(encoded)
        except ValueError as error:
            raise ImportPreviewTokenError("Die Importvorschau ist abgelaufen oder ungültig.") from error

        if len(raw) < _IMPORT_PREVIEW_V2_MIN_BYTES:
            raise ImportPreviewTokenError("Die Importvorschau ist abgelaufen oder ungültig.")

        nonce = raw[:_IMPORT_PREVIEW_NONCE_SIZE]
        ciphertext = raw[_IMPORT_PREVIEW_NONCE_SIZE:]
        aad = _import_preview_v2_aad(camp_id=camp_id, user_id=user_id)
        primary, fallbacks = get_configured_secret_keys()

        decrypted: bytes | None = None
        for secret in (primary, *fallbacks):
            try:
                decrypted = AESGCM(_derive_import_preview_v2_key(secret)).decrypt(nonce, ciphertext, aad)
                break
            except InvalidTag:
                continue
        if decrypted is None:
            raise ImportPreviewTokenError("Die Importvorschau ist abgelaufen oder ungültig.")

        try:
            payload = json.loads(decrypted.decode("utf-8"))
        except ValueError as error:
            raise ImportPreviewTokenError("Die Importvorschau ist abgelaufen oder ungültig.") from error

        if (
            not isinstance(payload, dict)
            or isinstance(payload.get("v"), bool)
            or payload.get("v") != 2
            or isinstance(payload.get("camp_id"), bool)
            or payload.get("camp_id") != camp_id
            or isinstance(payload.get("user_id"), bool)
            or payload.get("user_id") != user_id
            or not isinstance(payload.get("rows"), list)
        ):
            raise ImportPreviewTokenError("Die Importvorschau passt nicht zu diesem Lager oder Benutzer.")

        iat = payload.get("iat")
        if not isinstance(iat, int) or isinstance(iat, bool):
            raise ImportPreviewTokenError("Die Importvorschau ist abgelaufen oder ungültig.")

        now = int(time.time())
        if now - iat > ttl_seconds or iat - now > _IMPORT_PREVIEW_MAX_CLOCK_SKEW_SECONDS:
            raise ImportPreviewTokenError("Die Importvorschau ist abgelaufen oder ungültig.")
    else:
        try:
            decrypted_legacy = _legacy_import_preview_cipher().decrypt_at_time(
                token.encode("ascii"),
                ttl=ttl_seconds,
                current_time=int(time.time()),
            )
            payload = json.loads(decrypted_legacy.decode("utf-8"))
        except (InvalidToken, ValueError) as error:
            raise ImportPreviewTokenError("Die Importvorschau ist abgelaufen oder ungültig.") from error

        if (
            not isinstance(payload, dict)
            or isinstance(payload.get("v"), bool)
            or payload.get("v") != 1
            or isinstance(payload.get("camp_id"), bool)
            or payload.get("camp_id") != camp_id
            or isinstance(payload.get("user_id"), bool)
            or payload.get("user_id") != user_id
            or not isinstance(payload.get("rows"), list)
        ):
            raise ImportPreviewTokenError("Die Importvorschau passt nicht zu diesem Lager oder Benutzer.")

    try:
        return rows_from_payload(payload["rows"])
    except (KeyError, TypeError, ValueError, InvalidOperation) as error:
        raise ImportPreviewTokenError("Die Importvorschau enthält ungültige Daten.") from error


ADMIN_ONLY_IMPORT_FIELDS: frozenset[str] = frozenset(
    {"email", "phone", "birth_date", "postal_code", "gender", "kjfp_role"}
)
_PRESERVED_IF_OMITTED_ON_UPDATE: frozenset[str] = frozenset({"birth_date", "postal_code", "gender", "kjfp_role"})


def save_participants(camp, rows, *, allow_admin_fields: bool = True):
    """Persist valid participant import rows, gating admin-only PII fields when disallowed."""
    created = []
    with transaction.atomic():
        for row in rows:
            if not row.valid:
                continue
            archived = Participant.objects.filter(
                camp=camp,
                first_name=row.data["first_name"],
                last_name=row.data["last_name"],
                archived_at__isnull=False,
            ).exists()
            if archived:
                raise ValidationError(
                    f"{row.data['first_name']} {row.data['last_name']} ist archiviert "
                    "und muss zuerst wiederhergestellt werden."
                )
            existing = Participant.objects.filter(
                camp=camp,
                first_name=row.data["first_name"],
                last_name=row.data["last_name"],
            ).first()
            # An empty status is not a model choice. Keep the default on creation
            # and never change an existing registration without an explicit value.
            columns = PARTICIPANT_COLUMNS
            if not str(row.data["status"]).strip():
                columns = [column for column in columns if column != "status"]
            if existing is None:
                create_kwargs = {
                    field: row.data[field]
                    for field in columns
                    if allow_admin_fields or field not in ADMIN_ONLY_IMPORT_FIELDS
                }
                participant = Participant.objects.create(
                    camp=camp,
                    **create_kwargs,
                )
            else:
                provided = set(row.provided_fields)
                update_fields: list[str] = []
                for field_name in columns:
                    if field_name in {"first_name", "last_name"}:
                        continue
                    if not allow_admin_fields and field_name in ADMIN_ONLY_IMPORT_FIELDS:
                        continue
                    if provided and field_name in _PRESERVED_IF_OMITTED_ON_UPDATE and field_name not in provided:
                        continue
                    setattr(existing, field_name, row.data[field_name])
                    update_fields.append(field_name)
                if update_fields:
                    existing.save(update_fields=[*update_fields, "updated_at"])
                participant = existing
            created.append(participant)
    return created
