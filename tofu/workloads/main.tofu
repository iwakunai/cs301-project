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

provider "aws" {
  region              = local.region
  allowed_account_ids = [var.allowed_account_id]

  default_tags {
    tags = local.tags
  }
}

# CLOUDFRONT-scope WAF must live in us-east-1.
provider "aws" {
  alias               = "us_east_1"
  region              = "us-east-1"
  allowed_account_ids = [var.allowed_account_id]

  default_tags {
    tags = local.tags
  }
}

module "manifest" {
  source = "../modules/manifest"

  project     = var.project
  environment = var.environment
  account_id  = var.allowed_account_id
}

# Read-only view of the foundation stack's outputs. Applying foundation first is required.
data "terraform_remote_state" "foundation" {
  backend = "s3"

  config = {
    bucket = var.foundation_state.bucket
    key    = var.foundation_state.key
    region = var.foundation_state.region
  }
}

locals {
  stack = data.terraform_remote_state.foundation.outputs.stack

  # A function exists only while its slice is enabled; queue triggers and schedules follow it.
  deployed = { for fn, f in module.manifest.functions : fn => f if anytrue([for s in var.enabled_slices : contains(module.manifest.slice_members[s], fn)]) }
}
