import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID
from zlib import compress, crc32

import httpx
import pytest
from sqlalchemy.exc import ProgrammingError

from app.attachment_storage import LocalAttachmentStorage, MAX_BYTES, validate_file
from app.identity import Account, require_account
from app.main import create_app

TICKET = UUID(int=100)
OBJECT = UUID(int=101)
KEY = UUID(int=102)
PATH = f"/api/v1/tickets/{TICKET}/attachments"


def chunk(kind, data):
    return len(data).to_bytes(4, "big") + kind + data + crc32(kind + data).to_bytes(4, "big")


PNG = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\0\0\0\1\0\0\0\1\x08\x02\0\0\0")
       + chunk(b"IDAT", compress(b"\0\xff\x00\x00")) + chunk(b"IEND", b""))
ROW = {"id": OBJECT, "uploader_name": "Maya", "file_name": "evidence.png",
       "content_type": "image/png", "size_bytes": len(PNG),
       "created_at": datetime(2026, 12, 22, tzinfo=timezone.utc)}


def call(app, method="GET", path=PATH, **kwargs):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)
    return asyncio.run(request())


def mocked(tmp_path, role="requester"):
    app = create_app()
    app.dependency_overrides[require_account] = lambda: Account(UUID(int=1), role)
    app.state.database = MagicMock()
    app.state.attachment_storage = LocalAttachmentStorage(tmp_path / "private")
    app.state.database.begin.return_value.__enter__.return_value.execute.return_value.scalar_one_or_none.return_value = TICKET
    return app


def upload(app, data=PNG, name="evidence.png"):
    return call(app, "POST", params={"file_name": name, "request_id": str(KEY)},
                content=data, headers={"Content-Type": "application/octet-stream"})


def test_auth_required_on_all_routes():
    app = create_app()
    assert call(app).status_code == 401
    assert upload(app).status_code == 401
    assert call(app, path=f"{PATH}/{OBJECT}/download").status_code == 401


@pytest.mark.parametrize("role", ["requester", "agent", "admin"])
def test_scoped_list(tmp_path, role):
    app = mocked(tmp_path, role)
    conn = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    conn.execute.return_value.scalar_one_or_none.return_value = TICKET
    conn.execute.return_value.mappings.return_value.all.return_value = [ROW] * 26
    result = call(app, params={"page": 2})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert len(result.json()["items"]) == 25 and result.json()["has_next"]
    assert "sha256" not in result.json()["items"][0]
    assert conn.execute.call_args.args[1]["offset"] == 25


@pytest.mark.parametrize("created,status", [(True, 201), (False, 200)])
def test_upload_records_metadata_and_writes_private_object(tmp_path, created, status):
    app = mocked(tmp_path)
    conn = app.state.database.begin.return_value.__enter__.return_value
    conn.execute.return_value.mappings.return_value.one.return_value = {**ROW, "created": created}
    result = upload(app)
    assert result.status_code == status
    assert result.json()["file_name"] == "evidence.png"
    assert app.state.attachment_storage.read(OBJECT, len(PNG), sha256(PNG).hexdigest()) == PNG
    sql, params = conn.execute.call_args.args
    assert "public.add_ticket_attachment" in str(sql)
    assert params["digest"] == sha256(PNG).hexdigest()


@pytest.mark.parametrize("body,name,status", [(b"", "a.png", 422), (b"fake", "a.png", 415),
    (PNG, "a.pdf", 415), (PNG, "../a.png", 422), (PNG, "a.exe", 415),
    (PNG[:-1], "a.png", 415), (b"x" * (MAX_BYTES + 1), "a.png", 413)])
def test_invalid_upload(tmp_path, body, name, status):
    app = mocked(tmp_path)
    assert upload(app, body, name).status_code == status
    assert not app.state.attachment_storage.root.exists()


def test_hidden_parent_denies_upload_and_download(tmp_path):
    app = mocked(tmp_path)
    app.state.database.begin.return_value.__enter__.return_value.execute.return_value.scalar_one_or_none.return_value = None
    conn = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    conn.execute.return_value.scalar_one_or_none.return_value = None
    assert upload(app).status_code == 404
    assert call(app).status_code == 404
    assert call(app, path=f"{PATH}/{OBJECT}/download").status_code == 404
    assert not app.state.attachment_storage.root.exists()


def test_download_rechecks_parent_and_attachment_and_integrity(tmp_path):
    app = mocked(tmp_path)
    storage = app.state.attachment_storage
    storage.write(OBJECT, PNG)
    conn = app.state.database.connect.return_value.execution_options.return_value.__enter__.return_value
    conn.execute.return_value.scalar_one_or_none.return_value = TICKET
    conn.execute.return_value.mappings.return_value.one_or_none.return_value = {**ROW, "sha256": sha256(PNG).hexdigest()}
    path = f"{PATH}/{OBJECT}/download"
    response = call(app, path=path)
    assert response.status_code == 200 and response.content == PNG
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    storage.write(OBJECT, b"tampered")
    assert call(app, path=path).status_code == 503
    conn.execute.return_value.mappings.return_value.one_or_none.return_value = None
    assert call(app, path=path).status_code == 404


@pytest.mark.parametrize("code,status", [("P0191", 404), ("P0192", 409), ("P0193", 403), ("P0194", 409), ("42883", 503)])
def test_writer_errors(tmp_path, code, status):
    app = mocked(tmp_path)
    conn = app.state.database.begin.return_value.__enter__.return_value
    parent = MagicMock()
    parent.scalar_one_or_none.return_value = TICKET
    conn.execute.side_effect = [MagicMock(), parent, MagicMock(),
                                ProgrammingError("stmt", {}, SimpleNamespace(sqlstate=code))]
    assert upload(app).status_code == status
    assert not app.state.attachment_storage.root.exists()


def test_regular_app_has_no_local_storage(tmp_path):
    app = mocked(tmp_path)
    del app.state.attachment_storage
    assert call(app).status_code == 503


def test_staging_rejects_all_attachment_routes_even_if_local_storage_is_misconfigured(tmp_path):
    app = mocked(tmp_path)
    app.state.deployment = "staging"
    assert call(app).status_code == 503
    assert upload(app).status_code == 503
    assert call(app, path=f"{PATH}/{OBJECT}/download").status_code == 503
    app.state.database.begin.assert_not_called()
    app.state.database.connect.assert_not_called()
    assert not app.state.attachment_storage.root.exists()


def test_supported_format_screening():
    assert validate_file("fixture.PNG", PNG) == "image/png"
    pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    xref_offset = len(pdf)
    pdf += b"xref\n0 2\n0000000000 65535 f \n0000000009 00000 n \ntrailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n" + str(xref_offset).encode() + b"\n%%EOF\n"
    assert validate_file("fixture.pdf", pdf) == "application/pdf"
    # Structurally recognizable minimal JPEG frame and scan fixture.
    jpeg = bytes.fromhex("ffd8 ffc0 000b 08 0001 0001 01 01 11 00 ffda 0008 01 01 00 00 3f 00 11 ffd9")
    assert validate_file("fixture.jpeg", jpeg) == "image/jpeg"


@pytest.mark.parametrize("name,data", [
    ("fake.jpg", b"\xff\xd8\xff\xe0" + b"0"*12 + b"\xff\xda\xff\xd9"),
    ("fake.pdf", b"%PDF-1.4\nstartxref\n0\n%%EOF\n"),
])
def test_signature_only_is_not_enough(name, data):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        validate_file(name, data)
    assert error.value.status_code == 415
