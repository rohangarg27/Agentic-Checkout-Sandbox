import pytest

from agentic_checkout import cli


@pytest.fixture
def run(monkeypatch, client, tmp_path):
    monkeypatch.setattr(cli, "PayoutClient", lambda url: client)
    return lambda request: cli.main([request, "--audit-log", str(tmp_path / "audit.jsonl")])


def test_paid(run, capsys):
    assert run("buy a mouse") == 0
    out = capsys.readouterr().out
    assert "Wireless mouse from techmart, $29.00" in out
    assert "PAID" in out


@pytest.mark.parametrize("answer, code", [("y", 0), ("YES ", 0), ("n", 1), ("", 1), ("maybe", 1)])
def test_approval_prompt(run, monkeypatch, service, answer, code):
    monkeypatch.setattr("builtins.input", lambda _: answer)
    assert run("buy a monitor") == code
    assert len(service.requests) == (1 if code == 0 else 0)


def test_non_interactive_session_is_a_rejection(run, monkeypatch, service):
    def no_stdin(_):
        raise EOFError
    monkeypatch.setattr("builtins.input", no_stdin)
    assert run("buy a monitor") == 1
    assert service.requests == []


def test_unusable_request(run, capsys):
    assert run("buy a") == 2
    assert "could not understand" in capsys.readouterr().err
