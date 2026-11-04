output "function_arns" {
  value = module.manifest.function_arns
}

# Slice => function IDs, so a release step knows which images a slice needs.
output "slice_functions" {
  value = { for s in module.manifest.slices : s => sort([for fn, f in module.manifest.functions : fn if f.slice == s]) }
}

output "spa_bucket" {
  value = module.manifest.bucket_names["spa"]
}

output "distribution_id" {
  value = aws_cloudfront_distribution.this.id
}
