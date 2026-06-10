from gmail_unread import gmail


def test_header_case_insensitive_lookup():
    headers = [{"name": "From", "value": "a@x"}, {"name": "Subject", "value": "Hi"}]
    assert gmail._header(headers, "from") == "a@x"
    assert gmail._header(headers, "SUBJECT") == "Hi"


def test_header_missing_returns_empty():
    assert gmail._header([], "Date") == ""


def test_parse_message_extracts_fields():
    response = {
        "id": "m1",
        "snippet": "hello there",
        "payload": {"headers": [
            {"name": "From", "value": "a@x"},
            {"name": "Subject", "value": "Hi"},
            {"name": "Date", "value": "Mon, 1 Jan 2026 10:00:00 +0000"},
        ]},
    }
    assert gmail.parse_message(response) == {
        "id": "m1",
        "from": "a@x",
        "subject": "Hi",
        "date": "Mon, 1 Jan 2026 10:00:00 +0000",
        "snippet": "hello there",
    }


class _FakeRequest:
    def __init__(self, result):
        self._result = result

    def execute(self):
        return self._result


class _FakeMessages:
    def __init__(self, list_result, get_results):
        self._list_result = list_result
        self._get_results = get_results
        self.list_kwargs = None

    def list(self, **kwargs):
        self.list_kwargs = kwargs
        return _FakeRequest(self._list_result)

    def get(self, *, userId, id, **kwargs):
        return _FakeRequest(self._get_results[id])


class _FakeUsers:
    def __init__(self, messages):
        self._messages = messages

    def messages(self):
        return self._messages


class _FakeBatch:
    def __init__(self, callback):
        self._callback = callback
        self._reqs = []

    def add(self, request, request_id=None):
        self._reqs.append((request_id, request))

    def execute(self):
        for rid, req in self._reqs:
            self._callback(rid, req.execute(), None)


class FakeService:
    def __init__(self, list_result, get_results):
        self.messages = _FakeMessages(list_result, get_results)
        self._users = _FakeUsers(self.messages)

    def users(self):
        return self._users

    def new_batch_http_request(self, callback):
        return _FakeBatch(callback)


def _msg(mid, frm):
    return {
        "id": mid,
        "snippet": f"snip {mid}",
        "payload": {"headers": [
            {"name": "From", "value": frm},
            {"name": "Subject", "value": f"subj {mid}"},
            {"name": "Date", "value": "Mon, 1 Jan 2026 10:00:00 +0000"},
        ]},
    }


def test_list_unread_returns_parsed_messages_in_order():
    list_result = {"messages": [{"id": "m1"}, {"id": "m2"}]}
    get_results = {"m1": _msg("m1", "a@x"), "m2": _msg("m2", "b@x")}
    service = FakeService(list_result, get_results)

    result = gmail.list_unread(service)

    assert result["unread_count"] == 2
    assert [m["id"] for m in result["messages"]] == ["m1", "m2"]
    assert result["messages"][0]["from"] == "a@x"


def test_list_unread_empty():
    service = FakeService({}, {})
    result = gmail.list_unread(service)
    assert result == {"unread_count": 0, "messages": []}


def test_list_unread_adds_after_filter():
    service = FakeService({}, {})
    gmail.list_unread(service, after=1780300800)
    assert service.messages.list_kwargs["q"] == (
        "in:inbox is:unread after:1780300800"
    )
