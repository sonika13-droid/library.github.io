"""Local API entry point. Tests can override DB before making requests."""
import logging
from pathlib import Path
from fastapi import FastAPI
from routers.issues import router

logging.basicConfig(level=logging.INFO)
DB = Path(__file__).with_name("library.db")
app = FastAPI(title="Library Book Issue Tracker", version="2.0")
app.include_router(router)
