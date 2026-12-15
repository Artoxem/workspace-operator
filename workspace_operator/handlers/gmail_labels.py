"""Gmail labels and bulk message flags."""

import logging
from typing import Any, Dict, List, Optional

from ..config import Config
from ..google_clients import api_client, mcp_call

LABEL_FIELDS = "labels(id,name,type,messageListVisibility,labelListVisibility,messagesTotal)"

LABEL_LIST_VISIBILITY = {
    "labelShow": "LABEL_SHOW",
    "labelShowIfUnread": "LABEL_SHOW_IF_UNREAD",
    "labelHide": "LABEL_HIDE",
}
MESSAGE_LIST_VISIBILITY = {
    "show": "SHOW",
    "hide": "HIDE",
}


def _mcp_visibility(value: str, mapping: dict[str, str], field: str) -> str:
    """Accept the public REST spelling or the native MCP enum."""
    if value in mapping:
        return mapping[value]
    if value in mapping.values():
        return value
    raise ValueError(f"unsupported {field}: {value}")


def _gmail(config: Config):
    return api_client(config, "gmail", "v1")


def list_labels_handler(config: Config, logger: logging.Logger) -> str:
    try:
        if config.google_backend == "mcp":
            result = mcp_call(config, "gmail", "list_labels")
            labels = [
                {
                    "id": item.get("labelId"),
                    "name": item.get("name"),
                    "type": "system" if item.get("labelType") == "SYSTEM" else "user",
                }
                for item in result.get("labels", [])
            ]
        else:
            result = _gmail(config).users().labels().list(userId="me").execute()
            labels = result.get("labels", [])
        if not labels:
            return "No labels found."

        system = [item for item in labels if item.get("type") == "system"]
        user = [item for item in labels if item.get("type") != "system"]
        lines = [f"Labels ({len(labels)}):"]
        if user:
            lines.append("\nUser labels:")
            lines.extend(f"- {item.get('name')} (ID: {item.get('id')})" for item in user)
        if system:
            lines.append("\nSystem labels:")
            lines.extend(f"- {item.get('name')} (ID: {item.get('id')})" for item in system)
        return "\n".join(lines)
    except Exception as e:
        return f"Error listing labels: {str(e)}"


def create_label_handler(
    config: Config,
    logger: logging.Logger,
    name: str,
    label_list_visibility: str = "labelShow",
    message_list_visibility: str = "show",
) -> str:
    try:
        if not name:
            return "Error: name is required."

        if config.google_backend == "mcp":
            created = mcp_call(
                config,
                "gmail",
                "create_label",
                {
                    "displayName": name,
                    "labelListVisibility": _mcp_visibility(
                        label_list_visibility, LABEL_LIST_VISIBILITY, "label_list_visibility"
                    ),
                    "messageListVisibility": _mcp_visibility(
                        message_list_visibility, MESSAGE_LIST_VISIBILITY, "message_list_visibility"
                    ),
                },
                logger=logger,
            )
            logger.info("Created Gmail label %s", name)
            return (
                f"Label created: {created.get('name')} (ID: {created.get('labelId')})\nApply it with gmail_label_apply."
            )

        body = {
            "name": name,
            "labelListVisibility": label_list_visibility,
            "messageListVisibility": message_list_visibility,
        }
        created = _gmail(config).users().labels().create(userId="me", body=body).execute()
        logger.info("Created Gmail label %s", name)
        return f"Label created: {created.get('name')} (ID: {created.get('id')})\nApply it with gmail_label_apply."
    except Exception as e:
        return f"Error creating label: {str(e)}"


def modify_messages_handler(
    config: Config,
    logger: logging.Logger,
    message_ids: List[str],
    add_labels: Optional[List[str]] = None,
    remove_labels: Optional[List[str]] = None,
    dry_run: bool = True,
) -> str:
    """Apply or remove labels (system labels cover read/unread and star)."""
    try:
        if not message_ids:
            return "Error: message_ids is required."
        if not add_labels and not remove_labels:
            return "Error: pass add_labels and/or remove_labels."

        add = [str(item) for item in (add_labels or [])]
        remove = [str(item) for item in (remove_labels or [])]

        if config is not None and config.google_backend == "mcp":
            sensitive = {"TRASH", "SPAM"} & {item.upper() for item in add + remove}
            if sensitive:
                return (
                    "Error: Google Gmail MCP update_message_labels cannot add or remove "
                    f"{', '.join(sorted(sensitive))}. Use delete_email for Trash and the "
                    "Gmail UI or the internal legacy backend for Spam."
                )

        if dry_run:
            return (
                f"DRY RUN — {len(message_ids)} message(s) would change.\n"
                f"add: {', '.join(add) or '—'}\n"
                f"remove: {', '.join(remove) or '—'}\n\n"
                "Call again with dry_run=false to apply."
            )

        if config.google_backend == "mcp":
            updated = 0
            for message_id in message_ids:
                arguments: Dict[str, Any] = {"messageId": str(message_id)}
                if add:
                    arguments["addLabelIds"] = add
                if remove:
                    arguments["removeLabelIds"] = remove
                try:
                    mcp_call(
                        config,
                        "gmail",
                        "update_message_labels",
                        arguments,
                        logger=logger,
                    )
                except Exception as exc:
                    return f"Error: Updated {updated} of {len(message_ids)} message(s), then stopped: {exc}"
                updated += 1
            logger.info(
                "Modified %s messages (add=%s remove=%s)",
                updated,
                len(add),
                len(remove),
            )
            return f"Updated {updated} message(s): added {len(add)} label(s), removed {len(remove)}."

        _gmail(config).users().messages().batchModify(
            userId="me",
            body={
                "ids": [str(item) for item in message_ids],
                "addLabelIds": add,
                "removeLabelIds": remove,
            },
        ).execute()
        logger.info(
            "Modified %s messages (add=%s remove=%s)",
            len(message_ids),
            len(add),
            len(remove),
        )
        return f"Updated {len(message_ids)} message(s): added {len(add)} label(s), removed {len(remove)}."
    except Exception as e:
        return f"Error modifying messages: {str(e)}"
