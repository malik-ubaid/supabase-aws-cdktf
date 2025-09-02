"""Environment-specific configuration for Supabase deployment."""

ENVIRONMENTS = {
    "development": {
        "region": "us-east-1",
        "environment": "dev",
        "vpc_cidr": "10.0.0.0/16",
        "public_subnet_cidrs": ["10.0.1.0/24", "10.0.2.0/24"],
        "private_subnet_cidrs": ["10.0.11.0/24", "10.0.12.0/24"],
        "database_subnet_cidrs": ["10.0.21.0/24", "10.0.22.0/24"],
        "availability_zones": ["us-east-1a", "us-east-1b"],
        
        # EKS Configuration
        "eks_version": "1.29",
        "node_groups": [
            {
                "name": "supabase-general",
                "instance_types": ["t3.micro"],
                "capacity_type": "ON_DEMAND",
                "min_size": 1,
                "max_size": 3,
                "desired_size": 1,
                "ami_type": "AL2_x86_64",
                "disk_size": 20
            },
            {
                "name": "supabase-spot",
                "instance_types": ["t3.micro", "t3a.micro"],
                "capacity_type": "SPOT",
                "min_size": 0,
                "max_size": 2,
                "desired_size": 0,
                "ami_type": "AL2_x86_64",
                "disk_size": 20
            }
        ],
        
        # RDS Configuration
        "rds_instance_class": "db.t4g.micro",
        "rds_allocated_storage": 20,
        "rds_storage_type": "gp2",
        "rds_backup_retention": 1,
        "rds_multi_az": False,
        "rds_engine_version": "15.7",
        
        # S3 Configuration
        "s3_bucket_name": "supabase-storage-dev",
        "s3_versioning": False,
        
        # Tags
        "common_tags": {
            "Environment": "development",
            "Project": "supabase",
            "ManagedBy": "CDKTF",
            "Owner": "DevOps"
        }
    },
    
    "production": {
        "region": "us-east-1",
        "environment": "prod",
        "vpc_cidr": "10.1.0.0/16",
        "public_subnet_cidrs": ["10.1.1.0/24", "10.1.2.0/24"],
        "private_subnet_cidrs": ["10.1.11.0/24", "10.1.12.0/24"],
        "database_subnet_cidrs": ["10.1.21.0/24", "10.1.22.0/24"],
        "availability_zones": ["us-east-1a", "us-east-1b"],
        
        # EKS Configuration
        "eks_version": "1.29",
        "node_groups": [
            {
                "name": "supabase-general",
                "instance_types": ["m5.large"],
                "capacity_type": "ON_DEMAND",
                "min_size": 3,
                "max_size": 20,
                "desired_size": 6,
                "ami_type": "AL2_x86_64",
                "disk_size": 50
            },
            {
                "name": "supabase-spot",
                "instance_types": ["m5.large", "m5a.large"],
                "capacity_type": "SPOT",
                "min_size": 0,
                "max_size": 10,
                "desired_size": 2,
                "ami_type": "AL2_x86_64",
                "disk_size": 50
            }
        ],
        
        # RDS Configuration
        "rds_instance_class": "db.r5.large",
        "rds_allocated_storage": 100,
        "rds_storage_type": "gp3",
        "rds_backup_retention": 30,
        "rds_multi_az": True,
        "rds_engine_version": "15.7",
        
        # S3 Configuration
        "s3_bucket_name": "supabase-storage-prod",
        "s3_versioning": True,
        
        # Tags
        "common_tags": {
            "Environment": "production",
            "Project": "supabase",
            "ManagedBy": "CDKTF",
            "Owner": "DevOps"
        }
    }
}

def get_environment_config(environment: str) -> dict:
    """Get configuration for specified environment."""
    if environment not in ENVIRONMENTS:
        raise ValueError(f"Environment '{environment}' not found. Available: {list(ENVIRONMENTS.keys())}")
    
    return ENVIRONMENTS[environment]