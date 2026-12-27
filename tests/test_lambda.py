"""The app works when AWS Lambda calls it through a Function URL (requests arrive as Lambda events)."""
import base64
import json
from pathlib import Path

import pipeline
import server
import store
from lambda_handler import handler
from tests.test_server import fakes, good_invoice  # noqa: F401  (reuse the fake database)

SAMPLE = Path(__file__).parent.parent / "samples" / "invoice_3310_greenleaf.pdf"


def event(method, path, body=b"", headers=None):
    return {
        "version": "2.0", "routeKey": "$default", "rawPath": path, "rawQueryString": "",
        "headers": {"host": "x.lambda-url.eu-north-1.on.aws", **(headers or {})},
        "requestContext": {"http": {"method": method, "path": path, "protocol": "HTTP/1.1", "sourceIp": "1.2.3.4", "userAgent": "t"},
                           "domainName": "x.lambda-url.eu-north-1.on.aws", "requestId": "r", "routeKey": "$default", "stage": "$default"},
        "body": base64.b64encode(body).decode(), "isBase64Encoded": True,
    }


def test_health_and_home_page():
    assert json.loads(handler(event("GET", "/health"), None)["body"]) == {"status": "ok"}
    page = handler(event("GET", "/"), None)
    assert page["statusCode"] == 200 and "AI Invoice Processor" in page["body"]


def test_upload_and_preview_through_lambda(monkeypatch):
    monkeypatch.setattr(pipeline, "extract", lambda path: good_invoice())
    boundary = "XyZ"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"greenleaf.pdf\"\r\n"
            f"Content-Type: application/pdf\r\n\r\n").encode() + SAMPLE.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    r = handler(event("POST", "/api/upload", body, {"content-type": f"multipart/form-data; boundary={boundary}"}), None)
    row = json.loads(r["body"])
    assert r["statusCode"] == 200 and row["status"] == "approved"

    monkeypatch.setattr(store, "download", lambda path: SAMPLE.read_bytes())
    p = handler(event("GET", f"/api/invoices/{row['id']}/preview.png"), None)
    assert p["statusCode"] == 200 and p["isBase64Encoded"] and base64.b64decode(p["body"])[:4] == b"\x89PNG"


def test_password_works_on_lambda(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "pw")
    assert handler(event("GET", "/api/stats"), None)["statusCode"] == 401
    auth = "Basic " + base64.b64encode(b"x:pw").decode()
    assert handler(event("GET", "/api/stats", headers={"authorization": auth}), None)["statusCode"] == 200
