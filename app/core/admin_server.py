"""Opt-in HTTPS owner administration. No Qt or camera credentials on the wire."""
from __future__ import annotations

import base64
from concurrent.futures import Future, TimeoutError
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import queue
import secrets
import ssl
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs


class AdminServer:
    def __init__(self, library=None):
        self.library = library
        self.jobs = queue.Queue(maxsize=16)
        self._lock = threading.Lock()
        self._server = None
        self._files = None
        self._generation = 0
        self._pairing = ""
        self._session = ""
        self._pair_until = self._session_until = 0.0
        self._pair_link = ""

    @property
    def running(self):
        return self._server is not None

    def state(self) -> dict:
        """Owner UI metadata, without access credentials."""
        with self._lock:
            now = time.monotonic()
            return {
                "running": self.running,
                "pairingRemainingSeconds": max(0, int(self._pair_until - now)) if self._pairing else 0,
                "sessionRemainingSeconds": max(0, int(self._session_until - now)) if self._session else 0,
                "paired": bool(self._session and now < self._session_until),
            }

    def pairing_link(self) -> str:
        with self._lock:
            return self._pair_link if self._pairing and time.monotonic() < self._pair_until else ""

    def start(self, address: str, port: int = 8766) -> str:
        """New certificate and credentials per activation; link is valid five minutes."""
        import ipaddress
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID

        self.stop()
        ip = ipaddress.ip_address(address)
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Photobooth local admin")])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=2))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), critical=False)
                .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                .sign(key, hashes.SHA256()))
        files = tempfile.TemporaryDirectory(prefix="photobooth-admin-")
        try:
            cert_file, key_file = Path(files.name) / "cert.pem", Path(files.name) / "key.pem"
            cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                                 serialization.PrivateFormat.PKCS8,
                                                 serialization.NoEncryption()))
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(cert_file, key_file)
            owner = self

            class Server(ThreadingHTTPServer):
                daemon_threads = True
                block_on_close = False
                allow_reuse_address = True
                slots = threading.BoundedSemaphore(8)

                def process_request(self, request, client_address):
                    if not self.slots.acquire(blocking=False):
                        request.close()
                        return
                    try:
                        super().process_request(request, client_address)
                    except Exception:
                        self.slots.release()
                        raise

                def process_request_thread(self, request, client_address):
                    try:
                        super().process_request_thread(request, client_address)
                    finally:
                        self.slots.release()

                def handle_error(self, request, client_address):
                    pass  # Clients may disconnect; never log a credential-bearing request.

            class Handler(BaseHTTPRequestHandler):
                def setup(self):
                    self.request.settimeout(8)
                    super().setup()

                def log_message(self, *_args):
                    pass

                def respond(self, status, value):
                    data = json.dumps(value, ensure_ascii=False).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(data)

                def do_GET(self):
                    self.execute()

                def do_POST(self):
                    self.execute()

                def library_read(self):
                    library = owner.library
                    if library is None:
                        raise ValueError("Bibliothèque indisponible sur ce PC.")
                    url = urlsplit(self.path)
                    query = parse_qs(url.query, strict_parsing=True)
                    if set(query) - {"offset", "kind", "large", "q"} or any(len(v) != 1 for v in query.values()):
                        raise ValueError("Paramètres invalides.")
                    parts = url.path.strip("/").split("/")
                    offset = library.offset(query.get("offset", ["0"])[0])
                    if parts == ["events"]:
                        self.respond(200, library.list_events(offset, query.get("q", [""])[0]))
                    elif len(parts) == 3 and parts[0] == "events" and parts[2] == "media":
                        self.respond(200, library.list_media(parts[1], offset, query.get("kind", ["all"])[0],
                                                            query.get("q", [""])[0]))
                    elif len(parts) == 5 and parts[0] == "events" and parts[2] == "media" and parts[4] in {"preview", "file"}:
                        record = library.file(parts[1], parts[3])
                        if parts[4] == "preview":
                            data = library.preview(record, query.get("large", ["0"])[0] == "1")
                            self.send_response(200)
                            self.send_header("Content-Type", "image/jpeg")
                            self.send_header("Content-Length", str(len(data)))
                            self.send_header("Cache-Control", "no-store")
                            self.end_headers()
                            self.wfile.write(data)
                        elif record[2] in {"video", "gif"}:
                            # Open once and stream in bounded chunks; seeking works for other owner clients too.
                            with record[0].open("rb") as source:
                                size = source.seek(0, 2)
                                start, end = 0, size - 1
                                header = self.headers.get("Range")
                                if header:
                                    import re
                                    match = re.fullmatch(r"bytes=(\d+)-(\d*)", header)
                                    if not match:
                                        raise ValueError("Plage invalide.")
                                    start = int(match[1])
                                    end = min(int(match[2]) if match[2] else end, end)
                                if start > end or start >= size:
                                    self.send_response(416)
                                    self.send_header("Content-Range", f"bytes */{size}")
                                    self.end_headers()
                                    return
                                self.send_response(206 if header else 200)
                                self.send_header("Content-Type", "video/mp4" if record[2] == "video" else "image/gif")
                                self.send_header("Content-Length", str(end - start + 1))
                                self.send_header("Accept-Ranges", "bytes")
                                self.send_header("Cache-Control", "no-store")
                                if header:
                                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                                self.end_headers()
                                source.seek(start)
                                remaining = end - start + 1
                                while remaining > 0:
                                    if owner.authenticated_generation(self.headers.get("Authorization", "")) is None:
                                        break
                                    data = source.read(min(65536, remaining))
                                    if not data:
                                        break
                                    self.wfile.write(data)
                                    remaining -= len(data)
                        else:
                            raise ValueError("Utilise l'aperçu pour les photos.")
                    else:
                        self.respond(404, {"error": "Opération inconnue."})

                def execute(self):
                    try:
                        if self.headers.get("Origin") or self.headers.get("Transfer-Encoding"):
                            raise PermissionError("Requête refusée.")
                        size = int(self.headers.get("Content-Length", "0"))
                        if not 0 <= size <= 4096:
                            raise ValueError("Requête trop volumineuse.")
                        body = json.loads(self.rfile.read(size)) if size else {}
                        if not isinstance(body, dict):
                            raise ValueError("Objet JSON attendu.")
                        if self.command == "POST" and self.path == "/pair":
                            result = owner.pair(body.get("code"))
                        else:
                            auth = self.headers.get("Authorization", "")
                            generation = owner.authenticated_generation(auth)
                            if generation is None:
                                raise PermissionError("Accès expiré ou révoqué. Appaire à nouveau depuis le PC.")
                            if self.command == "GET" and urlsplit(self.path).path.startswith("/events"):
                                self.library_read()
                                return
                            if (self.command, self.path) not in {("GET", "/settings"), ("POST", "/settings")}:
                                self.respond(404, {"error": "Opération inconnue."})
                                return
                            future = Future()
                            owner.jobs.put_nowait((generation, time.monotonic() + 6,
                                                   body if self.command == "POST" else None, future))
                            try:
                                result = future.result(timeout=7)
                            except TimeoutError:
                                future.cancel()
                                raise RuntimeError("Le PC est occupé. Recharge les réglages avant de réessayer.")
                        self.respond(200, result)
                    except PermissionError as exc:
                        self.respond(403, {"error": str(exc)})
                    except FileNotFoundError as exc:
                        self.respond(404, {"error": str(exc)})
                    except (ValueError, TypeError) as exc:
                        self.respond(400, {"error": str(exc)})
                    except queue.Full:
                        self.respond(503, {"error": "Le PC est occupé."})
                    except Exception:
                        self.respond(503, {"error": "Opération indisponible. Recharge les réglages sur le téléphone."})

            server = Server((address, port), Handler)
            try:
                server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
            except Exception:
                server.server_close()
                raise
            self._files, self._server = files, server
            with self._lock:
                self._pairing = secrets.token_urlsafe(32)
                self._pair_until = time.monotonic() + 300
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1},
                             name="owner-admin-https", daemon=True).start()
            payload = {"url": f"https://{address}:{server.server_port}", "code": self._pairing,
                       "fingerprint": cert.fingerprint(hashes.SHA256()).hex()}
            link = "photobooth-admin:" + base64.urlsafe_b64encode(
                json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
            with self._lock:
                self._pair_link = link
            return link
        except Exception:
            self.stop()
            files.cleanup()
            raise

    def pair(self, code):
        with self._lock:
            if (not isinstance(code, str) or not self._pairing or time.monotonic() > self._pair_until
                    or not secrets.compare_digest(code, self._pairing)):
                raise PermissionError("Appairage expiré ou déjà utilisé. Génère un nouveau QR sur le PC.")
            self._pairing = ""
            self._pair_link = ""
            self._session = secrets.token_urlsafe(32)
            self._session_until = time.monotonic() + 7200
            return {"token": self._session, "expiresInSeconds": 7200}

    def authenticated_generation(self, header):
        with self._lock:
            if (self._session and time.monotonic() < self._session_until
                    and secrets.compare_digest(header, "Bearer " + self._session)):
                return self._generation
            return None

    def drain(self, service, local_admin_open=False):
        """Called exclusively by the PC Qt timer; execute at most one job per tick."""
        try:
            generation, deadline, body, future = self.jobs.get_nowait()
        except queue.Empty:
            return
        if not future.set_running_or_notify_cancel():
            return
        try:
            if generation != self._generation or not self.running or time.monotonic() > deadline:
                raise ValueError("Requête expirée.")
            applied = None
            if body is not None:
                if local_admin_open and body.get("operation") != "directoryRead":
                    raise ValueError("Ferme l'administration PC avant de modifier les réglages depuis le téléphone.")
                applied = service.apply_mobile(body)
            snapshot = service.snapshot()
            snapshot["access"] = {
                "writesAllowed": not local_admin_open,
                "blockedReason": ("Ferme l'administration sur le PC pour modifier les réglages depuis le téléphone."
                                  if local_admin_open else ""),
                "sessionRemainingSeconds": self.state()["sessionRemainingSeconds"],
            }
            if applied is not None:
                snapshot["applied"] = {"operation": body["operation"], "application": applied.application}
                if applied.data is not None:
                    snapshot["directoryPage"] = applied.data
            future.set_result(snapshot)
        except Exception as exc:
            future.set_exception(exc)

    def stop(self):
        with self._lock:
            self._generation += 1
            self._pairing = self._session = ""
            self._pair_link = ""
            self._pair_until = self._session_until = 0.0
        while True:
            try:
                _, _, _, pending = self.jobs.get_nowait()
            except queue.Empty:
                break
            if pending.set_running_or_notify_cancel():
                pending.set_exception(ValueError("Accès mobile révoqué. Appaire à nouveau depuis le PC."))
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()
        if self._files is not None:
            self._files.cleanup()
            self._files = None
