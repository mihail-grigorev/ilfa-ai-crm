from fastapi import APIRouter, Depends

from app.models import User
from app.schemas import LlmStatusOut
from app.services.auth import get_current_user
from app.services.llm_service import get_llm_status

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/llm-status", response_model=LlmStatusOut)
def llm_status(_: User = Depends(get_current_user)):
    return LlmStatusOut(**get_llm_status())
