from fastapi import APIRouter

from app.api.v1.adp import router as adp_router
from app.api.v1.approval import router as approval_router
from app.api.v1.gl import router as gl_router
from app.api.v1.netsuite import router as netsuite_router
from app.api.v1.ocr import router as ocr_router
from app.api.v1.policy import router as policy_router
from app.api.v1.receipts import router as receipts_router
from app.api.v1.system import router as system_router

api_router = APIRouter()
api_router.include_router(system_router)
api_router.include_router(receipts_router)

api_router.include_router(ocr_router)
api_router.include_router(policy_router)

api_router.include_router(gl_router)

api_router.include_router(approval_router)
api_router.include_router(adp_router)
api_router.include_router(netsuite_router)
