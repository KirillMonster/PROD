import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, Request, Query, Response
from pydantic import ValidationError
from sqlalchemy import select, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.enums import StatusEnums
from app.exceptions import ServiceException
from app.models import Transaction, FraudRule, User
from app.schemas import (
	TransactionCreateRequest,
	TransactionDecision,
	PagedTransactions,
	TransactionBatchCreateRequest,
	TransactionBatchResult,
	TransactionBatchResultItem,
	UserRole,
	ApiErrorSchema
)
from app.utils import get_current_user_token
from app.dsl import evaluate_rule

router = APIRouter(prefix="/transactions", tags=["Transactions"])


async def _process_transaction_logic(
		db: AsyncSession,
		tx_dto: TransactionCreateRequest,
		requester_data: dict,
		rules: List[FraudRule]
) -> TransactionDecision:
	requester_role = requester_data["role"]
	requester_id = requester_data["sub"]
	
	if requester_role == UserRole.ADMIN:
		target_user_id = tx_dto.user_id
		if not target_user_id:
			raise ServiceException(status=StatusEnums.VALIDATION_FAILED,
			                       message="Для ADMIN поле userId обязательно",
			                       field_errors=[{"field": "userId", "issue": "Field is required for ADMIN"}])
	else:
		target_user_id = requester_id
	
	user = await db.get(User, target_user_id)
	if not user:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message="Пользователь не найден",
		                       details={"userId": target_user_id})
	if not user.is_active:
		raise ServiceException(status=StatusEnums.USER_INACTIVE, message="Пользователь деактивирован")
	
	user_context = {"age": user.age, "region": user.region}
	tx_context = tx_dto.model_dump(exclude_none=True)
	
	results = []
	is_fraud = False
	
	for rule in rules:
		try:
			matched, description = evaluate_rule(rule.dsl_expression, tx_context, user_context)
		except Exception as e:
			matched = False
			description = f"Internal rule error: {str(e)}"
		
		if matched:
			is_fraud = True
		
		results.append({
			"ruleId": rule.id,
			"ruleName": rule.name,
			"priority": rule.priority,
			"matched": matched,
			"description": description,
			"enabled": True
		})
	
	status = "DECLINED" if is_fraud else "APPROVED"
	
	ts = tx_dto.timestamp
	if ts.tzinfo is not None:
		ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
	
	new_tx = Transaction(
		id=str(uuid.uuid4()),
		user_id=user.id,
		amount=tx_dto.amount,
		currency=tx_dto.currency,
		status=status,
		is_fraud=is_fraud,
		timestamp=ts,
		merchant_id=tx_dto.merchant_id,
		merchant_category_code=tx_dto.merchant_category_code,
		ip_address=tx_dto.ip_address,
		device_id=tx_dto.device_id,
		channel=tx_dto.channel,
		location=tx_dto.location.model_dump() if tx_dto.location else None,
		metadata_field=tx_dto.metadata,
		rule_results=results,
		created_at=datetime.now(timezone.utc).replace(tzinfo=None)
	)
	db.add(new_tx)
	await db.flush()
	await db.refresh(new_tx)
	
	return TransactionDecision(transaction=new_tx, rule_results=results)


@router.post("/batch", status_code=201, response_model=TransactionBatchResult)
async def create_transaction_batch(
		payload: TransactionBatchCreateRequest,
		request: Request,
		db: AsyncSession = Depends(get_db)
):
	token_data = await get_current_user_token(request)
	results = []
	has_errors = False
	
	rules_res = await db.execute(
		select(FraudRule)
		.where(FraudRule.enabled.is_(True))
		.order_by(FraudRule.priority.asc(), FraudRule.id.asc())
	)
	rules = rules_res.scalars().all()
	
	for i, raw_item in enumerate(payload.items):
		try:
			async with db.begin_nested():
				try:
					dto = TransactionCreateRequest(**raw_item)
				except ValidationError as ve:
					raise ServiceException(
						status=StatusEnums.VALIDATION_FAILED,
						message="Ошибка валидации",
						details=None,
						field_errors=[
							{
								'field': '.'.join(str(loc) for loc in err['loc']),
								'issue': err['msg'],
								'rejectedValue': err.get('input')
							}
							for err in ve.errors()
						]
					)
				
				decision = await _process_transaction_logic(db, dto, token_data, rules)
				results.append(TransactionBatchResultItem(index=i, decision=decision))
		
		except ServiceException as e:
			has_errors = True
			details = e.details or {}
			if e.field_errors:
				details["fieldErrors"] = e.field_errors
			
			err_schema = ApiErrorSchema(
				code=e.status.name,
				message=e.message,
				trace_id=str(uuid.uuid4()),
				timestamp=datetime.now(timezone.utc),
				path=request.url.path,
				details=details if details else None
			)
			results.append(TransactionBatchResultItem(index=i, error=err_schema))
		
		except Exception as e:
			has_errors = True
			err_schema = ApiErrorSchema(
				code="INTERNAL_SERVER_ERROR",
				message=f"Внутренняя ошибка: {str(e)}",
				trace_id=str(uuid.uuid4()),
				timestamp=datetime.now(timezone.utc),
				path=request.url.path
			)
			results.append(TransactionBatchResultItem(index=i, error=err_schema))
	
	await db.commit()
	
	status_code = 207 if has_errors else 201
	
	return Response(
		content=TransactionBatchResult(items=results).model_dump_json(by_alias=True, exclude_none=True),
		status_code=status_code,
		media_type="application/json"
	)


@router.post("", status_code=201, response_model=TransactionDecision)
async def create_transaction(
		tx_dto: TransactionCreateRequest,
		request: Request,
		db: AsyncSession = Depends(get_db)
):
	token_data = await get_current_user_token(request)
	
	rules_res = await db.execute(
		select(FraudRule)
		.where(FraudRule.enabled.is_(True))
		.order_by(FraudRule.priority.asc(), FraudRule.id.asc())
	)
	rules = rules_res.scalars().all()
	
	decision = await _process_transaction_logic(db, tx_dto, token_data, rules)
	await db.commit()
	return decision


@router.get("", response_model=PagedTransactions)
async def get_transactions(
		request: Request,
		db: AsyncSession = Depends(get_db),
		page: int = 0,
		size: int = 20,
		userId: Optional[str] = None,
		status: Optional[str] = None,
		isFraud: Optional[bool] = None,
		from_: Optional[datetime] = Query(None, alias="from"),
		to: Optional[datetime] = None
):
	if page < 0:
		raise ServiceException(status=StatusEnums.VALIDATION_FAILED, field_errors=[
			{'field': 'page', 'issue': 'must be >= 0', 'rejectedValue': page}
		])
	if size < 1 or size > 100:
		raise ServiceException(status=StatusEnums.VALIDATION_FAILED, field_errors=[
			{'field': 'size', 'issue': 'must be >= 1 and <= 100', 'rejectedValue': size}
		])
	
	token_data = await get_current_user_token(request)
	requester_id = token_data["sub"]
	requester_role = token_data["role"]
	
	query = select(Transaction)
	
	if requester_role == UserRole.USER:
		query = query.where(Transaction.user_id == requester_id)
	elif userId:
		query = query.where(Transaction.user_id == userId)
	
	if status: query = query.where(Transaction.status == status)
	if isFraud is not None: query = query.where(Transaction.is_fraud == isFraud)
	
	if not to:
		to = datetime.now(timezone.utc).replace(tzinfo=None)
	else:
		if to.tzinfo is None:
			to = to.replace(tzinfo=timezone.utc)
		to = to.astimezone(timezone.utc).replace(tzinfo=None)
	
	if not from_:
		from_ = to - timedelta(days=90)
	else:
		if from_.tzinfo is None:
			from_ = from_.replace(tzinfo=timezone.utc)
		from_ = from_.astimezone(timezone.utc).replace(tzinfo=None)
	
	query = query.where(Transaction.timestamp >= from_)
	query = query.where(Transaction.timestamp < to)
	
	count_query = select(func.count()).select_from(query.subquery())
	total = (await db.execute(count_query)).scalar() or 0
	
	query = query.order_by(desc(Transaction.timestamp)).offset(page * size).limit(size)
	items = (await db.execute(query)).scalars().all()
	
	return {"items": items, "total": total, "page": page, "size": size}


@router.get("/{id}", response_model=TransactionDecision)
async def get_transaction_by_id(id: str, request: Request, db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	tx = await db.get(Transaction, id)
	if not tx:
		raise ServiceException(status=StatusEnums.NOT_FOUND, message="Транзакция не найдена")
	
	if token_data["role"] == UserRole.USER and tx.user_id != token_data["sub"]:
		raise ServiceException(status=StatusEnums.FORBIDDEN, message="Нет доступа к данной транзакции")
	
	return TransactionDecision(transaction=tx, rule_results=tx.rule_results)