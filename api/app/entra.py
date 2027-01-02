"""Verify delegated, single-tenant Microsoft Entra access tokens."""
from dataclasses import dataclass
from os import getenv
from threading import Lock
from time import monotonic
from uuid import UUID

import httpx
import jwt
from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.identity import Account


def unauthorized() -> HTTPException:
    return HTTPException(401, "Valid school-account sign-in required.", headers={"WWW-Authenticate": "Bearer"})


@dataclass(frozen=True)
class EntraConfig:
    tenant: UUID
    api_client: UUID
    spa_client: UUID

    @classmethod
    def from_environment(cls):
        mode = getenv("HELPDESK_AUTH_MODE", "disabled")
        if mode not in ("disabled", "entra"):
            raise RuntimeError("Unknown HELPDESK_AUTH_MODE")
        if mode == "disabled":
            return None
        if getenv("DEV_AUTH") == "1":
            raise RuntimeError("Entra and demo authentication cannot run together")
        try:
            values = [UUID(getenv(key, "")) for key in
                      ("ENTRA_TENANT_ID", "ENTRA_API_CLIENT_ID", "ENTRA_SPA_CLIENT_ID")]
        except ValueError as exc:
            raise RuntimeError("Set all three Entra application UUIDs") from exc
        if any(value.int == 0 for value in values) or values[1] == values[2]:
            raise RuntimeError("Use nonzero IDs and separate API and SPA registrations")
        return cls(*values)

    @property
    def issuer(self):
        return f"https://login.microsoftonline.com/{self.tenant}/v2.0"

    @property
    def jwks_url(self):
        return f"https://login.microsoftonline.com/{self.tenant}/discovery/v2.0/keys"


class EntraVerifier:
    def __init__(self, config: EntraConfig):
        self.config = config
        self.keys = {}
        self.expires = 0.0
        self.last_refresh = float("-inf")
        self.refresh_failed = False
        self.lock = Lock()

    def signing_key(self, kid: str):
        with self.lock:
            now = monotonic()
            refresh_needed = now >= self.expires or kid not in self.keys
            if refresh_needed and self.refresh_failed and now - self.last_refresh < 30:
                raise HTTPException(503, "School sign-in verification is temporarily unavailable.")
            if refresh_needed and now - self.last_refresh >= 30:
                # Fixed tenant endpoint; never follow a token-provided URL.
                self.last_refresh = now
                try:
                    response = httpx.get(self.config.jwks_url, timeout=3, follow_redirects=False)
                    response.raise_for_status()
                    keys = {}
                    for key in response.json()["keys"]:
                        issuer = key.get("issuer", self.config.issuer).replace("{tenantid}", str(self.config.tenant))
                        if (issuer == self.config.issuer and key.get("kty") == "RSA"
                                and key.get("use", "sig") == "sig"
                                and key.get("alg", "RS256") == "RS256"):
                            keys[key["kid"]] = jwt.PyJWK.from_dict(key, algorithm="RS256").key
                    if not keys:
                        raise ValueError("No trusted signing keys")
                except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, jwt.PyJWTError) as exc:
                    self.refresh_failed = True
                    raise HTTPException(503, "School sign-in verification is temporarily unavailable.") from exc
                self.refresh_failed = False
                self.keys = keys
                self.expires = now + 3600
            if kid not in self.keys:
                raise unauthorized()
            return self.keys[kid]

    def verify(self, token: str) -> tuple[UUID, str]:
        try:
            if not token or len(token) > 16384:
                raise ValueError("Invalid token size")
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid:
                raise ValueError("Invalid signing header")
            claims = jwt.decode(
                token, self.signing_key(kid), algorithms=["RS256"],
                audience=str(self.config.api_client), issuer=self.config.issuer,
                options={"require": ["exp", "nbf", "iat", "iss", "aud", "tid", "oid", "ver", "azp", "scp", "acct"],
                         "strict_aud": True},
            )
            if (UUID(claims["tid"]) != self.config.tenant
                    or UUID(claims["azp"]) != self.config.spa_client
                    or claims["ver"] != "2.0"
                    or not isinstance(claims["scp"], str)
                    or "access_as_user" not in claims["scp"].split()):
                raise ValueError("Invalid delegated identity")
            if type(claims["acct"]) not in (str, int) or claims["acct"] not in (0, "0"):
                raise ValueError("Only tenant members are eligible")
            oid = UUID(claims["oid"])
            if not oid.int:
                raise ValueError("Invalid object ID")
            name = claims.get("name")
            if not isinstance(name, str):
                name = ""
            name = "".join(c for c in name if c.isprintable()).strip()[:120] or "School account"
            return oid, name
        except (ValueError, TypeError, AttributeError, OverflowError, jwt.PyJWTError) as exc:
            raise unauthorized() from exc

    def authenticate(self, request: Request) -> Account:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer":
            raise unauthorized()
        oid, name = self.verify(token)
        engine = getattr(request.app.state, "database", None)
        if engine is None:
            raise HTTPException(503, "Account storage is unavailable.")
        try:
            with engine.begin() as connection:
                row = connection.execute(text("""
                    SELECT id, role, is_active FROM public.resolve_entra_account(:tenant, :oid, :name)
                """), {"tenant": self.config.tenant, "oid": oid, "name": name}).one()
        except SQLAlchemyError as exc:
            raise HTTPException(503, "Account storage is unavailable. Check identity setup and migration 0026.") from exc
        if not row.is_active or row.role not in ("requester", "agent", "admin"):
            raise HTTPException(403, "School account is unavailable.")
        return Account(row.id, row.role)
