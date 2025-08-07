from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pymongo import MongoClient
import os
import requests

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = MongoClient(os.getenv("MONGO_URI"))
db = client["swim_protocol"]
users = db["users"]

BOT_TOKEN = os.getenv("BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

@app.post("/webhook")
async def telegram_webhook(req: Request):
    data = await req.json()
    message = data.get("message") or data.get("callback_query", {}).get("message")
    chat_id = message["chat"]["id"]
    text = message.get("text", "")

    if text == "/start":
        send_message(chat_id, "Welcome to Swim Protocol 🌊\nTap below to start!", [
            {"text": "🎮 Play", "web_app": {"url": "https://swim-protocol-frontend.vercel.app"}},
        ])
        upsert_user(chat_id)
    return {"ok": True}

def send_message(chat_id, text, buttons=[]):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {"inline_keyboard": [buttons]} if buttons else {},
    }
    requests.post(f"{BASE_URL}/sendMessage", json=payload)

def upsert_user(chat_id):
    users.update_one({"chat_id": chat_id}, {"$setOnInsert": {
        "chat_id": chat_id,
        "coins": 0,
        "level": 1,
        "ads_watched": 0
    }}, upsert=True)

class GameAction(BaseModel):
    chat_id: int
    level: int
    success: bool
    watched_ad: bool = False

@app.get("/api/user/{chat_id}")
def get_user(chat_id: int):
    user = users.find_one({"chat_id": chat_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "chat_id": user["chat_id"],
        "coins": user["coins"],
        "level": user["level"],
        "ads_watched": user.get("ads_watched", 0)
    }

@app.post("/api/level/complete")
def complete_level(action: GameAction):
    user = users.find_one({"chat_id": action.chat_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    reward = 10 * action.level
    if action.watched_ad:
        reward += 5

    if action.success and action.level == user["level"]:
        users.update_one({"chat_id": action.chat_id}, {
            "$inc": {
                "coins": reward,
                "ads_watched": int(action.watched_ad)
            },
            "$set": {"level": user["level"] + 1}
        })
        return {"message": "Level complete", "reward": reward}
    elif action.watched_ad:
        users.update_one({"chat_id": action.chat_id}, {
            "$inc": {
                "coins": reward,
                "ads_watched": 1
            }
        })
        return {"message": "Ad watched. Bonus coins added!", "reward": reward}
    else:
        return {"message": "No progress. Try again!"}