# Earthmet Resources ERP

Internal ERP for **Earthmet Resources** — a tire-wire processing unit in India that buys tire wire from pyrolysis plants, shreds and cleans it via a continuous hammer-mill process across three parallel units (plus a carbon pelletizing circuit), and sells clean steel scrap to remelting units.

## Status

**Specification phase.** No code yet. 3 of 13 modules fully specced; 10 to go before scaffolding begins.

## Repo layout (planned)

```
apps/
  web/        Vite + React + TypeScript frontend
  api/        Fastify + Prisma backend
  worker/     BullMQ consumer (payroll, PDFs, sensor S3 ingest, OEE rollups)
packages/
  db/         Prisma schema + migrations
  shared/     Zod schemas + TS types (shared web/api)
  ui/         shadcn-based component library
docs/         project docs (see below)
```

## Docs

| File | Read this for |
|---|---|
| [docs/plan.md](docs/plan.md) | Architecture, stack, infra, phasing, cross-module flows |
| [docs/module-specs.md](docs/module-specs.md) | Per-module build-time specs (3 of 13 done) |
| [docs/decisions.md](docs/decisions.md) | Locked architectural decisions — do not revisit |
| [docs/progress.md](docs/progress.md) | Spec-progress tracker + cross-module debts |
| [CLAUDE.md](CLAUDE.md) | Context for Claude Code sessions (auto-loaded) |

## Tech

PostgreSQL (Supabase or Neon) with TimescaleDB extension · Node 20 · Fastify · Prisma · React 18 · Vite · Tailwind · shadcn/ui · BullMQ · Cloudflare R2 · Sentry · Pino.

## License

Private — internal use only.
