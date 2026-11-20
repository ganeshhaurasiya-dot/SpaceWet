"""
YouTube OAuth2 Initial Setup Script.
Run this ONCE locally on your machine to authorize your YouTube channel:
    python scripts/authenticate_youtube.py

This script:
1. Reads 'client_secrets.json' from your project root.
2. Opens your browser to authorize your YouTube channel.
3. Saves 'data/youtube_token.json'.
4. Prints the single-line string for your GitHub Secret 'YOUTUBE_TOKEN_JSON'.
"""

import json
from pathlib import Path

try:
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
except ImportError:
    print("Error: Missing google auth libraries. Run: pip install google-api-python-client google-auth-oauthlib")
    exit(1)

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]

def main():
    root = Path(__file__).resolve().parent.parent
    secrets_file = root / "client_secrets.json"
    if not secrets_file.exists() and (root / "client_secret.json").exists():
        secrets_file = root / "client_secret.json"
    token_file = root / "data" / "youtube_token.json"

    if not secrets_file.exists():
        print("=" * 70)
        print("ERROR: client_secrets.json not found in project root!")
        print("=" * 70)
        print("How to get it:")
        print("1. Go to Google Cloud Console: https://console.cloud.google.com/")
        print("2. Create a project and search for 'YouTube Data API v3' -> Enable it.")
        print("3. Go to APIs & Services -> Credentials -> Create Credentials -> OAuth Client ID.")
        print("4. Application type: Desktop App. Name: 'YouTube Automation'.")
        print("5. Download the JSON and save it as 'client_secrets.json' in this folder:")
        print(f"   {secrets_file}")
        print("=" * 70)
        return

    print("[1/3] Starting OAuth flow in your default browser...")
    flow = InstalledAppFlow.from_client_secrets_file(str(secrets_file), SCOPES)
    creds = flow.run_local_server(port=0)

    token_file.parent.mkdir(parents=True, exist_ok=True)
    with open(token_file, "w", encoding="utf-8") as f:
        f.write(creds.to_json())

    print(f"\n[2/3] ✓ Token saved locally to: {token_file}")

    print("\n" + "=" * 70)
    print("GITHUB ACTIONS SECRET SETUP (PERMANENT AUTOMATED DAILY UPLOADS)")
    print("=" * 70)
    print("IMPORTANT (To prevent token from expiring in 7 days):")
    print("1. Go to Google Cloud Console: https://console.cloud.google.com/apis/credentials/consent")
    print("2. Under 'Publishing status', click 'PUBLISH APP' to switch from Testing to Production.")
    print("   (This ensures your refresh token NEVER expires after 7 days!)")
    print("\nNext, add the token to GitHub Actions:")
    print("1. Open your repository on GitHub:")
    print("   Settings -> Secrets and variables -> Actions -> New repository secret")
    print("2. Name:  YOUTUBE_TOKEN_JSON")
    print("3. Value: Copy and paste the EXACT JSON line below:")
    print("-" * 70)
    print(creds.to_json())
    print("-" * 70)
    print("=" * 70)
    print("✓ You are now ready to push to GitHub for permanent automated daily uploads!")

if __name__ == "__main__":
    main()

