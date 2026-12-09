"""Drive extras: metadata, rename, trash/restore and permission removal."""

import logging

from ..config import Config
from ..google_clients import api_client, mcp_call
from ..text import clean_text, format_timestamp

FILE_FIELDS = (
    "id,name,mimeType,size,createdTime,modifiedTime,parents,webViewLink,trashed,shared,owners(displayName,emailAddress)"
)


def _drive(config: Config):
    return api_client(config, "drive", "v3")


def _format_mcp_metadata(meta: dict) -> str:
    size = meta.get("fileSize")
    try:
        size_text = f"Size: {int(size):,} bytes" if size else "Size: — (Google-native file)"
    except (TypeError, ValueError):
        size_text = "Size: —"
    owner = clean_text(meta.get("owner"), single_line=True) or "—"
    parent = clean_text(meta.get("parentId"), single_line=True) or "—"
    return "\n".join(
        [
            f"Name: {meta.get('title') or meta.get('name') or '—'}",
            f"ID: {meta.get('id')}",
            f"Type: {meta.get('mimeType')}",
            size_text,
            f"Created: {format_timestamp(meta.get('createdTime'))}",
            f"Modified: {format_timestamp(meta.get('modifiedTime'))}",
            f"Owner: {owner}",
            f"Parents: {parent}",
            f"Trashed: {meta.get('trashed')}",
            "Shared: — (not returned by Google MCP)",
            f"Link: {meta.get('viewUrl') or meta.get('resourceUri') or '—'}",
        ]
    )


def get_metadata_handler(config: Config, logger: logging.Logger, file_id: str) -> str:
    try:
        if not file_id:
            return "Error: file_id is required."
        if config.google_backend == "mcp":
            meta = mcp_call(
                config,
                "drive",
                "get_file_metadata",
                {"fileId": file_id, "excludeContentSnippets": True},
                logger=logger,
            )
            return _format_mcp_metadata(meta)

        meta = _drive(config).files().get(fileId=file_id, fields=FILE_FIELDS).execute()

        owners = ", ".join(
            f"{owner.get('displayName') or '?'} <{owner.get('emailAddress') or '?'}>"
            for owner in meta.get("owners", [])
        )
        size = meta.get("size")
        lines = [
            f"Name: {meta.get('name')}",
            f"ID: {meta.get('id')}",
            f"Type: {meta.get('mimeType')}",
            f"Size: {int(size):,} bytes" if size else "Size: — (Google-native file)",
            f"Created: {format_timestamp(meta.get('createdTime'))}",
            f"Modified: {format_timestamp(meta.get('modifiedTime'))}",
            f"Owner: {owners or '—'}",
            f"Parents: {', '.join(meta.get('parents', [])) or '—'}",
            f"Trashed: {meta.get('trashed')}",
            f"Shared: {meta.get('shared')}",
            f"Link: {meta.get('webViewLink')}",
        ]
        return "\n".join(lines)
    except Exception as e:
        return f"Error reading file metadata: {str(e)}"


def rename_file_handler(config: Config, logger: logging.Logger, file_id: str, name: str) -> str:
    try:
        if not file_id or not name:
            return "Error: file_id and name are required."
        if config.google_backend == "mcp":
            updated = mcp_call(
                config,
                "drive",
                "update_file",
                {"fileId": file_id, "title": name},
                logger=logger,
            )
            return (
                f"Renamed to '{updated.get('title') or name}' (ID: {updated.get('id')})\n"
                f"URL: {updated.get('viewUrl') or '—'}"
            )
        updated = (
            _drive(config).files().update(fileId=file_id, body={"name": name}, fields="id,name,webViewLink").execute()
        )
        return f"Renamed to '{updated.get('name')}' (ID: {updated.get('id')})\nURL: {updated.get('webViewLink')}"
    except Exception as e:
        return f"Error renaming file: {str(e)}"


def delete_file_handler(
    config: Config,
    logger: logging.Logger,
    file_id: str,
    confirm: bool = False,
) -> str:
    """Move a file to the trash. Permanent deletion is not exposed on purpose."""
    try:
        if not file_id:
            return "Error: file_id is required."
        if config.google_backend == "mcp":
            meta = mcp_call(
                config,
                "drive",
                "get_file_metadata",
                {"fileId": file_id, "excludeContentSnippets": True},
                logger=logger,
            )
            name = meta.get("title") or meta.get("name") or file_id
            if not confirm:
                return (
                    "CONFIRMATION REQUIRED\n\n"
                    f"Move to trash: {name} ({meta.get('mimeType')})\n"
                    f"ID: {file_id}\n\n"
                    "The file stays recoverable for 30 days.\n"
                    "Call again with confirm=true to proceed."
                )
            mcp_call(config, "drive", "trash_file", {"fileId": file_id}, logger=logger)
            logger.info("Trashed file %s (%s)", name, file_id)
            return (
                f"Moved to trash: {name}\n"
                "Google Drive MCP has no restore tool; use the Drive trash UI "
                "if the file must be restored."
            )

        drive = _drive(config)
        meta = drive.files().get(fileId=file_id, fields="id,name,mimeType").execute()

        if not confirm:
            return (
                "CONFIRMATION REQUIRED\n\n"
                f"Move to trash: {meta.get('name')} ({meta.get('mimeType')})\n"
                f"ID: {file_id}\n\n"
                "The file stays recoverable for 30 days.\n"
                "Call again with confirm=true to proceed."
            )

        drive.files().update(fileId=file_id, body={"trashed": True}).execute()
        logger.info("Trashed file %s (%s)", meta.get("name"), file_id)
        return (
            f"Moved to trash: {meta.get('name')}\n"
            "Restore with drive_write(action='restore') while it is still in the Trash."
        )
    except Exception as e:
        return f"Error deleting file: {str(e)}"


def restore_file_handler(config: Config, logger: logging.Logger, file_id: str) -> str:
    try:
        if not file_id:
            return "Error: file_id is required."
        if config.google_backend == "mcp":
            return (
                "Error: Google Drive MCP provides no restore tool. "
                "Restore the file in Google Drive, or use google_backend=rest "
                "only for an eligible internal legacy deployment."
            )
        updated = (
            _drive(config)
            .files()
            .update(fileId=file_id, body={"trashed": False}, fields="id,name,webViewLink")
            .execute()
        )
        return f"Restored: {updated.get('name')} (ID: {updated.get('id')})\nURL: {updated.get('webViewLink')}"
    except Exception as e:
        return f"Error restoring file: {str(e)}"


def remove_permission_handler(
    config: Config,
    logger: logging.Logger,
    file_id: str,
    permission_id: str,
    confirm: bool = False,
) -> str:
    try:
        if not file_id or not permission_id:
            return "Error: file_id and permission_id are required."
        if config.google_backend == "mcp":
            return (
                "Error: Google Drive MCP provides no permission-delete tool. "
                "Remove the permission in Google Drive, or use google_backend=rest "
                "only for an eligible internal legacy deployment."
            )
        drive = _drive(config)
        meta = drive.files().get(fileId=file_id, fields="id,name").execute()

        if not confirm:
            return (
                "CONFIRMATION REQUIRED\n\n"
                f"Remove permission {permission_id} from: {meta.get('name')}\n"
                "The person or group will lose access immediately.\n"
                "Call again with confirm=true to proceed."
            )

        drive.permissions().delete(fileId=file_id, permissionId=permission_id).execute()
        logger.info("Removed permission %s from %s", permission_id, file_id)
        return f"Permission {permission_id} removed from '{meta.get('name')}'."
    except Exception as e:
        return f"Error removing permission: {str(e)}"
