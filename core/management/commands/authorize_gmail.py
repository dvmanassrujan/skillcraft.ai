import http.server
import threading
import urllib.parse
import webbrowser
from django.core.management.base import BaseCommand, CommandError
from core.gmail_service import (
    build_oauth_authorization_url,
    exchange_code_for_token,
    get_token_file_path,
    load_gmail_client_config,
    load_gmail_credentials,
)


class Command(BaseCommand):
    help = 'Authorizes Gmail OAuth 2.0 (using gmail_credentials.json) so SkillCraft.AI can send real emails to candidates.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--port',
            type=int,
            default=8090,
            help='Localhost callback port for Google OAuth2 redirect (default: 8090).',
        )
        parser.add_argument(
            '--manual',
            action='store_true',
            help='Use manual copy/paste redirect URL or authorization code instead of local callback server.',
        )
        parser.add_argument(
            '--code',
            type=str,
            default='',
            help='Directly pass an authorization code or redirected URL to exchange for gmail_token.json.',
        )
        parser.add_argument(
            '--no-browser',
            action='store_true',
            help='Print authorization URL without launching a browser automatically.',
        )

    def handle(self, *args, **options):
        client_cfg = load_gmail_client_config()
        if not client_cfg:
            raise CommandError("gmail_credentials.json not found or invalid. Ensure it exists in the project root.")

        existing = load_gmail_credentials()
        if existing and existing.valid and not options['code'] and not options['manual']:
            self.stdout.write(self.style.SUCCESS(
                f"Gmail OAuth 2.0 is already authorized! Token file: {get_token_file_path()}"
            ))
            return

        port = options['port']

        # Handle direct --code or --manual paste
        if options['code'] or options['manual']:
            redirect_uri = f"http://localhost:{port}" if options['port'] != 8090 else "http://localhost"
            raw_input_val = options['code'].strip()
            if not raw_input_val:
                auth_url = build_oauth_authorization_url(redirect_uri=redirect_uri)
                self.stdout.write("\nOpen this Google OAuth URL in your browser and approve Gmail Send access:\n")
                self.stdout.write(f"\n  {auth_url}\n\n")
                if not options['no_browser']:
                    webbrowser.open(auth_url)
                raw_input_val = input("Paste the full redirected http://localhost/?code=... URL (or raw code): ").strip()

            code = self._extract_code(raw_input_val)
            if not code:
                raise CommandError("No valid authorization code found.")
            # If user pasted http://localhost:PORT/..., match that exact redirect_uri
            if raw_input_val.startswith('http://localhost:'):
                parsed = urllib.parse.urlparse(raw_input_val)
                redirect_uri = f"{parsed.scheme}://{parsed.netloc}"

            creds, sender_email = exchange_code_for_token(code, redirect_uri=redirect_uri)
            self.stdout.write(self.style.SUCCESS(
                f"Gmail OAuth 2.0 authorized successfully! Sender: {sender_email or 'authorized account'} | Token saved to {get_token_file_path()}"
            ))
            return

        # Automatic localhost loopback server flow
        captured = {'code': None, 'error': None}
        done_event = threading.Event()

        class OAuthCallbackHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                params = urllib.parse.parse_qs(parsed.query)
                if 'code' in params:
                    captured['code'] = params['code'][0]
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(
                        b"<html><body style='background:#070B14;color:#F8FAFC;font-family:sans-serif;text-align:center;padding:60px;'>"
                        b"<h2 style='color:#3B82F6;'>SkillCraft.AI Gmail Connected!</h2>"
                        b"<p>OAuth 2.0 authorization succeeded. You can close this window and return to the terminal.</p>"
                        b"</body></html>"
                    )
                else:
                    captured['error'] = params.get('error', ['Authorization cancelled'])[0]
                    self.send_response(400)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(f"<html><body><h3>Authorization Error: {captured['error']}</h3></body></html>".encode())
                done_event.set()

            def log_message(self, format, *args):
                return

        try:
            server = http.server.HTTPServer(('127.0.0.1', port), OAuthCallbackHandler)
        except OSError:
            # Automatically fall back to an available ephemeral port if requested port is busy
            server = http.server.HTTPServer(('127.0.0.1', 0), OAuthCallbackHandler)

        actual_port = server.server_address[1]
        redirect_uri = f"http://localhost:{actual_port}"
        auth_url = build_oauth_authorization_url(redirect_uri=redirect_uri)

        server_thread = threading.Thread(target=server.handle_request, daemon=True)
        server_thread.start()

        self.stdout.write("\n============================================================")
        self.stdout.write("  SkillCraft.AI — Google Gmail OAuth 2.0 Authorization")
        self.stdout.write("============================================================")
        self.stdout.write(f"Project ID: {client_cfg.get('project_id', 'skillcraftai')}")
        self.stdout.write(f"Callback URL: {redirect_uri}\n")
        self.stdout.write("Opening Google Consent Screen in your browser...\n")
        self.stdout.write(f"If it does not open automatically, visit:\n\n  {auth_url}\n")

        if not options['no_browser']:
            webbrowser.open(auth_url)

        completed = done_event.wait(timeout=180)
        server.server_close()

        if not completed:
            raise CommandError("Timed out waiting for Google OAuth callback. Try running with '--manual'.")
        if captured['error'] or not captured['code']:
            raise CommandError(f"Google OAuth authorization failed: {captured['error']}")

        creds, sender_email = exchange_code_for_token(captured['code'], redirect_uri=redirect_uri)
        self.stdout.write(self.style.SUCCESS(
            f"\nGmail OAuth 2.0 authorized! Sender: {sender_email or 'connected Gmail account'}\n"
            f"Saved token to: {get_token_file_path()}\n"
            f"Test sending with: ./venv/bin/python manage.py test_gmail --to <recipient@example.com>"
        ))

    @staticmethod
    def _extract_code(raw_val: str) -> str:
        if 'code=' in raw_val:
            parsed = urllib.parse.urlparse(raw_val)
            qs = urllib.parse.parse_qs(parsed.query)
            if 'code' in qs:
                return qs['code'][0]
        return raw_val
