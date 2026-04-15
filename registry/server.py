"""
AISpec Registry Server
======================
A FastAPI service that acts as the central hub for the AISpec ecosystem.

Core responsibilities:
  1. Publisher registration and JWT-based authentication
  2. Inference proxying — publishers call Claude through this server so their
     end-users never need an Anthropic API key
  3. Spec hosting — publishers upload .aispec files; end-users search and
     download them

The key design insight:
  ANTHROPIC_API_KEY lives here only.  Publishers pay for their users' installs.
  End users need zero AI credentials — the registry handles it all.

Environment variables (see README.md):
  ANTHROPIC_API_KEY   — required; Anthropic key used for all inference calls
  JWT_SECRET          — required; random string used to sign publisher tokens
  DATABASE_URL        — optional; defaults to sqlite:///./aispec_registry.db
"""

import logging
import mimetypes
import os
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import anthropic
import jwt as pyjwt
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy import create_engine, or_
from sqlalchemy.orm import Session, sessionmaker

from auth import create_publisher_token, verify_publisher_token
from models import Base, Publisher, Spec

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("aispec-registry")

# ---------------------------------------------------------------------------
# Configuration from environment
# ---------------------------------------------------------------------------
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
JWT_SECRET = os.environ.get("JWT_SECRET", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./aispec_registry.db")

# The model we proxy to.  Haiku is used for cost efficiency — publishers
# pay per-call via their credit balance, so we keep costs predictable.
CLAUDE_MODEL = "claude-haiku-4-5-20251001"

# Directory where uploaded .aispec files are stored on disk
SPECS_DIR = Path("./specs")

# ---------------------------------------------------------------------------
# Database setup
# ---------------------------------------------------------------------------
# connect_args is SQLite-specific; safe to include and ignored by other DBs
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """FastAPI dependency: yields a database session, ensures it is closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create tables and spec storage directory
    if not ANTHROPIC_API_KEY:
        logger.warning("ANTHROPIC_API_KEY is not set — /v1/inference calls will fail")
    if not JWT_SECRET:
        logger.warning("JWT_SECRET is not set — authentication will fail")
    Base.metadata.create_all(bind=engine)
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("AISpec Registry started (model=%s)", CLAUDE_MODEL)
    yield
    # Shutdown: nothing to clean up for SQLite; connection pool closes naturally


app = FastAPI(
    title="AISpec Registry",
    description=(
        "Central registry for .aispec files. "
        "Provides publisher authentication, inference proxying, "
        "and spec discovery/download."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# Pydantic request / response schemas
# ---------------------------------------------------------------------------


class InferenceRequest(BaseModel):
    """Body for POST /v1/inference."""

    publisher_token: str
    messages: list[dict[str, Any]]
    system: str = ""
    max_tokens: int = 1024


class InferenceResponse(BaseModel):
    """Successful inference response proxied from Claude."""

    content: str
    model: str
    credits_remaining: int


class PublisherRegisterRequest(BaseModel):
    """Body for POST /v1/publishers/register."""

    email: EmailStr
    publisher_id: str
    domain: str


class PublisherRegisterResponse(BaseModel):
    publisher_id: str
    token: str
    credits: int
    message: str


class BalanceResponse(BaseModel):
    publisher_id: str
    credit_balance: int
    is_verified: bool


class SpecSearchResult(BaseModel):
    spec_id: int
    publisher_id: str
    spec_name: str
    spec_version: str
    description: str | None
    platforms: str | None
    download_url: str
    download_count: int


# ---------------------------------------------------------------------------
# Helper: authenticate publisher from token
# ---------------------------------------------------------------------------

def _authenticate_publisher(token: str, db: Session) -> Publisher:
    """
    Decode a publisher JWT and return the matching Publisher row.

    Raises HTTP 401 for invalid tokens, HTTP 404 if the publisher no
    longer exists in the database (e.g. account deleted).
    """
    if not JWT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registry JWT_SECRET is not configured",
        )
    try:
        publisher_id = verify_publisher_token(token, JWT_SECRET)
    except pyjwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid publisher token: {exc}",
        ) from exc

    publisher = db.query(Publisher).filter(Publisher.publisher_id == publisher_id).first()
    if not publisher:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Publisher '{publisher_id}' not found",
        )
    return publisher


# ---------------------------------------------------------------------------
# Endpoint: Health check
# ---------------------------------------------------------------------------


@app.get("/health", tags=["System"])
def health_check():
    """
    Liveness probe.  Returns 200 if the server is running.
    Suitable for use as a Docker/k8s health check endpoint.
    """
    return {"status": "ok", "version": "0.1.0"}


# ---------------------------------------------------------------------------
# Endpoint: Publisher registration
# ---------------------------------------------------------------------------


@app.post(
    "/v1/publishers/register",
    response_model=PublisherRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Publishers"],
)
def register_publisher(
    body: PublisherRegisterRequest,
    db: Session = Depends(get_db),
):
    """
    Create a new publisher account and return a signed JWT token.

    publisher_id must be:
      - 3–100 characters
      - lowercase alphanumeric and hyphens only
      - unique across the registry

    New publishers receive 500 free inference credits.  Domain verification
    (is_verified) is a separate step — see AISPEC_REGISTRY.md for the
    well-known URL flow.
    """
    if not JWT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registry JWT_SECRET is not configured",
        )

    # Validate publisher_id format
    if not re.match(r"^[a-z0-9][a-z0-9\-]{1,98}[a-z0-9]$", body.publisher_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "publisher_id must be 3–100 characters, "
                "lowercase alphanumeric and hyphens, "
                "and cannot start or end with a hyphen"
            ),
        )

    # Reject duplicates
    existing = (
        db.query(Publisher)
        .filter(
            or_(
                Publisher.publisher_id == body.publisher_id,
                Publisher.email == body.email,
            )
        )
        .first()
    )
    if existing:
        field = "publisher_id" if existing.publisher_id == body.publisher_id else "email"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A publisher with that {field} already exists",
        )

    publisher = Publisher(
        email=body.email,
        publisher_id=body.publisher_id,
        domain=body.domain,
        credit_balance=500,
        is_verified=False,
    )
    db.add(publisher)
    db.commit()
    db.refresh(publisher)

    token = create_publisher_token(body.publisher_id, JWT_SECRET)
    logger.info("New publisher registered: %s (%s)", body.publisher_id, body.email)

    return PublisherRegisterResponse(
        publisher_id=body.publisher_id,
        token=token,
        credits=publisher.credit_balance,
        message=(
            f"Welcome to the AISpec Registry! You have {publisher.credit_balance} "
            "free inference credits. Keep your token safe — it cannot be recovered."
        ),
    )


# ---------------------------------------------------------------------------
# Endpoint: Credit balance
# ---------------------------------------------------------------------------


@app.get(
    "/v1/publishers/{publisher_id}/balance",
    response_model=BalanceResponse,
    tags=["Publishers"],
)
def get_balance(publisher_id: str, db: Session = Depends(get_db)):
    """
    Return the current credit balance for a publisher.

    This endpoint is public (no auth required) so that publishers can
    build dashboards or alerts without exposing their token.
    """
    publisher = db.query(Publisher).filter(Publisher.publisher_id == publisher_id).first()
    if not publisher:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Publisher '{publisher_id}' not found",
        )
    return BalanceResponse(
        publisher_id=publisher.publisher_id,
        credit_balance=publisher.credit_balance,
        is_verified=publisher.is_verified,
    )


# ---------------------------------------------------------------------------
# Endpoint: Inference proxy
# ---------------------------------------------------------------------------


@app.post("/v1/inference", response_model=InferenceResponse, tags=["Inference"])
def proxy_inference(body: InferenceRequest, db: Session = Depends(get_db)):
    """
    Proxy an inference request to Anthropic Claude on behalf of a publisher.

    Flow:
      1. Validate the publisher JWT
      2. Check the publisher has at least 1 credit
      3. Forward the request to Claude (claude-haiku for cost efficiency)
      4. Deduct 1 credit on success
      5. Return the Claude response

    This is the core monetization mechanism: the Anthropic API key lives
    only on this server.  End users of .aispec files need no credentials.
    Publishers top up their balance to keep their specs functional.

    Request body:
      publisher_token  — JWT issued at registration
      messages         — Claude messages array (role/content pairs)
      system           — optional system prompt
      max_tokens       — response length cap (default 1024)
    """
    if not ANTHROPIC_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registry ANTHROPIC_API_KEY is not configured",
        )

    publisher = _authenticate_publisher(body.publisher_token, db)

    # Check credit balance before making the (paid) API call
    if publisher.credit_balance <= 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Publisher '{publisher.publisher_id}' has no inference credits remaining. "
                "Please top up your balance at https://aispec.org/billing"
            ),
        )

    # Build the Anthropic request
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    kwargs: dict[str, Any] = {
        "model": CLAUDE_MODEL,
        "max_tokens": min(body.max_tokens, 4096),  # hard cap — protect against abuse
        "messages": body.messages,
    }
    if body.system:
        kwargs["system"] = body.system

    try:
        response = client.messages.create(**kwargs)
    except anthropic.AuthenticationError as exc:
        logger.error("Anthropic auth failure: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registry Anthropic credentials are invalid — contact the registry operator",
        ) from exc
    except anthropic.RateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Upstream rate limit reached — please retry in a few seconds",
        ) from exc
    except anthropic.APIError as exc:
        logger.error("Anthropic API error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Upstream inference error: {exc}",
        ) from exc

    # Extract text content from the response
    content_text = ""
    for block in response.content:
        if hasattr(block, "text"):
            content_text += block.text

    # Deduct credit only after a successful call
    publisher.credit_balance -= 1
    db.commit()

    logger.info(
        "Inference OK publisher=%s credits_remaining=%d",
        publisher.publisher_id,
        publisher.credit_balance,
    )

    return InferenceResponse(
        content=content_text,
        model=response.model,
        credits_remaining=publisher.credit_balance,
    )


# ---------------------------------------------------------------------------
# Endpoint: Publish a spec
# ---------------------------------------------------------------------------


@app.post("/v1/specs/publish", tags=["Specs"], status_code=status.HTTP_201_CREATED)
async def publish_spec(
    publisher_token: str = Form(...),
    spec_name: str = Form(...),
    spec_version: str = Form(...),
    description: str = Form(""),
    platforms: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """
    Upload and publish a .aispec file.

    The file is validated (must end in .aispec), stored on disk, and a
    database record is created.  Publishers authenticate with their JWT token.

    Form fields:
      publisher_token  — JWT from registration
      spec_name        — short slug (e.g. "jellyfin-macos", "nodejs")
      spec_version     — semver or freeform (e.g. "10.11.8", "1.0.0")
      description      — human-readable description (optional)
      platforms        — comma-separated: "macos", "windows", "linux" (optional)
      file             — the .aispec file (multipart upload)

    Returns:
      spec_id   — integer database ID
      url       — download URL for this spec
    """
    publisher = _authenticate_publisher(publisher_token, db)

    # Validate file type
    filename = file.filename or ""
    if not filename.endswith(".aispec"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded file must have a .aispec extension",
        )

    # Validate spec_name: alphanumeric + hyphens + underscores
    if not re.match(r"^[a-z0-9][a-z0-9_\-]{0,198}$", spec_name):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="spec_name must be lowercase alphanumeric with hyphens/underscores",
        )

    # Read the file content
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded file is empty",
        )

    # Basic structural validation: must contain ## IDENTITY and ## INSTALL or ## DETECT
    content_str = content.decode("utf-8", errors="replace")
    if "## IDENTITY" not in content_str:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Spec file must contain an ## IDENTITY section",
        )

    # Generate a unique spec_id slug for the filesystem path
    spec_uuid = str(uuid.uuid4())[:8]
    spec_dir = SPECS_DIR / publisher.publisher_id / f"{spec_name}-{spec_uuid}"
    spec_dir.mkdir(parents=True, exist_ok=True)

    # Store with a clean filename
    safe_filename = re.sub(r"[^\w\-.]", "_", filename)
    file_path = spec_dir / safe_filename
    file_path.write_bytes(content)

    # Persist the record
    spec = Spec(
        publisher_id=publisher.publisher_id,
        spec_name=spec_name,
        spec_version=spec_version,
        description=description or None,
        platforms=platforms or None,
        file_path=str(file_path),
        download_count=0,
    )
    db.add(spec)
    db.commit()
    db.refresh(spec)

    download_url = f"/v1/specs/{publisher.publisher_id}/{spec.id}"
    logger.info(
        "Spec published: %s/%s v%s (id=%d)",
        publisher.publisher_id,
        spec_name,
        spec_version,
        spec.id,
    )

    return {
        "spec_id": spec.id,
        "url": download_url,
        "spec_name": spec.spec_name,
        "spec_version": spec.spec_version,
        "publisher_id": publisher.publisher_id,
    }


# ---------------------------------------------------------------------------
# Endpoint: Search specs
# ---------------------------------------------------------------------------


@app.get("/v1/specs/search", response_model=list[SpecSearchResult], tags=["Specs"])
def search_specs(q: str = "", db: Session = Depends(get_db)):
    """
    Search published specs by keyword.

    The `q` query parameter is matched (case-insensitive, substring) against:
      - spec_name
      - description
      - publisher_id

    Returns up to 50 results, newest first.  Omit `q` or pass an empty
    string to list the most recently published specs.
    """
    query = db.query(Spec)

    if q.strip():
        term = f"%{q.strip().lower()}%"
        query = query.filter(
            or_(
                Spec.spec_name.ilike(term),
                Spec.description.ilike(term),
                Spec.publisher_id.ilike(term),
            )
        )

    specs = query.order_by(Spec.created_at.desc()).limit(50).all()

    return [
        SpecSearchResult(
            spec_id=s.id,
            publisher_id=s.publisher_id,
            spec_name=s.spec_name,
            spec_version=s.spec_version,
            description=s.description,
            platforms=s.platforms,
            download_url=f"/v1/specs/{s.publisher_id}/{s.id}",
            download_count=s.download_count,
        )
        for s in specs
    ]


# ---------------------------------------------------------------------------
# Endpoint: Download a spec
# ---------------------------------------------------------------------------


@app.get("/v1/specs/{publisher_id}/{spec_id}", tags=["Specs"])
def download_spec(publisher_id: str, spec_id: int, db: Session = Depends(get_db)):
    """
    Download a .aispec file by publisher_id and spec database ID.

    Increments the download counter on each successful download.
    Returns the raw file with an appropriate Content-Disposition header
    so browsers and CLI tools save it with the correct filename.
    """
    spec = (
        db.query(Spec)
        .filter(
            Spec.id == spec_id,
            Spec.publisher_id == publisher_id,
        )
        .first()
    )
    if not spec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spec {publisher_id}/{spec_id} not found",
        )

    file_path = Path(spec.file_path)
    if not file_path.exists():
        logger.error("Spec file missing on disk: %s", file_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Spec file is missing from storage — contact the registry operator",
        )

    # Increment download counter (fire-and-forget; don't fail the download if this fails)
    try:
        spec.download_count += 1
        db.commit()
    except Exception:
        db.rollback()

    media_type, _ = mimetypes.guess_type(str(file_path))
    return FileResponse(
        path=str(file_path),
        media_type=media_type or "text/plain",
        filename=file_path.name,
        headers={"Content-Disposition": f'attachment; filename="{file_path.name}"'},
    )
