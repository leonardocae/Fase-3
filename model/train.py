import pandas as pd
import numpy as np
import boto3
import os
import joblib
import json
from datetime import datetime
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
from xgboost import XGBRegressor, XGBClassifier
import logging

# Configuração de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Configurações
S3_BUCKET = os.getenv("S3_BUCKET", "b3-stock-prediction")
USE_S3 = os.getenv("USE_S3", "False").lower() == "true"
MODEL_TYPE = os.getenv("MODEL_TYPE", "regression")  # 'regression' ou 'classification'

def load_data_from_athena():
    """Em produção, carregar dados do Athena"""
    # Implementar consulta ao Athena
    # Para demonstração, vamos gerar dados sintéticos
    logger.info("Gerando dados sintéticos para demonstração")
    
    # Criar dados para 5 tickers ao longo de 500 dias
    tickers = ["PETR4", "VALE3", "ITUB4", "BBDC4", "ABEV3"]
    dates = pd.date_range(end=datetime.now(), periods=500).strftime("%Y-%m-%d").tolist()
    
    data = []
    for ticker in tickers:
        for date in dates:
            # Gerar preços com alguma tendência e aleatoriedade
            base_price = 10 + (hash(ticker) % 100) / 10
            day_factor = dates.index(date) / 100
            noise = np.random.normal(0, 0.5)
            
            open_price = base_price + day_factor + noise
            close_price = open_price + np.random.normal(0, 0.2)
            high_price = max(open_price, close_price) + abs(np.random.normal(0, 0.1))
            low_price = min(open_price, close_price) - abs(np.random.normal(0, 0.1))
            volume = int(1000000 + np.random.normal(0, 500000))
            
            data.append({
                "ticker": ticker,
                "trade_date": date,
                "open": open_price,
                "high": high_price,
                "low": low_price,
                "close": close_price,
                "volume": volume
            })
    
    df = pd.DataFrame(data)
    return df

def engineer_features(df):
    """Criar features para o modelo"""
    logger.info("Engenharia de features")
    
    # Ordenar por ticker e data
    df = df.sort_values(["ticker", "trade_date"])
    
    # Converter data para datetime
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    
    # Features por ticker
    feature_dfs = []
    
    for ticker, group in df.groupby("ticker"):
        # Retornos
        group["ret_1d"] = group["close"].pct_change(1)
        group["ret_5d"] = group["close"].pct_change(5)
        
        # Médias móveis
        group["ma_5"] = group["close"].rolling(5).mean()
        group["ma_10"] = group["close"].rolling(10).mean()
        
        # Volatilidade
        group["vol_10"] = group["ret_1d"].rolling(10).std()
        
        # RSI
        delta = group["close"].diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        avg_gain = gain.rolling(14).mean()
        avg_loss = loss.rolling(14).mean()
        rs = avg_gain / avg_loss
        group["rsi_14"] = 100 - (100 / (1 + rs))
        
        # High-Low spread
        group["high_low_spread"] = (group["high"] - group["low"]) / group["close"]
        
        # Dia da semana
        group["day_of_week"] = group["trade_date"].dt.dayofweek
        
        # Target: retorno do próximo dia
        group["y_target"] = group["ret_1d"].shift(-1)
        
        # Para classificação, criar target binário (1 se subiu, 0 se caiu)
        group["y_target_class"] = (group["y_target"] > 0).astype(int)
        
        feature_dfs.append(group)
    
    # Juntar todos os tickers novamente
    df_features = pd.concat(feature_dfs)
    
    # Remover linhas com NaN (devido aos cálculos de lag e rolling)
    df_features = df_features.dropna()
    
    return df_features

def train_model(df, model_type="regression"):
    """Treinar modelo de ML"""
    logger.info(f"Treinando modelo do tipo: {model_type}")
    
    # Definir features e target
    features = [
        "open", "high", "low", "close", "volume",
        "ret_1d", "ret_5d", "ma_5", "ma_10", "vol_10",
        "rsi_14", "high_low_spread", "day_of_week"
    ]
    
    if model_type == "regression":
        target = "y_target"
    else:  # classification
        target = "y_target_class"
    
    X = df[features]
    y = df[target]
    
    # Split temporal (não aleatório)
    train_size = int(len(df) * 0.7)
    val_size = int(len(df) * 0.15)
    
    X_train = X.iloc[:train_size]
    y_train = y.iloc[:train_size]
    
    X_val = X.iloc[train_size:train_size+val_size]
    y_val = y.iloc[train_size:train_size+val_size]
    
    X_test = X.iloc[train_size+val_size:]
    y_test = y.iloc[train_size+val_size:]
    
    # Treinar modelo
    if model_type == "regression":
        model = XGBRegressor(
            n_estimators=100,
            learning_rate=0.1,
            max_depth=5,
            random_state=42
        )
    else:  # classification
        model = XGBClassifier(
            n_estimators=100,
            learning_rate=0.1,
            max_depth=5,
            random_state=42
        )
    
    model.fit(
        X_train, y_train,
        eval_set=[(X_val, y_val)],
        early_stopping_rounds=10,
        verbose=False
    )
    
    # Avaliar modelo
    y_pred = model.predict(X_test)
    
    metrics = {}
    if model_type == "regression":
        metrics["rmse"] = float(np.sqrt(mean_squared_error(y_test, y_pred)))
        metrics["mae"] = float(mean_absolute_error(y_test, y_pred))
        metrics["r2"] = float(r2_score(y_test, y_pred))
    else:  # classification
        metrics["accuracy"] = float(accuracy_score(y_test, y_pred))
        metrics["precision"] = float(precision_score(y_test, y_pred))
        metrics["recall"] = float(recall_score(y_test, y_pred))
        metrics["f1"] = float(f1_score(y_test, y_pred))
        
        # Probabilidades para AUC
        y_prob = model.predict_proba(X_test)[:, 1]
        metrics["auc"] = float(roc_auc_score(y_test, y_prob))
    
    # Backtest simples (simulação de estratégia)
    if model_type == "classification":
        # Estratégia: comprar se probabilidade > 0.6
        y_prob = model.predict_proba(X_test)[:, 1]
        signals = (y_prob > 0.6).astype(int)
        
        # Calcular retorno da estratégia
        returns = df.iloc[train_size+val_size:]["ret_1d"].values
        strategy_returns = signals * returns
        
        metrics["strategy_return"] = float(np.sum(strategy_returns))
        metrics["market_return"] = float(np.sum(returns))
        metrics["win_rate"] = float(np.mean(strategy_returns > 0))
    
    return model, metrics, features

def save_model(model, metrics, features, model_type):
    """Salvar modelo e métricas"""
    timestamp = datetime.now().strftime("%Y-%m-%d-%H%M")
    model_dir = f"models/{model_type}/version={timestamp}"
    
    # Criar diretório se não existir
    os.makedirs(model_dir, exist_ok=True)
    
    # Salvar modelo
    model_path = f"{model_dir}/model.pkl"
    joblib.dump(model, model_path)
    
    # Salvar métricas
    metrics_path = f"{model_dir}/metrics.json"
    with open(metrics_path, "w") as f:
        json.dump(metrics, f, indent=2)
    
    # Salvar lista de features
    features_path = f"{model_dir}/features.json"
    with open(features_path, "w") as f:
        json.dump(features, f, indent=2)
    
    # Em produção, fazer upload para S3
    if USE_S3:
        s3_client = boto3.client("s3")
        
        # Upload do modelo
        s3_client.upload_file(model_path, S3_BUCKET, f"models/{model_type}/version={timestamp}/model.pkl")
        
        # Upload das métricas
        s3_client.upload_file(metrics_path, S3_BUCKET, f"models/{model_type}/version={timestamp}/metrics.json")
        
        # Upload das features
        s3_client.upload_file(features_path, S3_BUCKET, f"models/{model_type}/version={timestamp}/features.json")
        
        # Atualizar modelo "latest"
        s3_client.upload_file(model_path, S3_BUCKET, f"models/{model_type}/latest/model.pkl")
        s3_client.upload_file(metrics_path, S3_BUCKET, f"models/{model_type}/latest/metrics.json")
        s3_client.upload_file(features_path, S3_BUCKET, f"models/{model_type}/latest/features.json")
    
    logger.info(f"Modelo salvo em {model_dir} e {'enviado para S3' if USE_S3 else 'armazenado localmente'}")
    return model_dir

def main():
    """Função principal de treinamento"""
    logger.info("Iniciando processo de treinamento")
    
    # Carregar dados
    df = load_data_from_athena()
    logger.info(f"Dados carregados: {len(df)} registros")
    
    # Engenharia de features
    df_features = engineer_features(df)
    logger.info(f"Features criadas: {len(df_features)} registros após processamento")
    
    # Treinar modelo
    model, metrics, features = train_model(df_features, model_type=MODEL_TYPE)
    logger.info(f"Modelo treinado com métricas: {metrics}")
    
    # Salvar modelo
    model_dir = save_model(model, metrics, features, MODEL_TYPE)
    logger.info(f"Processo de treinamento concluído. Modelo salvo em {model_dir}")
    
    return model_dir, metrics

if __name__ == "__main__":
    main()