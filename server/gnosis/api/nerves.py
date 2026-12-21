from fastapi import APIRouter, HTTPException, status

from gnosis.api.deps import DbSession, SessionAuth, WriteAuth
from gnosis.schemas.nerves import (
    NerveEditRequest,
    NerveResponse,
    NerveRestoreRequest,
    NerveVersionResponse,
)
from gnosis.services.nerves import (
    NerveNotFoundError,
    NerveVersionConflict,
    NerveVersionNotFoundError,
    edit_nerve,
    list_nerves,
    nerve_versions,
    restore_nerve,
)

router = APIRouter(prefix="/api")


@router.get("/nerves", response_model=list[NerveResponse])
def list_nerves_route(_auth: SessionAuth, db: DbSession) -> list[NerveResponse]:
    return [NerveResponse.model_validate(item) for item in list_nerves(db)]


@router.patch("/nerves/{nerve_id}", response_model=NerveResponse)
def edit_nerve_route(
    nerve_id: str,
    payload: NerveEditRequest,
    auth: WriteAuth,
    db: DbSession,
) -> NerveResponse:
    changes = payload.model_dump(exclude_unset=True)
    expected_version = changes.pop("expected_version")
    try:
        item = edit_nerve(
            db,
            nerve_id,
            changes,
            expected_version=expected_version,
            actor=auth.account_id,
        )
    except NerveNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="nerve not found"
        ) from None
    except NerveVersionConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    db.commit()
    return NerveResponse.model_validate(item)


@router.get("/nerves/{nerve_id}/versions", response_model=list[NerveVersionResponse])
def nerve_versions_route(
    nerve_id: str,
    _auth: SessionAuth,
    db: DbSession,
) -> list[NerveVersionResponse]:
    try:
        items = nerve_versions(db, nerve_id)
    except NerveNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="nerve not found"
        ) from None
    return [NerveVersionResponse.model_validate(item) for item in items]


@router.post("/nerves/{nerve_id}/restore", response_model=NerveResponse)
def restore_nerve_route(
    nerve_id: str,
    payload: NerveRestoreRequest,
    auth: WriteAuth,
    db: DbSession,
) -> NerveResponse:
    try:
        item = restore_nerve(
            db,
            nerve_id,
            payload.version,
            expected_version=payload.expected_version,
            actor=auth.account_id,
        )
    except NerveNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="nerve not found"
        ) from None
    except NerveVersionNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="version not found"
        ) from None
    except NerveVersionConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    db.commit()
    return NerveResponse.model_validate(item)
