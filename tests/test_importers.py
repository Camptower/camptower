from io import BytesIO
from unittest.mock import patch

import pytest
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from billing.forms import ParticipantImportForm
from billing.importers import (
    decode_import_preview_token,
    describe_import,
    encode_import_preview_token,
    preview_participants,
    save_participants,
)
from billing.models import Participant
from billing.permissions import ADMIN_GROUP, EDITOR_GROUP
from tests.factories import ActorFactory, CampFactory, GroupFactory, ParticipantFactory, SuperUserFactory


def test_csv_preview_validates_required_fields_and_numbers():
    payload = (
        b"Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz,ist_n\xc3\xa4chte\n"
        b"Ada,,01.08.2026,10.08.2026,1.0,1.0,abc\n"
        b"Grace,Hopper,01.08.2026,10.08.2026,1.0,1.0,3\n"
    )

    rows = preview_participants(BytesIO(payload), "teilnehmer.csv")

    assert rows[0].valid is False
    assert "Nachname: Pflichtfeld fehlt" in rows[0].errors
    assert "actual_nights: keine gültige Zahl" in rows[0].errors

    assert rows[1].valid is True
    assert rows[1].data["actual_nights"] == 3


def test_csv_preview_validates_dates_and_rates():
    payload = (
        b"Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz\n"
        b"Invalid,Date,99.99.2026,10.08.2026,1.0,1.0\n"
        b"Invalid,Rate,01.08.2026,10.08.2026,1.5,-0.1\n"
        b"Valid,Person,01.08.2026,10.08.2026,1.0,1.0\n"
    )

    rows = preview_participants(BytesIO(payload), "teilnehmer.csv")

    assert rows[0].valid is False
    assert "Anreise: ungültiges Datumsformat" in rows[0].errors[0]

    assert rows[1].valid is False
    assert "Hilfssatz: Wert muss zwischen 0 und 1 liegen" in rows[1].errors
    assert "Berufssatz: Wert muss zwischen 0 und 1 liegen" in rows[1].errors

    assert rows[2].valid is True


def test_csv_preview_parses_optional_and_unknown_fields():
    payload = (
        b"Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz,Telefon,Kind,Lieblingsessen,Verein\n"
        b"Max,Mustermann,01.08.2026,10.08.2026,1.0,1.0,01234,Ja,Pizza,LSV\n"
    )

    rows = preview_participants(BytesIO(payload), "teilnehmer.csv")

    assert rows[0].valid is True
    assert rows[0].data["first_name"] == "Max"
    assert rows[0].data["phone"] == "01234"
    assert rows[0].data["is_child"] is True
    # Unknown fields should be joined into notes
    assert "Lieblingsessen: Pizza" in rows[0].data["notes"]
    assert "Verein: LSV" in rows[0].data["notes"]


def test_csv_preview_handles_none_values():
    from billing.importers import normalize_row

    # Simulates what openpyxl returns for empty cells
    row = normalize_row({"Vorname": "Empty", "Nachname": "Row", "Email": None}, 1)
    assert row.data["email"] == ""


@pytest.mark.django_db
def test_save_participants_upserts_valid_rows():
    camp = CampFactory()
    payload = (
        b"Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz,Email\n"
        b"Ada,Lovelace,01.08.2026,10.08.2026,1.0,1.0,ada@example.org\n"
    )
    rows = preview_participants(BytesIO(payload), "teilnehmer.csv")

    save_participants(camp, rows)
    save_participants(camp, rows)

    assert Participant.objects.count() == 1
    assert Participant.objects.get().email == "ada@example.org"


@pytest.mark.django_db
def test_participant_save_calculates_booked_nights():
    camp = CampFactory()
    import datetime

    participant = ParticipantFactory(
        camp=camp, arrival_date=datetime.date(2026, 8, 1), departure_date=datetime.date(2026, 8, 10), booked_nights=0
    )
    assert participant.booked_nights == 9


@pytest.mark.django_db
def test_save_participants_rejects_archived_name_conflict():
    camp = CampFactory()
    ParticipantFactory(camp=camp, first_name="Ada", last_name="Lovelace", archived_at="2026-06-09T12:00:00Z")
    payload = b"Vorname,Nachname,Anreise,Abreise,Hilfssatz,Berufssatz\nAda,Lovelace,01.08.2026,10.08.2026,1.0,1.0\n"
    rows = preview_participants(BytesIO(payload), "teilnehmer.csv")

    with pytest.raises(ValidationError, match="archiviert"):
        save_participants(camp, rows)


def test_xlsx_preview_rejects_invalid_magic_number():
    with pytest.raises(ValidationError, match="gültiges Excel"):
        preview_participants(BytesIO(b"not-an-xlsx"), "teilnehmer.xlsx")


def test_csv_preview_rejects_non_utf8_content():
    with pytest.raises(ValidationError, match="UTF-8"):
        preview_participants(BytesIO(b"first_name,last_name\n\xff,Test\n"), "teilnehmer.csv")


def test_participant_import_form_rejects_unsupported_extension_and_large_files():
    unsupported = ParticipantImportForm(files={"file": SimpleUploadedFile("participants.txt", b"data")})
    oversized = ParticipantImportForm(
        files={"file": SimpleUploadedFile("participants.csv", b"x" * (5 * 1024 * 1024 + 1))}
    )

    assert unsupported.is_valid() is False
    assert oversized.is_valid() is False
    assert "file" in unsupported.errors
    assert "file" in oversized.errors


@pytest.mark.django_db
def test_import_confirm_rejects_invalid_signature(client):
    user = SuperUserFactory(username="admin", email="admin@example.test")
    camp = CampFactory()
    client.force_login(user)

    response = client.post(
        reverse("participant-import", args=[camp.pk]),
        {
            "confirm": "1",
            "rows": "invalid-signature",
        },
    )

    assert response.status_code == 302
    assert response["Location"] == reverse("participant-import", args=[camp.pk])
    assert Participant.objects.filter(first_name="Ada").count() == 0


REQUIRED_HEADERS = ("Vorname", "Nachname", "Anreise", "Abreise", "Hilfssatz", "Berufssatz")
VALID_ROW = ("Ada", "Beispiel", "01.08.2026", "04.08.2026", "0", "1")


def _import_upload(extension, records):
    if extension == "csv":
        content = "\n".join(",".join(record) for record in records).encode()
    else:
        workbook = Workbook()
        for record in records:
            workbook.active.append(record)
        buffer = BytesIO()
        workbook.save(buffer)
        content = buffer.getvalue()
    return SimpleUploadedFile(f"liste.{extension}", content)


@pytest.mark.django_db
def test_import_help_and_template_match_required_fields(client, logged_in_admin):
    camp = CampFactory()
    response = client.get(reverse("participant-import", args=[camp.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    assert ", ".join(REQUIRED_HEADERS) in html
    assert "first_name" not in html
    assert "CSV oder XLSX, höchstens 5 MB." in html
    assert 'name="confirm"' not in html

    empty = client.post(reverse("participant-import", args=[camp.pk]), {})
    assert set(empty.context["form"].errors) == {"file"}
    assert empty.context["signed_rows"] is None
    assert b'name="confirm"' not in empty.content
    assert not Participant.objects.exists()

    template = client.get(reverse("participant-import-template", args=[camp.pk]))
    headers = load_workbook(BytesIO(template.content)).active[1]
    assert [cell.value for cell in headers if cell.value.endswith("*")] == [f"{name}*" for name in REQUIRED_HEADERS]
    examples = preview_participants(BytesIO(template.content), "vorlage.xlsx")
    assert examples and all(row.valid for row in examples)
    missing = preview_participants(BytesIO(b"Vorname,Nachname\n , \n"), "leer.csv")
    assert missing[0].errors == [f"{label}: Pflichtfeld fehlt" for label in REQUIRED_HEADERS]


@pytest.mark.django_db
@pytest.mark.parametrize("extension", ["csv", "xlsx"])
@pytest.mark.parametrize("records", [[REQUIRED_HEADERS], [REQUIRED_HEADERS[:2], VALID_ROW[:2]]])
def test_import_with_no_valid_rows_keeps_correction_without_confirmation(client, logged_in_admin, extension, records):
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    preview = client.post(path, {"file": _import_upload(extension, records)})
    assert preview.status_code == 200
    html = preview.content.decode()
    assert "0 gültige Zeilen" in html
    if len(records) == 2:
        assert "1 fehlerhafte Zeile" in html
        for label in REQUIRED_HEADERS[2:]:
            assert f"{label}: Pflichtfeld fehlt" in html
    else:
        assert "0 fehlerhafte Zeilen" in html
        assert "Die Datei enthält keine Datenzeilen." in html
    assert 'role="alert"' in html
    assert "Korrigiere die Datei und lade sie erneut hoch." in html
    assert 'name="confirm"' not in html
    assert 'name="rows"' not in html
    assert not Participant.objects.exists()

    next_preview = client.post(path, {"file": _import_upload(extension, [REQUIRED_HEADERS, VALID_ROW])})
    assert 'name="confirm"' in next_preview.content.decode()
    assert not Participant.objects.exists()
    saved = client.post(path, {"confirm": "1", "rows": next_preview.context["signed_rows"]})
    assert saved.status_code == 302
    assert Participant.objects.get().camp == camp


@pytest.mark.django_db
@pytest.mark.parametrize("raw", [b"Vorname,Nachname\n", b"Vorname,Nachname\nAda,Beispiel\n"])
def test_direct_import_confirmation_rejects_old_preview_without_valid_rows(client, logged_in_admin, raw):
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    rows = preview_participants(BytesIO(raw), "liste.csv")
    signed = encode_import_preview_token(rows, camp_id=camp.pk, user_id=logged_in_admin.pk)
    with patch("billing.views.save_participants", wraps=save_participants) as save:
        response = client.post(path, {"confirm": "1", "rows": signed, "valid_count": "99"})
    save.assert_not_called()
    assert response.status_code == 400
    assert "0 gültige Zeilen" in response.content.decode()
    assert 'name="confirm"' not in response.content.decode()
    assert not list(messages.get_messages(response.wsgi_request))
    assert not Participant.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("extension", ["csv", "xlsx"])
@pytest.mark.parametrize(
    ("role", "extra", "summary", "expected"),
    [
        (ADMIN_GROUP, [], "1 gültige Zeile · 0 fehlerhafte Zeilen", ["Ada"]),
        (EDITOR_GROUP, [("Eva", *VALID_ROW[1:-1], "2")], "1 gültige Zeile · 1 fehlerhafte Zeile", ["Ada"]),
        (ADMIN_GROUP, [("Eva", *VALID_ROW[1:])], "2 gültige Zeilen · 0 fehlerhafte Zeilen", ["Ada", "Eva"]),
    ],
)
def test_import_persists_only_announced_rows(client, extension, role, extra, summary, expected):
    user = ActorFactory()
    user.groups.add(GroupFactory(name=role))
    client.force_login(user)
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    records = [REQUIRED_HEADERS, VALID_ROW, *extra]
    preview = client.post(path, {"file": _import_upload(extension, records)})
    assert preview.status_code == 200
    html = preview.content.decode()
    assert summary in html
    assert 'role="status"' in html
    assert 'name="confirm"' in html
    assert "In Ordnung" in html
    if len(extra) + 1 > len(expected):
        assert "Berufssatz: Wert muss zwischen 0 und 1 liegen" in html
        assert "Nur die gültigen Zeilen werden importiert." in html
    assert not Participant.objects.exists()

    signed = preview.context["signed_rows"]
    announced = decode_import_preview_token(signed, camp_id=camp.pk, user_id=user.pk)
    assert [row.data["first_name"] for row in announced] == expected
    response = client.post(path, {"confirm": "1", "rows": signed, "valid_count": "99"})
    assert response.status_code == 302
    assert response["Location"] == reverse("camp-detail", args=[camp.pk])
    assert (
        list(Participant.objects.filter(camp=camp).order_by("first_name").values_list("first_name", flat=True))
        == expected
    )
    result = "1 Teilnehmer wurde importiert." if len(expected) == 1 else "2 Teilnehmer wurden importiert."
    assert [(msg.level, str(msg)) for msg in messages.get_messages(response.wsgi_request)] == [
        (messages.SUCCESS, result)
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("extension", "column", "invalid"),
    [
        ("csv", 0, "A" * 121),
        ("xlsx", 1, "B" * 121),
        ("csv", 4, "NaN"),
        ("xlsx", 5, "NaN"),
        ("xlsx", 2, 0),
        ("xlsx", 3, 0),
        ("csv", 6, "Infinity"),
        ("xlsx", 6, -1),
        ("xlsx", 6, 2**31),
        ("csv", 7, "0" * 81),
        ("xlsx", 8, "a" * 255),
        ("csv", 9, "Notiz\x00Ende"),
    ],
)
def test_invalid_value_cannot_hide_or_join_the_valid_subset(client, logged_in_admin, extension, column, invalid):
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    headers = (*REQUIRED_HEADERS, "actual_nights", "Telefon", "E-Mail", "Notizen")
    bad = ["Eva", *VALID_ROW[1:], "1", "", "", ""]
    bad[column] = invalid
    records = [headers, bad, (*VALID_ROW, "0", "", "", "")]
    preview = client.post(path, {"file": _import_upload(extension, records)})
    assert preview.status_code == 200
    assert "1 gültige Zeile · 1 fehlerhafte Zeile" in preview.content.decode()
    assert preview.context["rows"][0].errors[0].startswith(f"{headers[column]}:")
    assert not Participant.objects.exists()
    response = client.post(path, {"confirm": "1", "rows": preview.context["signed_rows"]})
    assert response.status_code == 302
    assert Participant.objects.get(camp=camp).first_name == "Ada"


def test_xlsx_numeric_note_preserves_extra_columns():
    rows = [(*REQUIRED_HEADERS, "Notizen", "Team"), (*VALID_ROW, 42, "Süd")]
    (row,) = preview_participants(_import_upload("xlsx", rows).file, "liste.xlsx")
    assert row.valid
    assert row.data["notes"] == "42\nTeam: Süd"


@pytest.mark.django_db
def test_older_mixed_preview_imports_only_valid_rows(client, logged_in_admin):
    camp = CampFactory()
    records = [REQUIRED_HEADERS, VALID_ROW, ("Eva", *VALID_ROW[1:-1], "2")]
    rows = preview_participants(_import_upload("csv", records).file, "liste.csv")
    signed = encode_import_preview_token(rows, camp_id=camp.pk, user_id=logged_in_admin.pk)
    response = client.post(reverse("participant-import", args=[camp.pk]), {"confirm": "1", "rows": signed})
    assert response.status_code == 302
    assert Participant.objects.get(camp=camp).first_name == "Ada"
    assert [str(msg) for msg in messages.get_messages(response.wsgi_request)] == ["1 Teilnehmer wurde importiert."]


@pytest.mark.django_db
def test_archived_name_after_preview_rolls_back_even_an_earlier_valid_row(client, logged_in_admin):
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    records = [REQUIRED_HEADERS, VALID_ROW, ("Eva", *VALID_ROW[1:])]
    preview = client.post(path, {"file": _import_upload("csv", records)})
    assert preview.context["valid_count"] == 2
    ParticipantFactory(camp=camp, first_name="Eva", last_name="Beispiel", archived_at="2026-06-09T12:00:00Z")
    before = list(Participant.objects.values())
    response = client.post(path, {"confirm": "1", "rows": preview.context["signed_rows"]})
    assert response.status_code == 302
    assert response.url == path
    assert list(Participant.objects.values()) == before
    (notice,) = messages.get_messages(response.wsgi_request)
    assert notice.level == messages.ERROR
    assert "archiviert" in str(notice)


def test_import_preview_allows_text_at_the_storage_limit():
    headers = (*REQUIRED_HEADERS, "Telefon", "E-Mail", "PLZ")
    record = ("A" * 120, "B" * 120, *VALID_ROW[2:], "0" * 80, "a" * 241 + "@example.test", "1" * 20)
    rows = preview_participants(_import_upload("csv", [headers, record]).file, "liste.csv")
    assert rows[0].valid
    assert rows[0].data["phone"] == "0" * 80
    assert len(rows[0].data["email"]) == 254


@pytest.mark.django_db
@pytest.mark.parametrize("invalid", ["expired", "tampered", "other_user", "other_camp", "lost_access"])
def test_direct_import_confirmation_requires_current_authorized_preview(client, logged_in_admin, invalid):
    camp = CampFactory()
    rows = preview_participants(_import_upload("csv", [REQUIRED_HEADERS, VALID_ROW]).file, "liste.csv")
    if invalid == "expired":
        with patch("billing.importers.time.time", return_value=1):
            signed = encode_import_preview_token(rows, camp_id=camp.pk, user_id=logged_in_admin.pk)
    else:
        signed = encode_import_preview_token(rows, camp_id=camp.pk, user_id=logged_in_admin.pk)
    if invalid == "tampered":
        signed += "!"
    elif invalid == "other_user":
        editor = ActorFactory()
        editor.groups.add(GroupFactory(name=EDITOR_GROUP))
        client.force_login(editor)
    elif invalid == "other_camp":
        camp = CampFactory(name="Zweites Lager")
    elif invalid == "lost_access":
        logged_in_admin.groups.clear()
    path = reverse("participant-import", args=[camp.pk])
    response = client.post(path, {"confirm": "1", "rows": signed})
    assert response.status_code == 302
    if invalid == "lost_access":
        assert response["Location"].startswith(reverse("login"))
    else:
        assert response["Location"] == path
        assert [msg.level for msg in messages.get_messages(response.wsgi_request)] == [messages.ERROR]
    assert not Participant.objects.exists()


@pytest.mark.parametrize("delimiter", [",", ";"])
def test_csv_uses_the_header_for_the_separator_and_reports_physical_source_lines(delimiter):
    raw = [
        delimiter.join(("Nachname*", "first_name", *REQUIRED_HEADERS[2:], '"Essen, Getränke; Hinweise"')),
        "",
        delimiter.join(("Übung", "Ada", *VALID_ROW[2:4], '"0,25"', "1", '"Obst, Brot; Tee\nund Wasser"')),
        delimiter.join(("", "Lio", *VALID_ROW[2:], "")),
        "",
        delimiter.join(("Muster", "Lia", *VALID_ROW[2:], "")),
    ]
    rows = preview_participants(BytesIO("\r\n".join(raw).encode("utf-8-sig")), "liste.csv")

    assert [row.row_number for row in rows] == [3, 5, 7]
    assert rows[0].valid and rows[2].valid
    assert rows[0].data["last_name"] == "Übung"
    assert str(rows[0].data["hilfssatz"]) == "0.25"
    assert rows[0].data["notes"] == "Essen, Getränke; Hinweise: Obst, Brot; Tee\nund Wasser"
    assert rows[1].errors == ["Nachname: Pflichtfeld fehlt"]


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
@pytest.mark.parametrize("headers", [("E-Mail", "E-Mail"), ("Email", " e-MAIL* "), ("Gruppe", "Gruppe")])
def test_ambiguous_headers_cannot_silently_clear_a_value(extension, headers):
    records = [(*REQUIRED_HEADERS, *headers), (*VALID_ROW, "ada@example.test", "")]
    upload = _import_upload(extension, records)
    with pytest.raises(ValidationError, match="Spalten 7 und 8"):
        preview_participants(upload.file, upload.name)


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_value_without_heading_is_a_row_error_and_blank_optional_cells_are_allowed(extension):
    records = [
        (*REQUIRED_HEADERS, "PLZ"),
        (*VALID_ROW, "01234", "Überhang"),
        ("Eva", *VALID_ROW[1:], ""),
    ]
    upload = _import_upload(extension, records)
    bad, good = preview_participants(upload.file, upload.name)
    assert not bad.valid
    assert "Spalte 8" in bad.errors[0]
    assert "Überschrift" in bad.errors[0]
    assert good.valid
    assert good.data["postal_code"] == ""
    assert "postal_code" in good.provided_fields


def test_csv_unclosed_quoted_field_reports_the_start_of_the_record():
    content = ",".join(REQUIRED_HEADERS) + ",Notizen\n\n" + ",".join(VALID_ROW) + ',"offen\nweiter'
    with pytest.raises(ValidationError, match="Zeile 3"):
        preview_participants(BytesIO(content.encode()), "liste.csv")


@pytest.mark.django_db
@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_import_preview_distinguishes_rows_from_people_without_changing_upsert(client, logged_in_admin, extension):
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    ada = ParticipantFactory(camp=camp, first_name="Ada", last_name="Beispiel", email="alt@example.test")
    other = ParticipantFactory(
        camp=CampFactory(name="Zweites Lager"),
        first_name="Eva",
        last_name="Beispiel",
        email="anderes-lager@example.test",
    )
    records = [
        (*REQUIRED_HEADERS, "Email"),
        (*VALID_ROW, "erste@example.test"),
        ("Eva", *VALID_ROW[1:], "eva@example.test"),
        (*VALID_ROW, ""),
        (*VALID_ROW[:-1], "2", "ungueltig@example.test"),
    ]
    preview = client.post(path, {"file": _import_upload(extension, records)})
    html = preview.content.decode()
    assert "3 gültige Zeilen · 1 fehlerhafte Zeile" in html
    assert "2 Personen" in html
    assert "Gültige Zeilen importieren (2 Personen)" in html
    assert "Gleicher Name in Zeile 4" in html
    assert html.count("Wird aktualisiert") == 1
    assert html.count("In Ordnung · Neu") == 1
    assert "01.08.2026 – 04.08.2026" in html
    assert "Nur Admins können" not in html
    assert "Leere oder fehlende Felder" in html
    assert "alt@example.test" not in html and "anderes-lager@example.test" not in html
    assert list(camp.participants.values_list("email", flat=True)) == ["alt@example.test"]
    token = preview.context["signed_rows"]
    signed = decode_import_preview_token(token, camp_id=camp.pk, user_id=logged_in_admin.pk)
    assert [row.row_number for row in signed] == [2, 3, 4]

    result = client.post(path, {"confirm": "1", "rows": token, "person_count": "77"})
    assert [str(message) for message in messages.get_messages(result.wsgi_request)] == [
        "2 Teilnehmer wurden importiert."
    ]
    assert camp.participants.count() == 2
    ada.refresh_from_db()
    assert ada.email == ""
    assert camp.participants.get(first_name="Eva").email == "eva@example.test"
    other.refresh_from_db()
    assert other.email == "anderes-lager@example.test"


@pytest.mark.django_db
def test_archived_name_blocks_the_whole_preview_and_can_be_corrected(client, logged_in_admin):
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    ParticipantFactory(camp=camp, first_name="Eva", last_name="Beispiel", archived_at="2026-06-09T12:00:00Z")
    records = [REQUIRED_HEADERS, VALID_ROW, ("Eva", *VALID_ROW[1:])]
    preview = client.post(path, {"file": _import_upload("xlsx", records)})
    assert "Archiviert" in preview.content.decode()
    assert 'role="alert"' in preview.content.decode()
    assert preview.context["signed_rows"] is None
    assert b'name="confirm"' not in preview.content
    assert camp.participants.count() == 1

    corrected = client.post(path, {"file": _import_upload("xlsx", records[:2])})
    assert corrected.context["signed_rows"]
    assert camp.participants.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("extension", ["csv", "xlsx"])
@pytest.mark.parametrize("status", [None, "", "   "])
def test_empty_import_status_uses_model_default_for_new_people_and_preserves_existing_status(
    client, logged_in_admin, extension, status
):
    camp = CampFactory()
    path = reverse("participant-import", args=[camp.pk])
    existing = [
        ParticipantFactory(camp=camp, first_name=str(i), last_name="Beispiel", status=value)
        for i, value in enumerate(Participant.Status.values)
    ]
    headers = REQUIRED_HEADERS if status is None else (*REQUIRED_HEADERS, "Status")
    row = VALID_ROW if status is None else (*VALID_ROW, status)
    records = [headers, row, *((p.first_name, *row[1:]) for p in existing)]
    preview = client.post(path, {"file": _import_upload(extension, records)})
    assert preview.context["valid_count"] == len(existing) + 1
    response = client.post(path, {"confirm": "1", "rows": preview.context["signed_rows"]})
    assert response.status_code == 302
    assert camp.participants.get(first_name="Ada").status == Participant.Status.REGISTERED
    assert list(camp.participants.exclude(first_name="Ada").order_by("pk").values_list("status", flat=True)) == list(
        Participant.Status.values
    )
    listing = client.get(response.url, {"bereich": "teilnehmende"})
    assert "Ada Beispiel" in listing.content.decode()


@pytest.mark.django_db
def test_duplicate_preview_matches_exact_names_once_and_keeps_explicit_status(django_assert_num_queries):
    camp = CampFactory()
    ParticipantFactory(camp=camp, first_name="Eda", last_name="Beispiel", archived_at="2026-06-09T12:00:00Z")
    records = [
        (*REQUIRED_HEADERS, "Status"),
        (*VALID_ROW, "Storniert"),
        ("ada", *VALID_ROW[1:], "active"),
        (*VALID_ROW, ""),
    ]
    rows = preview_participants(_import_upload("csv", records).file, "liste.csv")
    with django_assert_num_queries(1):
        preview = describe_import(camp, rows)
    assert preview.person_count == 2
    assert not preview.has_archived and not preview.has_updates
    assert preview.entries[0][1] == "Gleicher Name in Zeile 4"
    save_participants(camp, rows)
    assert camp.participants.get(first_name="Ada").status == Participant.Status.CANCELLED
    assert camp.participants.get(first_name="ada").status == Participant.Status.ACTIVE
