"""A failed refresh must not start an interactive browser flow under the lock."""

import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from workspace_operator import auth
from workspace_operator.config import Config


def _config(folder):
    return Config(
        client_secrets_file=str(Path(folder) / "keys.json"),
        token_file=str(Path(folder) / "token.json"),
        backup_dir=folder,
        log_file=None,
        mcp_auth_token=None,
        scopes=[],
    )


def test_refresh_failure_raises_without_interactive_flow():
    with tempfile.TemporaryDirectory() as folder:
        creds = SimpleNamespace(valid=False, expired=True, refresh_token="refresh")
        creds.refresh = mock.Mock(side_effect=RuntimeError("invalid_grant"))
        with (
            mock.patch.object(auth, "_load", return_value=creds),
            mock.patch.object(auth.InstalledAppFlow, "from_client_secrets_file") as flow,
        ):
            with pytest.raises(RuntimeError, match="refresh failed"):
                auth.get_creds(_config(folder))
        flow.assert_not_called()
