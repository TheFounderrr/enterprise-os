import ipaddress
import os
import re
import secrets
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from .settings import ConfigurationError

DNS_HOST = re.compile(r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                      r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*", re.IGNORECASE)


def boolean(env, name, default):
    value = env.get(name, default).lower()
    if value not in ("true", "false"):
        raise ConfigurationError(f"{name} must be true or false.")
    return value == "true"


def origin_of(value, *, allow_path=False):
    if not value or any(ord(char) < 32 or char.isspace() or char in "\\," for char in value):
        raise ValueError("Invalid URL")
    parsed = urlsplit(value)
    if (parsed.scheme not in ("http", "https") or not parsed.hostname
            or parsed.netloc.endswith(":")
            or parsed.username is not None or parsed.password is not None
            or (not allow_path and (parsed.path or "?" in value or "#" in value))):
        raise ValueError("Invalid URL")
    host = parsed.hostname
    if ":" in host:
        host = f"[{ipaddress.IPv6Address(host)}]"
    elif not DNS_HOST.fullmatch(host):
        raise ValueError("Invalid host")
    port = parsed.port
    if port == 0:
        raise ValueError("Invalid port")
    suffix = f":{port}" if port and port != (443 if parsed.scheme == "https" else 80) else ""
    return f"{parsed.scheme}://{host}{suffix}"


@dataclass(frozen=True)
class SMTPSettings:
    host: str
    port: int
    sender: str
    username: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class SecuritySettings:
    environment: str
    origin: str
    allowed_origins: tuple[str, ...]
    trusted_hosts: tuple[str, ...]
    trusted_proxies: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    secure: bool
    csrf_secret: bytes = field(repr=False)
    smtp: SMTPSettings | None = None
    demo_edge_key: str = field(default="", repr=False)
    demo_mail_key: str = field(default="", repr=False)
    demo_sender: str = ""
    demo_recipients: tuple[str, ...] = ()

    @property
    def production(self):
        return self.environment in ("production", "demo")

    @property
    def cookie_path(self):
        return "/" if self.production else "/api"

    def cookie_name(self, name):
        return f"__Host-{name}" if self.production else name


def load_security(url, env=None):
    env = os.environ if env is None else env
    mode = env.get("APP_ENV") or "development"
    if mode not in ("development", "test", "production", "demo"):
        raise ConfigurationError("Invalid APP_ENV.")
    demo = mode == "demo"
    production = mode in ("production", "demo")
    secure = boolean(env, "COOKIE_SECURE", "true" if production else "false")
    try:
        public = origin_of(env.get("APP_ORIGIN", "" if production else "http://localhost:3000"))
        extra = env.get("ALLOWED_ORIGINS", public if not production else "")
        origins = tuple(dict.fromkeys(origin_of(value.strip()) for value in extra.split(",")))
    except ValueError:
        raise ConfigurationError("Configure APP_ORIGIN and ALLOWED_ORIGINS as explicit origins.") from None
    if public not in origins:
        raise ConfigurationError("ALLOWED_ORIGINS must include APP_ORIGIN.")
    hosts = tuple(part.strip().lower() for part in env.get("TRUSTED_HOSTS", "").split(",") if part.strip())
    try:
        proxies = tuple(ipaddress.ip_network(part.strip(), strict=True)
                        for part in env.get("TRUSTED_PROXIES", "").split(",") if part.strip())
    except ValueError:
        raise ConfigurationError("TRUSTED_PROXIES must contain IP addresses or CIDRs.") from None
    key = env.get("CSRF_SECRET", "")
    if production:
        if not secure or any(not value.startswith("https://") for value in origins):
            raise ConfigurationError("Production requires HTTPS origins and secure cookies.")
        if (not hosts or urlsplit(public).hostname not in hosts
                or any(not DNS_HOST.fullmatch(host) for host in hosts)):
            raise ConfigurationError("Production requires explicit TRUSTED_HOSTS including the public hostname.")
        if (not demo and not proxies) or any(proxy.prefixlen == 0 for proxy in proxies):
            raise ConfigurationError("Production requires narrowly scoped TRUSTED_PROXIES.")
        blocks = re.findall(r".{8}", key.lower())
        if (not re.fullmatch(r"[0-9a-fA-F]{64}", key) or len(set(key.lower())) < 12
                or len(set(blocks)) != 8):
            raise ConfigurationError("Production requires CSRF_SECRET generated with secrets.token_hex(32).")
        password = url.password or ""
        if (url.drivername != "postgresql+psycopg" or not all((url.host, url.database, url.username))
                or url.username.lower() == "postgres" or len(password) < 24 or len(set(password)) < 8
                or url.query.get("sslmode") != "verify-full"
                or {"host", "hostaddr", "user", "password", "dbname", "service", "options"} & url.query.keys()):
            raise ConfigurationError("Production requires a dedicated PostgreSQL account and verify-full TLS.")
        if boolean(env, "APP_DEBUG", "false") or boolean(env, "DEMO_SEED", "false"):
            raise ConfigurationError("Production prohibits APP_DEBUG and DEMO_SEED.")
    if demo:
        if (url.query.get("channel_binding") != "require"
                or url.query.keys() - {"sslmode", "channel_binding"}):
            raise ConfigurationError("Demo requires channel_binding=require and uses the bundled CA roots.")
        edge = env.get("DEMO_EDGE_KEY", "")
        mail = env.get("DEMO_MAIL_KEY", "")
        sender = env.get("DEMO_MAIL_SENDER", "")
        recipients = tuple(value.strip().lower() for value in env.get("DEMO_MAIL_RECIPIENTS", "").split(","))
        email = re.compile(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+")
        if (not re.fullmatch(r"[a-f0-9]{64}", edge) or len(set(edge)) < 12 or edge == key.lower()
                or not re.fullmatch(r"[!-~]{20,512}", mail) or mail in (edge, key) or not email.fullmatch(sender)
                or not all(email.fullmatch(value) for value in recipients) or len(recipients) > 10
                or origins != (public,)):
            raise ConfigurationError("Demo requires independent edge and mail credentials and an explicit recipient list.")
        return SecuritySettings(mode, public, origins, hosts, (), secure, bytes.fromhex(key),
                                demo_edge_key=edge, demo_mail_key=mail, demo_sender=sender,
                                demo_recipients=recipients)
    smtp = load_smtp(env, required=production)
    return SecuritySettings(mode, public, origins, hosts, proxies, secure,
                            bytes.fromhex(key) if production else secrets.token_bytes(32), smtp)


def load_smtp(env, *, required=False):
    host, sender, username, password = (env.get(f"SMTP_{name}", "")
                                         for name in ("HOST", "SENDER", "USERNAME", "PASSWORD"))
    try:
        port = int(env.get("SMTP_PORT", "587"))
    except ValueError:
        port = 0
    if (not DNS_HOST.fullmatch(host)
            or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", sender)
            or not 1 <= port <= 65535 or (required and not username.strip())
            or bool(username.strip()) != bool(password.strip())
            or any("\r" in value or "\n" in value for value in (username, password))):
        if required:
            raise ConfigurationError("Production requires an authenticated SMTP relay with STARTTLS.")
        return None
    return SMTPSettings(host, port, sender, username, password)
