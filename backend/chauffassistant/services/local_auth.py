"""Optional single-user local access; passwords persist, sessions stay in memory."""

import asyncio
import hashlib
import hmac
import re
import secrets
import time
from collections import deque

from chauffassistant.models.errors import require
from chauffassistant.repositories.storage import read_json, write_json

SESSION_SECONDS = 8 * 60 * 60
COOKIE = "chauffassistant_session"


class LocalAuth:
    def __init__(self, directory):
        self.path = directory / "local-auth.json"
        self.config = read_json(self.path, {"configured": False, "enabled": False})
        # A broken credential file must never silently reopen the installation.
        require(isinstance(self.config, dict), "Configuration du compte local invalide", 503)
        require(
            type(self.config.get("configured")) is bool and type(self.config.get("enabled")) is bool,
            "Configuration du compte local invalide",
            503,
        )
        require(not self.enabled or self.configured, "Configuration du compte local invalide", 503)
        if self.enabled:
            require(
                all(
                    isinstance(self.config.get(k), str) and self.config[k]
                    for k in ("username", "salt", "digest")
                ),
                "Compte local invalide",
                503,
            )
            require(
                re.fullmatch(r"[a-f0-9]{32}", self.config["salt"]) is not None
                and re.fullmatch(r"[a-f0-9]{128}", self.config["digest"]) is not None,
                "Compte local invalide",
                503,
            )
        self.sessions = {}
        self.attempts = deque()
        self.lock = asyncio.Lock()

    @property
    def enabled(self):
        return self.config.get("enabled") is True

    @property
    def configured(self):
        return self.config.get("configured") is True

    def authenticated(self, token):
        key = hashlib.sha256(token.encode()).hexdigest() if token else ""
        return self.sessions.get(key, 0) > time.monotonic()

    def status(self, token=""):
        authenticated = self.authenticated(token)
        return {
            "configured": self.configured,
            "enabled": self.enabled,
            "authenticated": authenticated,
            "username": self.config.get("username", "") if authenticated else "",
        }

    def session(self):
        current = time.monotonic()
        self.sessions = {k: v for k, v in self.sessions.items() if v > current}
        if len(self.sessions) >= 64:
            self.sessions.pop(next(iter(self.sessions)))
        token = secrets.token_urlsafe(32)
        self.sessions[hashlib.sha256(token.encode()).hexdigest()] = current + SESSION_SECONDS
        return token

    def logout(self, token):
        self.sessions.pop(hashlib.sha256(token.encode()).hexdigest(), None)

    @staticmethod
    def password(value, *, new=False):
        require(isinstance(value, str) and 0 < len(value) <= 256, "Mot de passe invalide")
        require(not new or len(value) >= 12, "Choisissez un mot de passe d’au moins 12 caractères")
        return value

    @staticmethod
    def digest(password, salt):
        return hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=1, maxmem=64 * 1024 * 1024
        ).hex()

    def throttle(self):
        current = time.monotonic()
        while self.attempts and self.attempts[0] <= current - 60:
            self.attempts.popleft()
        require(len(self.attempts) < 10, "Trop de tentatives. Réessayez dans une minute", 429)
        self.attempts.append(current)

    async def verify(self, password):
        value = await asyncio.to_thread(self.digest, self.password(password), self.config["salt"])
        return hmac.compare_digest(value, self.config["digest"])

    async def save_account(self, username, password):
        require(
            isinstance(username, str) and re.fullmatch(r"[A-Za-z0-9_.@-]{3,64}", username),
            "Identifiant : 3 à 64 lettres, chiffres ou caractères . _ @ -",
        )
        password = self.password(password, new=True)
        salt = secrets.token_hex(16)
        digest = await asyncio.to_thread(self.digest, password, salt)
        config = {"configured": True, "enabled": True, "username": username, "salt": salt, "digest": digest}
        write_json(self.path, config)
        self.config = config
        self.sessions.clear()
        return self.session()

    async def setup(self, body):
        async with self.lock:
            require(not self.configured, "Premier démarrage déjà configuré", 409)
            require(type(body.get("enabled")) is bool, "Choisissez le mode d’accès")
            if body["enabled"]:
                return await self.save_account(body.get("username"), body.get("password"))
            self.disable()
            return ""

    async def login(self, username, password):
        # Do not queue unbounded expensive password hashing requests.
        self.throttle()
        async with self.lock:
            require(self.enabled, "Authentification désactivée", 409)
            valid = await self.verify(password)
            require(
                valid and username == self.config["username"], "Identifiant ou mot de passe incorrect", 401
            )
            return self.session()

    async def account(self, method, body):
        self.throttle()
        async with self.lock:
            require(self.configured, "Configurez d’abord le premier démarrage", 409)
            if not self.enabled:
                require(method == "POST", "Aucun compte configuré", 409)
                return await self.save_account(body.get("username"), body.get("password"))
            require(method in {"PUT", "DELETE"}, "Un compte existe déjà", 409)
            require(await self.verify(body.get("current_password")), "Mot de passe actuel incorrect", 401)
            if method == "DELETE":
                self.disable()
                return ""
            return await self.save_account(self.config["username"], body.get("password"))

    def disable(self):
        config = {"configured": True, "enabled": False}
        write_json(self.path, config)
        self.config = config
        self.sessions.clear()
