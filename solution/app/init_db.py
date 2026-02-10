from sqlalchemy import select
from app.database import engine, AsyncSessionLocal
from app.models import Base, User
from app.config import settings
from app.security import get_password_hash
import logging

logger = logging.getLogger(__name__)

async def init_models():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Tables created or verified.")

async def create_initial_admin():
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.email == settings.ADMIN_EMAIL))
        existing_admin = result.scalar_one_or_none()

        if not existing_admin:
            logger.info(f"Creating initial admin: {settings.ADMIN_EMAIL}")
            new_admin = User(
                email=settings.ADMIN_EMAIL,
                password_hash=get_password_hash(settings.ADMIN_PASSWORD.encode()),
                full_name=settings.ADMIN_FULLNAME,
                role="ADMIN",
                is_active=True,
                age=None,
                region=None,
                gender=None,
                marital_status=None
            )
            session.add(new_admin)
            await session.commit()
            logger.info("Admin created successfully.")
        else:
            logger.info("Admin already exists. Skipping creation.")

async def init_db():
    await init_models()
    await create_initial_admin()