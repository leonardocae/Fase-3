output "s3_bucket_name" {
  description = "Name of the S3 bucket created for data storage"
  value       = aws_s3_bucket.data_bucket.id
}

output "glue_job_name" {
  description = "Name of the Glue ETL job"
  value       = aws_glue_job.etl_job.name
}

output "glue_database_name" {
  description = "Name of the Glue catalog database"
  value       = aws_glue_catalog_database.b3_database.name
}

output "athena_workgroup" {
  description = "Athena workgroup for querying data"
  value       = aws_athena_workgroup.b3_workgroup.name
}

output "lambda_trigger_function" {
  description = "Lambda function that triggers the Glue job"
  value       = aws_lambda_function.glue_trigger.function_name
}

output "api_caller_function" {
  description = "Lambda function that calls the data collection API"
  value       = aws_lambda_function.api_caller.function_name
}

output "cloudwatch_schedule_expression" {
  description = "CloudWatch schedule expression for API calls"
  value       = aws_cloudwatch_event_rule.schedule.schedule_expression
}