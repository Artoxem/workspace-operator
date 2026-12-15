"""MCP resources: read-only views of Drive, Gmail, Calendar, Sheets and Docs."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import List

import mcp.types as types
from mcp.server.lowlevel.helper_types import ReadResourceContents
from pydantic import AnyUrl

from .config import Config
from .google_clients import api_client
from .handlers import document_to_text
from .text import clean_text, format_timestamp, parse_email_date

RESOURCE_TOOLS = {
    "gdrive://recent": "drive_read",
    "gmail://inbox": "gmail_read",
    "gcalendar://upcoming": "calendar_read",
}

RESOURCE_TEMPLATE_TOOLS = {
    "gdrive://file/{file_id}": "drive_read",
    "gsheets://{spreadsheet_id}/{range}": "sheets_read",
    "gdocs://{document_id}": "read_doc",
}


def _resource_tool(uri: str) -> str:
    if uri in RESOURCE_TOOLS:
        return RESOURCE_TOOLS[uri]
    if uri.startswith("gdrive://file/"):
        return "drive_read"
    if uri.startswith("gsheets://"):
        return "sheets_read"
    if uri.startswith("gdocs://"):
        return "read_doc"
    return ""


def list_resources(allowed_tools: set[str] | None = None) -> List[types.Resource]:
    resources = [
        types.Resource(
            uri="gdrive://recent",
            name="Recent Google Drive Files",
            description="Lists the 20 most recently modified files in Google Drive",
            mime_type="text/plain",
        ),
        types.Resource(
            uri="gmail://inbox",
            name="Gmail Inbox",
            description="Recent unread messages in the Gmail inbox",
            mime_type="text/plain",
        ),
        types.Resource(
            uri="gcalendar://upcoming",
            name="Upcoming Calendar Events",
            description="Upcoming events from the primary Google Calendar (next 7 days)",
            mime_type="text/plain",
        ),
    ]
    if allowed_tools is None:
        return resources
    return [item for item in resources if _resource_tool(str(item.uri)) in allowed_tools]


def list_resource_templates(allowed_tools: set[str] | None = None) -> List[types.ResourceTemplate]:
    templates = [
        types.ResourceTemplate(
            uri_template="gdrive://file/{file_id}",
            name="Google Drive File",
            description="Metadata for a specific Google Drive file (ID required)",
            mime_type="text/plain",
        ),
        types.ResourceTemplate(
            uri_template="gsheets://{spreadsheet_id}/{range}",
            name="Google Sheets Range",
            description=(
                "Data from a specific spreadsheet range, e.g. "
                "gsheets://SPREADSHEET_ID/Sheet1!A1:Z100"
            ),
            mime_type="text/plain",
        ),
        types.ResourceTemplate(
            uri_template="gdocs://{document_id}",
            name="Google Document",
            description="Full text content of a specific Google Doc (ID required)",
            mime_type="text/plain",
        ),
    ]
    if allowed_tools is None:
        return templates
    return [
        item
        for item in templates
        if RESOURCE_TEMPLATE_TOOLS.get(str(item.uri_template), "") in allowed_tools
    ]


async def read_resource(
    config: Config, uri: AnyUrl, *, allowed_tools: set[str] | None = None
) -> Iterable[ReadResourceContents]:

    from .auth import get_creds

    uri_str = str(uri)
    required_tool = _resource_tool(uri_str)
    if allowed_tools is not None and required_tool and required_tool not in allowed_tools:
        raise ValueError(
            f"Resource '{uri_str}' is not available in the active tool profile."
        )

    def _fetch() -> str:
        if uri_str == "gdrive://recent":
            get_creds(config)
            svc = api_client(config, 'drive', 'v3')
            results = svc.files().list(
                orderBy="modifiedTime desc",
                pageSize=20,
                fields="files(id,name,mimeType,modifiedTime,owners)",
            ).execute()
            files = results.get("files", [])
            if not files:
                return "No files found."
            lines = ["Recent Google Drive files (by last modified):\n"]
            for f in files:
                owners = f.get("owners", [{}])
                owner = owners[0].get("emailAddress", "?") if owners else "?"
                lines.append(
                    f"- {f['name']} (ID: {f['id']}) [{f.get('mimeType', '?')}] "
                    f"modified={format_timestamp(f.get('modifiedTime'))} owner={owner}"
                )
            return "\n".join(lines)

        elif uri_str == "gmail://inbox":
            get_creds(config)
            svc = api_client(config, 'gmail', 'v1')
            results = svc.users().messages().list(
                userId="me", maxResults=20, q="is:unread in:inbox"
            ).execute()
            messages = results.get("messages", [])
            if not messages:
                return "No unread messages in inbox."
            lines = [f"Unread inbox messages ({len(messages)}):\n"]
            for msg in messages:
                full = svc.users().messages().get(
                    userId="me",
                    id=msg["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                ).execute()
                hdrs = {
                    h["name"]: h["value"]
                    for h in full.get("payload", {}).get("headers", [])
                }
                lines.append(
                    f"- [{msg['id']}] {parse_email_date(hdrs.get('Date'))} | "
                    f"{clean_text(hdrs.get('From'))} | "
                    f"{clean_text(hdrs.get('Subject')) or '(no subject)'}"
                )
            return "\n".join(lines)

        elif uri_str == "gcalendar://upcoming":
            get_creds(config)
            svc = api_client(config, 'calendar', 'v3')
            now = datetime.now(timezone.utc)
            time_max = (now + timedelta(days=7)).isoformat()
            results = svc.events().list(
                calendarId="primary",
                timeMin=now.isoformat(),
                timeMax=time_max,
                maxResults=25,
                singleEvents=True,
                orderBy="startTime",
            ).execute()
            events = results.get("items", [])
            if not events:
                return "No upcoming events in the next 7 days."
            lines = ["Upcoming calendar events (next 7 days):\n"]
            for ev in events:
                start = ev.get("start", {}).get(
                    "dateTime", ev.get("start", {}).get("date", "?")
                )
                lines.append(
                    f"- {start} | {ev.get('summary', '(no title)')} (ID: {ev.get('id')})"
                )
            return "\n".join(lines)

        elif uri_str.startswith("gdrive://file/"):
            file_id = uri_str.removeprefix("gdrive://file/")
            if not file_id:
                raise ValueError("file_id is required in gdrive://file/{file_id}")
            get_creds(config)
            svc = api_client(config, 'drive', 'v3')
            f = svc.files().get(
                fileId=file_id,
                fields="id,name,mimeType,size,createdTime,modifiedTime,owners,webViewLink,parents",
            ).execute()
            owners = f.get("owners", [{}])
            owner = owners[0].get("emailAddress", "?") if owners else "?"
            size_bytes = int(f.get("size", 0))
            return (
                f"File: {f.get('name')}\n"
                f"ID: {f.get('id')}\n"
                f"Type: {f.get('mimeType')}\n"
                f"Size: {size_bytes:,} bytes\n"
                f"Created: {format_timestamp(f.get('createdTime'))}\n"
                f"Modified: {format_timestamp(f.get('modifiedTime'))}\n"
                f"Owner: {owner}\n"
                f"Link: {f.get('webViewLink', 'N/A')}"
            )

        elif uri_str.startswith("gsheets://"):
            # URI form: gsheets://{spreadsheet_id}/{range}
            remainder = uri_str.removeprefix("gsheets://")
            parts = remainder.split("/", 1)
            spreadsheet_id = parts[0]
            range_name = parts[1] if len(parts) > 1 else "Sheet1"
            if not spreadsheet_id:
                raise ValueError("spreadsheet_id is required in gsheets://{spreadsheet_id}/{range}")
            get_creds(config)
            svc = api_client(config, 'sheets', 'v4')
            result = svc.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id, range=range_name
            ).execute()
            values = result.get("values", [])
            if not values:
                return "No data found."
            rows = [
                "| " + " | ".join(str(c) for c in row) + " |"
                for row in values
            ]
            return f"Sheet data ({range_name}):\n" + "\n".join(rows)

        elif uri_str.startswith("gdocs://"):
            document_id = uri_str.removeprefix("gdocs://")
            if not document_id:
                raise ValueError("document_id is required in gdocs://{document_id}")
            svc = api_client(config, 'docs', 'v1')
            doc = svc.documents().get(documentId=document_id).execute()
            return (
                f"Document: {doc.get('title')}\n\n"
                f"{document_to_text(doc) or '(the document has no readable text)'}"
            )

        else:
            raise ValueError(f"Unknown resource URI scheme: {uri_str}")

    text = await asyncio.to_thread(_fetch)
    return [ReadResourceContents(content=text, mime_type="text/plain")]
