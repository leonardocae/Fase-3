# Projeto 3 - Sistema de Previsão de Preços B3

Este projeto implementa um sistema completo de Machine Learning para previsão de movimentos de preços de ações da B3, com coleta de dados em tempo quase real, processamento em pipeline batch, e exposição de predições via API.

## Arquitetura

- **Coleta de Dados**: FastAPI com autenticação JWT
- **Armazenamento**: AWS S3 (bronze/silver/gold)
- **Processamento**: AWS Glue ETL
- **Consulta**: AWS Athena
- **Modelo**: XGBoost/LightGBM
- **Servir Predições**: FastAPI
- **Dashboard**: Streamlit
- **CI/CD**: GitHub Actions
- **IaC**: Terraform/CDK (opcional)

## Estrutura do Projeto

```
.
├── api/                  # API de coleta e predição
│   ├── app/              # Código da aplicação
│   ├── Dockerfile        # Container para deploy
│   └── requirements.txt  # Dependências
├── etl/                  # Scripts ETL e configurações Glue
├── model/                # Código de treinamento e avaliação
├── dashboard/            # Dashboard Streamlit
├── infra/                # Código de infraestrutura (Terraform/CDK)
└── README.md             # Documentação
```

## Instalação e Uso

### Requisitos
- Python 3.8+
- AWS CLI configurado
- Docker (opcional)

### Configuração Local

```bash
# Instalar dependências da API
cd api
pip install -r requirements.txt

# Executar API localmente
uvicorn app.main:app --reload

# Executar dashboard
cd ../dashboard
pip install -r requirements.txt
streamlit run app.py
```

## Endpoints da API

- `POST /ingest/run?date=YYYY-MM-DD` - Dispara coleta e grava dados em bronze
- `GET /ingest/status/<job_id>` - Status de coleta
- `POST /predict` - Retorna previsão para ticker e data
- `GET /healthz` - Healthcheck

## Fluxo de Dados

1. Coleta via API (bronze)
2. Processamento ETL via Glue (silver)
3. Geração de features (gold)
4. Treinamento do modelo
5. Servir predições via API
6. Visualização no dashboard