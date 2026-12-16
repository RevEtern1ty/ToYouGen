"""Check the topic listing presented by the CLI."""

from core.infrastructure.storage.topic_registry import register_topic
from cli.main import main
import sys

def test_cli_list_outputs_topics(capsys, temp_topics_file, monkeypatch):
    register_topic("test", title="Test Topic", status="approved")

    monkeypatch.setattr(sys, "argv", ["prog", "list"])

    try:
        main()
    except SystemExit:
        pass

    output = capsys.readouterr().out
    assert "test" in output
    assert "approved" in output
