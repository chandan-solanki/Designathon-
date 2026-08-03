from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_container
from app.core.container import ProviderContainer
from app.core.security import get_current_user
from app.domain.models.chat import AuditEntry
from app.domain.models.user import UserContext

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit-log", response_model=list[AuditEntry])
async def list_audit_log(
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
    user_id: str | None = None,
    limit: Annotated[int, Query(gt=0, le=1000)] = 100,
) -> list[AuditEntry]:
    return await container.audit_log.list(user_id=user_id, limit=limit)
