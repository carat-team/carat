# Frontend

The Carat web UI: React 19, TypeScript, Vite and Tailwind CSS 4.

## Setup

You need Node (version in `.nvmrc`) and yarn. Settings come from the root `.env` (template: `.env.example`).

```sh
cd frontend
yarn install
yarn dev
```

The dev server proxies `/api` to the backend on `BACKEND_PORT` (default `8080`).

In Docker, nginx serves the build and proxies the API, see [nginx.conf](nginx.conf).

The REST contract with the backend is in [docs/api.md](../docs/api.md).
