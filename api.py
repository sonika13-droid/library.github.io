"""FastAPI entry point. Bind to loopback with the supplied launcher."""
import logging
from pathlib import Path
from fastapi import FastAPI
from routers import issues, books, students, admin

logging.basicConfig(level=logging.INFO)
DB = Path(__file__).with_name("library.db")
app = FastAPI(title="Library Book Issue Tracker", version="3.0")
for module in (issues, books, students, admin):
    app.include_router(module.router)
