from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.enums import StatusEnums
from app.exceptions import ServiceException
from app.models import User
from app.schemas import AuthResponse, RegisterRequest, LoginRequest
from app.security import create_access_token, get_password_hash, verify_password

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", status_code=201, response_model=AuthResponse)
async def register(payload: RegisterRequest,
                   db: AsyncSession = Depends(get_db)):
	resp = await db.execute(select(User).where(User.email == payload.email))
	if resp.scalar_one_or_none():
		raise ServiceException(
			status=StatusEnums.EMAIL_ALREADY_EXISTS,
			details={"field": "email", "value": payload.email}
		)
	
	password_hash = get_password_hash(payload.password)
	
	new_user = User(
		email=payload.email,
		password_hash=password_hash,
		full_name=payload.full_name,
		role="USER",
		is_active=True,
		age=payload.age,
		region=payload.region,
		gender=payload.gender.value if payload.gender else None,
		marital_status=payload.marital_status.value if payload.marital_status else None
	)
	
	db.add(new_user)
	await db.commit()
	await db.refresh(new_user)
	
	token, expires_in = create_access_token(user_id=new_user.id, role=new_user.role)
	
	return AuthResponse(
		access_token=token,
		expires_in=expires_in,
		user=new_user
	)


@router.post("/login", status_code=200, response_model=AuthResponse)
async def login(
		body: LoginRequest,
		db: AsyncSession = Depends(get_db)
):
	result = await db.execute(select(User).where(User.email == body.email))
	user = result.scalar_one_or_none()
	
	if not user or not verify_password(body.password, user.password_hash):
		raise ServiceException(status=StatusEnums.UNAUTHORIZED)
	
	if not user.is_active:
		raise ServiceException(status=StatusEnums.USER_INACTIVE)
	
	token, expires_in = create_access_token(user_id=user.id, role=user.role)
	
	return AuthResponse(
		access_token=token,
		expires_in=expires_in,
		user=user
	)