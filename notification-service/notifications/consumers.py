import asyncio
from channels.generic.websocket import AsyncJsonWebsocketConsumer


class NotificationConsumer(AsyncJsonWebsocketConsumer):

    async def connect(self):
        self.user_id         = self.scope.get("user_id")
        self._keepalive_task = None

        if not self.user_id:
            await self.close(code=4001)
            return

        self.group_name = f"user_{self.user_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        # FIX: asyncio.get_event_loop() is deprecated in Python 3.10+ inside
        # a running async context. Use asyncio.ensure_future() which always
        # schedules on the running loop correctly.
        self._keepalive_task = asyncio.ensure_future(self._keepalive())
        print(f"WebSocket CONNECTED — user {self.user_id}")

    async def _keepalive(self):
        """Ping every 20s — safely under any 30s timeout."""
        try:
            while True:
                await asyncio.sleep(20)
                if self.channel_layer:
                    await self.send_json({"type": "ping"})
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    async def disconnect(self, close_code):
        if self._keepalive_task:
            self._keepalive_task.cancel()
            try:
                await self._keepalive_task
            except asyncio.CancelledError:
                pass

        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

        print(f"WebSocket DISCONNECTED — user {getattr(self, 'user_id', '?')} "
              f"(code {close_code})")

    async def receive_json(self, content):
        if content.get("type") == "pong":
            return
        await self.send_json({"type": "echo", "data": content})

    async def send_notification(self, event):
        await self.send_json(event["data"])