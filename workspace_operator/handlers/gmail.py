import base64
import logging
import mimetypes
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import getaddresses
from pathlib import Path
from typing import List, Optional

from ..config import Config
from ..google_clients import api_client, mcp_call
from ..local_io import check_local_read
from ..security import validate_email
from ..text import clean_text, html_to_text, parse_email_date, shorten_links

BODY_LIMIT = 2500


def _header_map(payload: dict) -> dict:
    return {header["name"]: header["value"] for header in payload.get("headers", [])}


def _find_part_data(payload: dict, mime_type: str) -> str | None:
    """Depth-first search for the first non-empty body part of ``mime_type``."""
    if payload.get("mimeType") == mime_type and payload.get("body", {}).get("data"):
        return payload["body"]["data"]
    for part in payload.get("parts") or []:
        found = _find_part_data(part, mime_type)
        if found:
            return found
    return None


def _decode_part(data: str) -> str:
    try:
        return base64.urlsafe_b64decode(data.encode("ascii")).decode("utf-8", "replace")
    except (ValueError, UnicodeDecodeError):
        return ""


def _message_body(payload: dict) -> str:
    """Return readable text: text/plain if present, else text/html stripped."""
    plain = _find_part_data(payload, "text/plain")
    text = clean_text(_decode_part(plain)) if plain else ""
    if not text:
        markup = _find_part_data(payload, "text/html")
        text = html_to_text(_decode_part(markup)) if markup else ""

    text = shorten_links(text)
    if len(text) > BODY_LIMIT:
        return text[:BODY_LIMIT].rstrip() + f"\n… (truncated, {len(text):,} characters total)"
    return text


def _attachment_names(payload: dict) -> list[str]:
    names: list[str] = []

    def walk(part: dict) -> None:
        filename = part.get("filename")
        body = part.get("body", {})
        if filename and (body.get("attachmentId") or body.get("size")):
            names.append(clean_text(filename))
        for child in part.get("parts") or []:
            walk(child)

    walk(payload)
    return names


def _mcp_email_addresses(value: str) -> List[str]:
    """Parse one or more RFC 5322 addresses into MCP's plain-address list."""
    addresses = [address for _, address in getaddresses([value]) if address]
    if not addresses:
        raise ValueError("at least one recipient email address is required")
    for address in addresses:
        if not validate_email(address):
            raise ValueError(f"Invalid email format: {address}")
    return addresses


def _create_message(to: str, subject: str, message_text: str) -> dict:
    message = MIMEText(message_text)
    message["to"] = to
    message["from"] = "me"
    message["subject"] = subject
    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    return {"raw": raw_message}


def send_email_handler(
    config: Config,
    logger: logging.Logger,
    to: str,
    subject: str,
    body_text: str,
    draft_mode: bool = True,
) -> str:
    """Send email with draft mode by default for safety."""
    try:
        if not validate_email(to):
            return f"Error: Invalid email format: {to}"

        if config.google_backend == "mcp":
            recipients = _mcp_email_addresses(to)
            if draft_mode:
                created_draft = mcp_call(
                    config,
                    "gmail",
                    "create_draft",
                    {"to": recipients, "subject": subject, "body": body_text},
                    logger=logger,
                )
                draft_id = created_draft["id"]
                logger.info("Email draft created: %s to %s", draft_id, to)
                return (
                    f"📝 EMAIL DRAFT CREATED (ID: {draft_id})\n\n"
                    f"To: {to}\n"
                    f"Subject: {subject}\n"
                    f"Body: {body_text[:100]}{'...' if len(body_text) > 100 else ''}\n\n"
                    "⚠️ Email saved as DRAFT, not sent yet.\n\n"
                    "To send: send_email(..., draft_mode=False)\n"
                    f"Or send draft: send_draft(draft_id='{draft_id}')"
                )
            sent_message = mcp_call(
                config,
                "gmail",
                "send_message",
                {"to": recipients, "subject": subject, "body": body_text},
                logger=logger,
            )
            logger.info("Email sent: %s to %s", sent_message["id"], to)
            return f"✅ Email sent. Message Id: {sent_message['id']}"

        service = api_client(config, "gmail", "v1")
        message = _create_message(to, subject, body_text)

        # Safe by default: create draft unless explicitly disabled
        if draft_mode:
            draft = {"message": message}
            created_draft = service.users().drafts().create(userId="me", body=draft).execute()
            draft_id = created_draft["id"]

            logger.info("Email draft created: %s to %s", draft_id, to)
            return (
                f"📝 EMAIL DRAFT CREATED (ID: {draft_id})\n\n"
                f"To: {to}\n"
                f"Subject: {subject}\n"
                f"Body: {body_text[:100]}{'...' if len(body_text) > 100 else ''}\n\n"
                "⚠️ Email saved as DRAFT, not sent yet.\n\n"
                "To send: send_email(..., draft_mode=False)\n"
                f"Or send draft: send_draft(draft_id='{draft_id}')"
            )

        sent_message = service.users().messages().send(userId="me", body=message).execute()
        logger.info("Email sent: %s to %s", sent_message["id"], to)
        return f"✅ Email sent. Message Id: {sent_message['id']}"

    except Exception as e:
        logger.error("Error sending email to %s: %s", to, str(e))
        return f"Error sending email: {str(e)}"


def send_draft_handler(config: Config, logger: logging.Logger, draft_id: str) -> str:
    """Send an existing draft."""
    try:
        if config.google_backend == "mcp":
            sent_message = mcp_call(
                config,
                "gmail",
                "send_message",
                {"draftId": draft_id},
                logger=logger,
            )
            logger.info("Draft sent: %s", draft_id)
            return f"✅ Draft sent successfully. Message Id: {sent_message['id']}"

        service = api_client(config, "gmail", "v1")

        sent_message = service.users().drafts().send(userId="me", body={"id": draft_id}).execute()

        logger.info("Draft sent: %s", draft_id)
        return f"✅ Draft sent successfully. Message Id: {sent_message['id']}"

    except Exception as e:
        logger.error("Error sending draft %s: %s", draft_id, str(e))
        return f"Error sending draft: {str(e)}"


def _mcp_authenticated_email(config: Config, logger: logging.Logger) -> str:
    """Read the account address from a message the account already sent."""
    result = mcp_call(
        config,
        "gmail",
        "search_threads",
        {"query": "in:sent", "pageSize": 1},
        logger=logger,
    )
    for thread in result.get("threads") or []:
        for message in thread.get("messages") or []:
            sender = clean_text(message.get("sender"), single_line=True)
            if sender:
                addresses = _mcp_email_addresses(sender)
                if addresses:
                    return addresses[0]
    return ""


def get_gmail_profile_handler(config: Config, logger: logging.Logger) -> str:
    """Get the authenticated Gmail address (profile)."""
    try:
        if config.google_backend == "mcp":
            email_address = _mcp_authenticated_email(config, logger)
            if not email_address:
                return (
                    "Error: Gmail MCP could not determine the authenticated address "
                    "because the account has no sent messages yet."
                )
            logger.info("Gmail profile accessed: %s", email_address)
            return f"✅ Authenticated Gmail address: {email_address}"

        service = api_client(config, "gmail", "v1")
        profile = service.users().getProfile(userId="me").execute()
        email_address = profile.get("emailAddress", "Unknown")
        logger.info("Gmail profile accessed: %s", email_address)
        return f"✅ Authenticated Gmail address: {email_address}"
    except Exception as e:
        logger.error("Error getting Gmail profile: %s", str(e))
        return f"Error getting Gmail profile: {str(e)}"


def create_draft_handler(config: Config, logger: logging.Logger, to: str, subject: str, body_text: str) -> str:
    try:
        if config.google_backend == "mcp":
            created_draft = mcp_call(
                config,
                "gmail",
                "create_draft",
                {
                    "to": _mcp_email_addresses(to),
                    "subject": subject,
                    "body": body_text,
                },
                logger=logger,
            )
            return f"Draft created. Draft Id: {created_draft['id']}"

        service = api_client(config, "gmail", "v1")

        message = _create_message(to, subject, body_text)
        draft = {"message": message}
        created_draft = service.users().drafts().create(userId="me", body=draft).execute()

        return f"Draft created. Draft Id: {created_draft['id']}"
    except Exception as e:
        return f"Error creating draft: {str(e)}"


def _mcp_search_messages(config: Config, logger: logging.Logger, query: str, limit: int) -> List[dict]:
    result = mcp_call(
        config,
        "gmail",
        "search_threads",
        {"query": query or "", "pageSize": max(1, min(limit, 50))},
        logger=logger,
    )
    messages: List[dict] = []
    for thread in result.get("threads") or []:
        for message in thread.get("messages") or []:
            messages.append(message)
            if len(messages) >= limit:
                return messages
    return messages


def list_emails_handler(
    config: Config, logger: logging.Logger, max_results: int = 10, query: Optional[str] = None
) -> str:
    try:
        if config.google_backend == "mcp":
            messages = _mcp_search_messages(config, logger, query or "", max_results)
            if not messages:
                return "No messages found."
            output = f"Messages ({len(messages)}):\n"
            for index, message in enumerate(messages, start=1):
                date_text = parse_email_date(message.get("date"))
                prefix = f"{date_text} | " if date_text and date_text != "unknown date" else ""
                output += (
                    f"{index}. {prefix}"
                    f"{clean_text(message.get('sender'), single_line=True)} | "
                    f"{clean_text(message.get('subject'), single_line=True) or '(no subject)'}\n"
                    f"   ID: {message.get('id')}"
                    + (f" | {clean_text(message.get('snippet', ''), limit=120)}" if message.get("snippet") else "")
                    + "\n"
                )
            return output

        service = api_client(config, "gmail", "v1")

        q = query if query else ""
        results = service.users().messages().list(userId="me", maxResults=max_results, q=q).execute()
        messages = results.get("messages", [])

        if not messages:
            return "No messages found."

        output = f"Messages ({len(messages)}):\n"
        for index, msg in enumerate(messages, start=1):
            full = (
                service.users()
                .messages()
                .get(
                    userId="me",
                    id=msg["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                )
                .execute()
            )
            headers = _header_map(full.get("payload", {}))
            snippet = clean_text(full.get("snippet", ""), limit=120)
            output += (
                f"{index}. {parse_email_date(headers.get('Date'))} | "
                f"{clean_text(headers.get('From'), single_line=True)} | "
                f"{clean_text(headers.get('Subject'), single_line=True) or '(no subject)'}\n"
                f"   ID: {msg['id']}" + (f" | {snippet}" if snippet else "") + "\n"
            )

        return output
    except Exception as e:
        return f"Error listing emails: {str(e)}"


def _mcp_recipients(value: object) -> str:
    if isinstance(value, list):
        names = []
        for item in value:
            if isinstance(item, dict):
                names.append(str(item.get("email") or item.get("address") or item.get("name") or ""))
            else:
                names.append(str(item))
        return ", ".join(name for name in names if name)
    return clean_text(value, single_line=True)


def _mcp_attachment_names(message: dict) -> List[str]:
    names: List[str] = []
    for item in message.get("attachments") or []:
        if isinstance(item, dict):
            name = item.get("filename") or item.get("name")
        else:
            name = str(item)
        if name:
            names.append(clean_text(name, single_line=True))
    return names


def _format_mcp_message(message: dict) -> str:
    labels = [str(label) for label in message.get("labelIds") or [] if str(label) != "UNREAD"]
    unread = "UNREAD" in (message.get("labelIds") or [])
    body = shorten_links(clean_text(message.get("plaintextBody", "")))
    if len(body) > BODY_LIMIT:
        body = body[:BODY_LIMIT].rstrip() + f"\n… (truncated, {len(body):,} characters total)"
    lines = [
        f"From: {clean_text(message.get('sender'), single_line=True)}",
        f"To: {_mcp_recipients(message.get('toRecipients'))}",
        f"Date: {parse_email_date(message.get('date'))}",
        f"Subject: {clean_text(message.get('subject'), single_line=True) or '(no subject)'}",
        f"Status: {'unread' if unread else 'read'}" + (f" | labels: {', '.join(labels)}" if labels else ""),
        f"Attachments: {', '.join(_mcp_attachment_names(message)) or 'none'}",
        "",
        body or "(no readable text body)",
    ]
    return "\n".join(lines)


def read_email_handler(config: Config, logger: logging.Logger, message_id: str) -> str:
    try:
        if config.google_backend == "mcp":
            message = mcp_call(
                config,
                "gmail",
                "get_message",
                {"messageId": message_id, "messageFormat": "PLAIN_TEXT"},
                logger=logger,
            )
            return _format_mcp_message(message)

        service = api_client(config, "gmail", "v1")

        message = service.users().messages().get(userId="me", id=message_id, format="full").execute()

        payload = message.get("payload", {})
        headers = _header_map(payload)
        labels = [label for label in message.get("labelIds", []) if label != "UNREAD"]
        unread = "UNREAD" in message.get("labelIds", [])
        attachments = _attachment_names(payload)
        body = _message_body(payload)

        lines = [
            f"From: {clean_text(headers.get('From'), single_line=True)}",
            f"To: {clean_text(headers.get('To'), single_line=True)}",
            f"Date: {clean_text(headers.get('Date'), single_line=True)}",
            f"Subject: {clean_text(headers.get('Subject'), single_line=True) or '(no subject)'}",
            f"Status: {'unread' if unread else 'read'}" + (f" | labels: {', '.join(labels)}" if labels else ""),
            f"Attachments: {', '.join(attachments) if attachments else 'none'}",
            "",
            body or "(no readable text body)",
        ]

        return "\n".join(lines)
    except Exception as e:
        return f"Error reading email: {str(e)}"


def delete_email_handler(config: Config, logger: logging.Logger, message_id: str, confirm: bool = False) -> str:
    """Move one email to Trash with confirmation (recoverable 30 days)."""
    try:
        if config.google_backend == "mcp":
            if not confirm:
                logger.warning("Delete email attempted without confirm: %s", message_id)
                return (
                    "⚠️ CONFIRMATION REQUIRED\n\n"
                    f"This will move email {message_id} to Trash (recoverable for 30 days).\n"
                    "Google may also ask for confirmation in the browser.\n\n"
                    "⚠️ To proceed, call this tool again with confirm=True"
                )
            mcp_call(
                config,
                "gmail",
                "trash_message",
                {"messageId": message_id},
                logger=logger,
            )
            logger.info("Email moved to trash: %s", message_id)
            return f"✅ Email {message_id} moved to Trash. Recoverable in Gmail for 30 days."

        service = api_client(config, "gmail", "v1")

        # Provide a preview before destructive action
        try:
            msg = service.users().messages().get(userId="me", id=message_id, format="minimal").execute()
            snippet = clean_text(msg.get("snippet", "No preview available"), limit=120)
        except Exception:
            snippet = "Unable to load preview"

        if not confirm:
            logger.warning("Delete email attempted without confirm: %s", message_id)
            return (
                "⚠️ CONFIRMATION REQUIRED\n\n"
                f"This will move email {message_id} to Trash (recoverable for 30 days).\n\n"
                f"Email preview:\n{snippet}\n\n"
                "⚠️ To proceed, call this tool again with confirm=True"
            )

        service.users().messages().trash(userId="me", id=message_id).execute()
        logger.info("Email moved to trash: %s", message_id)
        return f"✅ Email {message_id} moved to Trash. Recoverable in Gmail for 30 days."

    except Exception as e:
        logger.error("Error moving email to trash %s: %s", message_id, str(e))
        return f"Error moving email to trash: {str(e)}"


def gmail_search_and_summarize_handler(
    config: Config, logger: logging.Logger, query: str, max_results: int = 50
) -> str:
    """Search Gmail and return a brief summary."""
    try:
        if not query:
            return "Error: Query is required."

        if config.google_backend == "mcp":
            messages = _mcp_search_messages(config, logger, query, max_results)
            if not messages:
                return "No messages found."
            summary_lines = []
            for message in messages[:20]:
                date_text = parse_email_date(message.get("date"))
                prefix = f"{date_text} | " if date_text and date_text != "unknown date" else ""
                summary_lines.append(
                    f"- {prefix}{clean_text(message.get('sender'))} | {clean_text(message.get('subject'))}"
                )
            logger.info("Gmail search: query='%s' results=%s", query, len(messages))
            return f"Found {len(messages)} message(s) for query: {query}\nTop results:\n" + "\n".join(summary_lines)

        service = api_client(config, "gmail", "v1")
        results = service.users().messages().list(userId="me", maxResults=min(max_results, 100), q=query).execute()
        messages = results.get("messages", [])

        if not messages:
            return "No messages found."

        summary_lines = []
        for msg in messages[: min(len(messages), 20)]:
            full = (
                service.users()
                .messages()
                .get(
                    userId="me",
                    id=msg["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                )
                .execute()
            )
            headers = {h["name"]: h["value"] for h in full.get("payload", {}).get("headers", [])}
            summary_lines.append(
                f"- {parse_email_date(headers.get('Date'))} | "
                f"{clean_text(headers.get('From'))} | "
                f"{clean_text(headers.get('Subject'))}"
            )

        logger.info("Gmail search: query='%s' results=%s", query, len(messages))
        output = f"Found {len(messages)} message(s) for query: {query}\n"
        output += "Top results:\n" + "\n".join(summary_lines)
        return output
    except Exception as e:
        logger.error("Error searching Gmail: %s", str(e))
        return f"Error searching Gmail: {str(e)}"


def gmail_archive_handler(config: Config, logger: logging.Logger, message_id: str, confirm: bool = False) -> str:
    """Archive a Gmail message (remove INBOX label)."""
    try:
        if not confirm:
            return (
                "⚠️ CONFIRMATION REQUIRED\n\n"
                f"This will archive message {message_id} (remove from INBOX).\n"
                "To proceed, call again with confirm=True."
            )

        if config.google_backend == "mcp":
            mcp_call(
                config,
                "gmail",
                "update_message_labels",
                {"messageId": message_id, "removeLabelIds": ["INBOX"]},
                logger=logger,
            )
            logger.info("Gmail archived: %s", message_id)
            return f"✅ Message archived: {message_id}"

        service = api_client(config, "gmail", "v1")

        service.users().messages().modify(userId="me", id=message_id, body={"removeLabelIds": ["INBOX"]}).execute()

        logger.info("Gmail archived: %s", message_id)
        return f"✅ Message archived: {message_id}"
    except Exception as e:
        logger.error("Error archiving message: %s", str(e))
        return f"Error archiving message: {str(e)}"


def _get_or_create_label_id_mcp(
    config: Config,
    logger: logging.Logger,
    label_name: str,
    create_if_missing: bool = True,
):
    labels = mcp_call(config, "gmail", "list_labels", {}, logger=logger).get("labels", [])
    for label in labels:
        if label.get("name") == label_name:
            return label.get("labelId")
    if not create_if_missing:
        return None
    created = mcp_call(
        config,
        "gmail",
        "create_label",
        {"displayName": label_name},
        logger=logger,
    )
    return created.get("labelId")


def _get_or_create_label_id(service, label_name: str, create_if_missing: bool = True):
    labels = service.users().labels().list(userId="me").execute().get("labels", [])
    for lbl in labels:
        if lbl.get("name") == label_name:
            return lbl.get("id")
    if not create_if_missing:
        return None
    created = (
        service.users()
        .labels()
        .create(
            userId="me",
            body={
                "name": label_name,
                "labelListVisibility": "labelShow",
                "messageListVisibility": "show",
            },
        )
        .execute()
    )
    return created.get("id")


def gmail_label_apply_handler(
    config: Config,
    logger: logging.Logger,
    message_ids: List[str],
    label_name: str,
    dry_run: bool = True,
    create_if_missing: bool = True,
) -> str:
    """Apply a label to messages with dry-run preview."""
    try:
        if not message_ids:
            return "Error: message_ids is required."
        if not label_name:
            return "Error: label_name is required."

        if config.google_backend == "mcp":
            label_id = _get_or_create_label_id_mcp(
                config, logger, label_name, create_if_missing and not dry_run
            )
            if not label_id:
                return f"Error: Label not found: {label_name}"

            if dry_run:
                preview_ids = message_ids[:10]
                logger.info("Gmail label dry-run: %s count=%s", label_name, len(message_ids))
                return (
                    f"🔍 DRY RUN: Would apply label '{label_name}' to "
                    f"{len(message_ids)} message(s).\n"
                    f"Sample IDs: {', '.join(preview_ids)}\n"
                    "To apply, call again with dry_run=False."
                )

            applied = 0
            for mid in message_ids:
                try:
                    mcp_call(
                        config,
                        "gmail",
                        "label_message",
                        {"messageId": str(mid), "labelIds": [label_id]},
                        logger=logger,
                    )
                except Exception as exc:
                    return (
                        f"Error: applied label '{label_name}' to {applied} of "
                        f"{len(message_ids)} message(s), then stopped: {exc}"
                    )
                applied += 1
            logger.info("Gmail label applied: %s count=%s", label_name, applied)
            return f"✅ Label '{label_name}' applied to {applied} message(s)."

        service = api_client(config, "gmail", "v1")
        label_id = _get_or_create_label_id(
            service, label_name, create_if_missing and not dry_run
        )
        if not label_id:
            return f"Error: Label not found: {label_name}"

        if dry_run:
            preview_ids = message_ids[:10]
            logger.info("Gmail label dry-run: %s count=%s", label_name, len(message_ids))
            return (
                f"🔍 DRY RUN: Would apply label '{label_name}' to "
                f"{len(message_ids)} message(s).\n"
                f"Sample IDs: {', '.join(preview_ids)}\n"
                "To apply, call again with dry_run=False."
            )

        for mid in message_ids:
            service.users().messages().modify(userId="me", id=mid, body={"addLabelIds": [label_id]}).execute()

        logger.info("Gmail label applied: %s count=%s", label_name, len(message_ids))
        return f"✅ Label '{label_name}' applied to {len(message_ids)} message(s)."
    except Exception as e:
        logger.error("Error applying label: %s", str(e))
        return f"Error applying label: {str(e)}"


def _create_message_with_attachments(
    to: str, subject: str, body_text: str, attachments: List[str], config: Optional[Config] = None
) -> dict:
    message = MIMEMultipart()
    message["to"] = to
    message["subject"] = subject
    message.attach(MIMEText(body_text, "plain", "utf-8"))

    total = 0
    for item in attachments:
        path = Path(item).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"attachment not found: {item}")
        guard = check_local_read(path, config, roots_attr="upload_roots", verb="attached")
        if guard:
            raise ValueError(guard)
        total += path.stat().st_size
        if total > 20 * 1024 * 1024:
            raise ValueError("attachments exceed the 20 MB limit")
        part = MIMEBase("application", "octet-stream")
        part.set_payload(path.read_bytes())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f'attachment; filename="{path.name}"')
        message.attach(part)

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    return {"raw": raw}


def _mcp_attachment_payload(
    attachments: List[str], config: Optional[Config] = None
) -> List[dict]:
    payloads = []
    total = 0
    for item in attachments:
        path = Path(item).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"attachment not found: {item}")
        guard = check_local_read(path, config, roots_attr="upload_roots", verb="attached")
        if guard:
            raise ValueError(guard)
        size = path.stat().st_size
        total += size
        if total > 20 * 1024 * 1024:
            raise ValueError("attachments exceed the 20 MB limit")
        content = path.read_bytes()
        mime_type, _ = mimetypes.guess_type(path.name)
        payloads.append(
            {
                "filename": path.name,
                "mimeType": mime_type or "application/octet-stream",
                "content": base64.b64encode(content).decode("ascii"),
            }
        )
    return payloads


def send_with_attachments_handler(
    config: Config,
    logger: logging.Logger,
    to: str,
    subject: str,
    body_text: str,
    attachments: List[str],
    draft_mode: bool = True,
) -> str:
    """Send or draft an email with local file attachments (20 MB cap)."""
    try:
        if not validate_email(to):
            return f"Error: Invalid email format: {to}"
        if not attachments:
            return "Error: attachments must list at least one local file."

        if config.google_backend == "mcp":
            recipients = _mcp_email_addresses(to)
            payloads = _mcp_attachment_payload(attachments, config)
            names = ", ".join(Path(item).name for item in attachments)
            if draft_mode:
                draft = mcp_call(
                    config,
                    "gmail",
                    "create_draft",
                    {
                        "to": recipients,
                        "subject": subject,
                        "body": body_text,
                        "attachments": payloads,
                    },
                    logger=logger,
                )
                return (
                    f"EMAIL DRAFT CREATED (ID: {draft['id']})\n\n"
                    f"To: {to}\nSubject: {subject}\nAttachments: {names}\n\n"
                    "Saved as a draft, not sent."
                )
            sent = mcp_call(
                config,
                "gmail",
                "send_message",
                {
                    "to": recipients,
                    "subject": subject,
                    "body": body_text,
                    "attachments": payloads,
                },
                logger=logger,
            )
            logger.info("Email with attachments sent: %s", sent.get("id"))
            return f"Email sent with {len(attachments)} attachment(s). Message Id: {sent.get('id')}"

        message = _create_message_with_attachments(to, subject, body_text, attachments, config)
        service = api_client(config, "gmail", "v1")
        names = ", ".join(Path(item).name for item in attachments)

        if draft_mode:
            draft = service.users().drafts().create(userId="me", body={"message": message}).execute()
            return (
                f"EMAIL DRAFT CREATED (ID: {draft['id']})\n\n"
                f"To: {to}\nSubject: {subject}\nAttachments: {names}\n\n"
                "Saved as a draft, not sent."
            )

        sent = service.users().messages().send(userId="me", body=message).execute()
        logger.info("Email with attachments sent: %s", sent.get("id"))
        return f"Email sent with {len(attachments)} attachment(s). Message Id: {sent.get('id')}"
    except Exception as e:
        return f"Error sending email with attachments: {str(e)}"
