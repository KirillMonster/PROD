from fastapi import APIRouter, Depends, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.enums import StatusEnums
from app.exceptions import ServiceException
from app.models import User
from app.schemas import UserRole, UserResponse, UserCreateRequest, UserUpdateRequest
from app.security import get_password_hash
from app.utils import get_current_user_token

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", status_code=200)
async def get_users(request: Request,
                    db: AsyncSession = Depends(get_db),
                    page: int = 0,
                    size: int = 20):
	if page < 0:
		raise ServiceException(status=StatusEnums.VALIDATION_FAILED, field_errors=[
			{
				'field': 'page',
				"issue": "must be >= 0",
                "rejectedValue": page
			}
		])
	if size < 1 or size > 100:
		raise ServiceException(status=StatusEnums.VALIDATION_FAILED, field_errors=[
			{
				'field': 'size',
				"issue": "must be >= 1 and <= 100",
				"rejectedValue": size
			}
		])
	
	
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	total = (await db.execute(select(func.count()).select_from(User))).scalar() or 0
	
	query = select(User).order_by(User.created_at.asc()).offset(page * size).limit(size)
	result = await db.execute(query)
	users = result.scalars().all()
	
	return {
		'items': users,
		'total': total,
		'page': page,
		'size': size
	}


@router.post("", response_model=UserResponse, status_code=201)
async def post_users(payload: UserCreateRequest,
                     request: Request,
                     db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	existing = await db.execute(select(User).where(User.email == payload.email))
	if existing.scalar_one_or_none():
		raise ServiceException(
			status=StatusEnums.EMAIL_ALREADY_EXISTS,
			details={"field": "email", "value": payload.email}
		)
	
	password_hash = get_password_hash(payload.password)
	
	new_user = User(
		email=payload.email,
		password_hash=password_hash,
		full_name=payload.full_name,
		role=payload.role.value,
		is_active=True,
		age=payload.age,
		region=payload.region,
		gender=payload.gender.value if payload.gender else None,
		marital_status=payload.marital_status.value if payload.marital_status else None
	)
	db.add(new_user)
	await db.commit()
	await db.refresh(new_user)
	
	return new_user


@router.get("/me", response_model=UserResponse)
async def get_me(request: Request, db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	user_id = token_data['sub']
	
	result = await db.execute(select(User).where(User.id == user_id))
	user = result.scalar_one_or_none()
	
	if user is None:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Пользователь не найден',
		                       details={"userId": user_id})
	if not user.is_active:
		raise ServiceException(status=StatusEnums.USER_INACTIVE, message="Пользователь деактивирован")
	return user


@router.put("/me", response_model=UserResponse, status_code=200)
async def put_me(payload: UserUpdateRequest,
                 request: Request,
                 db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	user_id = token_data['sub']
	
	if token_data['role'] != UserRole.ADMIN:
		if payload.role is not None or payload.is_active is not None:
			raise ServiceException(status=StatusEnums.FORBIDDEN, message="Вы не можете изменить роль или статус")
	
	result = await db.execute(select(User).where(User.id == user_id))
	user = result.scalar_one_or_none()
	
	if not user:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Пользователь не найден',
		                       details={"userId": user_id})
	if not user.is_active:
		raise ServiceException(status=StatusEnums.USER_INACTIVE, message="Пользователь деактивирован")
	_update_user_fields(user, payload, is_admin=False)
	
	await db.commit()
	await db.refresh(user)
	return user


@router.get("/{user_id}", response_model=UserResponse, status_code=200)
async def get_user_by_id(user_id: str,
                         request: Request,
                         db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	is_admin = token_data['role'] == UserRole.ADMIN
	if not is_admin:
		if user_id != token_data['sub']:
			raise ServiceException(status=StatusEnums.FORBIDDEN,
			                       message='Вы не можете смотреть других пользователей',
			                       details={"userId": user_id})
	
	result = await db.execute(select(User).where(User.id == user_id))
	user = result.scalar_one_or_none()
	
	if not user:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Пользователь не найден',
		                       details={"userId": user_id})
	if not is_admin and not user.is_active:
		raise ServiceException(status=StatusEnums.USER_INACTIVE, message="Пользователь деактивирован")
	return user


@router.put("/{user_id}", response_model=UserResponse)
async def put_user_by_id(user_id: str,
                         payload: UserUpdateRequest,
                         request: Request,
                         db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	
	is_admin = token_data['role'] == UserRole.ADMIN
	if not is_admin:
		if user_id != token_data['sub']:
			raise ServiceException(status=StatusEnums.FORBIDDEN)
		if payload.role is not None or payload.is_active is not None:
			raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	result = await db.execute(select(User).where(User.id == user_id))
	user = result.scalar_one_or_none()
	
	if not user:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Пользователь не найден',
		                       details={"userId": user_id})
	if not user.is_active:
		raise ServiceException(status=StatusEnums.USER_INACTIVE, message="Пользователь деактивирован")
	_update_user_fields(user, payload, is_admin=is_admin)
	
	await db.commit()
	await db.refresh(user)
	return user


@router.delete("/{user_id}", status_code=204)
async def delete_user(user_id: str,
                      request: Request,
                      db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	result = await db.execute(select(User).where(User.id == user_id))
	user = result.scalar_one_or_none()
	
	if not user:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Пользователь не найден',
		                       details={"userId": user_id})
	
	user.is_active = False
	
	await db.commit()



def _update_user_fields(user: User, payload: UserUpdateRequest, is_admin: bool):
	user.full_name = payload.full_name
	user.age = payload.age
	user.region = payload.region
	
	user.gender = payload.gender.value if payload.gender else None
	user.marital_status = payload.marital_status.value if payload.marital_status else None
	
	if is_admin:
		if payload.role is not None:
			user.role = payload.role.value
		if payload.is_active is not None:
			user.is_active = payload.is_active
			