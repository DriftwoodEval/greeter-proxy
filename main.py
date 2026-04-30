import asyncio
import base64
import hashlib
import hmac
import time
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from httpx import AsyncClient
from loguru import logger
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

import db


class Settings(BaseSettings):
    openphone_api_key: str = Field(default=...)
    openphone_number_id: str = Field(default=...)
    openphone_signing_secret: str = Field(default=...)

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = AsyncClient(
        base_url="https://api.openphone.com/v1",
        headers={
            "Authorization": settings.openphone_api_key,
            "Content-Type": "application/json",
        },
    )
    yield
    await app.state.client.aclose()


app = FastAPI(lifespan=lifespan)


async def verify_signature(request: Request, signature_header: str):
    try:
        parts = signature_header.split(";")
        if len(parts) != 4:
            raise ValueError("Invalid signature format")
        algo, version, timestamp, received_sig = parts
    except (ValueError, AttributeError):
        raise HTTPException(status_code=401, detail="Invalid signature format")

    now_ms = int(time.time() * 1000)
    if abs(now_ms - int(timestamp)) > 5 * 60 * 1000:
        raise HTTPException(status_code=401, detail="Signature expired")

    raw_body = await request.body()
    signing_payload = f"{timestamp}.{raw_body.decode('utf-8')}".encode("utf-8")

    secret_bytes = base64.b64decode(settings.openphone_signing_secret)

    expected_hmac = hmac.new(
        secret_bytes, msg=signing_payload, digestmod=hashlib.sha256
    ).digest()

    expected_sig_b64 = base64.b64encode(expected_hmac).decode()

    if not hmac.compare_digest(expected_sig_b64, received_sig):
        raise HTTPException(status_code=401, detail="Signature mismatch")


async def send_sms(to: str, body: str):
    client: AsyncClient = app.state.client
    try:
        response = await client.post(
            "/messages",
            json={
                "content": body,
                "from": settings.openphone_number_id,
                "to": [to],
            },
        )
        response.raise_for_status()
    except Exception as e:
        logger.error(f"Failed to send SMS to {to}: {e}")
        raise


async def process_message(sender_phone: str, message_body: str):
    user = db.get_user_by_phone(sender_phone)
    if not user:
        logger.error(f"Unknown number {sender_phone}")
        return

    if user.role == "evaluator":
        db.set_last_active_evaluator(user.phone_number)
        greeters = db.get_all_greeters()
        tasks = [
            send_sms(g.phone_number, f"[{user.name}] {message_body}") for g in greeters
        ]
        await asyncio.gather(*tasks)
    elif user.role == "greeter":
        target = db.get_last_active_evaluator()
        if target:
            await send_sms(target, f"[{user.name}] {message_body}")
        else:
            logger.error("No active evaluator found for greeter reply")


@app.post("/sms")
async def handle_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    openphone_signature: Annotated[str | None, Header()] = None,
):
    if not openphone_signature:
        raise HTTPException(status_code=401, detail="Missing signature")

    await verify_signature(request, openphone_signature)

    payload = await request.json()

    if payload.get("type") != "message.received":
        return {"status": "ignored"}

    data = payload.get("data", {}).get("object", {})
    sender_phone = data.get("from")
    message_body = data.get("body")

    background_tasks.add_task(process_message, sender_phone, message_body)

    return {"status": "accepted"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=4321)
