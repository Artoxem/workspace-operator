import logging

from ..config import Config
from ..google_clients import api_client, mcp_call
from ..text import clean_text


def _paragraph_text(paragraph: dict) -> str:
    return "".join(
        element.get("textRun", {}).get("content", "")
        for element in paragraph.get("elements", [])
    )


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


def document_to_text(document: dict) -> str:
    """Flatten a Google Docs document, including newer tabs and tables."""
    blocks = []
    tabs = document.get("tabs") or []
    if tabs:
        for tab in tabs:
            tab_body = (tab.get("documentTab") or {}).get("body") or {}
            blocks.extend(_body_blocks(tab_body))
    else:
        blocks.extend(_body_blocks(document.get("body") or {}))
    return clean_text("\n".join(blocks))


def read_doc_handler(config: Config, logger: logging.Logger, document_id: str) -> str:
    try:
        if config.google_backend == "mcp":
            result = mcp_call(
                config,
                "docs",
                "read_doc",
                {"documentId": document_id},
                logger=logger,
            )
            document = result.get("content") or {}
        else:
            service = api_client(config, 'docs', 'v1')
            document = service.documents().get(documentId=document_id).execute()
        text = document_to_text(document) or "(the document has no readable text)"
        return f"Document Content ({document.get('title')}):\n\n{text}"
    except Exception as e:
        return f"Error reading document: {str(e)}"


def create_doc_handler(config: Config, logger: logging.Logger, title: str) -> str:
    try:
        service = api_client(config, 'docs', 'v1')

        body = {"title": title}
        doc = service.documents().create(body=body).execute()

        return f"Created document: {doc.get('title')} (ID: {doc.get('documentId')})"
    except Exception as e:
        return f"Error creating document: {str(e)}"


def append_to_doc_handler(config: Config, logger: logging.Logger, document_id: str, text: str) -> str:
    try:
        service = api_client(config, 'docs', 'v1')

        requests = [
            {
                "insertText": {
                    "endOfSegmentLocation": {"segmentId": ""},
                    "text": text,
                }
            }
        ]

        service.documents().batchUpdate(
            documentId=document_id, body={"requests": requests}
        ).execute()

        return "Successfully appended text to document."
    except Exception as e:
        return f"Error appending to document: {str(e)}"




