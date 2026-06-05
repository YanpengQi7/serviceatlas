"""Queue producer (RabbitMQ via pika)."""

import json

import pika


class QueueProducer:
    """Publishes events to a RabbitMQ exchange."""

    def __init__(self, url: str):
        self.params = pika.URLParameters(url)
        self.queue_name = "note_events"

    def publish(self, event: dict) -> None:
        # FAILURE MODE: a new connection is opened per publish with no retry,
        # so a transient broker hiccup drops the event.
        connection = pika.BlockingConnection(self.params)
        channel = connection.channel()
        channel.queue_declare(queue=self.queue_name, durable=True)
        channel.basic_publish(
            exchange="",
            routing_key=self.queue_name,
            body=json.dumps(event),
        )
        connection.close()
