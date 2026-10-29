# The fixed one-environment allocation lives in modules/manifest so the workloads stack shares it.
# These aliases keep stack code and tests readable (local.buckets, local.functions, ...).
# Counts are asserted by tests/manifest.tftest.hcl.

module "manifest" {
  source = "./modules/manifest"

  project     = var.project
  environment = var.environment
  account_id  = var.allowed_account_id
}

locals {
  slices                  = module.manifest.slices
  buckets                 = module.manifest.buckets
  work_queues             = module.manifest.work_queues
  delivery_failure_queues = module.manifest.delivery_failure_queues
  functions               = module.manifest.functions
  schedules               = module.manifest.schedules
  bucket_names            = module.manifest.bucket_names
  bucket_arns             = module.manifest.bucket_arns
  queue_names             = module.manifest.queue_names
  queue_arns              = module.manifest.queue_arns
  role_names              = module.manifest.function_names
  role_arns               = module.manifest.role_arns
  trail_name              = module.manifest.trail_name
}
