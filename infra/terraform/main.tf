terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Remote state in S3 — bucket created separately (see bootstrap/README.md)
  backend "s3" {
    bucket = "atlas-shop-tfstate-shalemkeys"
    key    = "atlas-shop/terraform.tfstate"
    region = "eu-west-2"
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "atlas-shop"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
