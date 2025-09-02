"""Data Stack - RDS PostgreSQL, S3 Storage, and Secrets Manager for Supabase."""

import json
from constructs import Construct
from cdktf import TerraformStack, TerraformOutput
from cdktf_cdktf_provider_aws.provider import AwsProvider
from cdktf_cdktf_provider_aws.data_aws_caller_identity import DataAwsCallerIdentity
from cdktf_cdktf_provider_aws.db_instance import DbInstance
from cdktf_cdktf_provider_aws.db_parameter_group import DbParameterGroup
from cdktf_cdktf_provider_aws.s3_bucket import S3Bucket
from cdktf_cdktf_provider_aws.s3_bucket_versioning import S3BucketVersioningA
from cdktf_cdktf_provider_aws.s3_bucket_server_side_encryption_configuration import S3BucketServerSideEncryptionConfigurationA
from cdktf_cdktf_provider_aws.s3_bucket_public_access_block import S3BucketPublicAccessBlock
from cdktf_cdktf_provider_aws.s3_bucket_cors_configuration import S3BucketCorsConfiguration, S3BucketCorsConfigurationCorsRule
from cdktf_cdktf_provider_aws.secretsmanager_secret import SecretsmanagerSecret
from cdktf_cdktf_provider_aws.secretsmanager_secret_version import SecretsmanagerSecretVersion
from cdktf_cdktf_provider_random.provider import RandomProvider
from cdktf_cdktf_provider_random.password import Password
from cdktf_cdktf_provider_random.uuid import Uuid

from ..config.constants import RESOURCE_NAMING, POSTGRES_CONFIG


class DataStack(TerraformStack):
    """Data infrastructure stack for Supabase deployment.
    
    Creates:
    - RDS PostgreSQL instance with Supabase-optimized configuration
    - S3 bucket for object storage with proper security
    - AWS Secrets Manager for sensitive configuration
    - Auto-generated secure passwords and JWT secrets
    """
    
    def __init__(self, scope: Construct, id: str, config: dict, network_stack, security_stack):
        super().__init__(scope, id)
        
        # Store configuration and dependencies
        self.config = config
        self.network_stack = network_stack
        self.security_stack = security_stack
        self.common_tags = config["common_tags"]
        
        # Providers
        AwsProvider(self, "aws", region=config["region"])
        RandomProvider(self, "random")
        
        # Get current AWS account info
        self.current = DataAwsCallerIdentity(self, "current")
        
        # Generate secure secrets
        self._generate_secrets()
        
        # Create data components
        self._create_rds_parameter_group()
        self._create_rds_instance()
        self._create_s3_bucket()
        self._create_secrets_manager()
        self._create_outputs()
    
    def _generate_secrets(self):
        """Generate secure random passwords and keys."""
        
        # PostgreSQL master password
        self.postgres_password = Password(self, "postgres_password",
            length=32,
            special=True,
            numeric=True,
            upper=True,
            lower=True,
            min_special=2,
            min_numeric=2,
            min_upper=2,
            min_lower=2
        )
        
        # JWT Secret (256-bit)
        self.jwt_secret = Password(self, "jwt_secret",
            length=64,
            special=False,
            numeric=True,
            upper=True,
            lower=True
        )
        
        # Dashboard admin password
        self.dashboard_password = Password(self, "dashboard_password",
            length=24,
            special=True,
            numeric=True,
            upper=True,
            lower=True,
            min_special=1,
            min_numeric=2,
            min_upper=2,
            min_lower=2
        )
        
        # Unique UUID for anon and service keys
        self.anon_key_uuid = Uuid(self, "anon_key_uuid")
        self.service_key_uuid = Uuid(self, "service_key_uuid")
    
    def _create_rds_parameter_group(self):
        """Create RDS parameter group optimized for Supabase."""
        
        self.db_parameter_group = DbParameterGroup(self, "postgres_params",
            family=POSTGRES_CONFIG["parameter_group_family"],
            name=f"supabase-postgres-{self.config['environment']}",
            description="PostgreSQL parameter group optimized for Supabase",
            
            # Supabase-specific PostgreSQL parameters
            parameter=[
                {
                    "name": "shared_preload_libraries",
                    "value": "pg_cron,pg_net,pgsodium,pg_graphql,pg_stat_statements,auto_explain"
                },
                {
                    "name": "cron.database_name", 
                    "value": "postgres"
                },
                {
                    "name": "pgsodium.getkey_script",
                    "value": "/etc/postgresql-custom/pgsodium_getkey.sh"
                },
                {
                    "name": "log_statement",
                    "value": "mod"
                },
                {
                    "name": "log_min_duration_statement",
                    "value": "1000"
                }
            ],
            
            tags={
                **self.common_tags,
                "Name": f"supabase-postgres-{self.config['environment']}"
            }
        )
    
    def _create_rds_instance(self):
        """Create RDS PostgreSQL instance for Supabase."""
        
        instance_name = RESOURCE_NAMING["rds_instance"].format(
            environment=self.config["environment"]
        )
        
        self.rds_instance = DbInstance(self, "postgres_db",
            identifier=instance_name,
            
            # Engine configuration
            engine=POSTGRES_CONFIG["engine"],
            engine_version=self.config["rds_engine_version"],
            instance_class=self.config["rds_instance_class"],
            
            # Storage configuration
            allocated_storage=self.config["rds_allocated_storage"],
            storage_type=self.config["rds_storage_type"],
            storage_encrypted=True,
            
            # Database configuration
            db_name=POSTGRES_CONFIG["database_name"],
            username=POSTGRES_CONFIG["username"],
            password=self.postgres_password.result,
            port=POSTGRES_CONFIG["port"],
            
            # Network configuration
            db_subnet_group_name=self.network_stack.db_subnet_group.name,
            vpc_security_group_ids=[self.security_stack.rds_sg.id],
            publicly_accessible=False,
            
            # Backup and maintenance
            backup_retention_period=self.config["rds_backup_retention"],
            backup_window="03:00-04:00",
            maintenance_window="sun:04:00-sun:05:00",
            multi_az=self.config["rds_multi_az"],
            
            # Parameter group
            parameter_group_name=self.db_parameter_group.name,
            
            # Monitoring and logging
            monitoring_interval=60,
            monitoring_role_arn=f"arn:aws:iam::{self.current.account_id}:role/rds-monitoring-role",
            enabled_cloudwatch_logs_exports=["postgresql", "upgrade"],
            
            # Security
            deletion_protection=False,  # Set to True for production
            skip_final_snapshot=True,   # Set to False for production
            final_snapshot_identifier=f"{instance_name}-final-snapshot",
            
            tags={
                **self.common_tags,
                "Name": instance_name,
                "Purpose": "supabase-database"
            }
        )
    
    def _create_s3_bucket(self):
        """Create S3 bucket for Supabase object storage."""
        
        bucket_name = RESOURCE_NAMING["s3_bucket"].format(
            environment=self.config["environment"],
            account_id=self.current.account_id
        )
        
        # S3 Bucket
        self.s3_bucket = S3Bucket(self, "storage_bucket",
            bucket=bucket_name,
            tags={
                **self.common_tags,
                "Name": bucket_name,
                "Purpose": "supabase-storage"
            }
        )
        
        # Enable versioning
        if self.config["s3_versioning"]:
            S3BucketVersioningA(self, "storage_bucket_versioning",
                bucket=self.s3_bucket.id,
                versioning_configuration={
                    "status": "Enabled"
                }
            )
        
        # Server-side encryption
        S3BucketServerSideEncryptionConfigurationA(self, "storage_bucket_encryption",
            bucket=self.s3_bucket.id,
            rule=[{
                "apply_server_side_encryption_by_default": {
                    "sse_algorithm": "AES256"
                },
                "bucket_key_enabled": True
            }]
        )
        
        # Block public access
        S3BucketPublicAccessBlock(self, "storage_bucket_pab",
            bucket=self.s3_bucket.id,
            block_public_acls=True,
            block_public_policy=True,
            ignore_public_acls=True,
            restrict_public_buckets=True
        )
        
        # CORS configuration for Supabase Storage API
        S3BucketCorsConfiguration(self, "storage_bucket_cors",
            bucket=self.s3_bucket.id,
            cors_rule=[S3BucketCorsConfigurationCorsRule(
                allowed_headers=["*"],
                allowed_methods=["GET", "PUT", "POST", "DELETE", "HEAD"],
                allowed_origins=["*"],  # Should be restricted to actual domain in production
                expose_headers=["ETag"],
                max_age_seconds=3000
            )]
        )
    
    def _create_secrets_manager(self):
        """Create AWS Secrets Manager secret for Supabase configuration."""
        
        secret_name = RESOURCE_NAMING["secrets"].format(
            environment=self.config["environment"]
        )
        
        # Create secret
        self.secrets_manager_secret = SecretsmanagerSecret(self, "supabase_secrets",
            name=secret_name,
            description="Supabase configuration secrets",
            kms_key_id="alias/aws/secretsmanager",
            tags={
                **self.common_tags,
                "Name": secret_name,
                "Purpose": "supabase-configuration"
            }
        )
        
        # Generate JWT tokens (simplified - in production use proper JWT library)
        anon_key = f"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InN1cGFiYXNlIiwicm9sZSI6ImFub24iLCJpYXQiOjE2NDUxOTI4NzIsImV4cCI6MTk2MDc2ODg3Mn0.{self.anon_key_uuid.result[:32]}"
        
        service_key = f"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InN1cGFiYXNlIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTY0NTE5Mjg3MiwiZXhwIjoxOTYwNzY4ODcyfQ.{self.service_key_uuid.result[:32]}"
        
        # Secret value with all Supabase configuration
        secret_value = {
            "jwt_secret": self.jwt_secret.result,
            "anon_key": anon_key,
            "service_key": service_key,
            "postgres_password": self.postgres_password.result,
            "postgres_username": POSTGRES_CONFIG["username"],
            "postgres_database": POSTGRES_CONFIG["database_name"],
            "postgres_host": self.rds_instance.endpoint,
            "postgres_port": str(POSTGRES_CONFIG["port"]),
            "dashboard_username": "admin",
            "dashboard_password": self.dashboard_password.result,
            "s3_bucket": self.s3_bucket.bucket,
            "s3_region": self.config["region"],
            "api_external_url": f"https://supabase-{self.config['environment']}.example.com",
            "supabase_public_url": f"https://supabase-{self.config['environment']}.example.com"
        }
        
        # Store secret value
        SecretsmanagerSecretVersion(self, "supabase_secrets_version",
            secret_id=self.secrets_manager_secret.id,
            secret_string=json.dumps(secret_value, indent=2)
        )
    
    def _create_outputs(self):
        """Create stack outputs for use by other stacks."""
        
        # RDS Outputs
        TerraformOutput(self, "rds_endpoint", value=self.rds_instance.endpoint)
        TerraformOutput(self, "rds_port", value=str(self.rds_instance.port))
        TerraformOutput(self, "rds_database_name", value=self.rds_instance.db_name)
        TerraformOutput(self, "rds_instance_id", value=self.rds_instance.id)
        
        # S3 Outputs
        TerraformOutput(self, "s3_bucket_name", value=self.s3_bucket.bucket)
        TerraformOutput(self, "s3_bucket_arn", value=self.s3_bucket.arn)
        TerraformOutput(self, "s3_bucket_domain_name", value=self.s3_bucket.bucket_domain_name)
        
        # Secrets Manager Outputs
        TerraformOutput(self, "secrets_manager_secret_arn", value=self.secrets_manager_secret.arn)
        TerraformOutput(self, "secrets_manager_secret_name", value=self.secrets_manager_secret.name)