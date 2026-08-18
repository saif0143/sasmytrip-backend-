from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os

from app.database import Base, engine
from app.routers import auth, listings, bookings, admin, wishlist, reviews, notifications, users

# Creates tables only if they don't already exist — never drops/recreates
# existing tables, so real data in sasmytrip.db is preserved.
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="SaSmyTrip Travel API",
    description=(
        "REST API powering the SaSmyTrip (sasmytrip.com) travel platform — flights, "
        "hotels, holiday packages and bookings, with five account types: **Customer**, "
        "**Agent**, **Distributor**, **Admin**, and **Super Admin**.\n\n"
        "Interactive Swagger docs are available at `/docs` and ReDoc at `/redoc`."
    ),
    version="1.1.0",
    contact={"name": "SaSmyTrip Engineering", "url": "https://www.sasmytrip.com"},
)

# Default origins cover local dev. Add your real domain(s) via the
# CORS_EXTRA_ORIGINS env var (comma-separated) when deploying — e.g.
# CORS_EXTRA_ORIGINS=https://www.sasmytrip.com,https://sasmytrip.com
DEFAULT_ORIGINS = [
    "http://localhost:5173", "http://127.0.0.1:5173",   # Vite dev server
    "https://www.sasmytrip.com", "https://sasmytrip.com",  # production
]
extra_origins = [o.strip() for o in os.getenv("CORS_EXTRA_ORIGINS", "").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=DEFAULT_ORIGINS + extra_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(listings.router)
app.include_router(bookings.router)
app.include_router(wishlist.router)
app.include_router(reviews.router)
app.include_router(notifications.router)
app.include_router(admin.router)


@app.get("/", tags=["Health"], summary="API health check")
def health_check():
    return {"status": "ok", "service": "SaSmyTrip Travel API", "docs": "/docs"}
