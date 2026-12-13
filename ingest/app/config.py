import os

PROJECT_ID = os.getenv("GCP_PROJECT_ID", os.getenv("GOOGLE_CLOUD_PROJECT", "local-project"))
EVENTS_TOPIC = os.getenv("EVENTS_TOPIC", "meta-ads-events")
REJECTS_TOPIC = os.getenv("REJECTS_TOPIC", "meta-ads-rejects")
MAX_BATCH_EVENTS = int(os.getenv("MAX_BATCH_EVENTS", "1000"))
PUBLISH_TIMEOUT_S = float(os.getenv("PUBLISH_TIMEOUT_S", "30"))
PUBLISHER_BACKEND = os.getenv("PUBLISHER_BACKEND", "pubsub")
DEBUG_INGEST = os.getenv("DEBUG_INGEST", "0") == "1"
SUPPORTED_SCHEMA_MAJOR = "1"
