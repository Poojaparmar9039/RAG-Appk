# Video Lens

A vintage-styled FastAPI full-stack RAG app for chatting with YouTube videos. It fetches a transcript, splits it into overlapping chunks, embeds those chunks with `all-MiniLM-L6-v2`, stores them in persistent Chroma, retrieves the most relevant excerpts, and uses OpenAI to answer questions or produce a short summary. The supplied URL also becomes the dynamic embedded video in the screening room.

## Setup

1. Create a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and set `LLM_PROVIDER=huggingface`, `HF_API_KEY`, and `HF_MODEL`. Hugging Face Router provides free-tier inference for supported models subject to rate limits. Gemini and OpenAI are also supported by changing `LLM_PROVIDER` and their corresponding settings.

4. Start the FastAPI app:

   ```powershell
   uvicorn app:app --reload
   ```

Open `http://127.0.0.1:8000`, paste a YouTube URL, and select **Index film**.

## Architecture

`app.py` provides the FastAPI service and JSON endpoints. `static/index.html`, `static/styles.css`, and `static/app.js` provide the responsive vintage screening-room interface. `rag_pipeline.py` owns URL parsing, transcript retrieval, chunking, embedding, Chroma persistence, semantic retrieval, prompt augmentation, chat generation, and summarization. Each video receives its own deterministic Chroma collection, so indexed videos remain available across restarts.
