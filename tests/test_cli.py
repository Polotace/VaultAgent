import subprocess
import sys


def test_client_ask_subcommand_help():
    """vault-agent-cli ask --help works."""
    result = subprocess.run(
        [sys.executable, "-m", "vaultagent.cli.client", "ask", "--help"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert "--query" in result.stdout or "query" in result.stdout


def test_client_draft_subcommand_help():
    """vault-agent-cli draft --help works."""
    result = subprocess.run(
        [sys.executable, "-m", "vaultagent.cli.client", "draft", "--help"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert "list" in result.stdout


def test_client_connection_refused():
    """vault-agent-cli ask prints error when server not running."""
    result = subprocess.run(
        [sys.executable, "-m", "vaultagent.cli.client", "ask", "-q", "test",
         "--host", "127.0.0.1", "--port", "19999"],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    output = (result.stdout + result.stderr).lower()
    assert "not running" in output or "refused" in output or "error" in output
