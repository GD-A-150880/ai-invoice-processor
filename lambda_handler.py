"""Runs the same FastAPI app on AWS Lambda (behind a Lambda Function URL)."""
from mangum import Mangum

from server import app

handler = Mangum(app, lifespan="off")
