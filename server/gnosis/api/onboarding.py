from fastapi import APIRouter, HTTPException, status

from gnosis.api.deps import DbSession, WriteAuth
from gnosis.schemas.onboarding import (
    OnboardingConfirmRequest,
    OnboardingConfirmResponse,
    OnboardingPreview,
    OnboardingRequest,
)
from gnosis.services.onboarding import (
    OnboardingConflictError,
    OnboardingSelectionError,
    build_preview,
    confirm_onboarding,
)

router = APIRouter(prefix="/api")


@router.post("/onboarding", response_model=OnboardingPreview)
def onboarding_preview_route(
    payload: OnboardingRequest,
    _auth: WriteAuth,
) -> OnboardingPreview:
    return build_preview(payload.name, payload.path, payload.answers)


@router.post("/onboarding/confirm", response_model=OnboardingConfirmResponse)
def onboarding_confirm_route(
    payload: OnboardingConfirmRequest,
    auth: WriteAuth,
    db: DbSession,
) -> OnboardingConfirmResponse:
    try:
        response = confirm_onboarding(
            db,
            name=payload.name,
            path=payload.path,
            answers=payload.answers,
            selected=payload.selected,
            actor=auth.account_id,
        )
    except OnboardingSelectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from None
    except OnboardingConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    db.commit()
    return response
