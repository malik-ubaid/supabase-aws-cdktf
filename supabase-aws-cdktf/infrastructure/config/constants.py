"""Global constants for Supabase deployment."""

# Kubernetes Add-on Versions
EKS_ADDON_VERSIONS = {
    "vpc-cni": "v1.18.1-eksbuild.1",
    "ebs-csi": "v1.25.0-eksbuild.1", 
    "efs-csi": "v1.7.7-eksbuild.1",
    "coredns": "v1.11.1-eksbuild.4"
}

# Supabase Service Configuration
SUPABASE_SERVICES = {
    "kong": {"port": 8000, "name": "api-gateway"},
    "studio": {"port": 3000, "name": "dashboard"},
    "auth": {"port": 9999, "name": "authentication"},
    "rest": {"port": 3000, "name": "postgrest"},
    "realtime": {"port": 4000, "name": "realtime"},
    "storage": {"port": 5000, "name": "storage-api"},
    "functions": {"port": 9000, "name": "edge-functions"},
    "meta": {"port": 8080, "name": "postgres-meta"},
    "imgproxy": {"port": 5001, "name": "image-proxy"},
    "analytics": {"port": 4000, "name": "logflare"},
    "vector": {"port": 9001, "name": "log-router"}
}

# AWS Resource Naming Convention
RESOURCE_NAMING = {
    "vpc": "{environment}-supabase-vpc",
    "eks_cluster": "supabase-eks-cluster-{environment}",
    "rds_instance": "supabase-postgres-{environment}",
    "s3_bucket": "supabase-storage-{environment}-{account_id}",
    "secrets": "supabase-secrets-{environment}",
    "security_group_prefix": "supabase-{environment}"
}

# Security Configuration
SECURITY_SETTINGS = {
    "allowed_cidr_blocks": {
        "public_access": "0.0.0.0/0",
        "internal_only": "10.0.0.0/8"
    },
    "required_tags": ["Environment", "Project", "ManagedBy", "Owner"],
    "encryption": {
        "rds_storage_encrypted": True,
        "s3_encryption": "AES256",
        "secrets_kms_encryption": True
    }
}

# Helm Configuration  
HELM_REPOSITORIES = {
    "supabase": "https://helm.supabase.com",
    "external_secrets": "https://charts.external-secrets.io",
    "aws_load_balancer_controller": "https://aws.github.io/eks-charts",
    "cluster_autoscaler": "https://kubernetes.github.io/autoscaler"
}

# PostgreSQL Configuration for Supabase
POSTGRES_CONFIG = {
    "engine": "postgres",
    "engine_version": "15.7",
    "parameter_group_family": "postgres15",
    "port": 5432,
    "database_name": "postgres",
    "username": "postgres",
    "required_extensions": [
        "pg_cron",
        "pgcrypto", 
        "pgjwt",
        "pg_net",
        "uuid-ossp",
        "pgsodium"
    ]
}