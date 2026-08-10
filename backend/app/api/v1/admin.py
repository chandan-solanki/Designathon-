from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_container
from app.core.container import ProviderContainer
from app.core.security import get_current_user
from app.domain.models.chat import AuditEntry
from app.domain.models.user import UserContext

router = APIRouter(prefix="/admin", tags=["admin"])


#: Header carrying the unpaginated total, so a client can render "page N of M"
#: without the response body changing shape. Clients that ignore it still get
#: exactly the list they got before offset existed.
TOTAL_COUNT_HEADER = "X-Total-Count"


@router.get("/audit-log", response_model=list[AuditEntry])
async def list_audit_log(
    response: Response,
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
    user_id: str | None = None,
    limit: Annotated[int, Query(gt=0, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditEntry]:
    response.headers[TOTAL_COUNT_HEADER] = str(await container.audit_log.count(user_id=user_id))
    return await container.audit_log.list(user_id=user_id, limit=limit, offset=offset)
