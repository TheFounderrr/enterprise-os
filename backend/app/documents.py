import io
import logging
import os
import socket
import struct
import time

from fastapi import HTTPException
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from .http_security import FILE_LIMIT
from .models import Document, DocumentContent, Request
from .policy import HR, ROLES

EXTENSIONS = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}
IMAGE_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG"}
logging.getLogger("pypdf").addHandler(logging.NullHandler())
logging.getLogger("pypdf").propagate = False


def document_query(actor, request_id, *, owner_only=False):
    query = select(Document).join(Request, (Request.id == Document.request_id)
                                 & (Request.company_id == Document.company_id)).where(
        Document.company_id == actor.company_id, Document.request_id == request_id,
        Document.classification == "MEDICAL", Request.kind == "SICK",
    )
    if actor.role not in ROLES:
        raise HTTPException(403, "Document access denied")
    return query if actor.role == HR and not owner_only else query.where(Request.user_id == actor.id)


def validate(content, media):
    if media not in EXTENSIONS:
        raise HTTPException(415, "Unsupported document format")
    try:
        source = io.BytesIO(content)
        if media == "application/pdf":
            if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
                raise ValueError
            pdf = PdfReader(source, strict=True)
            if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 250:
                raise ValueError
        else:
            if media == "image/jpeg" and not content.endswith(b"\xff\xd9"):
                raise ValueError
            if media == "image/png" and not content.endswith(b"IEND\xaeB\x60\x82"):
                raise ValueError
            with Image.open(source, formats=[IMAGE_FORMATS[media]]) as image:
                if image.width * image.height > 20_000_000 or getattr(image, "n_frames", 1) != 1:
                    raise ValueError
                image.verify()
            with Image.open(io.BytesIO(content), formats=[IMAGE_FORMATS[media]]) as image:
                image.load()
    except Exception:
        raise HTTPException(415, "Malformed or unsupported document") from None


def scan(content):
    """Only an explicit clean verdict from the local ClamAV daemon allows storage."""
    try:
        port = int(os.getenv("CLAMD_LOCAL_PORT", ""))
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            deadline = time.monotonic() + 10
            connection.sendall(b"zINSTREAM\0")
            for start in range(0, len(content), 64 * 1024):
                chunk = content[start:start + 64 * 1024]
                connection.settimeout(max(0.001, deadline - time.monotonic()))
                connection.sendall(struct.pack("!I", len(chunk)) + chunk)
            connection.sendall(b"\0" * 4)
            reply = bytearray()
            while len(reply) < 512 and time.monotonic() < deadline:
                connection.settimeout(max(0.001, deadline - time.monotonic()))
                part = connection.recv(512 - len(reply))
                if not part:
                    break
                reply.extend(part)
                if b"\0" in part:
                    break
        if reply == b"stream: OK\0":
            return
        if reply.startswith(b"stream: ") and reply.endswith(b" FOUND\0"):
            raise HTTPException(422, "Document rejected by security screening")
    except (OSError, ValueError, OverflowError):
        pass
    raise HTTPException(503, "Document screening unavailable")


async def verified_upload(file):
    try:
        content = await file.read(FILE_LIMIT + 1)
    finally:
        await file.close()
    if len(content) > FILE_LIMIT:
        raise HTTPException(413, "Document exceeds 10 MiB")
    await run_in_threadpool(validate, content, file.content_type)
    await run_in_threadpool(scan, content)
    return file.content_type, content


def publish(db, actor, request_id, media, content):
    item = db.scalar(document_query(actor, request_id, owner_only=True).with_for_update(of=Document))
    if item is None:
        item = Document(company_id=actor.company_id, request_id=request_id, media=media, state="AVAILABLE")
        db.add(item)
        db.flush()
    else:
        item.media = media
        item.state = "AVAILABLE"
    payload = db.get(DocumentContent, (actor.company_id, item.id))
    if payload is None:
        db.add(DocumentContent(company_id=actor.company_id, document_id=item.id, content=content))
    else:
        payload.content = content
    return item
