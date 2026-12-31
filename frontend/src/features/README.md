# Feature boundaries

Group feature-specific UI, hooks and API calls under auth, documents, chat,
search, analysis, comparison, graph, analytics and settings as they land.
Pages compose features. Shared controls live in components. All network calls
use the client in api with relative /api/v1 paths. Keep model credentials and
access decisions on the server.
