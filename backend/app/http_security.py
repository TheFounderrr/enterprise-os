import hashlib
import hmac
import ipaddress
import logging
import re
import secrets
import time
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from .security_config import origin_of
from .security_audit import request_id

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_LIFETIME = 600
JSON_LIMIT = 1024 * 1024
FILE_LIMIT = 10 * 1024 * 1024
MULTIPART_LIMIT = FILE_LIMIT + JSON_LIMIT
DEMO_PASSWORD_PATHS = {"/api/auth/login", "/api/auth/reset", "/api/auth/invitations/accept", "/api/auth/password"}
logger = logging.getLogger(__name__)


def cookie_options(settings):
    return dict(path=settings.cookie_path, secure=settings.secure, httponly=True, samesite="lax")


class HttpSecurity:
    def __init__(self, app, settings):
        self.app = app
        self.settings = settings
        self.demo_in_flight = 0
        self.demo_password_in_flight = 0
        self.session_cookie = settings.cookie_name("enterprise_session")
        self.anonymous_cookie = settings.cookie_name("enterprise_csrf")
        self.cors = CORSMiddleware(
            self.dispatch, allow_origins=list(settings.allowed_origins), allow_credentials=True,
            allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-CSRF-Token", "X-CSRF-Bootstrap"],
        )

    def binding(self, request):
        if session := request.cookies.get(self.session_cookie):
            return "session:" + session
        if anonymous := request.cookies.get(self.anonymous_cookie):
            return "anonymous:" + anonymous
        return ""

    def signature(self, binding, payload):
        message = f"csrf-v1:{payload}:{binding}".encode()
        return hmac.digest(self.settings.csrf_secret, message, hashlib.sha256).hex()

    def valid_csrf(self, request):
        binding = self.binding(request)
        values = request.headers.getlist("x-csrf-token")
        if len(values) != 1 or not binding:
            return False
        token = values[0]
        if not re.fullmatch(r"[0-9]{1,12}\.[a-f0-9]{32}\.[a-f0-9]{64}", token):
            return False
        payload, signature = token.rsplit(".", 1)
        expires = int(payload.split(".", 1)[0])
        return (int(time.time()) < expires <= int(time.time()) + CSRF_LIFETIME
                and hmac.compare_digest(signature, self.signature(binding, payload)))

    def bootstrap(self, request):
        binding = self.binding(request)
        anonymous = None
        if not binding:
            anonymous = secrets.token_urlsafe(32)
            binding = "anonymous:" + anonymous
        payload = f"{int(time.time()) + CSRF_LIFETIME}.{secrets.token_hex(16)}"
        response = JSONResponse({"token": f"{payload}.{self.signature(binding, payload)}"})
        if anonymous:
            response.set_cookie(self.anonymous_cookie, anonymous, max_age=8 * 3600,
                                **cookie_options(self.settings))
        return response

    def allowed_source(self, request, *, required):
        for header in ("origin", "referer"):
            values = request.headers.getlist(header)
            if values:
                if len(values) != 1:
                    return False
                try:
                    source = origin_of(values[0], allow_path=header == "referer")
                except ValueError:
                    return False
                return source in self.settings.allowed_origins
        return not required

    def transport(self, request):
        if not self.settings.production:
            return True
        try:
            if self.settings.environment == "demo":
                credentials = request.headers.getlist("x-enterprise-demo-edge")
                trusted = (len(credentials) == 1 and credentials[0].isascii()
                           and bool(self.settings.demo_edge_key)
                           and hmac.compare_digest(credentials[0], self.settings.demo_edge_key))
            else:
                peer = ipaddress.ip_address(request.client.host) if request.client else None
                trusted = peer is not None and any(peer in network for network in self.settings.trusted_proxies)
            if trusted and request.headers.getlist("x-forwarded-proto") == ["https"]:
                # The edge replaces this header with one validated client IP.
                forwarded = request.headers.getlist("x-enterprise-client-ip")
                if len(forwarded) != 1:
                    return False
                client = ipaddress.ip_address(forwarded[0])
                request.scope["client"] = (str(client), 0)
                request.scope["scheme"] = "https"
                return True
        except ValueError:
            return False
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        context = request_id.set(uuid4().hex)
        try:
            await self.handle_http(scope, receive, send)
        finally:
            request_id.reset(context)

    async def handle_http(self, scope, receive, send):
        request = Request(scope)
        started = False
        https = False

        async def secured_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id.get()
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                policy = "default-src 'none'; frame-ancestors 'none'; sandbox"
                if not self.settings.production and scope["path"] in {"/docs", "/redoc"}:
                    policy = ("default-src 'self'; frame-ancestors 'none';"
                              " script-src https://cdn.jsdelivr.net 'unsafe-inline';"
                              " style-src 'self' https://cdn.jsdelivr.net https://fonts.googleapis.com 'unsafe-inline';"
                              " font-src https://fonts.gstatic.com;"
                              " img-src 'self' https://fastapi.tiangolo.com data:;"
                              " worker-src blob:; connect-src 'self'")
                headers.setdefault("Content-Security-Policy", policy)
                if self.settings.production and https:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        async def reject(status, detail):
            await JSONResponse({"detail": detail}, status_code=status)(scope, receive, secured_send)

        try:
            hosts = request.headers.getlist("host")
            if len(hosts) != 1:
                await reject(400, "Invalid host")
                return
            host = origin_of("http://" + hosts[0], allow_path=False)
            hostname = urlsplit(host).hostname
            if self.settings.trusted_hosts and hostname not in self.settings.trusted_hosts:
                await reject(400, "Invalid host")
                return
        except ValueError:
            await reject(400, "Invalid host")
            return
        if not self.transport(request):
            await reject(400, "HTTPS required")
            return
        https = scope["scheme"] == "https"
        demo = self.settings.environment == "demo"
        password_request = demo and scope["path"] in DEMO_PASSWORD_PATHS
        # Allow the workspace read fan-out while limiting simultaneous Argon2 work.
        if demo and (self.demo_in_flight >= 16 or (password_request and self.demo_password_in_flight >= 2)):
            await reject(503, "Demo temporarily busy")
            return
        if demo:
            self.demo_in_flight += 1
        if password_request:
            self.demo_password_in_flight += 1
        try:
            await self.cors(scope, receive, secured_send)
        except Exception:
            logger.error("Unhandled HTTP application error")
            if not started:
                await reject(500, "Internal server error")
        finally:
            if demo:
                self.demo_in_flight -= 1
            if password_request:
                self.demo_password_in_flight -= 1

    async def dispatch(self, scope, receive, send):
        request = Request(scope)

        async def reject(status, detail):
            await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)

        if request.method == "GET" and scope["path"] == "/api/auth/csrf":
            if (request.headers.getlist("x-csrf-bootstrap") != ["1"]
                    or not self.allowed_source(request, required=False)):
                await reject(403, "CSRF request rejected")
                return
            request.state.csrf_response = self.bootstrap(request)
        if request.method not in SAFE_METHODS:
            if not self.allowed_source(request, required=True) or not self.valid_csrf(request):
                await reject(403, "CSRF request rejected")
                return
        multipart = request.headers.get("content-type", "").lower().startswith("multipart/form-data")
        limit = MULTIPART_LIMIT if multipart and not self.settings.production else JSON_LIMIT
        lengths = request.headers.getlist("content-length")
        if lengths:
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,20}", lengths[0]):
                await reject(400, "Invalid content length")
                return
            if int(lengths[0]) > limit:
                await reject(413, "Request body too large")
                return
        replay = request.method not in SAFE_METHODS or bool(lengths) or "transfer-encoding" in request.headers
        if replay:
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > limit:
                    await reject(413, "Request body too large")
                    return
                body.extend(chunk)
                if not message.get("more_body"):
                    break
            if lengths and int(lengths[0]) != len(body):
                await reject(400, "Invalid content length")
                return

        async def bounded_receive():
            nonlocal replay
            if replay:
                replay = False
                content = bytes(body)
                body.clear()
                return {"type": "http.request", "body": content, "more_body": False}
            return await receive()

        await self.app(scope, bounded_receive, send)
