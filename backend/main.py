from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from api import agent, connections, dashboard, metadata, recommendations, rules, workflow
from auth import create_access_token, get_current_user, hash_password, verify_password
from config import get_settings
from database import get_db, init_db
from models import DQUser
from schemas import LoginRequest, TokenResponse, UserResponse

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    _seed_default_user()
    yield


def _seed_default_user():
    from database import SessionLocal
    db = SessionLocal()
    try:
        existing = db.query(DQUser).filter(DQUser.username == settings.default_admin_username).first()
        if not existing:
            admin = DQUser(
                username=settings.default_admin_username,
                hashed_password=hash_password(settings.default_admin_password),
                role=settings.default_admin_role,
            )
            db.add(admin)
            db.commit()
    finally:
        db.close()


app = FastAPI(
    title="Data Quality Agent",
    description="Local-first data quality platform with LLM-powered recursive checks",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])


@auth_router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(DQUser).filter(DQUser.username == data.username, DQUser.is_active == True).first()
    if not user or not verify_password(data.password, user.hashed_password):
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(user.username, user.role)
    return TokenResponse(access_token=token, role=user.role)


@auth_router.get("/me", response_model=UserResponse)
def get_me(user: DQUser = Depends(get_current_user)):
    return UserResponse(username=user.username, role=user.role)


app.include_router(auth_router)
app.include_router(connections.router)
app.include_router(metadata.router)
app.include_router(rules.router)
app.include_router(agent.router)
app.include_router(recommendations.router)
app.include_router(dashboard.router)
app.include_router(workflow.router)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "dq-agent-backend"}
