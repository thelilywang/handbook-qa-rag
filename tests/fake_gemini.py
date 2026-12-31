"""A stand-in for the Gemini API, for failure drills and CI. Never used by the real app.

Change its behaviour while it runs:  curl -X POST localhost:9000/mode/slow
Modes: ok, slow, rate_limited, down, down_once, bad_key, bad_citation
"""

import asyncio

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()
state = {"mode": "ok", "calls": []}
ERRORS = {
    "rate_limited": (429, "RESOURCE_EXHAUSTED", "Quota exceeded"),
    "down": (503, "UNAVAILABLE", "The model is overloaded"),
    "bad_key": (400, "INVALID_ARGUMENT", "API key not valid"),
}


@app.post("/mode/{mode}")
async def set_mode(mode: str) -> dict:
    state.update(mode=mode, calls=[])
    return state


@app.get("/calls")
async def calls() -> dict:
    return state


@app.post("/{version}/models/{target}")
async def model_call(version: str, target: str, request: Request):
    state["calls"].append(target)
    mode = state["mode"]
    if mode == "down_once":  # only the first request for an answer fails
        answers = [call for call in state["calls"] if call.endswith(":generateContent")]
        mode = "down" if answers == [target] else "ok"
    if mode in ERRORS:
        code, status, message = ERRORS[mode]
        error = {"code": code, "message": message, "status": status}
        return JSONResponse({"error": error}, status_code=code)
    if mode == "slow":
        await asyncio.sleep(60)
    body = await request.json()
    embedding = {"values": [1.0] + [0.0] * 767}
    if target.endswith(":batchEmbedContents"):
        return {"embeddings": [embedding] * len(body["requests"])}
    if target.endswith(":embedContent"):
        return {"embedding": embedding}
    cite = "[99]" if mode == "bad_citation" else "[1]"
    text = f'{{"answerable": true, "answer": "A canned answer from the fake model {cite}."}}'
    return {
        "candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}],
        "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 40},
    }
