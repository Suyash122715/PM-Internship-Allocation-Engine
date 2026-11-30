"""
PMIS API Service Entrypoint
===========================
Executes the FastAPI application server via Uvicorn.
Run locally with:
    python -m src.api.main
    OR
    uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
"""

from src.api.app import create_app

app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api.main:app", host="0.0.0.0", port=8000, reload=True)
