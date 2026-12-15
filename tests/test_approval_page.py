"""The approval page: compact review, full list, CSV manifest."""

import csv
import io

import pytest
from starlette.testclient import TestClient

from workspace_operator import server
from workspace_operator.approvals import ApprovalStore
from workspace_operator.config import Config
from workspace_operator.http_transport import HttpOptions, build_asgi_app

BASE = "http://127.0.0.1:8765"


def make_config(folder):
    return Config(
        "x", "x", folder, None, "t", [],
        approval_dir=folder, bulk_dir=folder, scope_routing=False, tool_profile="full",
    )


def move_review(count):
    groups = (("Inbox", 320), ("Scans 2025", 112), ("Loose", 68))
    items, index = [], 0
    for name, amount in groups:
        for _ in range(min(amount, count - index)):
            items.append(
                {
                    "id": f"ID-FILE-{index:04d}",
                    "name": f"File {index} — report.pdf",
                    "sources": [{"id": "SRC-" + name.replace(" ", "-"), "name": name}],
                    "size": 2048,
                }
            )
            index += 1
    items += [
        {"id": f"ID-FILE-{i:04d}", "name": f"File {i} — report.pdf",
         "sources": [{"id": "SRC-Loose", "name": "Loose"}], "size": 2048}
        for i in range(index, count)
    ]
    return {"operation": "move", "destination": {"id": "DEST", "name": "Archive 2026"}, "items": items}


@pytest.fixture()
def page(tmp_path):
    config = make_config(str(tmp_path))
    queue = ApprovalStore(config)
    app = build_asgi_app(server.create_server(config, __import__("logging").getLogger(__name__)),
                         HttpOptions(tokens={"default": "t"}), "test", approval_store=queue)
    with TestClient(app, base_url=BASE) as client:
        yield client, queue, config


def request_page(client, queue, record, query=""):
    link = queue.browser_link(record, BASE)
    secret = link.split("?k=", 1)[1]
    response = client.get(f"/approvals/{record['id']}?k={secret}{query}")
    assert response.status_code == 200
    return response, secret


def test_pending_page_explains_the_decision_in_plain_language(page):
    client, queue, _ = page
    record = queue.request("calendar_delete", None, {"event_id": "e"})
    response, _ = request_page(client, queue, record)
    text = response.text

    assert "Requested by <b>Workspace Operator</b>" in text
    assert "not a Google consent screen" in text
    assert "Waiting for your decision" in text
    assert "No automatic undo is available for this request" in text
    assert "Approve once" in text
    assert "<details><summary>Technical details</summary>" in text


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("trash", "Undo: bulk_undo can restore successfully processed items"),
        ("rename", "Undo: bulk_undo can restore previous names"),
        ("move", "Reversal requires a new reviewed move plan"),
    ],
)
def test_bulk_review_explains_its_actual_reversal_path(page, operation, expected):
    client, queue, _ = page
    review = {**move_review(1), "operation": operation}
    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=review)
    response, _ = request_page(client, queue, record)
    assert expected in response.text


def test_large_review_lists_every_file_in_collapsible_groups(page):
    client, queue, _ = page
    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=move_review(500))
    response, _ = request_page(client, queue, record)
    text = response.text
    assert "320 file(s) from <bdi>Inbox</bdi>" in text
    assert "and 310 more" not in text
    assert text.count("<tr><td class='name'>") == 500
    assert "<details>" in text, "large groups stay collapsed"
    assert "show all 500 files" in text
    assert len(text) < 100000, f"compact page grew to {len(text)} bytes"
    assert "ID-FILE-" not in text, "file ids must stay out of the page"
    assert "fingerprint" in text


def test_small_review_is_expanded(page):
    client, queue, _ = page
    review = move_review(1)
    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=review)
    response, _ = request_page(client, queue, record)
    assert "<details open>" in response.text


def test_share_review_shows_options_and_public_warning(page):
    client, queue, _ = page
    review = {
        "operation": "share",
        "destination": {"id": "in-place", "name": "Changed in place"},
        "items": [{"id": "1", "name": "secret-doc", "sources": []}],
        "options": {"type": "anyone", "role": "reader", "allow_public": True},
        "warning": "PUBLIC: anyone with the link will get access to these files.",
    }
    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=review)
    response, _ = request_page(client, queue, record)
    assert "PUBLIC" in response.text
    assert "type" in response.text and "anyone" in response.text


def test_csv_manifest_neutralises_formulas(page):
    client, queue, _ = page
    review = move_review(1)
    review["items"][0]["name"] = "=cmd|' /C calc'!A0"
    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=review)
    link = queue.browser_link(record, BASE)
    secret = link.split("?k=", 1)[1]
    response = client.get(f"/approvals/{record['id']}/manifest.csv?k={secret}")
    assert response.status_code == 200
    assert "'=cmd" in response.text


def test_full_list_is_paginated(page):
    client, queue, _ = page
    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=move_review(500))
    first, _ = request_page(client, queue, record, "&all=1")
    assert first.text.count("<tr><td class='name'>") == 100
    assert "page 1 / 5" in first.text
    last, _ = request_page(client, queue, record, "&all=1&page=5")
    assert last.text.count("<tr><td class='name'>") == 100
    assert "page 5 / 5" in last.text


def test_csv_manifest_has_every_row_and_needs_the_secret(page):
    client, queue, _ = page
    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=move_review(500))
    _, secret = request_page(client, queue, record)
    response = client.get(f"/approvals/{record['id']}/manifest.csv?k={secret}")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 500
    assert rows[0]["id"] == "ID-FILE-0000"
    assert rows[0]["source_folders"] == "Inbox"
    assert rows[0]["destination"] == "Archive 2026"
    assert rows[0]["fingerprint"] == rows[-1]["fingerprint"]
    assert client.get(f"/approvals/{record['id']}/manifest.csv").status_code == 404
    assert client.get(f"/approvals/{record['id']}/manifest.csv?k=wrong").status_code == 404


def test_gmail_plan_page_lists_senders_subjects_and_snippets(tmp_path):
    from workspace_operator.bulk.models import Plan
    from workspace_operator.bulk.review import review_for
    from workspace_operator.bulk.store import load_plan, save_plan
    from workspace_operator.http_transport import _review_page

    config = make_config(str(tmp_path))
    plan = Plan(
        "bp_gmail", "gmail", "trash", {}, {"ids": ["a", "b", "c"]},
        "2026-01-01T00:00:00+00:00", "2099-01-01T00:00:00+00:00",
        items=[{"id": key, "name": "", "size": 0, "mimeType": "message/rfc822"} for key in "abc"],
        sample=[
            {"id": "a", "subject": "Invoice 42", "from": "Acme <billing@acme.test>",
             "snippet": "Your invoice is ready to download"},
            {"id": "b", "subject": "9 new vacancies", "from": "LinkedIn <noreply@linkedin.com>",
             "snippet": "Director of engineering and 8 more"},
        ],
    )
    save_plan(config, plan)
    loaded = load_plan(config, plan.id)
    assert loaded.sample == plan.sample, "the sample must survive save/load"
    review = review_for(loaded)
    page = _review_page(
        {"id": "apr_x", "status": "pending", "expires_at": "2099-01-01T00:00:00+00:00",
         "tool": "bulk_run", "summary": "Delete 3 item(s)", "review": review},
        "apr_x", "secret", False, 1,
    )
    assert "Delete <b>3</b> message(s)" in page
    assert "Invoice 42" in page and "Acme &lt;billing@acme.test&gt;" in page
    assert "Your invoice is ready" in page
    assert "Showing the first 2 of 3" in page
    assert "show all 3 messages" in page


def test_gmail_review_lists_and_exports_every_message(page):
    """The sample supplies subjects; show all and the CSV must still cover the plan."""
    from workspace_operator.bulk.models import Plan
    from workspace_operator.bulk.review import review_for

    client, queue, _ = page
    total, preview = 28, 5
    plan = Plan(
        "bp_gmail", "gmail", "trash", {}, {"query": "from:newsletter@example.test"},
        "2026-01-01T00:00:00+00:00", "2099-01-01T00:00:00+00:00",
        items=[
            {"id": f"MSG-{index:04d}", "name": "", "size": 0, "mimeType": "message/rfc822"}
            for index in range(total)
        ],
        sample=[
            {"id": f"MSG-{index:04d}", "subject": f"Offer {index}",
             "from": f"Sender {index} <sender{index}@example.test>",
             "snippet": f"Preview text {index}"}
            for index in range(preview)
        ],
    )
    review = review_for(plan)
    assert len(review["items"]) == total, "the review must cover the plan, not the sample"
    assert review["total"] == total and review["preview"] == preview

    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=review)
    compact, secret = request_page(client, queue, record)
    assert "Delete <b>28</b> message(s)" in compact.text
    assert "Showing the first 5 of 28" in compact.text
    assert "… and 23 more" in compact.text
    assert "show all 28 messages" in compact.text
    assert compact.text.count("<tr><td class='name'>") == preview

    full, _ = request_page(client, queue, record, "&all=1")
    assert full.text.count("<tr><td class='name'>") == total
    assert "Subjects and senders are fetched for the first 5" in full.text
    assert "Offer 4" in full.text and "message MSG-0027" in full.text

    response = client.get(f"/approvals/{record['id']}/manifest.csv?k={secret}")
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == total
    assert [row["id"] for row in rows] == [f"MSG-{index:04d}" for index in range(total)]
    assert rows[0]["name"] == "Offer 0"
    assert rows[-1]["name"] == "message MSG-0027"

    # Every row carries the same fingerprint: the list you checked is the one that runs.
    assert len({row["fingerprint"] for row in rows}) == 1


def test_gmail_review_with_full_metadata_shows_every_message_by_sender_and_subject(page):
    """New Gmail plans carry metadata for the whole batch, not just five rows."""
    from workspace_operator.bulk.models import Plan
    from workspace_operator.bulk.review import review_for

    client, queue, _ = page
    total = 62
    plan = Plan(
        "bp_gmail", "gmail", "trash", {}, {"query": "label:inbox"},
        "2026-01-01T00:00:00+00:00", "2099-01-01T00:00:00+00:00",
        items=[
            {"id": f"MSG-{index:04d}", "name": "", "size": 0, "mimeType": "message/rfc822"}
            for index in range(total)
        ],
        sample=[
            {"id": f"MSG-{index:04d}", "subject": f"Subject {index}",
             "from": f"Sender {index} <sender{index}@example.test>",
             "date": "Mon, 01 Jan 2026 10:00:00 +0000",
             "snippet": f"Preview text {index}"}
            for index in range(total)
        ],
    )
    review = review_for(plan)
    assert review["total"] == total and review["preview"] == total

    record = queue.request("bulk_run", None, {"plan_id": "bp_x"}, review=review)
    compact, secret = request_page(client, queue, record)
    assert compact.text.count("<tr><td class='name'>") == total
    assert "Showing the first" not in compact.text
    assert "unknown sender" not in compact.text
    assert "Subject 61" in compact.text and "Sender 61 &lt;sender61@example.test&gt;" in compact.text
    assert "Mon, 01 Jan 2026 10:00:00 +0000" in compact.text

    full, _ = request_page(client, queue, record, "&all=1")
    assert full.text.count("<tr><td class='name'>") == total
    assert "unknown sender" not in full.text
    assert "message MSG-0061" not in full.text

    response = client.get(f"/approvals/{record['id']}/manifest.csv?k={secret}")
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == total
    assert rows[-1]["name"] == "Subject 61"
    assert rows[-1]["source_folders"] == "Sender 61 <sender61@example.test>"
    assert rows[-1]["date"] == "Mon, 01 Jan 2026 10:00:00 +0000"


def test_upload_review_shows_size_and_type_without_ids(page):
    client, queue, _ = page
    review = {
        "operation": "upload",
        "destination": {"id": "DEST", "name": "Inbox"},
        "items": [{
            "id": "/home/app/report.pdf", "name": "report.pdf",
            "sources": [{"id": "/home/app/report.pdf", "name": "report.pdf"}],
            "size_bytes": 4096, "mime_type": "application/pdf",
        }],
    }
    record = queue.request("drive_write", "upload", {}, review=review)
    response, _ = request_page(client, queue, record)
    assert "4 KB" in response.text
    assert "application/pdf" in response.text
    assert "/home/app/report.pdf" not in response.text
