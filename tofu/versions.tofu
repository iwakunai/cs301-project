terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.66"
    }
  }

  required_version = ">= 1.12"

  # Partial configuration: supply bucket/key/region with
  # `tofu init -backend-config=backend.hcl` (see backend.hcl.example).
  backend "s3" {}
}
