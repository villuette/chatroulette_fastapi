import json
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, WebSocketException
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from models import UserDataQueue, UserMetadata
from queue_manager import QueueManager

# Для работы с пулом пользователей redis
queue_manager = QueueManager()

# Для хранения активных соединений: user_id → WebSocket
active_connections: dict[str, WebSocket] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting up...")
    await queue_manager.start()
    # await queue_manager.cleanup_all_users()
    yield  # <-- здесь работает приложение
    # Shutdown
    logger.info("Shutting down...")
    await queue_manager.disconnect()


app = FastAPI(lifespan=lifespan)

# Разрешить CORS (если фронтенд на другом порту)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # в продакшене укажите точные домены
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    user_id = None
    try:
        # 🔸 Ждём ПЕРВОЕ сообщение — ожидаем JSON с метаданными
        init_data = await websocket.receive_text()
        metadata = json.loads(init_data)

        # Опционально: валидация через Pydantic
        user_meta = UserMetadata(**metadata)
        # logger.info(f"Received metadata: {user_meta}")
        # Генерируем ID на сервере
        user_id = str(uuid.uuid4())

        # Регистрируем в системе
        user_data: UserDataQueue = UserDataQueue(
            user_id=user_id, **user_meta.model_dump()
        )
        await queue_manager.add_user(user_data)

        # Добавляем сокет в пул соединений (клиент-сервер) (RAM)
        active_connections[user_id] = websocket
        # логируем всех пользователей
        active_users = await queue_manager.get_active_users()

        # logger.info(f"Active users: {len(active_users)}")

        # ищем пару
        other_user = await queue_manager.find_pair(user_id)

        if other_user and other_user in active_connections:
            try:
                # для определения инициатор/слушатель
                await websocket.send_text(
                    json.dumps({"type": "my_id", "my_id": user_id})
                )
                await active_connections[other_user].send_text(
                    json.dumps({"type": "my_id", "my_id": other_user})
                )
                # 1. Сначала отправляем сообщения
                await websocket.send_text(
                    json.dumps({"type": "match_found", "peer": other_user})
                )

                await active_connections[other_user].send_text(
                    json.dumps({"type": "match_found", "peer": user_id})
                )

                # 2. Только после успешной отправки — обновляем статус
                await queue_manager.pair_users(user_id, other_user)

            except Exception as e:
                logger.error(f"Failed to notify peers: {e}")
                # Не обновляем статус — остаются в "searching"
        else:
            await websocket.send_text(json.dumps({"type": "waiting_for_peer"}))

        # Теперь можно обрабатывать остальные сообщения (offer/answer/candidate)
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)

            msg["from"] = user_id  # ← добавляем отправителя
            target_id = msg.get("to")
            if target_id and target_id in active_connections:
                await active_connections[target_id].send_text(json.dumps(msg))
            # ... обработка сигнальных сообщений

    except (json.JSONDecodeError, ValueError) as e:
        await websocket.send_text('{"error": "Invalid JSON"}')
        await websocket.close(code=1003)
    except WebSocketDisconnect:
        pass
    finally:
        if user_id:  # если подключение было, удалить из очереди
            await queue_manager.remove_user(user_id)


@app.get("/active")
async def get_active():
    users = await queue_manager.get_active_users()
    return {"active_users": list(users)}
