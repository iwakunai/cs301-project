# Creating the state bucket (M3) and a scoped deploy role (M2)

> **Status update, 6 November 2026 (checked at `main` `53750d6`):** this runbook has since been used: Deploy plans and applies through its OIDC roles, and the "Nothing here has been run" notice below is out of date. Do not re-run its commands against the existing account without checking what already exists. The text below keeps its original date and scope. Current deployment status: [AWS status](AWS-STATUS-AND-NEXT-STEPS.md).


Operator runbook for the two things that must exist in AWS before `tofu init` and `scripts/deploy.sh` can work. Neither can be created by OpenTofu: the state bucket must exist before OpenTofu has anywhere to keep state, and the role is the identity OpenTofu runs as.

**Nothing here has been run.** Every command creates real AWS resources, and `AGENTS.md` requires an explicit request before any cloud deployment. The IAM policies in Part 2 were written from the resource types in `tofu/` and `tofu/workloads/` and have **not** been tested against a real apply. Expect to add a few missing actions on the first run (section 2.6). Part 2 states every known gap.

Written against branch `infra/opentofu-aws-2026-10-29`, after commit `047af1c`. Use the same shell for all commands in a part, because later commands reuse variables set earlier.

---

## 0. Sign in and check the account

```sh
aws login --profile g4t1-root      # the earlier session had expired; this opens a browser
export AWS_PROFILE=g4t1-root
aws sts get-caller-identity        # confirm the account ID is the one you intend to use
```

If you see `InvalidClientTokenId`, a stale `[default]` block in `~/.aws/credentials` holds an expired temporary token (it has an `aws_session_token` line). Rename or remove that block once you are sure you don't need it. Environment variables `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` also override the profile.

Check the account against `docs/OPENTOFU.md` M1 before going further. The old starter's untracked state mentions `426909276917`, and `g4t1-root` points at the same account. Confirm it is the intended one. `g4t1-root` is the profile for `TEAM-G4T1`, an IAM user that is not meant for deploys: use it only for the one-time setup in Parts 1 and 2 if your team agrees, and never for `tofu` or `deploy.sh`.

---

# Part 1: The state bucket (M3)

## 1.1 Create it

```sh
REGION=ap-southeast-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=g4t1-crm-tfstate-${ACCOUNT}-${REGION}-an
echo "$BUCKET"

aws s3api create-bucket \
  --bucket "$BUCKET" \
  --bucket-namespace account-regional \
  --region "$REGION" \
  --create-bucket-configuration LocationConstraint="$REGION"
```

`LocationConstraint` is required in every region except `us-east-1`. Without it you get `IllegalLocationConstraintException`.

The name deliberately does not start with `g4t1-crm-prod-`, the prefix of the stack's own buckets. The deploy role in Part 2 is scoped to that prefix, so it cannot touch the state bucket's configuration.

## 1.2 Lock it down

```sh
# Block all public access
aws s3api put-public-access-block --bucket "$BUCKET" \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# Versioning: lets you recover an earlier state file
aws s3api put-bucket-versioning --bucket "$BUCKET" \
  --versioning-configuration Status=Enabled

# Encryption at rest. SSE-S3 is deliberate: the stack's KMS key does not exist yet.
aws s3api put-bucket-encryption --bucket "$BUCKET" \
  --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"},"BucketKeyEnabled":true}]}'

# Disable ACLs: the bucket owner owns every object
aws s3api put-bucket-ownership-controls --bucket "$BUCKET" \
  --ownership-controls 'Rules=[{ObjectOwnership=BucketOwnerEnforced}]'

# TLS only (matches what the stack itself does for its buckets)
aws s3api put-bucket-policy --bucket "$BUCKET" --policy "{
  \"Version\":\"2012-10-17\",
  \"Statement\":[{
    \"Sid\":\"DenyInsecureTransport\",\"Effect\":\"Deny\",\"Principal\":\"*\",\"Action\":\"s3:*\",
    \"Resource\":[\"arn:aws:s3:::$BUCKET\",\"arn:aws:s3:::$BUCKET/*\"],
    \"Condition\":{\"Bool\":{\"aws:SecureTransport\":\"false\"}}
  }]
}"

# Optional: stop old state versions piling up
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" --lifecycle-configuration '{
  "Rules":[{"ID":"expire-old-state-versions","Status":"Enabled","Filter":{},
    "NoncurrentVersionExpiration":{"NoncurrentDays":90},
    "AbortIncompleteMultipartUpload":{"DaysAfterInitiation":7}}]
}'
```

## 1.3 Verify

```sh
aws s3api get-public-access-block --bucket "$BUCKET"
aws s3api get-bucket-versioning   --bucket "$BUCKET"   # Status: Enabled
aws s3api get-bucket-encryption   --bucket "$BUCKET"
aws s3api get-bucket-location     --bucket "$BUCKET"   # ap-southeast-1
```

## 1.4 Point both stacks at it

Run these from the repo root.

```sh
cp tofu/backend.hcl.example            tofu/backend.hcl
cp tofu/workloads/backend.hcl.example  tofu/workloads/backend.hcl
```

Put the bucket name on the `bucket =` line of **both** files. Keep the keys different so the stacks have separate state:

```hcl
# tofu/backend.hcl
bucket       = "g4t1-crm-tfstate-<account-id>-ap-southeast-1-an"
key          = "g4t1-crm/foundation/terraform.tfstate"
region       = "ap-southeast-1"
encrypt      = true
use_lockfile = true

# tofu/workloads/backend.hcl: same bucket, key "g4t1-crm/workloads/terraform.tfstate"
```

In `tofu/workloads/prod.tfvars`, set `foundation_state.bucket` to the same name:

```hcl
foundation_state = {
  bucket = "g4t1-crm-tfstate-<account-id>-ap-southeast-1-an"
  key    = "g4t1-crm/foundation/terraform.tfstate"
  region = "ap-southeast-1"
}
```

Check that OpenTofu can use it (needs credentials that can read and write the bucket, so run it as a deployer assuming the role from Part 2; the deploy role cannot exist until Part 2 is done, so for the very first `init` an administrator can run it):

```sh
tofu -chdir=tofu init -backend-config=backend.hcl
```

The `terraform.tfstate*` files already in `tofu/` are the unused starter state. Decline any offer to migrate them.

## 1.5 Notes

- `use_lockfile = true` locks with an S3 object next to the state file (OpenTofu 1.10+). No DynamoDB table is needed. The identity needs `s3:ListBucket`, `s3:GetObject`, `s3:PutObject` and `s3:DeleteObject` on this bucket, which Part 2 grants.
- Neither backend file holds a credential. The bucket name is an identifier. Both files are git-ignored.
- No stack contains this bucket, so `tofu destroy` never touches it. Delete it by hand last. Versioning is on, so every version has to be deleted first (`docs/AWS-APPLY-AND-TEARDOWN.md` section 4.7).

---

# Part 2: A scoped deploy role (M2)

## 2.1 What this gives you, and what it does not

You get a role named `g4t1-crm-tofu-deploy` with permissions for only the AWS services the two stacks use. Its resource access is limited to names starting `g4t1-crm-prod` where the service supports that. You assume it for `tofu` and `scripts/deploy.sh`, instead of running them as an account-wide user.

**Assumed setup:** the account is an AWS Organizations *member* account, so IAM Identity Center is not available, and each developer has their own IAM user. Developers sign in as themselves, and a group-controlled, MFA-gated role (2.4) is what they run `tofu` as. Nobody shares a login or an access key for deploys.

Be clear about the limits:

- **Services without name-based scoping are granted broadly.** API Gateway, CloudFront, WAF, Route 53, KMS, ACM and parts of EC2 either have no resource-level permissions for creating things, or the resource ID only exists after creation. Those statements use `*` or a wide pattern. The region guard still applies to most of them.
- **It can effectively grant itself more power inside its prefix.** The stacks create Lambda execution roles with inline policies, so the deploy role needs `iam:CreateRole`, `iam:PutRolePolicy` and `iam:PassRole` on `role/g4t1-crm-prod*`. Someone holding this role could create a role there with a very broad inline policy and run a Lambda as it. Closing that needs a permissions boundary, which is not set up here (section 2.7). Treat the role as powerful and keep the `g4t1-crm-deployers` group small.
- **It does not cover the app's runtime access.** Running `scripts/migrate-aurora.sh` and `scripts/seed-cloud.sh` (M8, M9) needs `rds-data:*` and read access to the Aurora secret, plus Cognito admin actions. Those are separate, deliberate permissions, and the deploy role does not have them.
- **It is not a substitute for review.** Untested policies, a plan you did not read and a role that can create IAM roles are three separate risks. Review the plan before every `apply`.

The role comes in four managed policies because one IAM managed policy is limited to 6,144 characters:

| Policy | Covers |
|---|---|
| `g4t1-crm-tofu-a-state-guardrails` | Read and write on the state bucket; deny actions outside `ap-southeast-1` and `us-east-1`; deny creating IAM users, access keys, and attaching managed policies; deny creating or deleting a Route 53 hosted zone and every Route 53 Domains action, which covers registering, transferring, deleting or renewing a domain (the stack only manages records in the existing zone) |
| `g4t1-crm-tofu-b-data` | S3 (project buckets), KMS, SQS, SNS, ECR, Secrets Manager, RDS, the VPC parts of EC2 |
| `g4t1-crm-tofu-c-compute` | Lambda, CloudWatch Logs and alarms, EventBridge, Scheduler, API Gateway, Cognito |
| `g4t1-crm-tofu-d-edge-iam` | CloudFront, WAF, ACM, Route 53, SES, Budgets, CloudTrail, IAM roles |

Why the project prefix works: bucket names are `<project>-<environment>-<key>-<account>`, queue and function names are `<project>-<environment>-<key>`, and the Lambda roles use the function name, so `g4t1-crm-prod` matches them all. The ECR repository is `<project>-<environment>` and the SNS topic is `AmazonTextract-<project>-<environment>`; both are handled separately in the policies. If you change `project` or `environment`, change the prefix below too.

## 2.2 Choose the values

```sh
export AWS_PROFILE=g4t1-root
REGION=ap-southeast-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
PREFIX=g4t1-crm-prod                       # <project>-<environment>
STATE_BUCKET=g4t1-crm-tfstate-$ACCOUNT-$REGION-an    # from Part 1
ROLE=g4t1-crm-tofu-deploy
TAG_VALUE=g4t1-crm                        # every role and policy created below is tagged g4t1=$TAG_VALUE
D=$(mktemp -d); echo "$D"                 # policy files go here, outside the repo
```

**Who does what.** `TEAM-G4T1` is an IAM user that is not meant for deploys, so it never runs `tofu` or `scripts/deploy.sh`. The one-time setup in Part 1 and Part 2 (creating a bucket, policies and a role) is administration, not deployment, so it can be done by whichever identity holds IAM administration rights. Use `TEAM-G4T1` for that only if the team agrees; otherwise ask an administrator to run these commands. Check the setup identity with `aws iam list-roles --max-items 1`. The people who deploy are separate IAM users, who belong to the group created in 2.4.

## 2.3 Write the four policies

Each command writes a JSON file with placeholders, then one `sed` fills them in.

```sh
cat > "$D/a-state-guardrails.json" <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "StateBucketList",
      "Effect": "Allow",
      "Action": ["s3:ListBucket", "s3:GetBucketLocation", "s3:GetBucketVersioning"],
      "Resource": "arn:aws:s3:::__STATE_BUCKET__"
    },
    {
      "Sid": "StateObjects",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::__STATE_BUCKET__/*"
    },
    {
      "Sid": "DenyOtherRegions",
      "Effect": "Deny",
      "NotAction": ["iam:*", "sts:*", "cloudfront:*", "route53:*", "budgets:*", "support:*", "ce:*"],
      "Resource": "*",
      "Condition": {"StringNotEquals": {"aws:RequestedRegion": ["ap-southeast-1", "us-east-1"]}}
    },
    {
      "Sid": "DenyIdentityCreation",
      "Effect": "Deny",
      "Action": [
        "iam:CreateUser", "iam:CreateAccessKey", "iam:CreateLoginProfile", "iam:UpdateLoginProfile",
        "iam:CreateGroup", "iam:AttachUserPolicy", "iam:PutUserPolicy", "iam:AttachRolePolicy",
        "iam:CreatePolicyVersion", "iam:CreateSAMLProvider", "iam:CreateOpenIDConnectProvider"
      ],
      "Resource": "*"
    },
    {
      "Sid": "DenyHostedZonesAndDomains",
      "Effect": "Deny",
      "Action": [
        "route53:CreateHostedZone", "route53:DeleteHostedZone", "route53:AssociateVPCWithHostedZone",
        "route53:CreateReusableDelegationSet", "route53:DeleteReusableDelegationSet",
        "route53domains:*"
      ],
      "Resource": "*"
    },
    {
      "Sid": "DenyOrganizations",
      "Effect": "Deny",
      "Action": ["organizations:*", "account:*"],
      "Resource": "*"
    }
  ]
}
EOF

cat > "$D/b-data.json" <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ProjectBuckets",
      "Effect": "Allow",
      "Action": "s3:*",
      "Resource": ["arn:aws:s3:::__PREFIX__-*", "arn:aws:s3:::__PREFIX__-*/*"]
    },
    {
      "Sid": "S3AccountReads",
      "Effect": "Allow",
      "Action": ["s3:ListAllMyBuckets", "s3:GetAccountPublicAccessBlock"],
      "Resource": "*"
    },
    {
      "Sid": "KmsManage",
      "Effect": "Allow",
      "Action": [
        "kms:CreateKey", "kms:CreateAlias", "kms:DeleteAlias", "kms:UpdateAlias", "kms:DescribeKey",
        "kms:GetKeyPolicy", "kms:PutKeyPolicy", "kms:GetKeyRotationStatus", "kms:EnableKeyRotation",
        "kms:DisableKeyRotation", "kms:ListAliases", "kms:ListResourceTags", "kms:ListKeyPolicies",
        "kms:TagResource", "kms:UntagResource", "kms:ScheduleKeyDeletion", "kms:CancelKeyDeletion",
        "kms:EnableKey", "kms:DisableKey", "kms:UpdateKeyDescription", "kms:CreateGrant"
      ],
      "Resource": "*"
    },
    {
      "Sid": "Queues",
      "Effect": "Allow",
      "Action": "sqs:*",
      "Resource": "arn:aws:sqs:__REGION__:__ACCOUNT__:__PREFIX__-*"
    },
    {
      "Sid": "QueueList",
      "Effect": "Allow",
      "Action": "sqs:ListQueues",
      "Resource": "*"
    },
    {
      "Sid": "Topics",
      "Effect": "Allow",
      "Action": "sns:*",
      "Resource": [
        "arn:aws:sns:__REGION__:__ACCOUNT__:__PREFIX__-*",
        "arn:aws:sns:__REGION__:__ACCOUNT__:AmazonTextract-__PREFIX__"
      ]
    },
    {
      "Sid": "Repository",
      "Effect": "Allow",
      "Action": "ecr:*",
      "Resource": "arn:aws:ecr:__REGION__:__ACCOUNT__:repository/__PREFIX__"
    },
    {
      "Sid": "EcrLogin",
      "Effect": "Allow",
      "Action": "ecr:GetAuthorizationToken",
      "Resource": "*"
    },
    {
      "Sid": "Secrets",
      "Effect": "Allow",
      "Action": "secretsmanager:*",
      "Resource": "arn:aws:secretsmanager:__REGION__:__ACCOUNT__:secret:__PREFIX__/*"
    },
    {
      "Sid": "Aurora",
      "Effect": "Allow",
      "Action": "rds:*",
      "Resource": [
        "arn:aws:rds:__REGION__:__ACCOUNT__:*:__PREFIX__*",
        "arn:aws:rds:__REGION__:__ACCOUNT__:*:default*"
      ]
    },
    {
      "Sid": "AuroraReads",
      "Effect": "Allow",
      "Action": ["rds:Describe*", "rds:ListTagsForResource"],
      "Resource": "*"
    },
    {
      "Sid": "VpcNetworking",
      "Effect": "Allow",
      "Action": [
        "ec2:CreateVpc", "ec2:DeleteVpc", "ec2:ModifyVpcAttribute",
        "ec2:CreateSubnet", "ec2:DeleteSubnet", "ec2:ModifySubnetAttribute",
        "ec2:CreateRouteTable", "ec2:DeleteRouteTable", "ec2:AssociateRouteTable", "ec2:DisassociateRouteTable",
        "ec2:CreateSecurityGroup", "ec2:DeleteSecurityGroup",
        "ec2:AuthorizeSecurityGroupIngress", "ec2:AuthorizeSecurityGroupEgress",
        "ec2:RevokeSecurityGroupIngress", "ec2:RevokeSecurityGroupEgress",
        "ec2:CreateTags", "ec2:DeleteTags",
        "ec2:DescribeVpcs", "ec2:DescribeVpcAttribute", "ec2:DescribeSubnets", "ec2:DescribeRouteTables",
        "ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules", "ec2:DescribeTags",
        "ec2:DescribeAvailabilityZones", "ec2:DescribeAccountAttributes", "ec2:DescribeNetworkInterfaces",
        "ec2:DescribeInternetGateways", "ec2:DescribeNetworkAcls", "ec2:DescribeVpcEndpoints"
      ],
      "Resource": "*"
    }
  ]
}
EOF

cat > "$D/c-compute.json" <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "Functions",
      "Effect": "Allow",
      "Action": "lambda:*",
      "Resource": [
        "arn:aws:lambda:__REGION__:__ACCOUNT__:function:__PREFIX__-*",
        "arn:aws:lambda:__REGION__:__ACCOUNT__:event-source-mapping:*"
      ]
    },
    {
      "Sid": "LambdaAccountReads",
      "Effect": "Allow",
      "Action": ["lambda:GetAccountSettings", "lambda:ListEventSourceMappings"],
      "Resource": "*"
    },
    {
      "Sid": "LogGroups",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup", "logs:DeleteLogGroup", "logs:PutRetentionPolicy", "logs:DeleteRetentionPolicy",
        "logs:TagResource", "logs:UntagResource", "logs:ListTagsForResource", "logs:ListTagsLogGroup",
        "logs:TagLogGroup", "logs:UntagLogGroup", "logs:AssociateKmsKey", "logs:DisassociateKmsKey"
      ],
      "Resource": "arn:aws:logs:__REGION__:__ACCOUNT__:log-group:*"
    },
    {
      "Sid": "LogReads",
      "Effect": "Allow",
      "Action": "logs:DescribeLogGroups",
      "Resource": "*"
    },
    {
      "Sid": "Alarms",
      "Effect": "Allow",
      "Action": [
        "cloudwatch:PutMetricAlarm", "cloudwatch:DeleteAlarms", "cloudwatch:DescribeAlarms",
        "cloudwatch:ListTagsForResource", "cloudwatch:TagResource", "cloudwatch:UntagResource"
      ],
      "Resource": "*"
    },
    {
      "Sid": "EventRules",
      "Effect": "Allow",
      "Action": "events:*",
      "Resource": "arn:aws:events:__REGION__:__ACCOUNT__:rule/__PREFIX__-*"
    },
    {
      "Sid": "Schedules",
      "Effect": "Allow",
      "Action": "scheduler:*",
      "Resource": [
        "arn:aws:scheduler:__REGION__:__ACCOUNT__:schedule/*/__PREFIX__-*",
        "arn:aws:scheduler:__REGION__:__ACCOUNT__:schedule-group/*"
      ]
    },
    {
      "Sid": "ApiGateway",
      "Effect": "Allow",
      "Action": "apigateway:*",
      "Resource": "arn:aws:apigateway:__REGION__::/*"
    },
    {
      "Sid": "CognitoManage",
      "Effect": "Allow",
      "Action": [
        "cognito-idp:CreateUserPool", "cognito-idp:DeleteUserPool", "cognito-idp:UpdateUserPool",
        "cognito-idp:DescribeUserPool", "cognito-idp:AddCustomAttributes",
        "cognito-idp:GetUserPoolMfaConfig", "cognito-idp:SetUserPoolMfaConfig",
        "cognito-idp:CreateUserPoolClient", "cognito-idp:UpdateUserPoolClient",
        "cognito-idp:DeleteUserPoolClient", "cognito-idp:DescribeUserPoolClient",
        "cognito-idp:CreateUserPoolDomain", "cognito-idp:UpdateUserPoolDomain",
        "cognito-idp:DeleteUserPoolDomain", "cognito-idp:DescribeUserPoolDomain",
        "cognito-idp:CreateGroup", "cognito-idp:DeleteGroup", "cognito-idp:GetGroup", "cognito-idp:UpdateGroup",
        "cognito-idp:TagResource", "cognito-idp:UntagResource", "cognito-idp:ListTagsForResource",
        "cognito-idp:GetLogDeliveryConfiguration", "cognito-idp:SetLogDeliveryConfiguration"
      ],
      "Resource": "*"
    }
  ]
}
EOF

cat > "$D/d-edge-iam.json" <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "Cloudfront",
      "Effect": "Allow",
      "Action": "cloudfront:*",
      "Resource": "*"
    },
    {
      "Sid": "Waf",
      "Effect": "Allow",
      "Action": "wafv2:*",
      "Resource": "*"
    },
    {
      "Sid": "Certificates",
      "Effect": "Allow",
      "Action": [
        "acm:RequestCertificate", "acm:DescribeCertificate", "acm:GetCertificate", "acm:DeleteCertificate",
        "acm:ListCertificates", "acm:ListTagsForCertificate", "acm:AddTagsToCertificate", "acm:RemoveTagsFromCertificate"
      ],
      "Resource": "*"
    },
    {
      "Sid": "Dns",
      "Effect": "Allow",
      "Action": "route53:*",
      "Resource": "*"
    },
    {
      "Sid": "Email",
      "Effect": "Allow",
      "Action": "ses:*",
      "Resource": "arn:aws:ses:*:__ACCOUNT__:*"
    },
    {
      "Sid": "SingaporeSesReceiptProvisioning",
      "Effect": "Allow",
      "Action": [
        "ses:CreateReceiptRuleSet", "ses:CreateReceiptRule", "ses:DescribeReceiptRuleSet",
        "ses:DescribeReceiptRule", "ses:DescribeActiveReceiptRuleSet",
        "ses:SetActiveReceiptRuleSet", "ses:UpdateReceiptRule"
      ],
      "Resource": "*",
      "Condition": {
        "StringEquals": {
          "aws:RequestedRegion": "__REGION__",
          "aws:PrincipalAccount": "__ACCOUNT__"
        }
      }
    },
    {
      "Sid": "Budget",
      "Effect": "Allow",
      "Action": "budgets:*",
      "Resource": "arn:aws:budgets::__ACCOUNT__:budget/__PREFIX__*"
    },
    {
      "Sid": "BudgetReads",
      "Effect": "Allow",
      "Action": ["budgets:ViewBudget", "budgets:DescribeBudgets"],
      "Resource": "*"
    },
    {
      "Sid": "Trail",
      "Effect": "Allow",
      "Action": "cloudtrail:*",
      "Resource": "arn:aws:cloudtrail:__REGION__:__ACCOUNT__:trail/__PREFIX__*"
    },
    {
      "Sid": "TrailReads",
      "Effect": "Allow",
      "Action": ["cloudtrail:DescribeTrails", "cloudtrail:GetTrailStatus", "cloudtrail:ListTags"],
      "Resource": "*"
    },
    {
      "Sid": "FunctionRoles",
      "Effect": "Allow",
      "Action": [
        "iam:CreateRole", "iam:DeleteRole", "iam:GetRole", "iam:UpdateRole", "iam:UpdateAssumeRolePolicy",
        "iam:TagRole", "iam:UntagRole",
        "iam:PutRolePolicy", "iam:GetRolePolicy", "iam:DeleteRolePolicy",
        "iam:ListRolePolicies", "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole"
      ],
      "Resource": "arn:aws:iam::__ACCOUNT__:role/__PREFIX__*"
    },
    {
      "Sid": "PassFunctionRoles",
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": "arn:aws:iam::__ACCOUNT__:role/__PREFIX__*",
      "Condition": {
        "StringEquals": {
          "iam:PassedToService": ["lambda.amazonaws.com", "scheduler.amazonaws.com"]
        }
      }
    },
    {
      "Sid": "AuroraServiceLinkedRole",
      "Effect": "Allow",
      "Action": "iam:CreateServiceLinkedRole",
      "Resource": "arn:aws:iam::__ACCOUNT__:role/aws-service-role/rds.amazonaws.com/*",
      "Condition": {"StringEquals": {"iam:AWSServiceName": "rds.amazonaws.com"}}
    }
  ]
}
EOF

for f in a-state-guardrails b-data c-compute d-edge-iam; do
  sed -i.bak \
    -e "s|__STATE_BUCKET__|$STATE_BUCKET|g" -e "s|__PREFIX__|$PREFIX|g" \
    -e "s|__ACCOUNT__|$ACCOUNT|g" -e "s|__REGION__|$REGION|g" "$D/$f.json"
  rm "$D/$f.json.bak"
  python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(sys.argv[1].split('/')[-1], 'ok,', len(json.dumps(d, separators=(',',':'))), 'chars (limit 6144)')" "$D/$f.json"
done
```

Read each file once before creating it. The Python line checks that each is valid JSON and under the managed-policy size limit.

**SES receipt permission correction,7November2026:** receipt-management actions do not support resource-level IAM scoping, so the separate region/account-limited receipt statement above uses `Resource: "*"`; the ARN-scoped Email statement alone cannot authorize receipt-set creation. For an existing GitHub deployment role, follow the [partial-apply recovery](aws-channels/PARTIAL-APPLY-2026-11-07.md) and its role-only inline patch instead of replacing a shared managed policy. This documentation does not change live IAM permissions automatically.

## 2.4 Create the role and attach the policies

This account is an Organizations member account, so IAM Identity Center is not available, and each developer has their own IAM user. Access is therefore controlled with a **group**, not a hand-typed list of users:

- The role's trust policy trusts the account itself, and only when the caller signed in with MFA. On its own that trust lets nobody in, because an identity also needs a permission to assume the role.
- The group `g4t1-crm-deployers` holds the only policy that grants `sts:AssumeRole` on this role. Adding or removing a developer from the group is how access changes.
- **`TEAM-G4T1` is not meant for deploys: never add it to the group.** Also check that no other user or group has `AdministratorAccess` or `sts:*` that you did not intend, because an identity with those can assume the role too.

```sh
cat > "$D/trust.json" <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"AWS": "arn:aws:iam::${ACCOUNT}:root"},
    "Action": "sts:AssumeRole",
    "Condition": {"Bool": {"aws:MultiFactorAuthPresent": "true"}}
  }]
}
EOF
python3 -c "import json,sys; json.load(open(sys.argv[1])); print('trust.json ok')" "$D/trust.json"
grep '"AWS"' "$D/trust.json"          # must read exactly arn:aws:iam::<12-digit account>:root, nothing else

aws iam create-role --role-name "$ROLE" \
  --assume-role-policy-document "file://$D/trust.json" \
  --description "OpenTofu deploy role for g4t1-crm (scoped; see docs/AWS-STATE-BUCKET-AND-DEPLOY-ROLE.md)" \
  --tags "Key=g4t1,Value=${TAG_VALUE}"

# If the role already exists (an earlier run), tag it instead; this is safe to repeat:
# aws iam tag-role --role-name "$ROLE" --tags "Key=g4t1,Value=${TAG_VALUE}"
```

**zsh pitfall.** In zsh, `$ACCOUNT:root` is read as the history-style modifier `:r`, which strips a "file extension", so the principal silently became `arn:aws:iam::<account>oot` and `create-role` failed with `Invalid principal in policy`. Always write `${ACCOUNT}:root`, and check the `grep '"AWS"'` line above. The JSON syntax check cannot catch this, because the broken value is still valid JSON.

Create and attach the four policies. This loop can be re-run: it creates a missing policy, adds a new version to an existing one (so the policy text matches the files in `$D`), and stops on the first failure.

```sh
for f in a-state-guardrails b-data c-compute d-edge-iam; do
  arn="arn:aws:iam::${ACCOUNT}:policy/g4t1-crm-tofu-$f"
  if aws iam get-policy --policy-arn "$arn" >/dev/null 2>&1; then
    # a managed policy keeps at most 5 versions; delete the oldest non-default one first if this fails
    aws iam create-policy-version --policy-arn "$arn" \
      --policy-document "file://$D/$f.json" --set-as-default >/dev/null || break
  else
    aws iam create-policy --policy-name "g4t1-crm-tofu-$f" \
      --policy-document "file://$D/$f.json" --tags "Key=g4t1,Value=${TAG_VALUE}" >/dev/null || break
  fi
  # create-policy-version cannot set tags, so tag every policy (a no-op when it already has the tag)
  aws iam tag-policy --policy-arn "$arn" --tags "Key=g4t1,Value=${TAG_VALUE}" || break
  aws iam attach-role-policy --role-name "$ROLE" --policy-arn "$arn" || break
  echo "attached $arn"
done
```

IAM groups cannot be tagged, so `g4t1-crm-deployers` (below) carries no tag. The setup identity needs `iam:TagRole` and `iam:TagPolicy` (an administrator has them). The deploy role itself already has `iam:TagRole` on `role/g4t1-crm-prod*`, which is what lets it tag the Lambda roles the stacks create; those carry the stacks' own tags (`Project`, `Environment`, `Owner`, `ManagedBy` and `g4t1`, set from `local.tags` as provider default tags).

### Create the group and add the developers

Run this as the administrator, after the role exists. The group policy is what actually lets a developer assume the role:

```sh
GROUP=g4t1-crm-deployers
aws iam create-group --group-name "$GROUP"

cat > "$D/group-assume.json" <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": "sts:AssumeRole",
    "Resource": "arn:aws:iam::${ACCOUNT}:role/$ROLE"
  }]
}
EOF
python3 -c "import json,sys; json.load(open(sys.argv[1])); print('group-assume.json ok')" "$D/group-assume.json"
aws iam put-group-policy --group-name "$GROUP" --policy-name assume-deploy-role \
  --policy-document "file://$D/group-assume.json"

aws iam list-users --query 'Users[].UserName' --output text     # pick the developers who deploy
aws iam add-user-to-group --group-name "$GROUP" --user-name <person>   # once per person
```

Each person registers a virtual MFA device on their own IAM user (the IAM console, "Security credentials") before they can assume the role. The trust policy refuses a session without MFA. This is how the role is gated. It means `aws login` alone may not be enough: that sign-in may not carry the MFA flag, which is why the profile in 2.5 asks for the MFA code at the moment it assumes the role. The MFA behaviour of `aws login` sessions is untested here.

The policies make no other change for a developer: their IAM users still have whatever permissions they had. Review those separately, and keep the deploy role the only way they change this stack.

## 2.5 Use it (each developer, on their own machine)

The role requires MFA, and `tofu` cannot prompt for a one-time code. As far as I know the AWS SDK that `tofu` uses has no built-in prompt, so a profile with `mfa_serial` can fail when `tofu` reads it directly. Let the AWS CLI do the assume-role and hand `tofu` plain environment variables.

1. **Sign in as your own IAM user.** Either of these (not `TEAM-G4T1`):
   ```sh
   aws login --profile g4t1-user-login          # browser sign-in with your IAM user; no stored key
   ```
   or an access key created for your own user and used only for assuming the role (`aws configure --profile g4t1-user-login`). Prefer the first. Do not put the key in the repo.
2. **Add a profile that assumes the role**, using your own username and MFA device:
   ```ini
   # ~/.aws/config
   [profile g4t1-deploy]
   role_arn       = arn:aws:iam::<account-id>:role/g4t1-crm-tofu-deploy
   source_profile = g4t1-user-login
   mfa_serial     = arn:aws:iam::<account-id>:mfa/<your-iam-username>
   region         = ap-southeast-1
   ```
3. **Export short-lived credentials** (the CLI asks for your authenticator code), then run the stacks:
   ```sh
   eval "$(aws configure export-credentials --profile g4t1-deploy --format env)"
   aws sts get-caller-identity          # should show assumed-role/g4t1-crm-tofu-deploy
   scripts/deploy.sh plan
   ```
   The credentials last about an hour. When `tofu` reports expired or invalid credentials, run the `eval` line again. Nothing is written to disk and nothing needs to go in the repo.

`aws login` as a source profile and `export-credentials` have not been tried with these stacks. If the CLI cannot resolve the profile, assume the role by hand and export the three values it returns:

```sh
aws sts assume-role --role-arn "arn:aws:iam::${ACCOUNT}:role/$ROLE" --role-session-name tofu \
  --serial-number "arn:aws:iam::${ACCOUNT}:mfa/<your-iam-username>" --token-code <6-digit-code> \
  --query Credentials --output json
# then export AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_SESSION_TOKEN from that output
```

Do not paste those values into any file in the repo.

### How the team works with one shared stack

- **Plan** whenever you like. A `plan` takes the state lock for a moment, but never changes AWS.
- **Apply** one person at a time, from the reviewed branch. `use_lockfile = true` makes a second concurrent `apply` fail instead of corrupting state, but it does not tell you someone is mid-apply, so agree in the team channel first. `deploy.sh` also refuses a dirty tree and the wrong account.
- **Optional split:** create a read-only `g4t1-crm-tofu-plan` role for everyone and keep `g4t1-crm-tofu-deploy` for a smaller group (for example `g4t1-crm-appliers`). Not set up here.
- **Later, with GitHub Actions** (Part 3), a merged pull request plans and applies through the OIDC roles, so developers need no AWS write access at all.

## 2.6 Expect to iterate

Run `scripts/deploy.sh plan` first. A `plan` fails fast on missing read permissions, before anything is created. Each `AccessDenied` message names the exact action and resource:

```text
User: arn:aws:sts::<acct>:assumed-role/g4t1-crm-tofu-deploy/... is not authorized to perform: <service>:<Action> on resource: <arn>
```

Add that action to the matching policy file, then update the managed policy:

```sh
arn=arn:aws:iam::${ACCOUNT}:policy/g4t1-crm-tofu-b-data      # whichever policy you edited
aws iam create-policy-version --policy-arn "$arn" --policy-document "file://$D/b-data.json" --set-as-default
```

A managed policy keeps at most five versions. If you reach the limit, delete the oldest with `aws iam delete-policy-version`. Remember that policy A denies `iam:CreatePolicyVersion` for the deploy role itself, so run the update commands with an administrator identity, not with the deploy role.

Places where the first apply is likely to need extra actions:

- **Aurora** with a managed master password: Secrets Manager and KMS permissions on an `rds!`-named secret.
- **API Gateway, CloudFront, WAF** details that need an action I did not list.
- **Cognito** updates to the pool, such as a feature a newer provider version reads.
- **SES** identity or configuration-set actions.

A second source for missing actions is Pike (`pike scan`). It only reads `.tf` files, so scan a renamed copy of `tofu/`, not the real directory. It does not follow `module` blocks reliably, so treat its output as a cross-check, not the answer.

You can also dry-run a specific action with `aws iam simulate-principal-policy --policy-source-arn <role-arn> --action-names <service:Action> --resource-arns <arn>`. The result shows allowed or implicit deny.

## 2.7 Hardening to do before the role is used on anything real

1. **Permissions boundary.** Create a managed policy that is the maximum a function role may ever have: queue, bucket, Aurora Data API and Bedrock actions on project resources, and nothing for IAM. Attach it to every role the stacks create by adding a `permissions_boundary` argument to `aws_iam_role` in `tofu/workloads/iam.tofu`. Then require it in the deploy role by adding `"Condition": {"StringEquals": {"iam:PermissionsBoundary": "<boundary-arn>"}}` to the `FunctionRoles` statement's create and put-policy actions. That closes the self-escalation gap in section 2.1. It changes `tofu/`, so decide whether to do it.
2. **Block everything else until MFA is registered.** The trust policy already needs MFA to assume the role. To stop developers using their own IAM users for anything but self-service MFA and assuming the role before they have MFA, add a deny-unless-MFA policy to the group. It is not written here; model it on AWS's "Allow users to manage their own MFA" example and test it with a new user first.
3. **Narrow KMS** to the project key once it exists. `KmsManage` uses `*` because a key has no name until it is created.
4. **Narrow API Gateway** by stage or API ID once the APIs exist.
5. **Review the role with Access Analyzer** or the IAM console's unused-access view after a few weeks of real use, then remove what was never exercised.

## 2.8 Removing the role

```sh
for p in $(aws iam list-attached-role-policies --role-name "$ROLE" --query 'AttachedPolicies[].PolicyArn' --output text); do
  aws iam detach-role-policy --role-name "$ROLE" --policy-arn "$p"
  aws iam delete-policy --policy-arn "$p"
done
aws iam delete-role --role-name "$ROLE"

# the developers' group
for u in $(aws iam get-group --group-name g4t1-crm-deployers --query 'Users[].UserName' --output text); do
  aws iam remove-user-from-group --group-name g4t1-crm-deployers --user-name "$u"
done
aws iam delete-group-policy --group-name g4t1-crm-deployers --policy-name assume-deploy-role
aws iam delete-group --group-name g4t1-crm-deployers
```

Do this after the stacks are destroyed (`docs/AWS-APPLY-AND-TEARDOWN.md` section 4.7). Run it with an administrator profile.

## 2.9 Member-account caveats

This account sits under an organization whose management account this repo cannot see. These cannot be checked from here, so treat each as a possible first-apply surprise:

- **Service control policies (SCPs)** can deny actions the policies above allow. The error says "with an explicit deny in a service control policy". Adding actions to a policy will not fix it. Only the organization's administrator can.
- **An organization CloudTrail** may already record this account. If so, set `create_cloudtrail = false` in `tofu/prod.tfvars` (the variable exists in `tofu/variables.tofu`), or the stack creates a second trail.
- **Billing and Budgets.** Creating the monthly budget as an assumed role in a member account may need the management account to allow IAM access to billing. If the budget resource is denied, ask the organization's administrator rather than widening the role.
- **Account quotas and sandboxes** (Lambda concurrency, SES sandbox exit, Textract, Bedrock model access) are the same manual items as M5 to M7 in `docs/OPENTOFU.md`. A member account's quotas may be lower than expected.
- **Administrator-only actions:** the IAM OIDC provider for GitHub (Part 3), the account's first service-linked roles and the policies themselves are created or updated by an administrator, never by the deploy role.

---

# Part 3: GitHub Actions roles (OIDC)

The workflow in `.github/workflows/deploy.yml` signs in to AWS with GitHub's OIDC provider instead of an IAM user or stored keys. Every pull request plans with a read-only role, and a merge to `main` (or a manual apply or rollback) applies with a deploy role. Both are covered by the setup list in `docs/OPENTOFU.md` ("Automated deploy"). Once these exist, developers no longer need the deploy role or any AWS write access to ship. Build them after the local deploy role works, as an administrator: the OIDC provider and the roles are administration, and Policy A denies the deploy role `iam:CreateOpenIDConnectProvider`.

**How the sign-in works.** A job that declares `permissions: id-token: write` can ask GitHub for a short-lived token. For a job that names a GitHub environment, the token's `sub` claim is `<prefix>:environment:<name>`. The prefix depends on the repository: classic repositories use `repo:<org>/<repo>`, but a repository with **immutable subject claims** (which includes `cs301-itsa/project-2026-27T1-g4-t1`) uses `repo:<org>@<org id>/<repo>@<repo id>`, so a trust policy written with the plain name never matches. Read the real prefix from GitHub (section 3.1) instead of assuming it. AWS accepts the token only if the OIDC provider exists and the role's trust policy matches `aud` and `sub`. The `plan` job names the `plan` environment and the `apply` job names `production`, so each role trusts exactly one environment. The `sub` claim does not contain a branch: the limit to `main` comes from the `production` environment's deployment-branch rule, not from AWS.

## 3.1 Choose the values

```sh
export AWS_PROFILE=<an administrator profile>
REGION=ap-southeast-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
STATE_BUCKET=g4t1-crm-tfstate-$ACCOUNT-$REGION-an    # from Part 1
TAG_VALUE=g4t1-crm
REPO=cs301-itsa/project-2026-27T1-g4-t1              # <org>/<repo>, exactly as on GitHub (case matters)
# The `sub` prefix this repository's OIDC tokens really carry (needs read access to the repository):
SUB_PREFIX=$(gh api "repos/$REPO/actions/oidc/customization/sub" --jq 'if .use_immutable_subject then .sub_claim_prefix else "repo:" + env.REPO end')
echo "$SUB_PREFIX"   # for this repository: repo:cs301-itsa@<org id>/project-2026-27T1-g4-t1@<repo id>
OIDC_ARN="arn:aws:iam::${ACCOUNT}:oidc-provider/token.actions.githubusercontent.com"
D=$(mktemp -d); echo "$D"                            # policy files go here, outside the repo
```

## 3.2 Create the OIDC provider (once per account)

```sh
# Empty output means it does not exist yet.
aws iam list-open-id-connect-providers --query "OpenIDConnectProviderList[?Arn=='${OIDC_ARN}']"

aws iam create-open-id-connect-provider \
  --url https://token.actions.githubusercontent.com \
  --client-id-list sts.amazonaws.com \
  --tags "Key=g4t1,Value=${TAG_VALUE}"
```

If the command asks for `--thumbprint-list`, your CLI is older than AWS's change to validate GitHub's certificate chain itself. Use the thumbprint from GitHub's or AWS's current documentation. If an SCP denies this, only the organization's administrator can fix it (section 2.9).

## 3.3 Create the deploy role

It trusts only the `production` environment and gets the four Part 2 policies, which must already exist (section 2.4).

```sh
trust() {  # trust <environment>: a trust policy for this repository and that GitHub environment
cat <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Federated": "${OIDC_ARN}"},
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": "${SUB_PREFIX}:environment:$1"
      }
    }
  }]
}
EOF
}

trust production > "$D/trust-deploy.json"
python3 -c "import json,sys; json.load(open(sys.argv[1])); print('trust ok')" "$D/trust-deploy.json"
grep '"sub"' "$D/trust-deploy.json"      # must read <SUB_PREFIX>:environment:production

aws iam create-role --role-name g4t1-crm-gha-deploy \
  --assume-role-policy-document "file://$D/trust-deploy.json" \
  --description "GitHub Actions deploy role for g4t1-crm (production environment only)" \
  --tags "Key=g4t1,Value=${TAG_VALUE}"

for f in a-state-guardrails b-data c-compute d-edge-iam; do
  aws iam attach-role-policy --role-name g4t1-crm-gha-deploy \
    --policy-arn "arn:aws:iam::${ACCOUNT}:policy/g4t1-crm-tofu-$f" || break
done
```

**Add the migration policy.** A merge now runs `scripts/migrate.py --apply` through the Data API, which the four policies deliberately do not allow (section 2.1). Give the pipeline role only this, scoped to the one cluster and secret, and do not attach it to the developers' role. The cluster and secret ARNs come from the foundation stack (run this with a profile that can read its state):

```sh
tofu -chdir=tofu output -json backend_env | python3 -I -c "import json,sys; e=json.load(sys.stdin)['core']; print(e['AURORA_CLUSTER_ARN']); print(e['AURORA_SECRET_ARN'])"
CLUSTER_ARN=<first line>; SECRET_ARN=<second line>

cat > "$D/gha-migrate.json" <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "DataApi", "Effect": "Allow",
     "Action": ["rds-data:ExecuteStatement", "rds-data:BatchExecuteStatement", "rds-data:BeginTransaction",
                "rds-data:CommitTransaction", "rds-data:RollbackTransaction"],
     "Resource": "${CLUSTER_ARN}"},
    {"Sid": "DbSecret", "Effect": "Allow", "Action": "secretsmanager:GetSecretValue", "Resource": "${SECRET_ARN}"}
  ]
}
EOF
aws iam create-policy --policy-name g4t1-crm-gha-migrate \
  --policy-document "file://$D/gha-migrate.json" --tags "Key=g4t1,Value=${TAG_VALUE}"
aws iam attach-role-policy --role-name g4t1-crm-gha-deploy \
  --policy-arn "arn:aws:iam::${ACCOUNT}:policy/g4t1-crm-gha-migrate"
```

If the secret is encrypted with a customer-managed KMS key, also allow `kms:Decrypt` on that key. The database identity in the secret needs DDL privileges for the migrations (`docs/cloud-security/README.md`). Rollback skips migrations, so it does not use this policy.

## 3.4 Create the plan role

It trusts only the `plan` environment, which any branch or pull request in this repository can use, so keep it read-only. Besides the AWS-managed `ViewOnlyAccess`, it needs the state file, the lock file (`use_lockfile = true` writes `<key>.tflock` during `plan`) and the ECR reads that `deploy.sh plan` makes:

```sh
cat > "$D/gha-plan-extra.json" <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "StateList", "Effect": "Allow", "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
     "Resource": "arn:aws:s3:::${STATE_BUCKET}"},
    {"Sid": "StateRead", "Effect": "Allow", "Action": "s3:GetObject",
     "Resource": "arn:aws:s3:::${STATE_BUCKET}/g4t1-crm/*"},
    {"Sid": "StateLock", "Effect": "Allow", "Action": ["s3:PutObject", "s3:DeleteObject"],
     "Resource": "arn:aws:s3:::${STATE_BUCKET}/g4t1-crm/*.tflock"},
    {"Sid": "EcrRead", "Effect": "Allow",
     "Action": ["ecr:DescribeRepositories", "ecr:DescribeImages", "ecr:ListTagsForResource",
                "ecr:GetLifecyclePolicy", "ecr:GetRepositoryPolicy"],
     "Resource": "arn:aws:ecr:${REGION}:${ACCOUNT}:repository/g4t1-crm-prod*"}
  ]
}
EOF
aws iam create-policy --policy-name g4t1-crm-gha-plan-extra \
  --policy-document "file://$D/gha-plan-extra.json" --tags "Key=g4t1,Value=${TAG_VALUE}"

trust plan > "$D/trust-plan.json"
python3 -c "import json,sys; json.load(open(sys.argv[1])); print('trust ok')" "$D/trust-plan.json"
grep '"sub"' "$D/trust-plan.json"        # must read <SUB_PREFIX>:environment:plan

aws iam create-role --role-name g4t1-crm-gha-plan \
  --assume-role-policy-document "file://$D/trust-plan.json" \
  --description "GitHub Actions plan role for g4t1-crm (read-only, plan environment)" \
  --tags "Key=g4t1,Value=${TAG_VALUE}"
aws iam attach-role-policy --role-name g4t1-crm-gha-plan --policy-arn arn:aws:iam::aws:policy/job-function/ViewOnlyAccess
aws iam attach-role-policy --role-name g4t1-crm-gha-plan --policy-arn "arn:aws:iam::${ACCOUNT}:policy/g4t1-crm-gha-plan-extra"
```

`ViewOnlyAccess` may miss some `Get*` calls on bucket and queue configuration that the provider makes during refresh. Expect to iterate on `AccessDenied` from a real plan, as in section 2.6, adding the single missing read action to `g4t1-crm-gha-plan-extra` each time. Do not swap in `ReadOnlyAccess`: it can read the contents of every bucket.

## 3.5 Configure GitHub

Run these from a clone, after `tofu fmt` has been run on both tfvars files (the workflow writes them into the tree and `deploy.sh` runs `tofu fmt -check`). Set `AWS_PLAN_ROLE_ARN` **last**, because setting it switches the plan and apply jobs on.

```sh
export GH_REPO=$REPO
# The `plan` and `production` environments must already exist (Settings -> Environments). Do not recreate them
# through the API: an empty PUT can reset a protection rule such as the branch limit.
for env in plan production; do
  gh variable set FOUNDATION_BACKEND --env "$env" < tofu/backend.hcl
  gh variable set WORKLOADS_BACKEND  --env "$env" < tofu/workloads/backend.hcl
  gh variable set FOUNDATION_TFVARS  --env "$env" < tofu/prod.tfvars
  gh variable set WORKLOADS_TFVARS   --env "$env" < tofu/workloads/prod.tfvars
done
gh variable set AWS_DEPLOY_ROLE_ARN --env production --body "arn:aws:iam::${ACCOUNT}:role/g4t1-crm-gha-deploy"
# For the SPA release (automatic on a frontend merge; also a manual apply with spa, or rollback-spa):
#   gh variable set VITE_COGNITO_DOMAIN    --env production --body https://<prefix>.auth.ap-southeast-1.amazoncognito.com
#   gh variable set VITE_COGNITO_CLIENT_ID --env production --body <client id>
gh variable set AWS_PLAN_ROLE_ARN --body "arn:aws:iam::${ACCOUNT}:role/g4t1-crm-gha-plan"   # repository variable, last
```

Then, in the repository settings: limit the `production` environment to the `main` branch (leave it without reviewers; the merge gate replaces them), and add the `plan-gate` check to the Main ruleset once the first pull request plan passes.

## 3.6 Test it, and read the errors

Open a pull request. In its `plan` job, the "Configure AWS credentials" step must succeed and the plan must run. Then merge it and watch the `apply` job. Common failures:

| Error | Cause |
|---|---|
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` | The `sub` in the trust policy does not match: the plain `repo:<org>/<repo>` form on a repository that uses immutable subject claims (the usual cause here; see 3.1 and the fix below), wrong repository spelling or case, wrong environment name, or the job does not name an environment. Compare the `grep '"sub"'` output with `gh api repos/<org>/<repo>/actions/oidc/customization/sub` and the job's `environment:`. |
| `Could not load credentials` or a missing OIDC token message | The job has no `id-token: write`, or it is a pull request from a fork (forks get no token). |
| `AccessDenied` during `tofu plan` | The plan role lacks a read action. Add it to `g4t1-crm-gha-plan-extra`. |
| `AccessDenied` on `rds-data:` or `secretsmanager:` during apply | The migration policy is missing or scoped to the wrong cluster or secret. |
| Plan skipped, `plan-gate` red | `AWS_PLAN_ROLE_ARN` is unset or not a repository variable. |

### Fixing roles created with the wrong `sub`

Rewrite the trust policy of an existing role in place. No other part of the role changes, and the policy attachments stay:

```sh
for pair in "g4t1-crm-gha-plan:plan" "g4t1-crm-gha-deploy:production"; do
  role=${pair%%:*}; env_name=${pair##*:}
  trust "$env_name" > "$D/trust-$env_name.json"
  grep '"sub"' "$D/trust-$env_name.json"
  aws iam update-assume-role-policy --role-name "$role" --policy-document "file://$D/trust-$env_name.json"
done
```

Then re-run the failed workflow run (`gh run rerun <run id> --failed`).

## 3.7 Notes

- The plan role is reachable by any same-repository pull request, which runs that branch's `scripts/deploy.sh` with it. That is why it is read-only and why the pull request, not the branch, is the unit of review.
- The deploy role is reachable only from jobs on the `production` environment, which accepts `main` only. A rollback also checks out an earlier commit but must be a commit already merged to `main`.
- Neither GitHub role has been created or tested.

---

## Quick order

```text
0  aws login, confirm account
1  state bucket (1.1-1.5)
2  four policies, role, profile (2.2-2.5)
3  tofu init, then scripts/deploy.sh plan; fix AccessDenied (2.6)
4  harden (2.7) before relying on it
5  GitHub OIDC provider and roles (Part 3), then the GitHub settings (3.5), then the plan-gate ruleset check
```
