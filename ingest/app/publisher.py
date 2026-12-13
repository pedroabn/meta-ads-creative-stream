from concurrent import futures
from typing import Protocol

from . import config as C


class Publisher(Protocol):
    def publish_many(self, topic: str, messages: list[tuple[str, bytes]]) -> int: ...


class PubSubPublisher:
    def __init__(self, project_id: str):
        from google.cloud import pubsub_v1

        self.client = pubsub_v1.PublisherClient(
            batch_settings=pubsub_v1.types.BatchSettings(max_messages=500, max_bytes=5_000_000, max_latency=0.05)
        )
        self.project_id = project_id

    def publish_many(self, topic: str, messages: list[tuple[str, bytes]]) -> int:
        path = self.client.topic_path(self.project_id, topic)
        pending = [self.client.publish(path, data, event_type=event_type) for event_type, data in messages]
        done, not_done = futures.wait(pending, timeout=C.PUBLISH_TIMEOUT_S)
        if not_done:
            raise TimeoutError(f"{len(not_done)} mensagens sem confirmação do Pub/Sub")
        for f in done:
            f.result()
        return len(done)


class MemoryPublisher:
    def __init__(self):
        self.topics: dict[str, list[tuple[str, bytes]]] = {}

    def publish_many(self, topic: str, messages: list[tuple[str, bytes]]) -> int:
        self.topics.setdefault(topic, []).extend(messages)
        return len(messages)


def build_publisher() -> Publisher:
    if C.PUBLISHER_BACKEND == "memory":
        return MemoryPublisher()
    return PubSubPublisher(C.PROJECT_ID)
