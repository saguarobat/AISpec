"""
AISpec Registry — SQLAlchemy database models.

Two core entities:
  - Publisher  : an organization or individual that publishes specs
  - Spec       : a versioned .aispec file stored on this server

The database defaults to SQLite (file-local, zero-config) but is fully
swappable to PostgreSQL by setting DATABASE_URL at runtime.
"""

import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Publisher(Base):
    """
    Represents a registered AISpec publisher account.

    Publishers are issued a JWT token on registration and use it to
    authenticate inference calls and spec uploads. Each inference call
    deducts one credit from `credit_balance`. New publishers receive
    500 free credits to bootstrap their integration.

    `is_verified` is set to True after domain ownership is confirmed
    (future: automated well-known URL check, as described in AISPEC_REGISTRY.md).
    """

    __tablename__ = "publishers"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    publisher_id = Column(String(100), unique=True, nullable=False, index=True)
    domain = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    credit_balance = Column(Integer, default=500, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)

    # Back-reference: all specs published under this account
    specs = relationship("Spec", back_populates="publisher", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Publisher {self.publisher_id!r} balance={self.credit_balance}>"


class Spec(Base):
    """
    Represents a single published .aispec file.

    Specs are stored on disk at `file_path` (relative to the server's
    working directory, under `./specs/<publisher_id>/<spec_id>/`).
    The `platforms` field is a comma-separated list matching the PLATFORMS
    directive in the spec's ## IDENTITY section (e.g. "macos,windows").
    """

    __tablename__ = "specs"

    id = Column(Integer, primary_key=True, index=True)
    publisher_id = Column(
        String(100),
        ForeignKey("publishers.publisher_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    spec_name = Column(String(200), nullable=False, index=True)
    spec_version = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)

    # Comma-separated platform list: "macos", "windows", "linux", or combinations
    platforms = Column(String(200), nullable=True)

    # Filesystem path where the .aispec file is stored
    file_path = Column(String(500), nullable=False)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    download_count = Column(Integer, default=0, nullable=False)

    # Relationship back to the publisher
    publisher = relationship("Publisher", back_populates="specs")

    def __repr__(self) -> str:
        return f"<Spec {self.publisher_id!r}/{self.spec_name!r} v{self.spec_version}>"
