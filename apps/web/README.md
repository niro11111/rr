# nexus-web

Hebrew RTL command center for INSTINCT NEXUS (Next.js App Router, Tailwind v4).

```bash
npm install
NEXUS_API_URL=http://localhost:8000 npm run dev   # http://localhost:3000
npm run lint && npm run typecheck && npm run build
```

The browser only talks to this origin; `/api/v1/*` is rewritten to `NEXUS_API_URL`, so the
httpOnly session cookie stays first-party. See the root README for the full stack.
