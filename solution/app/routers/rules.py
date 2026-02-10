from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.enums import StatusEnums
from app.exceptions import ServiceException
from app.models import FraudRule
from app.schemas import (
	UserRole,
	FraudRuleCreateRequest,
	FraudRuleUpdateRequest,
	FraudRuleResponse,
	DslValidateRequest,
	DslValidateResponse
)
from app.utils import get_current_user_token
from app.dsl import validate_dsl

router = APIRouter(prefix="/fraud-rules", tags=["FraudRules"])


@router.get("", response_model=list[FraudRuleResponse], status_code=200)
async def get_rules(request: Request,
                    db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	result = await db.execute(select(FraudRule).order_by(FraudRule.priority.asc(), FraudRule.id.asc()))
	rules = result.scalars().all()
	
	return rules


@router.post("", response_model=FraudRuleResponse, status_code=201)
async def create_rule(payload: FraudRuleCreateRequest,
                      request: Request,
                      db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	resp = await db.execute(select(FraudRule).where(FraudRule.name == payload.name))
	if resp.scalar_one_or_none():
		raise ServiceException(
			status=StatusEnums.RULE_NAME_ALREADY_EXISTS,
			details={"field": "name", "value": payload.name}
		)
	
	new_rule = FraudRule(
		name=payload.name,
		description=payload.description,
		dsl_expression=payload.dsl_expression,
		enabled=payload.enabled,
		priority=payload.priority,
	)
	db.add(new_rule)
	await db.commit()
	await db.refresh(new_rule)
	return new_rule


@router.post("/validate", response_model=DslValidateResponse, status_code=200)
async def validate_rule_expression(payload: DslValidateRequest,
                                   request: Request):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	result = validate_dsl(payload.dsl_expression)
	return result


@router.get("/{rule_id}", response_model=FraudRuleResponse, status_code=200)
async def get_rule_by_id(rule_id: str,
                         request: Request,
                         db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	resp = await db.execute(select(FraudRule).where(FraudRule.id == rule_id))
	rule = resp.scalar_one_or_none()
	
	if rule is None:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Правило не найдено',
		                       details={"ruleId": rule_id})
	
	return rule


@router.put("/{rule_id}", response_model=FraudRuleResponse, status_code=200)
async def update_rule(rule_id: str,
                      payload: FraudRuleUpdateRequest,
                      request: Request,
                      db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	resp = await db.execute(select(FraudRule).where(FraudRule.id == rule_id))
	rule = resp.scalar_one_or_none()
	if rule is None:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Правило не найдено',
		                       details={"ruleId": rule_id})
	
	if payload.name != rule.name:
		name_check = await db.execute(select(FraudRule).where(FraudRule.name == payload.name))
		if name_check.scalar_one_or_none():
			raise ServiceException(
				status=StatusEnums.RULE_NAME_ALREADY_EXISTS,
				details={"field": "name", "value": payload.name}
			)
	
	rule.name = payload.name
	rule.description = payload.description
	rule.dsl_expression = payload.dsl_expression
	rule.enabled = payload.enabled
	rule.priority = payload.priority
	
	await db.commit()
	await db.refresh(rule)
	return rule


@router.delete("/{rule_id}", status_code=204)
async def delete_rule(rule_id: str,
                      request: Request,
                      db: AsyncSession = Depends(get_db)):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	result = await db.execute(select(FraudRule).where(FraudRule.id == rule_id))
	rule = result.scalar_one_or_none()
	
	if not rule:
		raise ServiceException(status=StatusEnums.NOT_FOUND,
		                       message='Правило не найдено',
		                       details={"ruleId": rule_id})
	
	if rule.enabled:
		rule.enabled = False
		await db.commit()
