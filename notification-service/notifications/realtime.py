from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def push_notification(user_id, data):
    """
    Push a real-time notification to a specific user's WebSocket connection.

    Called from views or tasks after creating a Notification in the database.
    Uses Redis channel layer (configured in settings.CHANNEL_LAYERS).

    Args:
        user_id : int  — the auth_user_id of the recipient
        data    : dict — payload sent to the browser, e.g.:
                  {
                    "type":    "new_assignment",
                    "title":   "Nouveau devoir",
                    "message": "Algorithmes — deadline 01/05"
                  }
    """
    channel_layer = get_channel_layer()

    async_to_sync(channel_layer.group_send)(
        f"user_{user_id}",
        {
            "type": "send_notification",  # maps to consumer.send_notification()
            "data": data,
        }
    )