import streamlit as st
import pandas as pd
import numpy as np
import requests
import json
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import os

# Configurações
API_URL = os.getenv("API_URL", "http://localhost:8000")
API_TOKEN = os.getenv("API_TOKEN", "")

# Função para autenticar na API
def get_token():
    try:
        response = requests.post(
            f"{API_URL}/token",
            data={"username": "admin", "password": "password"}
        )
        return response.json()["access_token"]
    except Exception as e:
        st.error(f"Erro ao autenticar na API: {str(e)}")
        return None

# Função para fazer predição
def get_prediction(ticker, as_of_date, features=None):
    try:
        token = API_TOKEN or get_token()
        if not token:
            return None
        
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "ticker": ticker,
            "as_of_date": as_of_date,
            "features": features
        }
        
        response = requests.post(
            f"{API_URL}/predict",
            headers=headers,
            json=payload
        )
        
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"Erro na API: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        st.error(f"Erro ao fazer predição: {str(e)}")
        return None

# Função para obter dados históricos (simulação)
def get_historical_data(ticker, start_date, end_date):
    # Em produção, consultar Athena
    # Para demonstração, gerar dados sintéticos
    date_range = pd.date_range(start=start_date, end=end_date)
    
    # Gerar preços com tendência e aleatoriedade
    base_price = 10 + (hash(ticker) % 100) / 10
    data = []
    
    for i, date in enumerate(date_range):
        day_factor = i / 100
        noise = np.random.normal(0, 0.5)
        
        open_price = base_price + day_factor + noise
        close_price = open_price + np.random.normal(0, 0.2)
        high_price = max(open_price, close_price) + abs(np.random.normal(0, 0.1))
        low_price = min(open_price, close_price) - abs(np.random.normal(0, 0.1))
        volume = int(1000000 + np.random.normal(0, 500000))
        
        # Calcular algumas features
        if i > 0:
            ret_1d = (close_price / data[-1]["close"]) - 1
        else:
            ret_1d = 0
            
        data.append({
            "date": date.strftime("%Y-%m-%d"),
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "close": close_price,
            "volume": volume,
            "ret_1d": ret_1d
        })
    
    return pd.DataFrame(data)

# Configuração da página
st.set_page_config(
    page_title="B3 Stock Prediction Dashboard",
    page_icon="📈",
    layout="wide"
)

# Título
st.title("📈 B3 Stock Prediction Dashboard")

# Sidebar para seleção de parâmetros
st.sidebar.header("Parâmetros")

# Seleção de ticker
tickers = ["PETR4", "VALE3", "ITUB4", "BBDC4", "ABEV3"]
ticker = st.sidebar.selectbox("Ticker", tickers)

# Seleção de data
end_date = datetime.now().date()
start_date = end_date - timedelta(days=90)

selected_start_date = st.sidebar.date_input("Data inicial", start_date)
selected_end_date = st.sidebar.date_input("Data final", end_date)

# Botão para atualizar
if st.sidebar.button("Atualizar dados"):
    st.session_state["update_data"] = True
else:
    if "update_data" not in st.session_state:
        st.session_state["update_data"] = True

# Carregar dados históricos
if st.session_state["update_data"]:
    with st.spinner("Carregando dados históricos..."):
        df = get_historical_data(
            ticker,
            selected_start_date,
            selected_end_date
        )
        st.session_state["historical_data"] = df
        st.session_state["update_data"] = False
else:
    df = st.session_state["historical_data"]

# Layout principal
col1, col2 = st.columns([2, 1])

# Gráfico de preços
with col1:
    st.subheader(f"Histórico de Preços - {ticker}")
    
    fig = go.Figure()
    
    # Candlestick
    fig.add_trace(go.Candlestick(
        x=df["date"],
        open=df["open"],
        high=df["high"],
        low=df["low"],
        close=df["close"],
        name="Preço"
    ))
    
    # Layout
    fig.update_layout(
        xaxis_title="Data",
        yaxis_title="Preço (R$)",
        height=500,
        margin=dict(l=0, r=0, t=0, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Gráfico de volume
    st.subheader("Volume de Negociação")
    
    fig_volume = px.bar(
        df,
        x="date",
        y="volume",
        color_discrete_sequence=["rgba(0, 0, 255, 0.5)"],
        height=200
    )
    
    fig_volume.update_layout(
        xaxis_title="Data",
        yaxis_title="Volume",
        margin=dict(l=0, r=0, t=0, b=0)
    )
    
    st.plotly_chart(fig_volume, use_container_width=True)

# Painel de predição
with col2:
    st.subheader("Predição de Retorno")
    
    # Data para predição
    pred_date = st.date_input(
        "Data para predição",
        datetime.now().date() + timedelta(days=1)
    )
    
    # Botão para predição
    if st.button("Fazer Predição"):
        with st.spinner("Calculando predição..."):
            # Obter últimos dados para features
            last_data = df.iloc[-1].to_dict()
            
            # Preparar features
            features = {
                "open": last_data["open"],
                "high": last_data["high"],
                "low": last_data["low"],
                "close": last_data["close"],
                "volume": last_data["volume"],
                "ret_1d": last_data["ret_1d"]
            }
            
            # Fazer predição
            prediction = get_prediction(
                ticker,
                pred_date.strftime("%Y-%m-%d"),
                features
            )
            
            if prediction:
                # Exibir resultado
                pred_value = prediction["prediction"]
                pred_type = prediction["prediction_kind"]
                model_version = prediction["model_version"]
                
                # Formatar valor
                if pred_type == "return_t_plus_1":
                    formatted_value = f"{pred_value:.2%}"
                    direction = "positivo" if pred_value > 0 else "negativo"
                    color = "green" if pred_value > 0 else "red"
                else:
                    formatted_value = f"{pred_value:.4f}"
                    direction = "N/A"
                    color = "blue"
                
                # Mostrar resultado
                st.metric(
                    label=f"Retorno Previsto para {pred_date.strftime('%d/%m/%Y')}",
                    value=formatted_value,
                    delta=direction
                )
                
                # Informações adicionais
                st.info(f"Tipo de predição: {pred_type}")
                st.info(f"Versão do modelo: {model_version}")
                
                # Calcular preço estimado
                last_close = last_data["close"]
                estimated_price = last_close * (1 + pred_value)
                
                st.metric(
                    label="Preço Estimado",
                    value=f"R$ {estimated_price:.2f}",
                    delta=f"R$ {estimated_price - last_close:.2f}"
                )
    
    # Estatísticas
    st.subheader("Estatísticas")
    
    # Calcular estatísticas
    stats = {
        "Último Preço": f"R$ {df.iloc[-1]['close']:.2f}",
        "Variação 1d": f"{df.iloc[-1]['ret_1d']:.2%}",
        "Máxima (período)": f"R$ {df['high'].max():.2f}",
        "Mínima (período)": f"R$ {df['low'].min():.2f}",
        "Volume Médio": f"{df['volume'].mean():.0f}"
    }
    
    # Exibir estatísticas
    for label, value in stats.items():
        st.metric(label=label, value=value)

# Seção de análise de retornos
st.subheader("Análise de Retornos Diários")

# Calcular retornos acumulados
df["ret_acum"] = (1 + df["ret_1d"]).cumprod() - 1

# Gráfico de retornos
col1, col2 = st.columns(2)

with col1:
    # Retornos diários
    fig_ret = px.bar(
        df,
        x="date",
        y="ret_1d",
        color=df["ret_1d"] > 0,
        color_discrete_map={True: "green", False: "red"},
        labels={"ret_1d": "Retorno Diário", "date": "Data"},
        title="Retornos Diários"
    )
    
    fig_ret.update_layout(showlegend=False)
    st.plotly_chart(fig_ret, use_container_width=True)

with col2:
    # Retornos acumulados
    fig_acum = px.line(
        df,
        x="date",
        y="ret_acum",
        labels={"ret_acum": "Retorno Acumulado", "date": "Data"},
        title="Retorno Acumulado no Período"
    )
    
    fig_acum.update_traces(line=dict(color="blue", width=2))
    st.plotly_chart(fig_acum, use_container_width=True)

# Rodapé
st.markdown("---")
st.caption("Dashboard de Predição de Preços B3 - Projeto 3")
st.caption(f"Última atualização: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")