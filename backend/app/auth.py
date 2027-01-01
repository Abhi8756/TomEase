"""
Authentication router — JWT-based auth for website + mobile app shared accounts.
Routes:
  POST /auth/register  — Create account
  POST /auth/login     — Get access + refresh token
  POST /auth/refresh   — Get new access token
  GET  /auth/me        — Get current user profile
"""
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from sqlalchemy import Column, String, Integer, DateTime, Enum as SQLEnum
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime, timedelta
from typing import Optional
import uuid
import os
import re

import bcrypt
from jose import jwt, JWTError

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)

_DEV_SECRET = "tomease-local-development-secret-not-for-production"
IS_PRODUCTION = bool(os.getenv("RENDER")) or os.getenv("ENVIRONMENT") == "production"
SECRET_KEY = os.getenv("JWT_SECRET_KEY") or _DEV_SECRET
if IS_PRODUCTION and (len(SECRET_KEY) < 32 or SECRET_KEY == _DEV_SECRET or "change" in SECRET_KEY.lower()):
    raise RuntimeError("Set JWT_SECRET_KEY to a long random value (at least 32 characters) before running in production.")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24        # 1 day
REFRESH_TOKEN_EXPIRE_DAYS = 30

# ── Pydantic models ──────────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str

class LoginRequest(BaseModel):
    email: str
    password: str

class RefreshRequest(BaseModel):
    refresh_token: str

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    created_at: str

from .database import database as db

def _hash_password(pw: str) -> str:
    # bcrypt only uses the first 72 bytes
    return bcrypt.hashpw(pw.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")

def _verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode("utf-8")[:72], hashed.encode("utf-8"))
    except ValueError:
        return False

def _create_token(data: dict, expires_delta: timedelta) -> str:
    return jwt.encode({**data, "exp": datetime.utcnow() + expires_delta}, SECRET_KEY, algorithm=ALGORITHM)

def _decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(401, "Invalid or expired token")

def _issue_tokens(email: str, role: str) -> "TokenResponse":
    return TokenResponse(
        access_token=_create_token({"sub": email, "role": role}, timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)),
        refresh_token=_create_token({"sub": email, "type": "refresh"}, timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)),
    )

async def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer)):
    if not credentials:
        raise HTTPException(401, "Not authenticated")
    payload = _decode_token(credentials.credentials)
    email = payload.get("sub")
    if not email or payload.get("type") == "refresh":
        raise HTTPException(401, "Invalid token format")
    
    user = await db.get_user_by_email(email)
    if not user:
        raise HTTPException(401, "User not found")
    return user

# ── Routes ───────────────────────────────────────────────────────────────────
@router.post("/register", response_model=TokenResponse)
async def register(req: RegisterRequest):
    email = req.email.strip().lower()
    name = req.name.strip()
    if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter your name and a valid email address")
    if await db.get_user_by_email(email):
        raise HTTPException(400, "Email already registered")
    if len(req.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")

    # Admin is whoever you name in ADMIN_EMAIL, not whoever registers first.
    role = "admin" if email == os.getenv("ADMIN_EMAIL", "").strip().lower() else "user"
    await db.create_user(
        user_id=str(uuid.uuid4()),
        email=email,
        name=name,
        password_hash=_hash_password(req.password),
        role=role
    )
    return _issue_tokens(email, role)

@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest):
    user = await db.get_user_by_email(req.email)
    if not user or not _verify_password(req.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    return _issue_tokens(user["email"], user["role"])

@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(req: RefreshRequest):
    payload = _decode_token(req.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(401, "Invalid refresh token")
    email = payload.get("sub")
    
    user = await db.get_user_by_email(email)
    if not user:
        raise HTTPException(401, "User not found")

    return _issue_tokens(user["email"], user["role"])

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    return UserResponse(
        id=current_user["id"],
        name=current_user["name"],
        email=current_user["email"],
        role=current_user["role"],
        created_at=current_user["created_at"],
    )
