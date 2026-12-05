"""FastAPI backend for the bond pricing engine."""

from bond_engine.api.app import app, create_app

__all__ = ["app", "create_app"]
