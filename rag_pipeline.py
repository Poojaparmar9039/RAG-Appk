from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import chromadb
from openai import OpenAI
from sentence_transformers import SentenceTransformer
from youtube_transcript_api import YouTubeTranscriptApi


@dataclass
class VideoInfo:
    video_id: str
    title: str
    url: str
    chunks: int


class YouTubeRAG:
    def __init__(self, persist_dir: str = "data/chroma") -> None:
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(self.persist_dir))
        self.embedder = SentenceTransformer("all-MiniLM-L6-v2")
        provider = os.getenv("LLM_PROVIDER", "gemini").lower()
        if provider == "gemini":
            api_key = os.getenv("GEMINI_API_KEY")
            base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
        elif provider == "huggingface":
            api_key = os.getenv("HF_API_KEY")
            base_url = "https://router.huggingface.co/v1"
        else:
            api_key = os.getenv("OPENAI_API_KEY")
            base_url = None
        self.llm = OpenAI(api_key=api_key, base_url=base_url) if api_key else None
        if provider == "gemini":
            self.model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        elif provider == "huggingface":
            configured_model = os.getenv("HF_MODEL", "Qwen/Qwen2.5-7B-Instruct:featherless-ai")
            self.model = configured_model if ":" in configured_model else configured_model + ":featherless-ai"
        else:
            self.model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    @staticmethod
    def extract_video_id(url: str) -> str:
        parsed = urlparse(url.strip())
        host = parsed.netloc.lower().replace("www.", "")
        if host in {"youtu.be", "youtube.com", "m.youtube.com"}:
            if host == "youtu.be":
                video_id = parsed.path.strip("/").split("/")[0]
            elif parsed.path == "/watch":
                video_id = parse_qs(parsed.query).get("v", [""])[0]
            else:
                parts = [part for part in parsed.path.split("/") if part]
                video_id = parts[1] if len(parts) > 1 and parts[0] in {"embed", "shorts", "live"} else ""
            if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
                return video_id
        raise ValueError("Enter a valid YouTube watch, shorts, live, embed, or youtu.be URL.")

    @staticmethod
    def _collection_name(video_id: str) -> str:
        return "video_" + hashlib.sha1(video_id.encode("utf-8")).hexdigest()[:20]

    @staticmethod
    def _chunk_text(text: str, words_per_chunk: int = 180, overlap: int = 35) -> list[str]:
        words = text.split()
        if not words:
            return []
        chunks: list[str] = []
        step = max(1, words_per_chunk - overlap)
        for start in range(0, len(words), step):
            chunk = " ".join(words[start : start + words_per_chunk]).strip()
            if chunk:
                chunks.append(chunk)
            if start + words_per_chunk >= len(words):
                break
        return chunks

    def ingest(self, url: str) -> VideoInfo:
        video_id = self.extract_video_id(url)
        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id, languages=["en", "en-US", "en-GB"])
        text = " ".join(item.text for item in transcript if item.text).strip()
        chunks = self._chunk_text(text)
        if not chunks:
            raise ValueError("The video transcript was empty.")

        collection = self.client.get_or_create_collection(
            name=self._collection_name(video_id), metadata={"video_id": video_id}
        )
        existing = collection.get(include=[])
        if len(existing.get("ids", [])) == 0:
            embeddings = self.embedder.encode(chunks, normalize_embeddings=True).tolist()
            collection.add(
                ids=[f"{video_id}-{index}" for index in range(len(chunks))],
                documents=chunks,
                embeddings=embeddings,
                metadatas=[{"video_id": video_id, "chunk": index} for index in range(len(chunks))],
            )
        return VideoInfo(video_id, f"YouTube video {video_id}", f"https://youtu.be/{video_id}", len(chunks))

    def retrieve(self, video_id: str, question: str, top_k: int = 5) -> list[dict[str, Any]]:
        collection = self.client.get_collection(self._collection_name(video_id))
        query_embedding = self.embedder.encode([question], normalize_embeddings=True).tolist()
        result = collection.query(query_embeddings=query_embedding, n_results=top_k)
        documents = result.get("documents", [[]])[0]
        distances = result.get("distances", [[]])[0]
        return [{"text": text, "distance": distance} for text, distance in zip(documents, distances)]

    def _complete(self, instruction: str, context: str) -> str:
        if not self.llm:
            return "AI generation is unavailable. Add a valid language-model API key in .env, then restart the server."
        try:
            response = self.llm.chat.completions.create(
                model=self.model,
                temperature=0.2,
                messages=[
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": context},
                ],
            )
        except Exception as error:
            if "Inference Providers" in str(error) or "403" in str(error):
                raise RuntimeError(
                    "Hugging Face denied inference access. Edit your token at huggingface.co/settings/tokens "
                    "and enable Inference Providers permission, then restart the server."
                ) from error
            raise RuntimeError("The language model could not generate a response. Check your provider settings.") from error
        return response.choices[0].message.content or "I could not generate an answer."

    def answer(self, video_id: str, question: str) -> tuple[str, list[dict[str, Any]]]:
        sources = self.retrieve(video_id, question)
        context = "\n\n---\n\n".join(item["text"] for item in sources)
        prompt = (
            "Answer the user's question using only the provided transcript excerpts. "
            "If the excerpts do not contain the answer, say that clearly. Be concise and cite "
            "the relevant idea in natural language.\n\nQUESTION:\n" + question + "\n\nTRANSCRIPT:\n" + context
        )
        return self._complete("You are a precise YouTube transcript assistant.", prompt), sources

    def summarize(self, video_id: str) -> str:
        collection = self.client.get_collection(self._collection_name(video_id))
        documents = collection.get(include=["documents"])["documents"]
        context = "\n\n".join(documents[:40])
        prompt = (
            "Create a short summary of this video transcript in 5 bullet points, followed by one "
            "sentence describing the main takeaway. Do not invent details.\n\nTRANSCRIPT:\n" + context
        )
        return self._complete("You summarize video transcripts accurately and clearly.", prompt)
