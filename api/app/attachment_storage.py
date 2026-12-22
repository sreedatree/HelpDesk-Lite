"""Private filesystem storage for synthetic local-development evidence only."""

import hashlib
import os
import re
import tempfile
from pathlib import Path
from uuid import UUID
from zlib import crc32

from fastapi import HTTPException

MAX_BYTES = 5 * 1024 * 1024
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".pdf": "application/pdf"}


def valid_png(data: bytes) -> bool:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    offset = 8
    first = True
    has_pixels = False
    while offset + 12 <= len(data):
        size = int.from_bytes(data[offset:offset + 4], "big")
        end = offset + 12 + size
        if end > len(data):
            return False
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:end - 4]
        if crc32(kind + payload) != int.from_bytes(data[end - 4:end], "big"):
            return False
        if first:
            if kind != b"IHDR" or size != 13 or not all(
                int.from_bytes(payload[i:i + 4], "big") for i in (0, 4)
            ):
                return False
            first = False
        if kind == b"IDAT":
            has_pixels = True
        if kind == b"IEND":
            return has_pixels and size == 0 and end == len(data)
        offset = end
    return False


def valid_jpeg(data: bytes) -> bool:
    if not data.startswith(b"\xff\xd8"):
        return False
    offset, frame, scan = 2, False, False
    while offset < len(data):
        if data[offset] != 0xff:
            return False
        while offset < len(data) and data[offset] == 0xff:
            offset += 1
        if offset == len(data):
            return False
        marker = data[offset]
        offset += 1
        if marker == 0xd9:
            return frame and scan and offset == len(data)
        if marker in (0, 0xd8) or 0xd0 <= marker <= 0xd7 or offset + 2 > len(data):
            return False
        length = int.from_bytes(data[offset:offset + 2], "big")
        if length < 2 or offset + length > len(data):
            return False
        if marker in (0xc0, 0xc1, 0xc2):
            if length < 11 or not int.from_bytes(data[offset + 3:offset + 5], "big") or not int.from_bytes(data[offset + 5:offset + 7], "big"):
                return False
            frame = True
        offset += length
        if marker == 0xda:
            if not frame or length < 6:
                return False
            scan = True
            # Find the next unescaped marker after the compressed scan.
            start = offset
            while offset < len(data):
                offset = data.find(b"\xff", offset)
                if offset < 0 or offset + 1 >= len(data):
                    return False
                following = data[offset + 1]
                if following == 0 or 0xd0 <= following <= 0xd7:
                    offset += 2
                    continue
                if following == 0xff:
                    offset += 1
                    continue
                break
            if offset <= start:
                return False
    return False


def valid_pdf(data: bytes) -> bool:
    if not re.match(rb"%PDF-[12]\.\d[\r\n]", data):
        return False
    trailer = re.search(rb"startxref\s+(\d{1,12})\s+%%EOF\s*$", data[-1024:])
    if not trailer:
        return False
    offset = int(trailer.group(1))
    if not 8 <= offset < len(data):
        return False
    # Classic xref table or an indirect cross-reference stream object.
    return data[offset:offset + 4] == b"xref" or bool(
        re.match(rb"\d+\s+\d+\s+obj\b", data[offset:offset + 64])
    )


def validate_file(name: str, data: bytes) -> str:
    if not name.strip() or len(name) > 180 or re.search(r"[/\\\x00-\x1f\x7f]", name):
        raise HTTPException(422, "Enter a valid file name.")
    if not data:
        raise HTTPException(422, "Choose a nonempty file.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Files must be 5 MiB or smaller.")
    content_type = TYPES.get(Path(name).suffix.lower())
    # Structural/signature screening, not a malware scanner or full decoder.
    valid = (
        valid_png(data) if content_type == "image/png" else
        valid_jpeg(data)
        if content_type == "image/jpeg" else
        valid_pdf(data)
        if content_type == "application/pdf" else False
    )
    if not valid:
        raise HTTPException(415, "Choose a valid PNG, JPEG or PDF file that matches its extension.")
    return content_type


class LocalAttachmentStorage:
    def __init__(self, root: Path):
        self.root = root

    def write(self, object_id: UUID, data: bytes) -> None:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or self.root.stat().st_mode & 0o077:
            raise OSError("Attachment directory must be private.")
        # Only generated UUIDs become paths. Atomic publication before the
        # metadata transaction commits leaves no downloadable partial object.
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as temporary:
            path = Path(temporary.name)
            try:
                temporary.write(data)
                temporary.flush()
                os.fsync(temporary.fileno())
                os.replace(path, self.root / str(object_id))
            finally:
                path.unlink(missing_ok=True)

    def read(self, object_id: UUID, size: int, digest: str) -> bytes:
        if self.root.is_symlink() or self.root.stat().st_mode & 0o077:
            raise OSError("Attachment directory must be private.")
        fd = os.open(self.root / str(object_id), os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as source:
            data = source.read(MAX_BYTES + 1)
        if len(data) != size or len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != digest:
            raise OSError("Attachment integrity check failed.")
        return data
