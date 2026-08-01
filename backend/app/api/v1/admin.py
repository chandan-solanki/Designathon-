from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_container
from app.core.container import ProviderContainer
from app.domain.models.chat import AuditEntry

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/audit-log", response_model=list[AuditEntry])
async def list_audit_log(
    container: Annotated[ProviderContainer, Depends(get_container)],
    user_id: str | None = None,
    limit: Annotated[int, Query(gt=0, le=1000)] = 100,
) -> list[AuditEntry]:
    return await container.audit_log.list(user_id=user_id, limit=limit)
