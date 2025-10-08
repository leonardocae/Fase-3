variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
  default     = "us-east-1"
}

variable "bucket_name" {
  description = "Name of the S3 bucket for data storage"
  type        = string
  default     = "b3-stock-prediction"
}

variable "api_url" {
  description = "URL of the data collection API"
  type        = string
  default     = "http://api.example.com"
}

variable "api_key" {
  description = "API key for authentication"
  type        = string
  default     = "default-key-replace-in-production"
  sensitive   = true
}