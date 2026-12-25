"""Isolated synthetic Blob Storage rehearsal; never connects to Azure."""
from base64 import b64encode
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from os import getenv
from uuid import uuid4

from azure.core.exceptions import (
    HttpResponseError,
    ResourceExistsError,
    ResourceNotFoundError,
)
from azure.storage.blob import (
    BlobClient,
    BlobSasPermissions,
    BlobServiceClient,
    ContentSettings,
    generate_blob_sas,
)

ACCOUNT = "helpdesklab"
KEY = b64encode(b"helpdesk-lite-local-emulator-only-not-a-real-azure-secret").decode()
API_VERSION = "2026-06-06"
DEFAULT_ENDPOINT = "http://azurite:10000/helpdesklab"
# The second endpoint permits a standalone local emulator during development.
ALLOWED_ENDPOINTS = {DEFAULT_ENDPOINT, "http://127.0.0.1:19100/helpdesklab"}


def expect_denied(action, label: str) -> None:
    try:
        action()
    except HttpResponseError as error:
        if error.status_code not in (401, 403, 404):
            raise RuntimeError(f"{label}: unexpected HTTP status {error.status_code}") from None
        print(f"PASS: {label} denied ({error.status_code})")
    else:
        raise RuntimeError(f"{label}: unexpectedly authorized")


def check_storage() -> None:
    endpoint = getenv("BLOB_EMULATOR_ENDPOINT", DEFAULT_ENDPOINT)
    if endpoint not in ALLOWED_ENDPOINTS:
        raise RuntimeError("Only the isolated Azurite test endpoints are allowed")
    service = BlobServiceClient.from_connection_string(
        f"DefaultEndpointsProtocol=http;AccountName={ACCOUNT};AccountKey={KEY};BlobEndpoint={endpoint};",
        api_version=API_VERSION, retry_total=1, connection_timeout=5, read_timeout=10,
    )
    container_name = f"hd-smoke-{uuid4().hex}"
    container = service.get_container_client(container_name)
    container.create_container(public_access=None)
    try:
        if container.get_container_properties().public_access is not None:
            raise RuntimeError("Container is not private")
        print("PASS: private container created")
        object_name = str(uuid4())
        payload = b"HelpDesk Lite fictional storage fixture"
        expected = sha256(payload).hexdigest()
        blob = container.get_blob_client(object_name)
        blob.upload_blob(payload, overwrite=False,
                         content_settings=ContentSettings(content_type="application/octet-stream"),
                         metadata={"sha256": expected})
        props = blob.get_blob_properties()
        data = blob.download_blob().readall()
        if props.size != len(payload) or props.metadata.get("sha256") != expected or sha256(data).hexdigest() != expected:
            raise RuntimeError("Object integrity mismatch")
        print("PASS: authenticated upload and download, byte count and SHA-256")
        try:
            blob.upload_blob(b"different", overwrite=False)
        except ResourceExistsError:
            if blob.download_blob().readall() != payload:
                raise RuntimeError("Existing object changed")
            print("PASS: create-only upload does not overwrite existing object")
        else:
            raise RuntimeError("Duplicate upload overwrote the object")

        def client(name: str, credential=None):
            return BlobClient(account_url=endpoint, container_name=container_name, blob_name=name,
                              credential=credential, api_version=API_VERSION, retry_total=0,
                              connection_timeout=5, read_timeout=10)

        with client(object_name) as anonymous:
            expect_denied(lambda: anonymous.download_blob().readall(), "anonymous download of existing object")

        # Shared Access Signature: one blob, short-lived create permission only.
        sas_object = str(uuid4())
        sas = generate_blob_sas(
            account_name=ACCOUNT, container_name=container_name, blob_name=sas_object,
            account_key=KEY, permission=BlobSasPermissions(create=True),
            expiry=datetime.now(UTC) + timedelta(minutes=10),
            protocol="https,http",  # Local emulator only; cloud must use HTTPS.
        )
        with client(sas_object, sas) as delegated:
            delegated.upload_blob(payload, overwrite=False)
            expect_denied(lambda: delegated.download_blob().readall(), "create-only SAS download")
            expect_denied(lambda: delegated.upload_blob(b"changed", overwrite=True), "create-only SAS overwrite")
        with client(str(uuid4()), sas) as other:
            expect_denied(lambda: other.upload_blob(payload, overwrite=False), "SAS write to another object")
        if container.get_blob_client(sas_object).download_blob().readall() != payload:
            raise RuntimeError("Delegated upload was not stored")
        expired_object = str(uuid4())
        expired = generate_blob_sas(
            account_name=ACCOUNT, container_name=container_name, blob_name=expired_object,
            account_key=KEY, permission=BlobSasPermissions(create=True),
            expiry=datetime.now(UTC) - timedelta(minutes=10), protocol="https,http",
        )
        with client(expired_object, expired) as old:
            expect_denied(lambda: old.upload_blob(payload, overwrite=False), "expired SAS upload")
        print("PASS: ten-minute single-object create grant")

        blob.delete_blob()
        try:
            blob.get_blob_properties()
        except ResourceNotFoundError:
            print("PASS: object deletion")
        else:
            raise RuntimeError("Deleted object remains reachable")
    finally:
        # Only the uniquely named container created by this invocation.
        container.delete_container()
        service.close()
    print("Azurite smoke checks passed: private storage, integrity, scoped upload and cleanup.")


if __name__ == "__main__":
    check_storage()
