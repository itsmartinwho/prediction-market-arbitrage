"""The web app: a read-only API over both exchanges' public data.

See app/services/scanner.py for the two ways it runs.
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, ORJSONResponse

from app.api.routes import router
from app.clients.http import UpstreamError
from app.config import get_settings
from app.services.scanner import Scanner

VERSION = "1.0.0"
REQUEST_TIMEOUT_SECONDS = 25  # well inside the function's maxDuration (vercel.json)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting in %s mode", app.state.scanner.settings.mode)
    await app.state.scanner.start()
    yield
    await app.state.scanner.stop()


app = FastAPI(
    title="Prediction Market Arbitrage",
    description="Sure profits between and within Polymarket and Kalshi, from their public data. Read-only.",
    version=VERSION,
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
    # Under /api so they are reachable on Vercel too, where only /api/* reaches Python
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
app.state.scanner = Scanner(get_settings())

# The page calls the API on its own origin. This only matters for a page
# served from somewhere else; nothing here uses cookies.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["GET"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=5)

# Seconds the CDN may keep an answer. Unlisted paths: CACHE_TTL_SECONDS.
KEEP = {"/api/field": 120, "/api/history": 60, "/api/rules": 600, "/api/markets": 45, "/api/search": 300, "/api/news": 600}
# How much longer it may hand out that copy while it fetches a new one. The
# board for an hour: the page shows how old it is and asks again at once.
LATE = {"/api/board": 3600}


@app.middleware("http")
async def time_limit_and_cache(request: Request, call_next):
    """Give up cleanly after REQUEST_TIMEOUT_SECONDS, and let the CDN keep
    successful answers for as long as this process would."""
    try:
        response = await asyncio.wait_for(call_next(request), timeout=REQUEST_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        return JSONResponse(status_code=504, content={"detail": f"No answer within {REQUEST_TIMEOUT_SECONDS} seconds"}, headers={"Cache-Control": "no-store"})
    path = request.url.path
    if request.method == "GET" and path.startswith("/api/") and response.status_code == 200 and path not in ("/api/health", "/api/status"):
        ttl = KEEP.get(path, get_settings().cache_ttl_seconds)
        # Browsers ask every time (max-age=0); the CDN answers from its copy,
        # and a while longer while it fetches a new one in the background.
        response.headers.setdefault("Cache-Control", f"public, max-age=0, s-maxage={ttl}, stale-while-revalidate={LATE.get(path, ttl)}")
    else:
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(UpstreamError)
async def upstream(request: Request, exc: UpstreamError):
    return JSONResponse(status_code=502, content={"detail": str(exc)}, headers={"Cache-Control": "no-store"})


app.include_router(router)


@app.get("/")
async def root():
    return {"name": "Prediction Market Arbitrage", "version": VERSION, "docs": "/api/docs"}
