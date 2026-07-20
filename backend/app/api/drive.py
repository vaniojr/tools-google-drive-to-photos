import logging

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.dependencies import (
    get_current_user,
    get_list_drive_folders_use_case,
    get_search_drive_folders_use_case,
)
from app.application.use_cases.list_drive_folders import DRIVE_ROOT, ListDriveFoldersUseCase
from app.application.use_cases.search_drive_folders import SearchDriveFoldersUseCase
from app.domain.entities import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/drive", tags=["drive"])


class DriveFolderResponse(BaseModel):
    id: str
    name: str


class DriveFolderPageResponse(BaseModel):
    folders: list[DriveFolderResponse]
    nextPageToken: str | None


@router.get("/folders")
async def list_folders(
    parent_id: str = Query(default=DRIVE_ROOT, alias="parentId"),
    page_token: str | None = Query(default=None, alias="pageToken"),
    user: User = Depends(get_current_user),
    use_case: ListDriveFoldersUseCase = Depends(get_list_drive_folders_use_case),
) -> DriveFolderPageResponse:
    """Lists folders directly under `parentId` (defaults to the Drive root).
    The same endpoint serves both the initial list and lazy-loaded children
    (07-roadmap.md Phase 2: "Folder list endpoint" + "Folder children
    endpoint" are the same Drive operation with a different parent)."""
    page = await use_case.execute(user_id=user.id, parent_id=parent_id, page_token=page_token)
    return DriveFolderPageResponse(
        folders=[DriveFolderResponse(id=f.id, name=f.name) for f in page.folders],
        nextPageToken=page.next_page_token,
    )


@router.get("/folders/search")
async def search_folders(
    q: str = Query(min_length=1),
    page_token: str | None = Query(default=None, alias="pageToken"),
    user: User = Depends(get_current_user),
    use_case: SearchDriveFoldersUseCase = Depends(get_search_drive_folders_use_case),
) -> DriveFolderPageResponse:
    page = await use_case.execute(user_id=user.id, query=q, page_token=page_token)
    return DriveFolderPageResponse(
        folders=[DriveFolderResponse(id=f.id, name=f.name) for f in page.folders],
        nextPageToken=page.next_page_token,
    )
