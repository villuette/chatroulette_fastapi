from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger

from queue_manager import QueueManager

queue_manager = QueueManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting up...")
    await queue_manager.start()
    yield  # <-- здесь работает приложение
    # Shutdown
    logger.info("Shutting down...")
    await queue_manager.disconnect()


app = FastAPI(lifespan=lifespan)


@app.get("/active")
async def get_active():
    users = await queue_manager.get_active_users()
    return {"active_users": list(users)}


# # Для хранения активных соединений: user_id → WebSocket
# active_connections: dict[str, WebSocket] = {}

# app = FastAPI()

# # Разрешить CORS (если фронтенд на другом порту)
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],  # в продакшене укажите точные домены
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )


# @app.websocket("/ws/{user_id}")
# async def websocket_endpoint(websocket: WebSocket, user_id: str):
#     await websocket.accept()
#     active_connections[user_id] = websocket
#     print(f"User {user_id} connected.")

#     try:
#         while True:
#             data = await websocket.receive_text()
#             try:
#                 msg = json.loads(data)
#                 target_id = msg.get("to")
#                 if not target_id:
#                     await websocket.send_text(
#                         json.dumps({"error": "Missing 'to' field"})
#                     )
#                     continue

#                 target_ws = active_connections.get(target_id)
#                 if target_ws:
#                     await target_ws.send_text(data)  # пересылаем как есть
#                 else:
#                     await websocket.send_text(
#                         json.dumps({"error": f"User {target_id} not online"})
#                     )

#             except json.JSONDecodeError:
#                 await websocket.send_text(json.dumps({"error": "Invalid JSON"}))

#     except WebSocketDisconnect:
#         print(f"User {user_id} disconnected.")
#         active_connections.pop(user_id, None)
