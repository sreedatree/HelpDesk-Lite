from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError
from starlette.concurrency import run_in_threadpool

from app.attachment_storage import MAX_BYTES, LocalAttachmentStorage, validate_file
from app.identity import Account, require_account
from app.tickets import set_ticket_identity

router = APIRouter(prefix="/api/v1/tickets", tags=["Attachments"])
PAGE_SIZE = 25
FIELDS = "id, uploader_name, file_name, content_type, size_bytes, created_at"


class Attachment(BaseModel):
    id: UUID
    uploader_name: str
    file_name: str
    content_type: Literal["image/png", "image/jpeg", "application/pdf"]
    size_bytes: int
    created_at: datetime


class AttachmentPage(BaseModel):
    items: list[Attachment]
    has_next: bool


def resources(request: Request):
    if getattr(request.app.state, "deployment", "local") == "staging":
        raise HTTPException(503, "Attachments are unavailable in staging.")
    engine = request.app.state.database
    storage = getattr(request.app.state, "attachment_storage", None)
    if engine is None or not isinstance(storage, LocalAttachmentStorage):
        raise HTTPException(503, "Local attachment storage is unavailable.")
    return engine, storage


def attachment_error(error: DBAPIError) -> HTTPException:
    code = getattr(error.orig, "sqlstate", None)
    errors = {
        "P0191": (404, "Ticket unavailable."),
        "P0192": (409, "This upload request was already used for a different file."),
        "P0193": (403, "Account unavailable."),
        "P0194": (409, "Closed tickets are read-only. Reopen the ticket before uploading."),
        "22023": (422, "Invalid attachment metadata."),
        "42P01": (503, "Attachments are unavailable. Apply migration 0021."),
        "42883": (503, "Attachments are unavailable. Apply migration 0021."),
    }
    if code in errors:
        return HTTPException(*errors[code])
    if isinstance(error, OperationalError):
        return HTTPException(503, "Attachments are unavailable.")
    raise error


def scoped_parent(connection, ticket_id, account):
    set_ticket_identity(connection, account)
    parent = connection.execute(text("SELECT id FROM public.tickets WHERE id = :ticket_id"),
                                {"ticket_id": ticket_id}).scalar_one_or_none()
    if parent is None:
        raise HTTPException(404, "Ticket unavailable.")


@router.get("/{ticket_id}/attachments", response_model=AttachmentPage)
def list_attachments(ticket_id: UUID, request: Request, response: Response,
                     account: Annotated[Account, Depends(require_account)],
                     page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1):
    response.headers["Cache-Control"] = "no-store"
    engine, _ = resources(request)
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                scoped_parent(connection, ticket_id, account)
                rows = connection.execute(text(f"""
                    SELECT {FIELDS} FROM public.ticket_attachments WHERE ticket_id = :ticket_id
                    ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset
                """), {"ticket_id": ticket_id, "limit": PAGE_SIZE + 1, "offset": (page - 1) * PAGE_SIZE}).mappings().all()
                return AttachmentPage(items=[Attachment.model_validate(row) for row in rows[:PAGE_SIZE]],
                                      has_next=len(rows) > PAGE_SIZE)
    except DBAPIError as error:
        raise attachment_error(error) from error
    except TimeoutError as error:
        raise HTTPException(503, "Attachments are unavailable.") from error


def save_attachment(engine, storage, ticket_id, account, request_id, name, data):
    content_type = validate_file(name, data)
    try:
        with engine.begin() as connection:
            set_ticket_identity(connection, account)
            row = connection.execute(text(f"""
                SELECT {FIELDS}, created FROM public.add_ticket_attachment(
                    :ticket_id, :request_id, :name, :content_type, :size, :digest)
            """), {"ticket_id": ticket_id, "request_id": request_id, "name": name,
                   "content_type": content_type, "size": len(data), "digest": sha256(data).hexdigest()}).mappings().one()
            attachment = Attachment.model_validate(row)
            # A retry can restore an identical missing object. If the database
            # commit fails after writing, an unreachable orphan may remain.
            storage.write(attachment.id, data)
            return attachment, row["created"]
    except DBAPIError as error:
        raise attachment_error(error) from error
    except (OSError, TimeoutError) as error:
        raise HTTPException(503, "Attachments are unavailable.") from error


@router.post("/{ticket_id}/attachments", response_model=Attachment, status_code=201,
             responses={200: {"model": Attachment, "description": "Safe retry"}},
             openapi_extra={"requestBody": {"required": True, "content": {
                 "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
             }}})
async def upload_attachment(ticket_id: UUID, request: Request, response: Response,
                            account: Annotated[Account, Depends(require_account)],
                            request_id: UUID, file_name: Annotated[str, Query(min_length=1, max_length=180)]):
    engine, storage = resources(request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "Send the file as application/octet-stream.")
    # Authorize before reading bytes; writer checks access and state again
    # under its parent lock after the bounded upload body has been received.
    def check_parent():
        try:
            with engine.begin() as connection:
                scoped_parent(connection, ticket_id, account)
        except DBAPIError as error:
            raise attachment_error(error) from error
        except TimeoutError as error:
            raise HTTPException(503, "Attachments are unavailable.") from error
    await run_in_threadpool(check_parent)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Files must be 5 MiB or smaller.")
        data.extend(chunk)
    attachment, created = await run_in_threadpool(
        save_attachment, engine, storage, ticket_id, account, request_id, file_name, bytes(data))
    response.headers["Cache-Control"] = "no-store"
    response.status_code = 201 if created else 200
    return attachment


@router.get("/{ticket_id}/attachments/{attachment_id}/download", response_class=Response,
            responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
def download_attachment(ticket_id: UUID, attachment_id: UUID, request: Request,
                        account: Annotated[Account, Depends(require_account)]):
    engine, storage = resources(request)
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                scoped_parent(connection, ticket_id, account)
                row = connection.execute(text(f"""
                    SELECT {FIELDS}, sha256 FROM public.ticket_attachments
                    WHERE ticket_id = :ticket_id AND id = :attachment_id
                """), {"ticket_id": ticket_id, "attachment_id": attachment_id}).mappings().one_or_none()
                if row is None:
                    raise HTTPException(404, "Attachment unavailable.")
                data = storage.read(attachment_id, row["size_bytes"], row["sha256"])
                return Response(data, media_type="application/octet-stream", headers={
                    "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row["file_name"], safe=""),
                    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                })
    except DBAPIError as error:
        raise attachment_error(error) from error
    except (OSError, TimeoutError) as error:
        raise HTTPException(503, "Attachments are unavailable.") from error
