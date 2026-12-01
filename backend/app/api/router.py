"""Main API v1 router."""

from fastapi import APIRouter

from app.api.routes import (
    admin,
    applications,
    audit,
    auth,
    documents,
    health,
    privacy,
    reviews,
    scholarships,
    support,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(applications.router)
api_router.include_router(scholarships.router)
api_router.include_router(reviews.router)
api_router.include_router(admin.router)
api_router.include_router(audit.router)
api_router.include_router(privacy.router)
api_router.include_router(support.router)
