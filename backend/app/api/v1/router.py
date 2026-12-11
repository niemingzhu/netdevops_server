from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    credentials,
    dashboard,
    departments,
    device_collection,
    devices,
    dictionaries,
    import_export,
    logs,
    roles,
    sites,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(devices.router)
api_router.include_router(device_collection.router)
api_router.include_router(import_export.router)
api_router.include_router(dictionaries.router)
api_router.include_router(sites.router)
api_router.include_router(departments.router)
api_router.include_router(credentials.router)
api_router.include_router(users.router)
api_router.include_router(roles.router)
api_router.include_router(logs.router)
