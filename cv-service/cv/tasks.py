"""RabbitMQ helpers for the CV service.

This module is intentionally small and safe to import during Django startup.
It avoids the ModuleNotFoundError that prevented cv-service from starting and
centralizes the publication of identity verification events.
"""

import json
import time
from typing import Any, Dict

import pika
from django.conf import settings


IDENTITY_QUEUE = "identity_verification_queue"


def publish_identity_result(payload: Dict[str, Any]) -> bool:
    """Publish an identity verification result to RabbitMQ.

    Returns True when the message is published, False otherwise.
    The function does not raise an exception so that a temporary RabbitMQ issue
    does not crash the HTTP request or the Django service startup.
    """
    try:
        message = dict(payload or {})
        message.setdefault("timestamp", time.time())

        params = pika.ConnectionParameters(
            host=getattr(settings, "RABBITMQ_HOST", "localhost"),
            port=int(getattr(settings, "RABBITMQ_PORT", 5672)),
            credentials=pika.PlainCredentials(
                getattr(settings, "RABBITMQ_USER", "guest"),
                getattr(settings, "RABBITMQ_PASS", "guest"),
            ),
            heartbeat=600,
            blocked_connection_timeout=300,
        )

        connection = pika.BlockingConnection(params)
        channel = connection.channel()
        channel.queue_declare(queue=IDENTITY_QUEUE, durable=True)
        channel.basic_publish(
            exchange="",
            routing_key=IDENTITY_QUEUE,
            body=json.dumps(message),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        connection.close()
        return True
    except Exception as exc:
        print(f"CV RabbitMQ publish error: {exc}")
        return False
