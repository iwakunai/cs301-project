terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.66"
    }
  }

  required_version = ">= 1.12"

  # Partial configuration: supply values with `tofu init -backend-config=backend.hcl`.
  backend "s3" {}
}
