import uuid
from contextlib import asynccontextmanager
from datetime import datetime, UTC

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.enums import StatusCodes, StatusEnums
from app.exceptions import ServiceException, api_exception_handler
from app.init_db import init_db
from app.routers import auth, users, rules, transactions, statistics


@asynccontextmanager
async def lifespan(app: FastAPI):
	await init_db()
	try:
		yield
	finally:
		pass

app = FastAPI(title="Antifraud Service", lifespan=lifespan)

api_prefix = "/api/v1"

app.include_router(auth.router, prefix=api_prefix)
app.include_router(users.router, prefix=api_prefix)
app.include_router(transactions.router, prefix=api_prefix)
app.include_router(rules.router, prefix=api_prefix)
app.include_router(statistics.router, prefix=api_prefix)

app.add_exception_handler(ServiceException, api_exception_handler)


# @app.exception_handler(RequestValidationError)
# async def validation_exception_handler(request: Request, exc: RequestValidationError):
# 	errors = []
# 	for err in exc.errors():
# 		field = ".".join(str(x) for x in err["loc"][1:])
# 		errors.append({"field": field, "issue": err["msg"], "rejectedValue": None})
#
# 	return JSONResponse(
# 		status_code=422,
# 		content={
# 			"code": "VALIDATION_FAILED",
# 			"message": "Validation error",
# 			"traceId": str(uuid.uuid4()),
# 			"timestamp": datetime.now(UTC).isoformat() + "Z",
# 			"path": request.url.path,
# 			"fieldErrors": errors
# 		}
# 	)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
	errors = []
	for err in exc.errors():
		loc_items = err["loc"]
		if len(loc_items) > 1 and loc_items[0] in ("body", "query", "path"):
			field = ".".join(str(x) for x in loc_items[1:])
		else:
			field = ".".join(str(x) for x in loc_items)
		
		rejected_value = err.get("input")
		
		errors.append({
			"field": field,
			"issue": err["msg"],
			"rejectedValue": rejected_value
		})
	
	return JSONResponse(
		status_code=422,
		content={
			"code": "VALIDATION_FAILED",
			"message": StatusCodes[StatusEnums.VALIDATION_FAILED]['message'],
			"traceId": str(uuid.uuid4()),
			"timestamp": datetime.now(UTC).isoformat() + "Z",
			"path": request.url.path,
			"fieldErrors": errors
		}
	)

# TODO: REMOVE ME
# @app.post("/api/v1/db/erase")
# async def erase_db():
# 	async with AsyncSessionLocal() as session:
# 		await session.execute(text("TRUNCATE TABLE transactions, fraud_rules, users RESTART IDENTITY CASCADE"))
# 		await session.commit()
# 		await create_initial_admin()
# 	return {"status": "erased"}

@app.get("/api/v1/ping")
async def ping():
	return {"status": "ok"}