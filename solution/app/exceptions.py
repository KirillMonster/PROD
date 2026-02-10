from fastapi import Request
from fastapi.responses import JSONResponse
import uuid
from datetime import datetime, UTC

from app.enums import StatusEnums, StatusCodes


class ServiceException(Exception):
    def __init__(self,
                 status: StatusEnums,
                 message: str = None,
                 details: dict = None,
                 field_errors: list[dict] = None,
                 code: str = None):
        self.status = status
        self.message = message
        self.details = details
        self.field_errors = field_errors
        self.code = code

async def api_exception_handler(request: Request, exc: ServiceException):
    status_data = StatusCodes.get(exc.status, {})
    error_code = exc.code if exc.code else exc.status.name
    
    content = {
            "code": error_code,
            "message": exc.message or status_data.get('message', 'Error'),
            "traceId": str(uuid.uuid4()),
            "timestamp": datetime.now(UTC).isoformat() + "Z",
            "path": request.url.path,
            "details": exc.details or {}
        }
    if exc.details:
        content |= { "details": exc.details}
    if exc.field_errors:
        content |= {"fieldErrors": exc.field_errors}
    return JSONResponse(
        status_code=exc.status.value,
        content=content
    )