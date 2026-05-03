import pika
import json
import logging
from django.conf import settings

logger = logging.getLogger(__name__)

def publish_event(queue_name, message: dict):
    """
    Publishes a message to a RabbitMQ queue.
    Uses a context manager to ensure the connection is closed even if an error occurs.
    """
    connection = None
    try:
        # Connection parameters with a heartbeat to keep the connection alive if needed
        params = pika.ConnectionParameters(
            host=getattr(settings, 'RABBITMQ_HOST', 'localhost'),
            port=getattr(settings, 'RABBITMQ_PORT', 5672),
            credentials=pika.PlainCredentials(
                getattr(settings, 'RABBITMQ_USER', 'guest'),
                getattr(settings, 'RABBITMQ_PASS', 'guest'),
            ),
            heartbeat=600,
            blocked_connection_timeout=300
        )
        
        connection = pika.BlockingConnection(params)
        channel = connection.channel()

        # Ensure the queue exists and is durable (survives broker restart)
        channel.queue_declare(queue=queue_name, durable=True)

        channel.basic_publish(
            exchange='',
            routing_key=queue_name,
            body=json.dumps(message),
            properties=pika.BasicProperties(
                delivery_mode=2,  # Persistent message
                content_type='application/json',
            )
        )
        
        logger.info(f"Successfully published event to {queue_name}")

    except pika.exceptions.AMQPError as e:
        logger.error(f"Failed to publish event to {queue_name}: {e}")
        # In a real microservice, you might want to raise this 
        # so the view can handle the failure (e.g., return 500)
        raise e
    
    except Exception as e:
        logger.exception(f"Unexpected error publishing to RabbitMQ: {e}")
        raise e

    finally:
        if connection and not connection.is_closed:
            connection.close()