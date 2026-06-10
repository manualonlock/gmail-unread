"""Gmail API: build service, list unread inbox messages, batch-fetch metadata."""
from googleapiclient.discovery import build

QUERY = "in:inbox is:unread"
MAX_RESULTS = 50
METADATA_HEADERS = ["From", "Subject", "Date"]


def build_service(creds):
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _header(headers, name):
    name = name.lower()
    for h in headers:
        if h.get("name", "").lower() == name:
            return h.get("value", "")
    return ""


def parse_message(response: dict) -> dict:
    headers = response.get("payload", {}).get("headers", [])
    return {
        "id": response.get("id"),
        "from": _header(headers, "From"),
        "subject": _header(headers, "Subject"),
        "date": _header(headers, "Date"),
        "snippet": response.get("snippet", ""),
    }


def list_unread(service, after: int | None = None) -> dict:
    query = f"{QUERY} after:{after}" if after is not None else QUERY
    resp = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=MAX_RESULTS)
        .execute()
    )
    ids = [m["id"] for m in resp.get("messages", [])]
    messages = _fetch_metadata(service, ids) if ids else []
    return {"unread_count": len(messages), "messages": messages}


def _fetch_metadata(service, ids) -> list:
    parsed = {}

    def _callback(request_id, response, exception):
        if exception is not None:
            return
        parsed[request_id] = parse_message(response)

    batch = service.new_batch_http_request(callback=_callback)
    for i, mid in enumerate(ids):
        request = (
            service.users()
            .messages()
            .get(userId="me", id=mid, format="metadata", metadataHeaders=METADATA_HEADERS)
        )
        batch.add(request, request_id=str(i))
    batch.execute()
    return [parsed[str(i)] for i in range(len(ids)) if str(i) in parsed]
