# Database-only VPC. Lambdas run outside it and reach Aurora through the RDS Data API,
# so there is no internet gateway, NAT gateway or route to either.

resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "${var.project}-${var.environment}" }
}

resource "aws_subnet" "private" {
  count = 2

  vpc_id                  = aws_vpc.this.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, count.index)
  availability_zone       = var.availability_zones[count.index]
  map_public_ip_on_launch = false

  tags = { Name = "${var.project}-${var.environment}-db-${count.index}" }
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "${var.project}-${var.environment}-db" }
}

resource "aws_route_table_association" "private" {
  count = 2

  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}

# No ingress and no egress rules: the Data API is reached over the AWS service plane.
resource "aws_security_group" "database" {
  name_prefix = "${var.project}-${var.environment}-db-"
  description = "Aurora cluster; no network ingress (RDS Data API only)."
  vpc_id      = aws_vpc.this.id

  lifecycle {
    create_before_destroy = true
  }
}
