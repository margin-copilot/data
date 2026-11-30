"""`riad-data policies --az`: the search token comes from the Azure CLI, never the browser."""

import subprocess

import pytest

from riad_data import cli

IDS = [f"{n}{n}{n}{n}{n}{n}{n}{n}-0000-0000-0000-000000000000" for n in range(1, 6)]
VALUES = {
    "SEARCH_ENDPOINT": "https://search.example",
    "POLICY_GROUPS": ",".join(
        f"{name}:{gid}"
        for name, gid in zip(("all", "north", "center", "south", "directors"), IDS, strict=True)
    ),
}


class Client:
    def __init__(self, endpoint, *args):
        self.credential = args[-1]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def pushed(monkeypatch):
    pushes = []
    monkeypatch.setattr(cli, "SearchIndexClient", Client)
    monkeypatch.setattr(cli, "SearchClient", Client)
    monkeypatch.setattr(cli, "sign_in", lambda *a: pytest.fail("no browser sign-in with --az"))

    def sync(index_client, search_client, docs):
        pushes.append((index_client.credential.get_token(cli.corpus.SCOPE).token, len(docs)))
        return len(docs), 0

    monkeypatch.setattr(cli.corpus, "sync", sync)
    return pushes


def test_az_takes_the_search_token_from_the_azure_cli(monkeypatch, pushed, capsys):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="cli-token\n", stderr="")

    monkeypatch.setattr(cli.subprocess, "run", run)
    cli.policies(VALUES, fixtures=True, az=True)
    assert calls == [
        ["az", "account", "get-access-token", "--scope", "https://search.azure.com/.default"]
        + ["--query", "accessToken", "--output", "tsv"]
    ]
    assert pushed == [("cli-token", 47)]
    assert capsys.readouterr().out == "policies: 47 clauses indexed, 0 removed\n"


def test_a_failed_az_call_stops_before_the_index(monkeypatch, pushed):
    failed = subprocess.CompletedProcess([], 1, stdout="", stderr="Please run 'az login'")
    monkeypatch.setattr(cli.subprocess, "run", lambda command, **kwargs: failed)
    with pytest.raises(SystemExit, match="az login"):
        cli.policies(VALUES, az=True)
    assert pushed == []
