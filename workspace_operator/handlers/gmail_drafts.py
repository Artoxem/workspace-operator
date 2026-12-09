"""Gmail drafts: list and delete."""

import logging

from ..config import Config
from ..google_clients import api_client, mcp_call
from ..text import clean_text
from .gmail import _create_message, _mcp_email_addresses, _mcp_recipients


def _gmail(config: Config):
    return api_client(config, "gmail", "v1")


def _headers(message: dict) -> dict:
    payload = message.get("payload") or {}
    return {header.get("name", "").lower(): header.get("value", "") for header in payload.get("headers", [])}


def list_drafts_handler(config: Config, logger: logging.Logger, limit: int = 10) -> str:
    try:
        if config.google_backend == "mcp":
            page_size = max(1, min(limit, 50))
            drafts: list[dict] = []
            page_token = None
            seen_tokens = set()
            for _ in range(5):
                arguments = {"pageSize": page_size, "view": "DRAFT_VIEW_FULL"}
                if page_token:
                    arguments["pageToken"] = page_token
                result = mcp_call(
                    config,
                    "gmail",
                    "list_drafts",
                    arguments,
                    logger=logger,
                )
                page = result.get("drafts") or []
                drafts.extend(page)
                page_token = result.get("nextPageToken")
                if not page_token or len(drafts) >= limit or page_token in seen_tokens:
                    break
                seen_tokens.add(page_token)
            drafts = drafts[:limit]
            if not drafts:
                return "No drafts."
            lines = [f"Drafts ({len(drafts)}):"]
            for draft in drafts:
                recipients = _mcp_recipients(draft.get("toRecipients")) or "—"
                subject = clean_text(draft.get("subject", "—"))
                lines.append(f"- {draft.get('id')} · to: {recipients} · subject: {subject}")
            return "\n".join(lines)

        service = _gmail(config)
        result = service.users().drafts().list(userId="me", maxResults=max(1, min(limit, 50))).execute()
        drafts = result.get("drafts", [])
        if not drafts:
            return "No drafts."

        lines = [f"Drafts ({len(drafts)}):"]
        for draft in drafts:
            message_id = (draft.get("message") or {}).get("id")
            if not message_id:
                lines.append(f"- {draft.get('id')} (empty draft)")
                continue
            message = (
                service.users()
                .messages()
                .get(
                    userId="me",
                    id=message_id,
                    format="metadata",
                    metadataHeaders=["To", "Subject"],
                )
                .execute()
            )
            headers = _headers(message)
            lines.append(
                f"- {draft.get('id')} · to: {headers.get('to', '—')} · "
                f"subject: {clean_text(headers.get('subject', '—'))}"
            )
        return "\n".join(lines)
    except Exception as e:
        return f"Error listing drafts: {str(e)}"


def delete_draft_handler(config: Config, logger: logging.Logger, draft_id: str, confirm: bool = False) -> str:
    try:
        if not draft_id:
            return "Error: draft_id is required."
        if config.google_backend == "mcp":
            return (
                "Error deleting draft: Google Gmail MCP does not provide delete_draft. "
                "Delete it in Gmail or use google_backend=rest only for an eligible "
                "internal legacy deployment."
            )
        if not confirm:
            return (
                "CONFIRMATION REQUIRED\n\n"
                f"Delete draft {draft_id}. The message is discarded, not sent.\n"
                "Call again with confirm=true to proceed."
            )
        _gmail(config).users().drafts().delete(userId="me", id=draft_id).execute()
        logger.info("Draft deleted: %s", draft_id)
        return f"Draft {draft_id} deleted."
    except Exception as e:
        return f"Error deleting draft: {str(e)}"


def update_draft_handler(
    config: Config,
    logger: logging.Logger,
    draft_id: str,
    to: str,
    subject: str,
    body_text: str,
) -> str:
    """Replace the content of an existing draft."""
    try:
        if not draft_id:
            return "Error: draft_id is required."
        if not to or not subject:
            return "Error: to and subject are required."
        if config.google_backend == "mcp":
            if not body_text:
                return (
                    "Error updating draft: Google Gmail MCP preserves the existing body "
                    "when body is empty; clearing a draft body requires the internal "
                    "legacy backend or Gmail's editor."
                )
            updated = mcp_call(
                config,
                "gmail",
                "update_draft",
                {
                    "draftId": draft_id,
                    "to": _mcp_email_addresses(to),
                    "subject": subject,
                    "body": body_text,
                },
                logger=logger,
            )
            logger.info("Draft updated: %s", draft_id)
            return f"Draft {updated.get('id')} updated.\nTo: {to}\nSubject: {subject}"

        message = _create_message(to, subject, body_text)
        updated = _gmail(config).users().drafts().update(userId="me", id=draft_id, body={"message": message}).execute()
        logger.info("Draft updated: %s", draft_id)
        return f"Draft {updated.get('id')} updated.\nTo: {to}\nSubject: {subject}"
    except Exception as e:
        return f"Error updating draft: {str(e)}"
