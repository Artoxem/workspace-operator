"""Editing an existing Google Doc: find and replace with a preview."""

import logging

from ..config import Config
from ..text import clean_text
from .docs import api_replies, batch_update_document, document_to_text, get_document


def _excerpt(text: str, needle: str, match_case: bool) -> str:
    haystack = text if match_case else text.lower()
    position = haystack.find(needle if match_case else needle.lower())
    if position == -1:
        return ""
    start = max(0, position - 60)
    end = min(len(text), position + len(needle) + 60)
    return clean_text(text[start:end], single_line=True)


def replace_text_handler(
    config: Config,
    logger: logging.Logger,
    document_id: str,
    find: str,
    replace: str,
    match_case: bool = False,
    confirm: bool = False,
) -> str:
    try:
        if not document_id or not find:
            return "Error: document_id and find are required."

        if not confirm:
            document = get_document(config, logger, document_id)
            text = document_to_text(document)
            haystack = text if match_case else text.lower()
            needle = find if match_case else find.lower()
            occurrences = haystack.count(needle)
            if not occurrences:
                return (
                    f"No matches for “{find}”"
                    + (" (case-sensitive)" if match_case else "")
                    + " — nothing would change."
                )
            excerpt = _excerpt(text, find, match_case)
            return (
                "CONFIRMATION REQUIRED\n\n"
                f"Would replace {occurrences} occurrence(s) of “{find}” with “{replace}”.\n"
                + (f"First match: …{excerpt}…\n" if excerpt else "")
                + "\nCall again with confirm=true to apply."
            )

        expected = None
        if config.google_backend == "mcp":
            text = document_to_text(get_document(config, logger, document_id))
            haystack = text if match_case else text.lower()
            needle = find if match_case else find.lower()
            expected = haystack.count(needle)

        result = batch_update_document(
            config,
            logger,
            document_id,
            [
                {
                    "replaceAllText": {
                        "containsText": {"text": find, "matchCase": match_case},
                        "replaceText": replace,
                    }
                }
            ],
        )
        replies = api_replies(result)
        if replies:
            changed = (replies[0].get("replaceAllText") or {}).get("occurrencesChanged", 0)
        else:
            changed = expected if expected is not None else 0
        logger.info("Replaced %s occurrence(s) in %s", changed, document_id)
        return f"Replaced {changed} occurrence(s) in document {document_id}."
    except Exception as e:
        return f"Error replacing text: {str(e)}"
