import logging

from ..config import Config
from ..google_clients import api_client, mcp_call
from ..text import clean_text


def _paragraph_text(paragraph: dict) -> str:
    return "".join(element.get("textRun", {}).get("content", "") for element in paragraph.get("elements", []))


def _table_text(table: dict) -> str:
    """Render a Docs table as markdown-ish rows so cell content is not lost."""
    lines = []
    for row in table.get("tableRows", []):
        cells = []
        for cell in row.get("tableCells", []):
            chunks = []
            for item in cell.get("content", []):
                if "paragraph" in item:
                    chunks.append(_paragraph_text(item["paragraph"]))
                elif "table" in item:
                    chunks.append(_table_text(item["table"]))
            cells.append(clean_text(" ".join(chunks)))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _body_blocks(body: dict) -> list[str]:
    blocks = []
    for item in body.get("content", []):
        if "paragraph" in item:
            blocks.append(_paragraph_text(item["paragraph"]))
        elif "table" in item:
            blocks.append(_table_text(item["table"]))
    return blocks


def iter_tab_bodies(document: dict):
    """Yield (tab_id, body) for the body and every nested tab."""
    tabs = document.get("tabs") or []

    def walk(items):
        for tab in items:
            body = (tab.get("documentTab") or {}).get("body") or {}
            tab_id = (tab.get("tabProperties") or {}).get("tabId")
            yield tab_id, body
            yield from walk(tab.get("childTabs") or [])

    if tabs:
        yield from walk(tabs)
    else:
        yield None, document.get("body") or {}


def primary_body(document: dict) -> dict:
    """First tab body, or the legacy top-level body."""
    return next(iter_tab_bodies(document))[1]


def document_to_text(document: dict) -> str:
    """Flatten a Google Docs document, including newer tabs and tables."""
    blocks = []
    for _, body in iter_tab_bodies(document):
        blocks.extend(_body_blocks(body))
    return clean_text("\n".join(blocks))


def api_replies(result: dict) -> list[dict]:
    """Flatten Google MCP's api_replies envelope into plain API replies."""
    flattened: list[dict] = []
    for reply in result.get("replies") or []:
        nested = reply.get("api_replies") if isinstance(reply, dict) else None
        if isinstance(nested, list):
            flattened.extend(item for item in nested if isinstance(item, dict))
        elif isinstance(reply, dict):
            flattened.append(reply)
    return flattened


def get_document(config: Config, logger: logging.Logger, document_id: str) -> dict:
    """Read a document through the selected backend."""
    if config.google_backend == "mcp":
        result = mcp_call(
            config,
            "docs",
            "read_doc",
            {"documentId": document_id},
            logger=logger,
        )
        return result.get("content") or {}
    service = api_client(config, "docs", "v1")
    return service.documents().get(documentId=document_id).execute()


def batch_update_document(
    config: Config,
    logger: logging.Logger,
    document_id: str,
    requests: list[dict],
) -> dict:
    """Apply Docs batchUpdate requests through the selected backend."""
    if config.google_backend == "mcp":
        return mcp_call(
            config,
            "docs",
            "update_doc",
            {"documentId": document_id, "requests": requests},
            logger=logger,
        )
    service = api_client(config, "docs", "v1")
    return service.documents().batchUpdate(documentId=document_id, body={"requests": requests}).execute()


def create_document(config: Config, logger: logging.Logger, title: str) -> dict:
    """Create an empty Google Doc through the selected backend."""
    if config.google_backend == "mcp":
        created = mcp_call(
            config,
            "drive",
            "create_file",
            {
                "title": title,
                "mimeType": "application/vnd.google-apps.document",
            },
            logger=logger,
        )
        return {
            "documentId": created.get("id"),
            "title": created.get("title") or title,
        }
    service = api_client(config, "docs", "v1")
    return service.documents().create(body={"title": title}).execute()


def read_doc_handler(config: Config, logger: logging.Logger, document_id: str) -> str:
    try:
        document = get_document(config, logger, document_id)
        text = document_to_text(document) or "(the document has no readable text)"
        return f"Document Content ({document.get('title')}):\n\n{text}"
    except Exception as e:
        return f"Error reading document: {str(e)}"


def create_doc_handler(config: Config, logger: logging.Logger, title: str) -> str:
    try:
        doc = create_document(config, logger, title)
        return f"Created document: {doc.get('title')} (ID: {doc.get('documentId')})"
    except Exception as e:
        return f"Error creating document: {str(e)}"


def append_to_doc_handler(config: Config, logger: logging.Logger, document_id: str, text: str) -> str:
    try:
        requests = [
            {
                "insertText": {
                    "endOfSegmentLocation": {"segmentId": ""},
                    "text": text,
                }
            }
        ]
        batch_update_document(config, logger, document_id, requests)
        return "Successfully appended text to document."
    except Exception as e:
        return f"Error appending to document: {str(e)}"
