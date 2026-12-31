# DocuMind AI client

React JavaScript and Vite with React Router, Tailwind, custom CSS, Axios, Recharts and Cytoscape. Run npm.cmd ci once, then npm.cmd run dev from this directory. Vite proxies /api to the local API on port 8000. All account and document data comes from the server. Use npm.cmd run lint and npm.cmd run build. The [Windows runbook](../LOCAL_RELEASE.md) covers complete Playwright verification against disposable PostgreSQL.

The warm palette and shared type rules live in src/index.css, src/App.css and src/editorial.css. Pages share components, API adapters, auth and workspace hooks. Illustrations and the mark are local SVGs. Never supply credentials through Vite.
