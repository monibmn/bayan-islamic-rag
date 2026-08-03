from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.schemas import (
    AuthResponse,
    AuthSessionOut,
    CsrfResponse,
    LoginRequest,
    RegisterRequest,
    UserOut,
    UserPreferences,
)
from app.config import get_settings
from app.database.models import AuthSession, User
from app.database.session import get_db
from app.services.security import (
    TokenPair,
    create_token_pair,
    decode_token,
    generate_csrf_token,
    hash_password,
    hash_secret,
    verify_password,
)
from app.services.translation_service import normalize_language

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


def user_to_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        preferred_language=user.preferred_language,
        subscription_status=user.subscription_status,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _client_hash(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    return hashlib.sha256(f"{settings.api_key_pepper}:{host}".encode()).hexdigest()


def _set_cookie(response: Response, name: str, value: str, max_age: int, httponly: bool) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        httponly=httponly,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        path="/",
    )


def _persist_session(db: Session, request: Request, user: User, pair: TokenPair) -> None:
    now = datetime.now(UTC)
    active_sessions = db.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        )
        .order_by(AuthSession.created_at.asc())
    ).all()
    # Keep at most twenty refresh sessions per account; prune oldest first.
    for old_session in active_sessions[: max(0, len(active_sessions) - 19)]:
        old_session.revoked_at = now
    db.add(
        AuthSession(
            user_id=user.id,
            jti_hash=hash_secret(pair.refresh_jti),
            user_agent=request.headers.get("user-agent", "")[:500],
            ip_hash=_client_hash(request),
            expires_at=pair.refresh_expires_at,
        )
    )


def _auth_response(response: Response, user: User, pair: TokenPair, csrf: str) -> AuthResponse:
    _set_cookie(
        response, settings.access_cookie_name, pair.access_token, settings.access_token_minutes * 60, True
    )
    _set_cookie(
        response, settings.refresh_cookie_name, pair.refresh_token, settings.refresh_token_days * 86400, True
    )
    _set_cookie(response, settings.csrf_cookie_name, csrf, settings.refresh_token_days * 86400, False)
    return AuthResponse(
        expires_in=settings.access_token_minutes * 60,
        csrf_token=csrf,
        user=user_to_out(user),
    )


def _clear_auth_cookies(response: Response) -> None:
    for name in (settings.access_cookie_name, settings.refresh_cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(name, path="/", domain=settings.cookie_domain)


@router.get("/csrf", response_model=CsrfResponse)
def csrf(response: Response) -> CsrfResponse:
    token = generate_csrf_token()
    _set_cookie(response, settings.csrf_cookie_name, token, settings.refresh_token_days * 86400, False)
    return CsrfResponse(csrf_token=token)


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    identifier_email = str(payload.email).casefold()
    duplicate = db.scalar(
        select(User.id).where(
            or_(
                func.lower(User.username) == payload.username.casefold(),
                func.lower(User.email) == identifier_email,
            )
        )
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="Username or email already exists")
    user = User(
        username=payload.username,
        email=identifier_email,
        password_hash=hash_password(payload.password),
        role="user",
        preferred_language=normalize_language(payload.preferred_language),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username or email already exists") from exc
    pair = create_token_pair(user)
    _persist_session(db, request, user, pair)
    db.commit()
    db.refresh(user)
    return _auth_response(response, user, pair, generate_csrf_token())


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    identifier = payload.username_or_email.casefold()
    user = db.scalar(
        select(User).where(or_(func.lower(User.username) == identifier, func.lower(User.email) == identifier))
    )
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if user.password_hash.startswith("pbkdf2_sha256$"):
        user.password_hash = hash_password(payload.password)
    pair = create_token_pair(user)
    _persist_session(db, request, user, pair)
    db.commit()
    return _auth_response(response, user, pair, generate_csrf_token())


@router.post("/refresh", response_model=AuthResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    token = request.cookies.get(settings.refresh_cookie_name)
    payload = decode_token(token or "", "refresh")
    if not payload:
        raise HTTPException(status_code=401, detail="Refresh session is invalid")
    session = db.scalar(select(AuthSession).where(AuthSession.jti_hash == hash_secret(payload["jti"])))
    now = datetime.now(UTC)
    if session and session.revoked_at is not None:
        # A rotated refresh token was replayed. Revoke every remaining session for this user.
        for active_session in db.scalars(
            select(AuthSession).where(
                AuthSession.user_id == session.user_id,
                AuthSession.revoked_at.is_(None),
            )
        ):
            active_session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token reuse detected; sessions revoked")
    expires_at = session.expires_at if session else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if not session or not expires_at or expires_at <= now or not session.user.is_active:
        raise HTTPException(status_code=401, detail="Refresh session is invalid")
    session.revoked_at = now
    session.last_used_at = now
    pair = create_token_pair(session.user)
    _persist_session(db, request, session.user, pair)
    db.commit()
    return _auth_response(response, session.user, pair, generate_csrf_token())


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    token = request.cookies.get(settings.refresh_cookie_name)
    payload = decode_token(token or "", "refresh")
    if payload:
        session = db.scalar(select(AuthSession).where(AuthSession.jti_hash == hash_secret(payload["jti"])))
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(UTC)
            db.commit()
    _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/sessions", response_model=list[AuthSessionOut])
def sessions(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuthSessionOut]:
    refresh = decode_token(request.cookies.get(settings.refresh_cookie_name, ""), "refresh")
    current_hash = hash_secret(refresh["jti"]) if refresh else None
    rows = db.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(UTC),
        )
        .order_by(AuthSession.created_at.desc())
        .limit(100)
    ).all()
    return [
        AuthSessionOut(
            id=row.id,
            user_agent=row.user_agent,
            expires_at=row.expires_at,
            last_used_at=row.last_used_at,
            created_at=row.created_at,
            current=row.jti_hash == current_hash,
        )
        for row in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204, response_class=Response)
def revoke_session(
    session_id: int,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    row = db.get(AuthSession, session_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    row.revoked_at = datetime.now(UTC)
    db.commit()
    refresh = decode_token(request.cookies.get(settings.refresh_cookie_name, ""), "refresh")
    if refresh and row.jti_hash == hash_secret(refresh["jti"]):
        _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.post("/logout-all", status_code=204, response_class=Response)
def logout_all(
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    now = datetime.now(UTC)
    for row in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
        row.revoked_at = now
    db.commit()
    _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return user_to_out(user)


@router.patch("/me/preferences", response_model=UserOut)
def update_preferences(
    payload: UserPreferences,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    user.preferred_language = normalize_language(payload.preferred_language)
    db.commit()
    db.refresh(user)
    return user_to_out(user)
