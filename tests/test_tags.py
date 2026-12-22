"""The tag-writing command against a fake daemon."""

import httpx
import pytest

from too_many_hats.hats import all_hats, load_modes
from too_many_hats.robot import tags


HATS = all_hats(load_modes())
HAT = next(iter(HATS))


class Daemon:
    """A fake daemon: fixed answers per route, and a record of every request."""

    def __init__(self, tag=None, status=None, write=None, write_status=200, tag_status=200, status_status=200):
        self.tag = tag if tag is not None else {"present": False, "uid": None, "content": None}
        self.status = status or {"connected": True, "enabled": True, "port": "COM7", "error": None}
        self.write = write or {"success": True, "error": None, "detail": None}
        self.write_status = write_status
        self.tag_status = tag_status
        self.status_status = status_status
        self.requests = []

    def handler(self, request):
        self.requests.append((request.method, request.url.path, request.content.decode()))
        if request.url.path == "/api/nfc/status":
            return httpx.Response(self.status_status, json=self.status)
        if request.url.path == "/api/nfc/write":
            return httpx.Response(self.write_status, json=self.write)
        return httpx.Response(self.tag_status, json=self.tag)


@pytest.fixture
def use(monkeypatch):
    monkeypatch.delenv("HATS_DAEMON_URL", raising=False)
    monkeypatch.setattr(tags.time, "sleep", lambda seconds: None)

    def install(daemon):
        monkeypatch.setattr(
            tags, "make_client", lambda url: httpx.Client(base_url=url, transport=httpx.MockTransport(daemon.handler))
        )
        return daemon

    return install


def present(content):
    return {"present": True, "uid": "04AA", "model": "NTAG215", "content": content, "error": None}


def test_list_prints_every_hat_without_a_request(use, capsys):
    daemon = use(Daemon())
    assert tags.run(["list"]) == 0
    out = capsys.readouterr().out
    assert all(name in out for name in HATS)
    assert daemon.requests == []


def test_status_of_a_working_reader(use, capsys):
    use(Daemon())
    assert tags.run(["status"]) == 0
    out = capsys.readouterr().out
    assert "connected: true" in out and "enabled: true" in out and "port: COM7" in out


def test_status_of_a_disabled_reader(use, capsys):
    use(
        Daemon(
            status={
                "connected": False,
                "enabled": False,
                "port": None,
                "error": "NFC reader disabled",
                "error_code": "DISABLED",
            }
        )
    )
    assert tags.run(["status"]) == 1
    out = capsys.readouterr().out
    assert "connected: false" in out
    assert "NFC reader disabled (DISABLED)" in out


def test_read_a_known_hat(use, capsys):
    use(Daemon(tag=present(f" {HAT.upper()} ")))
    assert tags.run(["read"]) == 0
    out = capsys.readouterr().out
    assert "uid: 04AA" in out and "model: NTAG215" in out and "known hat: yes" in out


def test_read_an_unknown_tag_or_no_tag(use, capsys):
    use(Daemon(tag={**present("sombrero"), "error": "odd tag"}))
    assert tags.run(["read"]) == 1
    out = capsys.readouterr().out
    assert "known hat: no" in out and "error: odd tag" in out
    use(Daemon())
    assert tags.run(["read"]) == 1
    assert "No tag on the reader" in capsys.readouterr().out


def test_read_with_the_reader_off(use, capsys):
    use(Daemon(tag_status=503))
    assert tags.run(["read"]) == 1
    assert "too-many-hats-tags status" in capsys.readouterr().out


def test_write_then_verify(use, capsys):
    daemon = use(Daemon(tag=present(HAT)))
    assert tags.run(["write", HAT.upper()]) == 0
    out = capsys.readouterr().out
    assert "Hold the tag on the reader" in out and "verified" in out
    assert daemon.requests[0] == ("POST", "/api/nfc/write", f'{{"text":"{HAT}"}}')
    assert daemon.requests[1][:2] == ("GET", "/api/nfc/tag")


def test_write_of_an_unknown_hat_is_refused_without_a_request(use, capsys):
    daemon = use(Daemon())
    assert tags.run(["write", "sombrero"]) == 1
    assert "is not a hat" in capsys.readouterr().out
    assert daemon.requests == []


@pytest.mark.parametrize("code", ["NO_TAG", "TOO_LONG", "LOCKED", "WRITE_REFUSED", "BUSY", "NOT_CONNECTED"])
def test_write_failure_prints_the_code(use, capsys, code):
    use(Daemon(write={"success": False, "error": code, "detail": "driver said no"}))
    assert tags.run(["write", HAT]) == 1
    out = capsys.readouterr().out
    assert code in out and "driver said no" in out


def test_write_with_the_reader_off(use, capsys):
    use(Daemon(write_status=503, write={"detail": "NFC reader disabled"}))
    assert tags.run(["write", HAT]) == 1
    assert "off or not fitted" in capsys.readouterr().out


def test_write_rejected_by_the_daemon(use, capsys):
    use(Daemon(write_status=422, write={"detail": "bad body"}))
    assert tags.run(["write", HAT]) == 1
    assert "HTTP 422" in capsys.readouterr().out


def test_write_that_reads_back_wrong(use, capsys):
    daemon = use(Daemon(tag=present("something-else")))
    assert tags.run(["write", HAT]) == 1
    assert "reads back as 'something-else'" in capsys.readouterr().out
    assert len(daemon.requests) == 1 + tags.READ_BACK_ATTEMPTS


def test_daemon_unreachable(use, capsys, monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(
        tags, "make_client", lambda url: httpx.Client(base_url=url, transport=httpx.MockTransport(refuse))
    )
    assert tags.run(["status"]) == 1
    assert "Could not reach the Reachy Mini daemon at http://127.0.0.1:8000" in capsys.readouterr().out


def test_usage_and_setting_errors_exit_2(use, capsys, monkeypatch):
    with pytest.raises(SystemExit) as usage:
        tags.run(["frobnicate"])
    assert usage.value.code == 2
    monkeypatch.setenv("HATS_DAEMON_URL", "not-a-url")
    assert tags.run(["status"]) == 2
    assert "HATS_DAEMON_URL" in capsys.readouterr().err


def test_main_exits_with_the_code(use, monkeypatch):
    use(Daemon())
    monkeypatch.setattr("sys.argv", ["too-many-hats-tags", "list"])
    with pytest.raises(SystemExit) as done:
        tags.main()
    assert done.value.code == 0


def test_make_client_points_at_the_daemon():
    client = tags.make_client("http://daemon.test")
    try:
        assert str(client.base_url) == "http://daemon.test"
    finally:
        client.close()


@pytest.mark.parametrize("command", ["status", "read"])
def test_a_daemon_without_the_nfc_routes_is_named(use, capsys, command):
    not_found = {"detail": "Not Found"}
    use(Daemon(status=not_found, tag=not_found, status_status=404, tag_status=404))
    assert tags.run([command]) == 1
    out = capsys.readouterr().out
    assert "HTTP 404" in out and "1.16" in out
    assert "No tag on the reader" not in out and "connected:" not in out
