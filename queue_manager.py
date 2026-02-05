import redis.asyncio as redis
from loguru import logger


class QueueManager:
    def __init__(self):
        self.redis: redis.client.Redis = redis.Redis(
            host="redis", port=6379, decode_responses=True
        )

    async def start(self):
        # res = await self.redis.execute_command("PING")
        res = await self.redis.ping()

        logger.info(f"Redis connection status: {res}")
