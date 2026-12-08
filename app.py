from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rag_pipeline import YouTubeRAG

load_dotenv()
ROOT = Path(__file__).parent
app = FastAPI(title="Video Lens", version="1.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
rag: YouTubeRAG | None = None


class VideoRequest(BaseModel):
    url: str = Field(min_length=1)


class ChatRequest(BaseModel):
    video_id: str = Field(min_length=11, max_length=11)
    question: str = Field(min_length=1, max_length=2000)


class VideoActionRequest(BaseModel):
    video_id: str = Field(min_length=11, max_length=11)


def get_rag() -> YouTubeRAG:
    global rag
    if rag is None:
        rag = YouTubeRAG()
    return rag


@app.get("/")
def home() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


@app.post("/api/index")
def index_video(payload: VideoRequest) -> dict:
    try:
        video = get_rag().ingest(payload.url)
        return {"video_id": video.video_id, "url": video.url, "title": video.title, "chunks": video.chunks}
    except Exception as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict:
    try:
        answer, sources = get_rag().answer(payload.video_id, payload.question)
        return {"answer": answer, "sources": sources}
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.post("/api/summary")
def summary(payload: VideoActionRequest) -> dict:
    try:
        return {"summary": get_rag().summarize(payload.video_id)}
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
