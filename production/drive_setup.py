"""One-time Google OAuth authorization on a trusted desktop, using the loopback flow."""

import webbrowser, secrets, os, base64, hashlib
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, HTTPServer
import httpx
from .providers import secret
from .store import need


def authorize():
    folder = Path(os.environ.get("DNS_SECRETS", "/run/secrets"))
    client = secret("drive_client_id")
    client_secret = secret("drive_client_secret")
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            q = parse_qs(urlsplit(self.path).query)
            if q.get("state") != [nonce] or "code" not in q:
                self.send_error(400)
                return
            self.server.code = q["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(
                b"Authorization received. Return to the Studio setup process."
            )

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        uri = f"http://127.0.0.1:{server.server_port}/"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
            dict(
                client_id=client,
                redirect_uri=uri,
                response_type="code",
                state=nonce,
                scope="https://www.googleapis.com/auth/drive.file",
                access_type="offline",
                prompt="consent",
                code_challenge=challenge,
                code_challenge_method="S256",
            )
        )
        need(webbrowser.open(url), "Open setup on a desktop with a default browser")
        server.timeout = 180
        server.handle_request()
        need(hasattr(server, "code"), "Drive authorization expired or declined")
        result = httpx.post(
            "https://oauth2.googleapis.com/token",
            data=dict(
                client_id=client,
                client_secret=client_secret,
                code=server.code,
                code_verifier=verifier,
                redirect_uri=uri,
                grant_type="authorization_code",
            ),
            timeout=20,
            trust_env=False,
        )
        need(
            result.status_code == 200 and result.json().get("refresh_token"),
            "Offline consent not granted",
        )
        tmp = folder / ("refresh-" + secrets.token_hex(12))
        with os.fdopen(
            os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
        ) as f:
            f.write(result.json()["refresh_token"])
        tmp.replace(folder / "drive_refresh")


if __name__ == "__main__":
    authorize()
