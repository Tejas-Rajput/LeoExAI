from fastapi import APIRouter

from app.api.routes import auth, chats, health, messages, users

api_router = APIRouter()
for module in (health, auth, users, chats, messages):
    api_router.include_router(module.router)
