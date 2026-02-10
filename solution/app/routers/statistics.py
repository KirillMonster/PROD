from datetime import datetime, timedelta, timezone
from typing import Optional, List
from collections import defaultdict

from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy import select, func, desc, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.enums import StatusEnums
from app.exceptions import ServiceException
from app.models import Transaction, User
from app.schemas import (
	UserRole, StatsOverview, TransactionsTimeSeries, TransactionsTimePoint,
	MerchantRiskStats, MerchantRiskRow, RuleMatchStats, RuleMatchRow,
	UserRiskProfile
)
from app.utils import get_current_user_token

router = APIRouter(prefix="/stats", tags=["Statistics"])


def _check_admin(token_data):
	if token_data['role'] != UserRole.ADMIN:
		raise ServiceException(status=StatusEnums.FORBIDDEN)


def _get_default_range(from_, to, days=30):
	now = datetime.now(timezone.utc).replace(tzinfo=None)
	if not to:
		to = now
	else:
		if to.tzinfo is not None:
			to = to.astimezone(timezone.utc).replace(tzinfo=None)
	
	if not from_:
		from_ = to - timedelta(days=days)
	else:
		if from_.tzinfo is not None:
			from_ = from_.astimezone(timezone.utc).replace(tzinfo=None)
	
	if from_ >= to:
		raise ServiceException(status=StatusEnums.VALIDATION_FAILED, message="'from' must be less than 'to'")
	if (to - from_).days > 90:
		raise ServiceException(status=StatusEnums.VALIDATION_FAILED, message="Range too large (max 90 days)")
	
	return from_, to


@router.get("/overview", response_model=StatsOverview)
async def get_stats_overview(
		request: Request,
		from_: Optional[datetime] = Query(None, alias="from"),
		to: Optional[datetime] = None,
		db: AsyncSession = Depends(get_db)
):
	token_data = await get_current_user_token(request)
	_check_admin(token_data)
	from_, to = _get_default_range(from_, to, 30)
	
	query = select(
		func.count(Transaction.id).label("volume"),
		func.coalesce(func.sum(Transaction.amount), 0).label("gmv"),
		func.count(case((Transaction.status == 'APPROVED', 1))).label("approved"),
		func.count(case((Transaction.status == 'DECLINED', 1))).label("declined")
	).where(Transaction.timestamp >= from_, Transaction.timestamp < to)
	
	res = (await db.execute(query)).one()
	volume = res.volume
	gmv = res.gmv
	
	app_rate = res.approved / volume if volume > 0 else 0.0
	dec_rate = res.declined / volume if volume > 0 else 0.0
	
	subq = select(
		Transaction.merchant_id,
		Transaction.merchant_category_code,
		func.count(Transaction.id).label("cnt"),
		func.coalesce(func.sum(Transaction.amount), 0).label("m_gmv"),
		func.count(case((Transaction.status == 'DECLINED', 1))).label("declined_cnt")
	).where(
		Transaction.timestamp >= from_,
		Transaction.timestamp < to,
		Transaction.merchant_id.isnot(None)
	).group_by(Transaction.merchant_id, Transaction.merchant_category_code).subquery()
	
	rows = await db.execute(select(subq))
	merchants = []
	for row in rows:
		d_rate = row.declined_cnt / row.cnt if row.cnt > 0 else 0
		merchants.append(MerchantRiskRow(
			merchantId=row.merchant_id,
			merchantCategoryCode=row.merchant_category_code,
			txCount=row.cnt,
			gmv=row.m_gmv,
			declineRate=d_rate
		))
	
	merchants.sort(key=lambda x: x.decline_rate, reverse=True)
	
	from_resp = from_.replace(tzinfo=timezone.utc)
	to_resp = to.replace(tzinfo=timezone.utc)
	
	return StatsOverview(
		from_=from_resp,
		to=to_resp,
		volume=volume,
		gmv=gmv,
		approvalRate=app_rate,
		declineRate=dec_rate,
		topRiskMerchants=merchants[:10]
	)


@router.get("/transactions/timeseries", response_model=TransactionsTimeSeries)
async def get_timeseries(
		request: Request,
		from_: Optional[datetime] = Query(None, alias="from"),
		to: Optional[datetime] = None,
		groupBy: str = "day",
		db: AsyncSession = Depends(get_db)
):
	token_data = await get_current_user_token(request)
	_check_admin(token_data)
	
	max_days = 365 if groupBy == 'week' else 90 if groupBy == 'day' else 7
	from_, to = _get_default_range(from_, to, 7 if groupBy == 'hour' else 30)
	
	if (to - from_).days > max_days:
		raise ServiceException(status=StatusEnums.VALIDATION_FAILED, message="Range too large")
	
	trunc = func.date_trunc(groupBy, Transaction.timestamp)
	
	query = select(
		trunc.label("bucket"),
		func.count(Transaction.id).label("cnt"),
		func.coalesce(func.sum(Transaction.amount), 0).label("gmv"),
		func.count(case((Transaction.status == 'APPROVED', 1))).label("app"),
		func.count(case((Transaction.status == 'DECLINED', 1))).label("dec")
	).where(
		Transaction.timestamp >= from_,
		Transaction.timestamp < to
	).group_by(trunc).order_by(trunc)
	
	rows = await db.execute(query)
	points = []
	for r in rows:
		total = r.cnt
		bucket_naive = r.bucket if r.bucket else from_
		bucket = bucket_naive.replace(tzinfo=timezone.utc)
		
		points.append(TransactionsTimePoint(
			bucketStart=bucket,
			txCount=total,
			gmv=r.gmv,
			approvalRate=r.app / total if total > 0 else 0,
			declineRate=r.dec / total if total > 0 else 0
		))
	
	return TransactionsTimeSeries(points=points)


@router.get("/rules/matches", response_model=RuleMatchStats)
async def get_rule_stats(
		request: Request,
		from_: Optional[datetime] = Query(None, alias="from"),
		to: Optional[datetime] = None,
		top: int = 20,
		db: AsyncSession = Depends(get_db)
):
	token_data = await get_current_user_token(request)
	_check_admin(token_data)
	from_, to = _get_default_range(from_, to, 30)
	
	txs = await db.execute(
		select(Transaction.rule_results, Transaction.user_id, Transaction.merchant_id, Transaction.status)
		.where(Transaction.timestamp >= from_, Transaction.timestamp < to)
	)
	
	stats = defaultdict(lambda: {"matches": 0, "users": set(), "merchants": set(), "declines": 0, "name": ""})
	total_declines = 0
	
	for row in txs:
		results = row.rule_results or []
		user_id = row.user_id
		merch_id = row.merchant_id
		is_declined = row.status == "DECLINED"
		
		if is_declined:
			total_declines += 1
		
		for res in results:
			if res.get("matched"):
				rid = res["ruleId"]
				s = stats[rid]
				s["name"] = res["ruleName"]
				s["matches"] += 1
				s["users"].add(user_id)
				if merch_id:
					s["merchants"].add(merch_id)
				if is_declined:
					s["declines"] += 1
	
	items = []
	for rid, data in stats.items():
		share = data["declines"] / total_declines if total_declines > 0 else 0
		items.append(RuleMatchRow(
			ruleId=rid,
			ruleName=data["name"],
			matches=data["matches"],
			uniqueUsers=len(data["users"]),
			uniqueMerchants=len(data["merchants"]),
			shareOfDeclines=share
		))
	
	items.sort(key=lambda x: x.matches, reverse=True)
	return RuleMatchStats(items=items[:top])


@router.get("/merchants/risk", response_model=MerchantRiskStats)
async def get_merchant_risk(
		request: Request,
		from_: Optional[datetime] = Query(None, alias="from"),
		to: Optional[datetime] = None,
		top: int = 50,
		db: AsyncSession = Depends(get_db)
):
	token_data = await get_current_user_token(request)
	_check_admin(token_data)
	from_, to = _get_default_range(from_, to, 30)
	
	query = select(
		Transaction.merchant_id,
		Transaction.merchant_category_code,
		func.count(Transaction.id).label("cnt"),
		func.coalesce(func.sum(Transaction.amount), 0).label("gmv"),
		func.count(case((Transaction.status == 'DECLINED', 1))).label("dec")
	).where(
		Transaction.timestamp >= from_,
		Transaction.timestamp < to,
		Transaction.merchant_id.isnot(None)
	).group_by(Transaction.merchant_id, Transaction.merchant_category_code)
	
	rows = await db.execute(query)
	items = []
	for r in rows:
		d_rate = r.dec / r.cnt if r.cnt > 0 else 0
		items.append(MerchantRiskRow(
			merchantId=r.merchant_id,
			merchantCategoryCode=r.merchant_category_code,
			txCount=r.cnt,
			gmv=r.gmv,
			declineRate=d_rate
		))
	
	items.sort(key=lambda x: x.tx_count, reverse=True)
	return MerchantRiskStats(items=items[:top])


@router.get("/users/{id}/risk-profile", response_model=UserRiskProfile)
async def get_user_risk_profile(
		id: str,
		request: Request,
		db: AsyncSession = Depends(get_db)
):
	token_data = await get_current_user_token(request)
	if token_data['role'] != UserRole.ADMIN and token_data['sub'] != id:
		raise ServiceException(status=StatusEnums.FORBIDDEN)
	
	user = await db.get(User, id)
	if not user:
		raise ServiceException(status=StatusEnums.NOT_FOUND)
	
	now = datetime.now(timezone.utc).replace(tzinfo=None)
	from_24h = now - timedelta(hours=24)
	from_30d = now - timedelta(days=30)
	
	q24 = select(
		func.count(Transaction.id).label("cnt"),
		func.coalesce(func.sum(Transaction.amount), 0).label("gmv"),
		func.count(func.distinct(Transaction.device_id)).label("devs"),
		func.count(func.distinct(Transaction.ip_address)).label("ips"),
	).where(Transaction.user_id == id, Transaction.timestamp >= from_24h)
	
	res24 = (await db.execute(q24)).one()
	
	q30 = select(
		func.count(Transaction.id).label("cnt"),
		func.count(case((Transaction.status == 'DECLINED', 1))).label("dec")
	).where(Transaction.user_id == id, Transaction.timestamp >= from_30d)
	
	res30 = (await db.execute(q30)).one()
	dec_rate = res30.dec / res30.cnt if res30.cnt > 0 else 0
	
	cities_q = select(Transaction.location).where(Transaction.user_id == id, Transaction.timestamp >= from_24h)
	locs = (await db.execute(cities_q)).scalars().all()
	cities = set()
	for l in locs:
		if l and isinstance(l, dict) and l.get('city'):
			cities.add(l['city'])
	
	last_tx_q = select(Transaction.timestamp).where(Transaction.user_id == id).order_by(desc(Transaction.timestamp)).limit(1)
	last_seen = (await db.execute(last_tx_q)).scalar_one_or_none()
	
	if last_seen:
		last_seen = last_seen.replace(tzinfo=timezone.utc)
	
	return UserRiskProfile(
		userId=id,
		txCount_24h=res24.cnt,
		gmv_24h=res24.gmv,
		distinctDevices_24h=res24.devs,
		distinctIps_24h=res24.ips,
		distinctCities_24h=len(cities),
		declineRate_30d=dec_rate,
		lastSeenAt=last_seen
	)