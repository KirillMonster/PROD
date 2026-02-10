import uuid
from datetime import datetime, UTC
from typing import Optional, List, Any
from sqlalchemy import String, Boolean, Integer, Float, ForeignKey, DateTime, Text, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column, DeclarativeBase


class Base(DeclarativeBase):
	pass


def generate_uuid() -> str:
	return str(uuid.uuid4())

def utc_now():
	return datetime.now(UTC).replace(tzinfo=None)


class User(Base):
	__tablename__ = "users"
	
	id: Mapped[str] = mapped_column(String, primary_key=True, default=generate_uuid)
	email: Mapped[str] = mapped_column(String(254), unique=True, index=True, nullable=False)
	password_hash: Mapped[str] = mapped_column(String, nullable=False)
	
	full_name: Mapped[str] = mapped_column(String(200), nullable=False)
	role: Mapped[str] = mapped_column(String, default="USER", nullable=False)
	is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
	
	age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
	region: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
	gender: Mapped[Optional[str]] = mapped_column(String, nullable=True)
	marital_status: Mapped[Optional[str]] = mapped_column(String, nullable=True)
	
	created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
	updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class FraudRule(Base):
	__tablename__ = "fraud_rules"
	
	id: Mapped[str] = mapped_column(String, primary_key=True, default=generate_uuid)
	name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
	description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
	
	dsl_expression: Mapped[str] = mapped_column(Text, nullable=False)
	
	enabled: Mapped[bool] = mapped_column(Boolean, default=True)
	priority: Mapped[int] = mapped_column(Integer, default=100)
	
	created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
	updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class Transaction(Base):
	__tablename__ = "transactions"
	
	id: Mapped[str] = mapped_column(String, primary_key=True, default=generate_uuid)
	user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
	
	amount: Mapped[float] = mapped_column(Float, nullable=False)
	currency: Mapped[str] = mapped_column(String(3), nullable=False)
	
	status: Mapped[str] = mapped_column(String, nullable=False)
	is_fraud: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
	
	timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
	
	merchant_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
	merchant_category_code: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)
	ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
	device_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
	channel: Mapped[Optional[str]] = mapped_column(String, nullable=True)
	
	location: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
	metadata_field: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
	
	rule_results: Mapped[List[dict]] = mapped_column(JSON, default=list)
	
	created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
	
	__table_args__ = (
		Index('ix_transactions_timestamp_desc', timestamp.desc()),
	)