from fastapi import FastAPI, Depends, HTTPException, status, BackgroundTasks
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from pydantic import BaseModel
import uuid
import os
import json
import pandas as pd
import boto3
import logging
import joblib
from pathlib import Path

# Configuração de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Configuração da API
app = FastAPI(
    title="B3 Stock Prediction API",
    description="API para coleta de dados da B3 e predição de movimentos de preço",
    version="1.0.0"
)

# Configuração de autenticação JWT
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "chave_secreta_temporaria_mudar_em_producao")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# Configuração AWS
S3_BUCKET = os.getenv("S3_BUCKET", "b3-stock-prediction")
MODEL_PATH = os.getenv("MODEL_PATH", "models/latest/model.pkl")

# Modelos de dados
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

class User(BaseModel):
    username: str
    disabled: Optional[bool] = None

class UserInDB(User):
    hashed_password: str

class IngestRequest(BaseModel):
    date: Optional[str] = None  # YYYY-MM-DD

class PredictionRequest(BaseModel):
    ticker: str
    as_of_date: str  # YYYY-MM-DD
    features: Optional[Dict[str, float]] = None

class PredictionResponse(BaseModel):
    ticker: str
    as_of_date: str
    prediction: float
    prediction_kind: str
    model_version: str

class JobStatus(BaseModel):
    job_id: str
    status: str
    details: Optional[str] = None
    created_at: str
    completed_at: Optional[str] = None

# Simulação de banco de dados de usuários
users_db = {
    "admin": {
        "username": "admin",
        "hashed_password": "$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW",  # "password"
        "disabled": False,
    }
}

# Simulação de banco de dados de jobs
jobs_db = {}

# Funções de autenticação
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

def verify_password(plain_password, hashed_password):
    # Em produção, usar bcrypt ou similar
    return plain_password == "password"  # Simplificado para demonstração

def get_user(db, username: str):
    if username in db:
        user_dict = db[username]
        return UserInDB(**user_dict)
    return None

def authenticate_user(fake_db, username: str, password: str):
    user = get_user(fake_db, username)
    if not user:
        return False
    if not verify_password(password, user.hashed_password):
        return False
    return user

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except JWTError:
        raise credentials_exception
    user = get_user(users_db, username=token_data.username)
    if user is None:
        raise credentials_exception
    return user

async def get_current_active_user(current_user: User = Depends(get_current_user)):
    if current_user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user

# Funções de coleta e predição
def ingest_data(date: str, job_id: str):
    """Função que realiza a coleta de dados da B3 e salva no S3"""
    try:
        logger.info(f"Iniciando coleta para data {date}, job_id: {job_id}")
        
        # Simulação de coleta (em produção, implementar scraping real)
        # Exemplo: dados de algumas ações da B3
        tickers = ["PETR4", "VALE3", "ITUB4", "BBDC4", "ABEV3"]
        data = []
        
        for ticker in tickers:
            # Dados simulados
            data.append({
                "ticker": ticker,
                "trade_date": date,
                "open": 10.0 + (hash(ticker + date) % 100) / 10,
                "high": 11.0 + (hash(ticker + date) % 100) / 10,
                "low": 9.0 + (hash(ticker + date) % 100) / 10,
                "close": 10.5 + (hash(ticker + date) % 100) / 10,
                "volume": 1000000 + hash(ticker + date) % 5000000
            })
        
        # Criar DataFrame
        df = pd.DataFrame(data)
        
        # Em produção, salvar no S3
        # s3_client = boto3.client('s3')
        # parquet_buffer = io.BytesIO()
        # df.to_parquet(parquet_buffer)
        # s3_path = f"b3/bronze/trade_date={date}/{job_id}.parquet"
        # s3_client.put_object(Bucket=S3_BUCKET, Key=s3_path, Body=parquet_buffer.getvalue())
        
        # Para demonstração, salvar localmente
        os.makedirs(f"data/bronze/trade_date={date}", exist_ok=True)
        df.to_parquet(f"data/bronze/trade_date={date}/{job_id}.parquet")
        
        # Atualizar status do job
        jobs_db[job_id]["status"] = "completed"
        jobs_db[job_id]["completed_at"] = datetime.now().isoformat()
        jobs_db[job_id]["details"] = f"Coletados dados de {len(tickers)} tickers para {date}"
        
        logger.info(f"Coleta finalizada com sucesso para job_id: {job_id}")
    except Exception as e:
        logger.error(f"Erro na coleta: {str(e)}")
        jobs_db[job_id]["status"] = "failed"
        jobs_db[job_id]["completed_at"] = datetime.now().isoformat()
        jobs_db[job_id]["details"] = f"Erro: {str(e)}"

def load_model():
    """Carrega o modelo mais recente do S3 ou local"""
    try:
        # Em produção, carregar do S3
        # s3_client = boto3.client('s3')
        # model_obj = s3_client.get_object(Bucket=S3_BUCKET, Key=MODEL_PATH)
        # model = joblib.load(io.BytesIO(model_obj['Body'].read()))
        
        # Para demonstração, criar um modelo simples
        from sklearn.ensemble import RandomForestRegressor
        model = RandomForestRegressor(n_estimators=10, random_state=42)
        model.fit([[1, 2, 3, 4, 5]], [10])  # Modelo dummy
        
        # Versão do modelo
        model_version = datetime.now().strftime("%Y-%m-%d-%H%M")
        
        return model, model_version
    except Exception as e:
        logger.error(f"Erro ao carregar modelo: {str(e)}")
        raise

# Carregar modelo na inicialização
model = None
model_version = None

@app.on_event("startup")
async def startup_event():
    global model, model_version
    model, model_version = load_model()
    logger.info(f"API iniciada com modelo versão {model_version}")

# Rotas da API
@app.post("/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(users_db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/ingest/run", response_model=JobStatus)
async def run_ingest(
    background_tasks: BackgroundTasks,
    request: IngestRequest,
    current_user: User = Depends(get_current_active_user)
):
    date = request.date or datetime.now().strftime("%Y-%m-%d")
    job_id = str(uuid.uuid4())
    
    # Registrar job
    jobs_db[job_id] = {
        "job_id": job_id,
        "status": "running",
        "details": f"Iniciando coleta para data {date}",
        "created_at": datetime.now().isoformat(),
        "completed_at": None
    }
    
    # Executar coleta em background
    background_tasks.add_task(ingest_data, date, job_id)
    
    return JobStatus(**jobs_db[job_id])

@app.get("/ingest/status/{job_id}", response_model=JobStatus)
async def get_ingest_status(
    job_id: str,
    current_user: User = Depends(get_current_active_user)
):
    if job_id not in jobs_db:
        raise HTTPException(status_code=404, detail="Job não encontrado")
    
    return JobStatus(**jobs_db[job_id])

@app.post("/predict", response_model=PredictionResponse)
async def predict(
    request: PredictionRequest,
    current_user: User = Depends(get_current_active_user)
):
    try:
        # Em produção, buscar features do S3/Athena se não fornecidas
        if not request.features:
            # Simulação de features
            features = {
                "open": 10.5,
                "high": 11.2,
                "low": 10.1,
                "close": 10.8,
                "volume": 2000000
            }
        else:
            features = request.features
        
        # Preparar features para o modelo
        feature_values = list(features.values())
        
        # Fazer predição
        prediction = model.predict([feature_values])[0]
        
        return PredictionResponse(
            ticker=request.ticker,
            as_of_date=request.as_of_date,
            prediction=float(prediction),
            prediction_kind="return_t_plus_1",
            model_version=model_version
        )
    except Exception as e:
        logger.error(f"Erro na predição: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Erro na predição: {str(e)}")

@app.get("/healthz")
async def healthcheck():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

# Para execução local
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)