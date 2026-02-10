from enum import Enum
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta, timezone
import re

from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict, model_validator, field_serializer


class Gender(str, Enum):
	MALE = "MALE"
	FEMALE = "FEMALE"


class MaritalStatus(str, Enum):
	SINGLE = "SINGLE"
	MARRIED = "MARRIED"
	DIVORCED = "DIVORCED"
	WIDOWED = "WIDOWED"


class UserRole(str, Enum):
	ADMIN = "ADMIN"
	USER = "USER"


class TransactionStatus(str, Enum):
	APPROVED = "APPROVED"
	DECLINED = "DECLINED"


class TransactionChannel(str, Enum):
	WEB = "WEB"
	MOBILE = "MOBILE"
	POS = "POS"
	OTHER = "OTHER"


def validate_password_complexity(v: str) -> str:
	if not re.search(r'[A-Za-z]', v) or not re.search(r'\d', v):
		raise ValueError("Password must contain at least one letter and one digit")
	return v


class UserResponse(BaseModel):
	id: str
	email: EmailStr
	full_name: str = Field(alias="fullName")
	role: UserRole
	is_active: bool = Field(alias="isActive")
	
	age: Optional[int] = None
	region: Optional[str] = None
	gender: Optional[Gender] = None
	marital_status: Optional[MaritalStatus] = Field(None, alias="maritalStatus")
	
	created_at: datetime = Field(alias="createdAt")
	updated_at: datetime = Field(alias="updatedAt")
	
	model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class AuthResponse(BaseModel):
	access_token: str = Field(alias="accessToken")
	expires_in: int = Field(alias="expiresIn")
	user: UserResponse
	model_config = ConfigDict(populate_by_name=True)


class RegisterRequest(BaseModel):
	email: EmailStr = Field(max_length=254)
	password: str = Field(min_length=8, max_length=72)
	full_name: str = Field(min_length=2, max_length=200, alias="fullName")
	# age: Optional[int] = Field(None)
	age: Optional[int] = Field(None, ge=18, le=120)
	region: Optional[str] = Field(None, max_length=32)
	gender: Optional[Gender] = None
	marital_status: Optional[MaritalStatus] = Field(None, alias="maritalStatus")
	
	@field_validator("password")
	@classmethod
	def check_password(cls, v):
		return validate_password_complexity(v)


class LoginRequest(BaseModel):
	email: EmailStr = Field(max_length=254)
	password: str = Field(min_length=8, max_length=72)


class UserCreateRequest(BaseModel):
	email: EmailStr = Field(max_length=254)
	password: str = Field(min_length=8, max_length=72)
	full_name: str = Field(alias="fullName", min_length=2, max_length=200)
	role: UserRole
	# age: Optional[int] = Field(None)
	age: Optional[int] = Field(None, ge=18, le=120)
	region: Optional[str] = Field(None, max_length=32)
	gender: Optional[Gender] = None
	marital_status: Optional[MaritalStatus] = Field(None, alias="maritalStatus")
	
	@field_validator("password")
	@classmethod
	def check_password(cls, v):
		return validate_password_complexity(v)


class UserUpdateRequest(BaseModel):
	full_name: str = Field(..., alias="fullName", min_length=2, max_length=200)
	age: int | None = Field(..., ge=18, le=120)
	region: str | None = Field(..., max_length=32)
	gender: Gender | None = Field(...)
	marital_status: MaritalStatus | None = Field(..., alias="maritalStatus")
	role: Optional[UserRole] = None
	is_active: Optional[bool] = Field(None, alias="isActive")
	email: Optional[str] = None
	
	model_config = ConfigDict(extra='ignore')


class PagedUsers(BaseModel):
	items: List[UserResponse]
	total: int
	page: int
	size: int


class DslValidateRequest(BaseModel):
	dsl_expression: str = Field(alias="dslExpression", min_length=3, max_length=2000)


class FraudRuleCreateRequest(BaseModel):
	name: str = Field(min_length=3, max_length=120)
	description: Optional[str] = Field(None, max_length=500)
	dsl_expression: str = Field(..., alias="dslExpression", min_length=3, max_length=2000)
	enabled: bool = True
	priority: int = Field(100, ge=1)


class FraudRuleUpdateRequest(BaseModel):
	name: str = Field(min_length=3, max_length=120)
	description: Optional[str] = Field(None, max_length=500)
	dsl_expression: str = Field(..., alias="dslExpression", min_length=3, max_length=2000)
	enabled: bool
	priority: int = Field(..., ge=1)


class FraudRuleResponse(BaseModel):
	id: str
	name: str
	description: Optional[str]
	dsl_expression: str = Field(alias="dslExpression")
	enabled: bool
	priority: int
	created_at: datetime = Field(alias="createdAt")
	updated_at: datetime = Field(alias="updatedAt")
	model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class DslError(BaseModel):
	code: str
	message: str
	position: Optional[int] = None
	near: Optional[str] = None


class DslValidateResponse(BaseModel):
	is_valid: bool = Field(alias="isValid")
	normalized_expression: Optional[str] = Field(None, alias="normalizedExpression")
	errors: List[DslError] = []
	model_config = ConfigDict(populate_by_name=True)


class TransactionLocation(BaseModel):
	country: Optional[str] = Field(None, pattern=r'^[A-Z]{2}$')
	city: Optional[str] = Field(None, max_length=128)
	latitude: Optional[float] = Field(None, ge=-90, le=90)
	longitude: Optional[float] = Field(None, ge=-180, le=180)
	
	@model_validator(mode='after')
	def check_lat_lon(self):
		lat = self.latitude
		lon = self.longitude
		if (lat is not None and lon is None) or (lat is None and lon is not None):
			raise ValueError("Latitude and longitude must be provided together")
		return self


class TransactionCreateRequest(BaseModel):
	user_id: Optional[str] = Field(None, alias="userId")
	amount: float = Field(..., ge=0.01, le=999999999.99)
	currency: str = Field(..., pattern=r'^[A-Za-z]{3}$')
	timestamp: datetime
	merchant_id: Optional[str] = Field(None, alias="merchantId", max_length=64)
	merchant_category_code: Optional[str] = Field(None, alias="merchantCategoryCode", pattern=r'^\d{4}$')
	ip_address: Optional[str] = Field(None, alias="ipAddress", max_length=64)
	device_id: Optional[str] = Field(None, alias="deviceId", max_length=128)
	channel: Optional[str] = None
	location: Optional[TransactionLocation] = None
	metadata: Optional[dict] = None
	
	@field_validator("currency")
	@classmethod
	def normalize_currency(cls, v: str):
		return v.upper()
	
	@field_validator("timestamp")
	@classmethod
	def check_timestamp(cls, v: datetime):
		now = datetime.now(timezone.utc)
		if v.tzinfo is None:
			v = v.replace(tzinfo=timezone.utc)
		
		if v > now + timedelta(minutes=5):
			raise ValueError("timestamp cannot be more than 5 minutes in the future")
		return v


class TransactionResponse(BaseModel):
	id: str
	user_id: str = Field(alias="userId")
	amount: float
	currency: str
	status: TransactionStatus
	is_fraud: bool = Field(alias="isFraud")
	timestamp: datetime
	merchant_id: Optional[str] = Field(None, alias="merchantId")
	merchant_category_code: Optional[str] = Field(None, alias="merchantCategoryCode")
	ip_address: Optional[str] = Field(None, alias="ipAddress")
	device_id: Optional[str] = Field(None, alias="deviceId")
	channel: Optional[str] = None
	location: Optional[dict] = None
	
	metadata: Optional[dict] = Field(
		None,
		serialization_alias="metadata",
		validation_alias="metadata_field"
	)
	
	created_at: datetime = Field(alias="createdAt")
	model_config = ConfigDict(from_attributes=True, populate_by_name=True)
	
	@field_serializer('timestamp', 'created_at')
	def serialize_dt(self, dt: datetime, _info):
		if dt.tzinfo is None:
			dt = dt.replace(tzinfo=timezone.utc)
		return dt.isoformat().replace("+00:00", "Z")


class FraudRuleEvaluationResult(BaseModel):
	rule_id: str = Field(alias="ruleId")
	rule_name: str = Field(alias="ruleName")
	priority: int
	matched: bool
	description: str
	enabled: bool = True
	model_config = ConfigDict(populate_by_name=True)


class TransactionDecision(BaseModel):
	transaction: TransactionResponse
	rule_results: List[FraudRuleEvaluationResult] = Field(alias="ruleResults")
	model_config = ConfigDict(populate_by_name=True)


class PagedTransactions(BaseModel):
	items: List[TransactionResponse]
	total: int
	page: int
	size: int


class TransactionBatchCreateRequest(BaseModel):
	items: List[Dict[str, Any]] = Field(..., min_items=1, max_items=500)


class ApiErrorSchema(BaseModel):
	code: str
	message: str
	trace_id: Optional[str] = Field(None, alias="traceId")
	timestamp: datetime
	path: Optional[str] = None
	details: Optional[dict] = None
	model_config = ConfigDict(populate_by_name=True)


class TransactionBatchResultItem(BaseModel):
	index: int
	decision: Optional[TransactionDecision] = None
	error: Optional[ApiErrorSchema] = None


class TransactionBatchResult(BaseModel):
	items: List[TransactionBatchResultItem]


class MerchantRiskRow(BaseModel):
	merchant_id: str = Field(alias="merchantId")
	merchant_category_code: Optional[str] = Field(None, alias="merchantCategoryCode")
	tx_count: int = Field(alias="txCount")
	gmv: float
	decline_rate: float = Field(alias="declineRate")
	model_config = ConfigDict(populate_by_name=True)


class StatsOverview(BaseModel):
	from_: datetime = Field(alias="from")
	to: datetime
	volume: int
	gmv: float
	approval_rate: float = Field(alias="approvalRate")
	decline_rate: float = Field(alias="declineRate")
	top_risk_merchants: List[MerchantRiskRow] = Field(alias="topRiskMerchants")
	model_config = ConfigDict(populate_by_name=True)


class TransactionsTimePoint(BaseModel):
	bucket_start: datetime = Field(alias="bucketStart")
	tx_count: int = Field(alias="txCount")
	gmv: float
	approval_rate: float = Field(alias="approvalRate")
	decline_rate: float = Field(alias="declineRate")
	model_config = ConfigDict(populate_by_name=True)


class TransactionsTimeSeries(BaseModel):
	points: List[TransactionsTimePoint]


class RuleMatchRow(BaseModel):
	rule_id: str = Field(alias="ruleId")
	rule_name: str = Field(alias="ruleName")
	matches: int
	unique_users: int = Field(alias="uniqueUsers")
	unique_merchants: int = Field(alias="uniqueMerchants")
	share_of_declines: float = Field(alias="shareOfDeclines")
	model_config = ConfigDict(populate_by_name=True)


class RuleMatchStats(BaseModel):
	items: List[RuleMatchRow]


class MerchantRiskStats(BaseModel):
	items: List[MerchantRiskRow]


class UserRiskProfile(BaseModel):
	user_id: str = Field(alias="userId")
	tx_count_24h: int = Field(alias="txCount_24h")
	gmv_24h: float = Field(alias="gmv_24h")
	distinct_devices_24h: int = Field(alias="distinctDevices_24h")
	distinct_ips_24h: int = Field(alias="distinctIps_24h")
	distinct_cities_24h: int = Field(alias="distinctCities_24h")
	decline_rate_30d: float = Field(alias="declineRate_30d")
	last_seen_at: Optional[datetime] = Field(None, alias="lastSeenAt")
	model_config = ConfigDict(populate_by_name=True)