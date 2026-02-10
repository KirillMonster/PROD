from fastapi import Request
import jwt
from app.config import settings
from app.exceptions import ServiceException
from app.enums import StatusEnums


async def get_current_user_token(request: Request) -> dict:
	auth = request.headers.get("Authorization")
	if not auth:
		raise ServiceException(status=StatusEnums.UNAUTHORIZED)
	try:
		scheme, token = auth.split()
		if scheme.lower() != "bearer":
			raise ServiceException(status=StatusEnums.UNAUTHORIZED)
		
		payload = jwt.decode(token, settings.RANDOM_SECRET, algorithms=["HS256"])
		return payload
	except Exception:
		raise ServiceException(status=StatusEnums.UNAUTHORIZED)