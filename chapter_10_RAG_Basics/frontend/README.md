# RAG Basics — frontend

Teaching UI for the Chapter 10 RAG explorer: it shows the ingested PRD as chunks, the top-K
vector-search hits with their similarity weights, and the generated answer with citations.

## Run

```powershell
cd chapter_10_RAG_Basics\frontend
npm install
npm run dev      # http://localhost:5174
```

The FastAPI backend must be running separately on `http://127.0.0.1:8000`
(`.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` from
`backend\`, or `.\run.ps1` from the chapter folder, which starts both).

## Proxy / ports

`vite.config.js` sets `server.port = 5174` and proxies `/api` → `http://127.0.0.1:8000` with no
path rewrite, so the browser only ever talks to `localhost:5174`. Nothing else is needed for
CORS or base URLs — if the backend moves, change the proxy target only.

`npm run build` produces a static bundle in `dist\`; serving it standalone requires its own
reverse proxy for `/api` (the dev proxy only exists while `npm run dev` runs).
