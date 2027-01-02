"""Launch the fictional API with disposable attachment storage for browser tests."""

from os import environ
from pathlib import Path
from secrets import token_urlsafe
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "api"))

import uvicorn  # noqa: E402
from app.attachment_storage import LocalAttachmentStorage  # noqa: E402
from app.dev import FIXTURES, create_local_app  # noqa: E402

tokens = {name: token_urlsafe(32) for name in FIXTURES}
application = create_local_app(tokens)
application.state.attachment_storage = LocalAttachmentStorage(Path(environ["E2E_UPLOADS_DIR"]))
for name, token in tokens.items():
    print(f"{name} Swagger token: {token}", flush=True)
uvicorn.run(application, host="127.0.0.1", port=8001, proxy_headers=False)
