"""Background worker that consumes note events from the queue."""

import json

import pika

from app.config import load_settings
from app.notify import send_notification


def handle_event(event: dict) -> None:
    # Notify a downstream system about the event (external HTTP dependency).
    send_notification({"type": event.get("type"), "id": event.get("id")})
    print(f"processing event: {event.get('type')} id={event.get('id')}")


def main() -> None:
    settings = load_settings()
    params = pika.URLParameters(settings.queue_url)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    channel.queue_declare(queue="note_events", durable=True)

    def _callback(ch, method, properties, body):  # noqa: ANN001
        # FAILURE MODE: message is acked before processing, so a crash in
        # handle_event loses the event (at-most-once instead of at-least-once).
        ch.basic_ack(delivery_tag=method.delivery_tag)
        handle_event(json.loads(body))

    channel.basic_consume(queue="note_events", on_message_callback=_callback)
    channel.start_consuming()


if __name__ == "__main__":
    main()
