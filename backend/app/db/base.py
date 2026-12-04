"""Declarative SQLAlchemy base class."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared ORM base for all AutoBench AI entities."""
