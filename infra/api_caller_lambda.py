import boto3
import os
import json
import logging
import requests
from datetime import datetime

# Configuração de logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    """
    Função Lambda que é acionada pelo CloudWatch Events para chamar a API de coleta.
    """
    try:
        # Obter configurações da API das variáveis de ambiente
        api_url = os.environ['API_URL']
        api_key = os.environ['API_KEY']
        
        # Data atual para coleta
        current_date = datetime.now().strftime('%Y-%m-%d')
        
        # Endpoint para ingestão
        ingest_endpoint = f"{api_url}/ingest/run"
        
        # Cabeçalhos da requisição
        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        }
        
        # Payload da requisição
        payload = {
            'date': current_date
        }
        
        logger.info(f"Chamando API de coleta para data {current_date}")
        
        # Fazer requisição POST para a API
        response = requests.post(
            ingest_endpoint,
            headers=headers,
            json=payload,
            timeout=30  # timeout em segundos
        )
        
        # Verificar resposta
        if response.status_code == 200:
            response_data = response.json()
            job_id = response_data.get('job_id')
            status = response_data.get('status')
            
            logger.info(f"Coleta iniciada com sucesso. JobID: {job_id}, Status: {status}")
            
            return {
                'statusCode': 200,
                'body': json.dumps({
                    'message': 'Data collection started successfully',
                    'job_id': job_id,
                    'status': status
                })
            }
        else:
            logger.error(f"Erro na chamada da API. Status: {response.status_code}, Resposta: {response.text}")
            
            return {
                'statusCode': response.status_code,
                'body': json.dumps({
                    'message': 'Error calling data collection API',
                    'api_response': response.text
                })
            }
            
    except Exception as e:
        logger.error(f"Erro ao chamar API de coleta: {str(e)}")
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'message': f'Error: {str(e)}'
            })
        }