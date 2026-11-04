provider "aws" {
  region              = local.region
  allowed_account_ids = [var.allowed_account_id]

  default_tags {
    tags = local.tags
  }
}

# CloudFront certificates (and CLOUDFRONT-scope WAF) must live in us-east-1.
provider "aws" {
  alias               = "us_east_1"
  region              = "us-east-1"
  allowed_account_ids = [var.allowed_account_id]

  default_tags {
    tags = local.tags
  }
}

locals {
  region = "ap-southeast-1"

  tags = {
    Project     = var.project
    Environment = var.environment
    Owner       = var.owner
    ManagedBy   = "opentofu"
    g4t1        = var.project
  }
}
