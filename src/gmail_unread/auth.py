"""OAuth flow, credential (de)serialization, and refresh."""
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def run_oauth_flow(credentials_path: str) -> Credentials:
    """Run the interactive installed-app (loopback) OAuth flow. Opens a browser."""
    flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
    return flow.run_local_server(port=0)


def credentials_to_blob(creds: Credentials) -> dict:
    return {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes) if creds.scopes else None,
    }


def blob_to_credentials(blob: dict) -> Credentials:
    return Credentials(
        token=blob.get("token"),
        refresh_token=blob["refresh_token"],
        token_uri=blob["token_uri"],
        client_id=blob["client_id"],
        client_secret=blob["client_secret"],
        scopes=blob.get("scopes"),
    )


def ensure_fresh(creds: Credentials):
    """Refresh the access token if expired. Returns (creds, refreshed: bool)."""
    if creds.valid:
        return creds, False
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        return creds, True
    return creds, False
