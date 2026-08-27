from __future__ import annotations

import argparse
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/gmail.send",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Authorize AqarFlow for Google Sheets and Gmail local testing."
    )
    parser.add_argument(
        "--credentials",
        type=Path,
        default=Path("credentials.json"),
        help="Desktop OAuth client JSON downloaded from Google Cloud.",
    )
    parser.add_argument(
        "--token",
        type=Path,
        default=Path("token.json"),
        help="Authorized-user token output path.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing token after completing consent again.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    credentials_path = args.credentials.resolve()
    token_path = args.token.resolve()

    if not credentials_path.is_file():
        raise SystemExit(f"OAuth client file not found: {credentials_path}")
    if token_path.exists() and not args.force:
        raise SystemExit(
            f"Token already exists: {token_path}\n"
            "Use --force only when you intentionally want to authorize again."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
    credentials = flow.run_local_server(
        host="localhost",
        port=0,
        open_browser=True,
        authorization_prompt_message=(
            "Open this URL in your browser if it did not open automatically:\n{url}"
        ),
        success_message="AqarFlow authorization completed. You may close this browser window.",
        prompt="consent",
    )

    if not credentials.refresh_token:
        raise SystemExit(
            "Google did not return a refresh token. Revoke the existing app grant and run again."
        )

    token_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = token_path.with_suffix(token_path.suffix + ".tmp")
    temporary_path.write_text(credentials.to_json(), encoding="utf-8")
    temporary_path.replace(token_path)

    print(f"Authorization complete. Token saved securely to: {token_path}")
    print("Authorized capabilities: Google Sheets edit and Gmail send.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
