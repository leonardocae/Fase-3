import boto3
import os
import json
import logging

# Configuração de logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Cliente Glue
glue_client = boto3.client('glue')

def lambda_handler(event, context):
    """
    Função Lambda que é acionada quando novos arquivos são adicionados ao bucket S3.
    Inicia o job do Glue para processar os dados.
    """
    try:
        # Obter nome do job do Glue das variáveis de ambiente
        glue_job_name = os.environ['GLUE_JOB_NAME']
        
        # Extrair informações do evento S3
        logger.info(f"Evento recebido: {json.dumps(event)}")
        
        # Verificar se o evento é do S3
        if 'Records' in event:
            for record in event['Records']:
                if 's3' in record:
                    bucket = record['s3']['bucket']['name']
                    key = record['s3']['object']['key']
                    
                    logger.info(f"Novo arquivo detectado: s3://{bucket}/{key}")
                    
                    # Extrair a data do caminho (assumindo formato s3://bucket/b3/bronze/trade_date=YYYY-MM-DD/...)
                    try:
                        # Extrair data do caminho
                        path_parts = key.split('/')
                        date_part = next((part for part in path_parts if part.startswith('trade_date=')), None)
                        
                        if date_part:
                            trade_date = date_part.split('=')[1]
                            logger.info(f"Data de negociação extraída: {trade_date}")
                        else:
                            trade_date = 'unknown'
                            logger.warning("Não foi possível extrair a data do caminho")
                    except Exception as e:
                        trade_date = 'unknown'
                        logger.warning(f"Erro ao extrair data: {str(e)}")
                    
                    # Iniciar job do Glue
                    response = glue_client.start_job_run(
                        JobName=glue_job_name,
                        Arguments={
                            '--source_path': f"s3://{bucket}/b3/bronze/",
                            '--target_silver_path': f"s3://{bucket}/b3/silver/",
                            '--target_gold_path': f"s3://{bucket}/b3/gold/",
                            '--trade_date': trade_date
                        }
                    )
                    
                    job_run_id = response['JobRunId']
                    logger.info(f"Job do Glue iniciado com sucesso. JobRunId: {job_run_id}")
                    
                    return {
                        'statusCode': 200,
                        'body': json.dumps({
                            'message': 'Glue job started successfully',
                            'jobRunId': job_run_id
                        })
                    }
        
        # Se não for um evento válido do S3
        logger.warning("Evento não reconhecido ou não contém registros S3")
        return {
            'statusCode': 400,
            'body': json.dumps({'message': 'Invalid S3 event'})
        }
        
    except Exception as e:
        logger.error(f"Erro ao processar evento: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({'message': f'Error: {str(e)}'})
        }