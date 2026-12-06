# purpleshield (backend)

FastAPI API and background worker. One package, two entrypoints:

- API: `uvicorn purpleshield.main:create_app --factory`
- Worker: `python -m purpleshield.worker_main`

See the repository [README](../README.md) and [architecture](../docs/ARCHITECTURE.md).
