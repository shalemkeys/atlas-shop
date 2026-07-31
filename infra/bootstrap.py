#!/usr/bin/env python3
"""
Bootstrap script — run this ONCE before terraform init.

Creates:
  1. S3 bucket for Terraform remote state
  2. IAM user for GitHub Actions with minimal permissions
  3. Prints the secrets you need to add to GitHub

Usage:
    pip install boto3
    python bootstrap.py
"""
import boto3, json, secrets

REGION     = "eu-west-2"
BUCKET     = "atlas-shop-tfstate-shalemkeys"
IAM_USER   = "atlas-shop-github-actions"

session = boto3.Session(region_name=REGION)
s3  = session.client("s3")
iam = session.client("iam")
sts = session.client("sts")

account_id = sts.get_caller_identity()["Account"]
print(f"AWS Account ID: {account_id}")

# ── S3 bucket for Terraform state ────────────────────────────────
print("\n1. Creating S3 bucket for Terraform state...")
try:
    s3.create_bucket(
        Bucket=BUCKET,
        CreateBucketConfiguration={"LocationConstraint": REGION}
    )
    s3.put_bucket_versioning(
        Bucket=BUCKET,
        VersioningConfiguration={"Status": "Enabled"}
    )
    s3.put_public_access_block(
        Bucket=BUCKET,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True, "IgnorePublicAcls": True,
            "BlockPublicPolicy": True, "RestrictPublicBuckets": True,
        }
    )
    print(f"   ✓ Created s3://{BUCKET}")
except s3.exceptions.BucketAlreadyOwnedByYou:
    print(f"   ✓ Bucket already exists")

# ── IAM user for GitHub Actions ───────────────────────────────────
print("\n2. Creating IAM user for GitHub Actions...")
try:
    iam.create_user(UserName=IAM_USER)
    print(f"   ✓ Created user: {IAM_USER}")
except iam.exceptions.EntityAlreadyExistsException:
    print(f"   ✓ User already exists")

# Minimal policy — only what GitHub Actions needs
policy = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": [
                "ecr:GetAuthorizationToken",
                "ecr:BatchCheckLayerAvailability",
                "ecr:GetDownloadUrlForLayer",
                "ecr:BatchGetImage",
                "ecr:PutImage",
                "ecr:InitiateLayerUpload",
                "ecr:UploadLayerPart",
                "ecr:CompleteLayerUpload",
            ],
            "Resource": "*"
        },
        {
            "Effect": "Allow",
            "Action": [
                "ecs:DescribeTaskDefinition",
                "ecs:RegisterTaskDefinition",
                "ecs:UpdateService",
                "ecs:DescribeServices",
                "ecs:WaitUntilServicesStable",
            ],
            "Resource": "*"
        },
        {
            "Effect": "Allow",
            "Action": ["iam:PassRole"],
            "Resource": f"arn:aws:iam::{account_id}:role/atlas-shop-ecs-execution"
        },
        {
            "Effect": "Allow",
            "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"],
            "Resource": [f"arn:aws:s3:::{BUCKET}", f"arn:aws:s3:::{BUCKET}/*"]
        }
    ]
}

policy_name = "atlas-shop-github-actions-policy"
try:
    iam.put_user_policy(
        UserName=IAM_USER,
        PolicyName=policy_name,
        PolicyDocument=json.dumps(policy)
    )
    print(f"   ✓ Attached policy: {policy_name}")
except Exception as e:
    print(f"   ✗ Policy error: {e}")

# Create access keys
print("\n3. Creating access keys...")
try:
    keys = iam.create_access_key(UserName=IAM_USER)["AccessKey"]
    access_key_id     = keys["AccessKeyId"]
    secret_access_key = keys["SecretAccessKey"]
except Exception as e:
    print(f"   ✗ Could not create keys (may already exist): {e}")
    access_key_id = secret_access_key = "ALREADY_EXISTS_CHECK_AWS_CONSOLE"

print("\n" + "="*60)
print("✅ Bootstrap complete!")
print("\nAdd these secrets to GitHub:")
print("  Settings → Secrets and variables → Actions → New repository secret")
print()
print(f"  AWS_ACCOUNT_ID          = {account_id}")
print(f"  AWS_ACCESS_KEY_ID       = {access_key_id}")
print(f"  AWS_SECRET_ACCESS_KEY   = {secret_access_key}")
print(f"  ATLAS_IDP_URL           = (Atlas IDP URL once deployed)")
print(f"  ATLAS_IDP_USER          = admin")
print(f"  ATLAS_IDP_PASS          = password123")
print()
print("Then create terraform.tfvars:")
print(f'  db_password    = "{secrets.token_urlsafe(16)}"')
print(f'  jwt_secret     = "{secrets.token_urlsafe(32)}"')
print(f'  resend_api_key = "your_resend_key_here"')
print()
print("Then run:")
print("  cd infra/terraform")
print("  terraform init")
print("  terraform plan")
print("  terraform apply")
