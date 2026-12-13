# AutoDS frontend

React + Vite UI for AutoDS. See the [main README](../README.md) for the full project.

```bash
npm install
npm run dev        # http://localhost:5173 (expects the API on http://localhost:8000)
npm run build      # production build into dist/
npm run lint       # oxlint
```

Set `VITE_API_URL` to point at a different backend (it is baked in at build time).

| File | What it does |
|---|---|
| `src/api.js` | All calls to the FastAPI backend |
| `src/App.jsx` | Page layout and top-level state (run id, finished run) |
| `src/components/UploadForm.jsx` | CSV upload, preview table, target picker |
| `src/components/RunProgress.jsx` | Polls `GET /runs/{id}`; live agent status and logs |
| `src/components/ReportView.jsx` | Headline metrics, Markdown report, download |
