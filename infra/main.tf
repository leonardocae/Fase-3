# Terraform para provisionar infraestrutura AWS para o projeto

provider "aws" {
  region = var.aws_region
}

# S3 Bucket para armazenar dados e modelos
resource "aws_s3_bucket" "data_bucket" {
  bucket = var.bucket_name
  force_destroy = true
}

# Configuração de versionamento do bucket
resource "aws_s3_bucket_versioning" "data_bucket_versioning" {
  bucket = aws_s3_bucket.data_bucket.id
  versioning_configuration {
    status = "Enabled"
  }
}

# Estrutura de diretórios no S3
resource "aws_s3_object" "bronze_folder" {
  bucket = aws_s3_bucket.data_bucket.id
  key    = "b3/bronze/"
  content_type = "application/x-directory"
}

resource "aws_s3_object" "silver_folder" {
  bucket = aws_s3_bucket.data_bucket.id
  key    = "b3/silver/"
  content_type = "application/x-directory"
}

resource "aws_s3_object" "gold_folder" {
  bucket = aws_s3_bucket.data_bucket.id
  key    = "b3/gold/"
  content_type = "application/x-directory"
}

resource "aws_s3_object" "models_folder" {
  bucket = aws_s3_bucket.data_bucket.id
  key    = "models/"
  content_type = "application/x-directory"
}

resource "aws_s3_object" "scripts_folder" {
  bucket = aws_s3_bucket.data_bucket.id
  key    = "scripts/"
  content_type = "application/x-directory"
}

# Upload do script ETL para o S3
resource "aws_s3_object" "glue_script" {
  bucket = aws_s3_bucket.data_bucket.id
  key    = "scripts/glue_etl.py"
  source = "${path.module}/../etl/glue_etl.py"
  etag   = filemd5("${path.module}/../etl/glue_etl.py")
}

# Glue Database
resource "aws_glue_catalog_database" "b3_database" {
  name = "b3_stocks"
}

# IAM Role para o Glue
resource "aws_iam_role" "glue_role" {
  name = "GlueETLRole"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "glue.amazonaws.com"
        }
      },
    ]
  })
}

# Anexar políticas ao role do Glue
resource "aws_iam_role_policy_attachment" "glue_service" {
  role       = aws_iam_role.glue_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

resource "aws_iam_role_policy" "s3_access" {
  name = "S3AccessPolicy"
  role = aws_iam_role.glue_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
          "s3:ListBucket"
        ]
        Effect   = "Allow"
        Resource = [
          "${aws_s3_bucket.data_bucket.arn}",
          "${aws_s3_bucket.data_bucket.arn}/*"
        ]
      },
    ]
  })
}

# Glue Job
resource "aws_glue_job" "etl_job" {
  name     = "B3StockETLJob"
  role_arn = aws_iam_role.glue_role.arn

  command {
    name            = "glueetl"
    script_location = "s3://${var.bucket_name}/scripts/glue_etl.py"
    python_version  = "3"
  }

  default_arguments = {
    "--job-language"                     = "python"
    "--job-bookmark-option"              = "job-bookmark-enable"
    "--enable-metrics"                   = "true"
    "--enable-continuous-cloudwatch-log" = "true"
    "--source_path"                      = "s3://${var.bucket_name}/b3/bronze/"
    "--target_silver_path"               = "s3://${var.bucket_name}/b3/silver/"
    "--target_gold_path"                 = "s3://${var.bucket_name}/b3/gold/"
  }

  max_retries      = 2
  timeout          = 60
  worker_type      = "G.1X"
  number_of_workers = 2
  glue_version     = "3.0"

  depends_on = [aws_s3_object.glue_script]
}

# Lambda para trigger do Glue Job
resource "aws_lambda_function" "glue_trigger" {
  function_name    = "GlueJobTrigger"
  filename         = "${path.module}/lambda_function.zip"
  source_code_hash = filebase64sha256("${path.module}/lambda_function.zip")
  role             = aws_iam_role.lambda_role.arn
  handler          = "lambda_function.lambda_handler"
  runtime          = "python3.9"
  timeout          = 30

  environment {
    variables = {
      GLUE_JOB_NAME = aws_glue_job.etl_job.name
    }
  }
}

# IAM Role para o Lambda
resource "aws_iam_role" "lambda_role" {
  name = "LambdaGlueTriggerRole"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      },
    ]
  })
}

# Anexar políticas ao role do Lambda
resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "glue_start" {
  name = "GlueStartJobPolicy"
  role = aws_iam_role.lambda_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "glue:StartJobRun",
          "glue:GetJobRun",
          "glue:GetJobRuns",
          "glue:BatchStopJobRun"
        ]
        Effect   = "Allow"
        Resource = "*"
      },
    ]
  })
}

# S3 Event para trigger do Lambda quando novos arquivos são adicionados ao bronze
resource "aws_s3_bucket_notification" "bucket_notification" {
  bucket = aws_s3_bucket.data_bucket.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.glue_trigger.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "b3/bronze/"
    filter_suffix       = ".parquet"
  }

  depends_on = [aws_lambda_permission.allow_bucket]
}

# Permissão para o S3 invocar o Lambda
resource "aws_lambda_permission" "allow_bucket" {
  statement_id  = "AllowExecutionFromS3Bucket"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.glue_trigger.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.data_bucket.arn
}

# CloudWatch Event Rule para execução periódica do Lambda (coleta agendada)
resource "aws_cloudwatch_event_rule" "schedule" {
  name                = "b3-data-collection-schedule"
  description         = "Trigger B3 data collection every 15 minutes"
  schedule_expression = "rate(15 minutes)"
}

resource "aws_cloudwatch_event_target" "api_target" {
  rule      = aws_cloudwatch_event_rule.schedule.name
  target_id = "InvokeAPI"
  arn       = aws_lambda_function.api_caller.arn
}

# Lambda para chamar a API de coleta
resource "aws_lambda_function" "api_caller" {
  function_name    = "APICallerFunction"
  filename         = "${path.module}/api_caller_lambda.zip"
  source_code_hash = filebase64sha256("${path.module}/api_caller_lambda.zip")
  role             = aws_iam_role.api_caller_role.arn
  handler          = "lambda_function.lambda_handler"
  runtime          = "python3.9"
  timeout          = 30

  environment {
    variables = {
      API_URL = var.api_url
      API_KEY = var.api_key
    }
  }
}

# IAM Role para o Lambda de chamada da API
resource "aws_iam_role" "api_caller_role" {
  name = "APICallerLambdaRole"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "api_caller_basic" {
  role       = aws_iam_role.api_caller_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Permissão para o CloudWatch Events invocar o Lambda
resource "aws_lambda_permission" "allow_cloudwatch" {
  statement_id  = "AllowExecutionFromCloudWatch"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api_caller.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.schedule.arn
}

# Athena Workgroup
resource "aws_athena_workgroup" "b3_workgroup" {
  name = "b3-stock-analysis"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true

    result_configuration {
      output_location = "s3://${var.bucket_name}/athena-results/"
    }
  }
}