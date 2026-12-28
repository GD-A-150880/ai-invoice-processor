"""Runs the same FastAPI app on AWS Lambda (behind a Lambda Function URL).

Secrets live in SSM Parameter Store under SSM_PREFIX (e.g. /ai-invoice-processor/OPENAI_API_KEY)
and are loaded into environment variables once, when Lambda starts the app.
"""
import os

import boto3


def load_ssm_parameters(prefix: str, client=None) -> None:
    client = client or boto3.client("ssm")
    for page in client.get_paginator("get_parameters_by_path").paginate(Path=prefix, WithDecryption=True):
        for p in page["Parameters"]:
            os.environ.setdefault(p["Name"].rsplit("/", 1)[-1], p["Value"])


if os.getenv("SSM_PREFIX"):
    load_ssm_parameters(os.environ["SSM_PREFIX"])

from mangum import Mangum  # noqa: E402  (secrets must be loaded before the app is imported)

from server import app  # noqa: E402

handler = Mangum(app, lifespan="off")
