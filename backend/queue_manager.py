import json
import random
from datetime import datetime

import redis.asyncio as redis
from loguru import logger


class QueueManager:
    def __init__(self):
        self.redis: redis.client.Redis = redis.Redis(
            host="redis", port=6379, decode_responses=True
        )

    async def start(self):
        res = await self.redis.ping()
        logger.info(f"Redis connection status: {res}")

    async def disconnect(self):
        await self.redis.close()

    async def add_user(self, userdata):
        # await self.redis.sadd("active_users", userdata.uuid) # improve speed for search candidates
        key = f"user:{userdata.user_id}"
        await self.redis.sadd("active_users", userdata.user_id)
        await self.redis.hset(
            # TODO сеты по различным тегам для быстрого поиска
            key,
            mapping={
                "status": "searching",
                "peer": "",
                "created_at": str(datetime.now()),
                "last_active": str(datetime.now()),
                "country": userdata.country,
                "gender": userdata.gender,
                "search_tags": json.dumps(userdata.search_tags),
            },
        )
        # Очистка всех пользователей

    async def cleanup_all_users(self):
        keys = await self.redis.keys("user:*")
        if keys:
            await self.redis.delete(*keys)
        await self.redis.delete("active_users")  # и очистить SET

    async def remove_user(self, user_id):
        await self.redis.delete(f"user:{user_id}")
        await self.redis.srem("active_users", user_id)

    async def get_active_users(self) -> set:
        users = await self.redis.smembers("active_users")
        # for user in users:
        #     user_data = await self.redis.hgetall(f"user:{user}")
        # logger.info(f"User {user} data: {user_data}")

        return users

    async def find_pair(self, user_id):
        all_users = await self.get_active_users()
        # others
        candidates = [
            uid
            for uid in all_users
            if (uid != user_id)
            and (await self.redis.hget(f"user:{uid}", "status") == "searching")
        ]
        if not candidates:
            return None

        # TODO replace with logic of comparing tags
        other_user = random.choice(list(candidates))
        ##########################################
        return other_user

    async def pair_users(self, user1: str, user2: str) -> bool:
        # Для простоты — просто проверим статусы
        status1 = await self.redis.hget(f"user:{user1}", "status")
        status2 = await self.redis.hget(f"user:{user2}", "status")

        if status1 != "searching" or status2 != "searching":
            return False

        pipe = self.redis.pipeline()
        pipe.hset(f"user:{user1}", mapping={"peer": user2, "status": "in_call"})
        pipe.hset(f"user:{user2}", mapping={"peer": user1, "status": "in_call"})
        await pipe.execute()
        return True
