"""
Skill 11: YouTube Uploader (v2: Rich Video Edition).
Automated upload via YouTube Data API v3 with scheduled publishing support.
Behind the --upload flag.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    YOUTUBE_API_AVAILABLE = True
except ImportError:
    YOUTUBE_API_AVAILABLE = False


SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


class YouTubeUploader:
    def __init__(self, secrets_file: Optional[Path] = None, token_file: Optional[Path] = None):
        base_dir = Path(__file__).resolve().parent.parent
        candidate_secret = secrets_file or (base_dir / "client_secrets.json")
        if not candidate_secret.exists() and (base_dir / "client_secret.json").exists():
            candidate_secret = base_dir / "client_secret.json"
        self.secrets_file = candidate_secret
        self.token_file = token_file or (base_dir / "data" / "youtube_token.json")

    def is_configured(self) -> bool:
        is_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
        if is_ci:
            return YOUTUBE_API_AVAILABLE and (
                bool(os.environ.get("YOUTUBE_TOKEN_JSON")) or self.token_file.exists()
            )
        return YOUTUBE_API_AVAILABLE and (
            bool(os.environ.get("YOUTUBE_TOKEN_JSON"))
            or self.token_file.exists()
            or self.secrets_file.exists()
        )

    def upload_video(
        self,
        video_path: Path,
        title: str,
        description: str,
        tags: List[str],
        thumbnail_path: Optional[Path] = None,
        privacy_status: str = "public",
        category_id: Optional[str] = None,
        niche: str = "space",
    ) -> Optional[str]:
        """
        Uploads video and custom thumbnail to YouTube via Data API v3.
        Supports headless execution in GitHub Actions via YOUTUBE_TOKEN_JSON.
        Returns YouTube video ID if successful.
        """
        if category_id is None:
            category_map = {
                "space": "28",   # Science & Technology
                "tech": "28",
                "finance": "27", # Education
                "mindset": "27",
                "crime": "27",
                "fitness": "26", # Howto & Style
                "health": "26",
                "diet": "26",
            }
            category_id = category_map.get(niche.lower(), "28")
        if not YOUTUBE_API_AVAILABLE:
            print("\n[Upload] google-api-python-client / google-auth-oauthlib not installed.")
            print("[Upload] Run: pip install google-api-python-client google-auth-oauthlib")
            return None

        # Allow environment override for privacy status (public, unlisted, private)
        privacy_status = os.environ.get("YOUTUBE_PRIVACY_STATUS", privacy_status)

        try:
            creds = None
            # 1. Check environment variable (GitHub Secrets)
            token_env = os.environ.get("YOUTUBE_TOKEN_JSON")
            if token_env:
                try:
                    token_data = json.loads(token_env)
                    creds = Credentials.from_authorized_user_info(token_data, SCOPES)
                except Exception as e:
                    print(f"[Upload] Warning: parsing YOUTUBE_TOKEN_JSON failed: {e}")

            # 2. Check local token file
            if not creds and self.token_file.exists():
                try:
                    creds = Credentials.from_authorized_user_file(str(self.token_file), SCOPES)
                except Exception as e:
                    print(f"[Upload] Warning: loading token file failed: {e}")

            # 3. Refresh or authenticate
            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    print("[Upload] Refreshing expired OAuth2 credentials...")
                    try:
                        creds.refresh(Request())
                        try:
                            self.token_file.parent.mkdir(parents=True, exist_ok=True)
                            with open(self.token_file, "w") as token:
                                token.write(creds.to_json())
                        except Exception:
                            pass
                    except Exception as re_err:
                        print(f"\n[Upload] ❌ Authentication Refresh Error: {re_err}")
                        if "invalid_grant" in str(re_err):
                            print("[Upload] Cause: Token was revoked or expired by Google (Testing OAuth apps expire every 7 days).")
                            print("[Upload] Permanent fix:")
                            print("  1. In Google Cloud Console -> 'OAuth consent screen' -> click 'PUBLISH APP' (sets app to production mode).")
                            print("  2. Locally run: python scripts/authenticate_youtube.py")
                            print("  3. Update GitHub Secret 'YOUTUBE_TOKEN_JSON' with the fresh token JSON.")
                        return None
                elif self.secrets_file.exists():
                    is_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
                    if is_ci:
                        print("[Upload] Running in GitHub Actions / CI (headless environment).")
                        print("[Upload] Cannot launch browser for OAuth. Missing valid YOUTUBE_TOKEN_JSON secret.")
                        print("[Upload] Video generated successfully, but automatic YouTube upload skipped.")
                        return None
                    print("[Upload] Initiating browser OAuth flow...")
                    flow = InstalledAppFlow.from_client_secrets_file(str(self.secrets_file), SCOPES)
                    creds = flow.run_local_server(port=0)
                    self.token_file.parent.mkdir(parents=True, exist_ok=True)
                    with open(self.token_file, "w") as token:
                        token.write(creds.to_json())
                else:
                    print("[Upload] Error: No valid credentials found.")
                    print("  In GitHub Actions: Set secret 'YOUTUBE_TOKEN_JSON'.")
                    print("  Locally: Run 'python scripts/authenticate_youtube.py' first.")
                    return None

            youtube = build("youtube", "v3", credentials=creds)

            # View-boosting optimization for YouTube Shorts algorithm:
            # 1. Guarantee #Shorts tag in title so YouTube immediately puts it into the Shorts shelf
            optimized_title = title.strip()
            if "#shorts" not in optimized_title.lower():
                optimized_title = f"{optimized_title} #Shorts"
            optimized_title = optimized_title[:100]

            # 2. Add pinned engagement CTA in description to maximize comment velocity
            enhanced_desc = description.strip()
            if niche.lower() == "space":
                if "COMMENT" not in enhanced_desc.upper():
                    enhanced_desc += (
                        "\n\n👇 COMMENT BELOW: Aapko space ka kaun sa mystery sabse zyada pasand hai? (Nebula, Galaxy ya Black Hole?)"
                        "\n🌌 Subscribe for daily space, nebula & galaxy Shorts!"
                    )
                if "#Shorts" not in enhanced_desc:
                    enhanced_desc += "\n\n#Shorts #Space #Nebula #Galaxy #Astronomy #Universe #Cosmos #NASA"
                default_tags = ["Shorts", "space", "nebula", "galaxy", "universe", "astronomy", "nasa", "james webb", "black hole", "cosmos", "hindi"]
            elif niche.lower() in ("fitness", "health", "diet"):
                if "COMMENT" not in enhanced_desc.upper():
                    enhanced_desc += (
                        "\n\n👇 COMMENT BELOW: Aapka sabse bada fitness goal kya hai? (Fat Loss ya Muscle Gain?)"
                        "\n🔥 Subscribe for daily verified health & fitness secrets!"
                    )
                if "#Shorts" not in enhanced_desc:
                    enhanced_desc += "\n\n#Shorts #FitnessHacks #HealthTips #WeightLoss #DietHacks #HinglishFitness"
                default_tags = ["Shorts", "fitness", "health", "fatloss", "weightloss", "diet", "hindi"]
            else:
                if "#Shorts" not in enhanced_desc:
                    enhanced_desc += f"\n\n#Shorts #{niche}"
                default_tags = ["Shorts", niche, "facts", "hindi"]

            # 3. High-traffic search tags
            optimized_tags = list(dict.fromkeys(tags + default_tags))[:30]

            body = {
                "snippet": {
                    "title": optimized_title,
                    "description": enhanced_desc[:5000],
                    "tags": optimized_tags,
                    "categoryId": category_id,
                },
                "status": {
                    "privacyStatus": privacy_status,
                    "selfDeclaredMadeForKids": False,
                },
            }

            print(f"[Upload] Uploading {video_path.name} to YouTube ({privacy_status})...")
            media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)
            request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
            response = request.execute()

            video_id = response.get("id")
            print(f"[Upload] ✓ Successfully uploaded! Video ID: {video_id}")
            print(f"[Upload] Watch URL: https://youtu.be/{video_id}")

            # Upload custom thumbnail if provided
            if thumbnail_path and thumbnail_path.exists() and video_id:
                try:
                    print(f"[Upload] Setting custom thumbnail: {thumbnail_path.name}...")
                    youtube.thumbnails().set(
                        videoId=video_id,
                        media_body=MediaFileUpload(str(thumbnail_path)),
                    ).execute()
                    print(f"[Upload] ✓ Custom thumbnail applied successfully.")
                except Exception as te:
                    print(f"[Upload] Warning setting thumbnail ({te})")

            return video_id

        except Exception as e:
            print(f"[Upload] Error during YouTube upload: {e}")
            return None

