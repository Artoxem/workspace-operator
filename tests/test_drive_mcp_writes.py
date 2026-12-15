"""Drive write operations routed through Google's managed MCP endpoint."""

import logging
import tempfile
from pathlib import Path
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.drive import (
    create_folder_handler,
    drive_copy_file_handler,
    drive_revoke_public_handler,
    share_file_handler,
)
from workspace_operator.handlers.drive_extra import (
    delete_file_handler,
    remove_permission_handler,
    rename_file_handler,
    restore_file_handler,
)
from workspace_operator.handlers.files import drive_export_handler

LOGGER = logging.getLogger("test.drive-mcp-writes")


def mcp_config(**overrides) -> Config:
    values = dict(
        client_secrets_file="x",
        token_file="x",
        backup_dir="x",
        log_file=None,
        mcp_auth_token=None,
        scopes=[],
        google_backend="mcp",
    )
    values.update(overrides)
    return Config(**values)


def no_rest(module: str):
    return mock.patch(
        f"workspace_operator.handlers.{module}.api_client",
        side_effect=AssertionError("REST must not be called"),
    )


def test_create_folder_uses_native_create_file():
    folder = {"id": "f1", "title": "Reports"}
    with (
        mock.patch("workspace_operator.handlers.drive.mcp_call", return_value=folder) as call,
        no_rest("drive"),
    ):
        result = create_folder_handler(mcp_config(), LOGGER, "Reports", parent_id="p1")

    assert result == "Folder created: Reports (ID: f1)"
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "create_file",
        {
            "title": "Reports",
            "mimeType": "application/vnd.google-apps.folder",
            "parentId": "p1",
        },
        logger=LOGGER,
    )


def test_copy_uses_native_copy_file():
    copied = {"id": "f2", "title": "Copy"}
    with (
        mock.patch("workspace_operator.handlers.drive.mcp_call", return_value=copied) as call,
        no_rest("drive"),
    ):
        result = drive_copy_file_handler(mcp_config(), LOGGER, "f1", name="Copy", parent_id="p1")

    assert "File copied: Copy (ID: f2)" in result
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "copy_file",
        {"fileId": "f1", "title": "Copy", "parentId": "p1"},
        logger=LOGGER,
    )


def test_share_user_uses_mcp_email_address():
    with (
        mock.patch("workspace_operator.handlers.drive.mcp_call", return_value={}) as call,
        no_rest("drive"),
    ):
        result = share_file_handler(
            mcp_config(),
            LOGGER,
            "f1",
            "reader",
            type="user",
            email_address="person@example.com",
        )

    assert "File shared successfully" in result
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "share_file",
        {
            "fileId": "f1",
            "emailAddress": "person@example.com",
            "role": "reader",
        },
        logger=LOGGER,
    )


def test_public_share_requires_explicit_flag_and_uses_anyone_with_link():
    config = mcp_config(allow_public_sharing=True)
    with (
        mock.patch(
            "workspace_operator.handlers.drive.mcp_call",
            return_value={"shareableLink": "https://drive.example/f1"},
        ) as call,
        no_rest("drive"),
    ):
        result = share_file_handler(config, LOGGER, "f1", "reader", type="anyone", allow_public=True)

    assert "https://drive.example/f1" in result
    call.assert_called_once_with(
        config,
        "drive",
        "share_file",
        {"fileId": "f1", "permissionId": "anyoneWithLink", "role": "reader"},
        logger=LOGGER,
    )


def test_public_share_preview_uses_mcp_metadata():
    config = mcp_config(allow_public_sharing=True)
    metadata = {"id": "f1", "title": "Budget", "fileSize": "2048"}
    with (
        mock.patch("workspace_operator.handlers.drive.mcp_call", return_value=metadata) as call,
        no_rest("drive"),
    ):
        result = share_file_handler(config, LOGGER, "f1", "reader", type="anyone")

    assert "PUBLIC ACCESS BLOCKED" in result
    assert "Budget" in result
    call.assert_called_once_with(
        config,
        "drive",
        "get_file_metadata",
        {"fileId": "f1", "excludeContentSnippets": True},
        logger=LOGGER,
    )


def test_rename_uses_native_update_file():
    updated = {"id": "f1", "title": "Renamed", "viewUrl": "https://drive.example/f1"}
    with (
        mock.patch("workspace_operator.handlers.drive_extra.mcp_call", return_value=updated) as call,
        no_rest("drive_extra"),
    ):
        result = rename_file_handler(mcp_config(), LOGGER, "f1", "Renamed")

    assert "Renamed to 'Renamed'" in result
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "update_file",
        {"fileId": "f1", "title": "Renamed"},
        logger=LOGGER,
    )


def test_trash_preview_then_trash_uses_metadata_and_trash_tool():
    metadata = {"id": "f1", "title": "Old file", "mimeType": "text/plain"}
    with (
        mock.patch(
            "workspace_operator.handlers.drive_extra.mcp_call",
            side_effect=[metadata, metadata, {}],
        ) as call,
        no_rest("drive_extra"),
    ):
        preview = delete_file_handler(mcp_config(), LOGGER, "f1", confirm=False)
        result = delete_file_handler(mcp_config(), LOGGER, "f1", confirm=True)

    assert "CONFIRMATION REQUIRED" in preview
    assert "Old file" in preview
    assert "Moved to trash: Old file" in result
    assert [item.args[2] for item in call.call_args_list] == [
        "get_file_metadata",
        "get_file_metadata",
        "trash_file",
    ]


def test_restore_revoke_and_permission_removal_are_explicitly_unsupported():
    with (
        mock.patch("workspace_operator.handlers.drive.mcp_call") as drive_call,
        mock.patch("workspace_operator.handlers.drive_extra.mcp_call") as extra_call,
        no_rest("drive"),
        no_rest("drive_extra"),
    ):
        restored = restore_file_handler(mcp_config(), LOGGER, "f1")
        revoked = drive_revoke_public_handler(mcp_config(), LOGGER, "f1")
        removed = remove_permission_handler(mcp_config(), LOGGER, "f1", "p1")

    assert "no restore tool" in restored
    assert "no permission-delete tool" in revoked
    assert "no permission-delete tool" in removed
    drive_call.assert_not_called()
    extra_call.assert_not_called()


def test_export_downloads_and_decodes_mcp_content():
    metadata = {
        "id": "f1",
        "title": "Report",
        "mimeType": "application/vnd.google-apps.document",
    }
    downloaded = {"content": "aGVsbG8=", "mimeType": "text/plain", "title": "Report"}
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "Report.txt"
        with (
            mock.patch(
                "workspace_operator.handlers.files.mcp_call",
                side_effect=[metadata, downloaded],
            ) as call,
            no_rest("files"),
        ):
            result = drive_export_handler(
                mcp_config(download_roots=[directory]),
                LOGGER,
                "f1",
                "txt",
                save_to=str(target),
            )

        assert target.read_bytes() == b"hello"
        assert "Exported 'Report'" in result
    assert call.call_args_list[0].args[2] == "get_file_metadata"
    assert call.call_args_list[1].args[2] == "download_file_content"


def test_export_refuses_to_write_outside_download_roots():
    metadata = {
        "id": "f1",
        "title": "Report",
        "mimeType": "application/vnd.google-apps.document",
    }
    downloaded = {"content": "aGVsbG8=", "mimeType": "text/plain", "title": "Report"}
    with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as other:
        target = Path(other) / "Report.txt"
        with (
            mock.patch(
                "workspace_operator.handlers.files.mcp_call",
                side_effect=[metadata, downloaded],
            ),
            no_rest("files"),
        ):
            result = drive_export_handler(
                mcp_config(download_roots=[directory]),
                LOGGER,
                "f1",
                "txt",
                save_to=str(target),
                overwrite=True,
            )
        assert "download_roots" in result
        assert not target.exists()
