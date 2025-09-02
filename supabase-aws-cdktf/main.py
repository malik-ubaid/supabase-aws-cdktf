#!/usr/bin/env python3
"""Main CDKTF application entry point for Supabase on AWS deployment."""

import os
import sys
from constructs import Construct
from cdktf import App, TerraformStack, S3Backend

# Add infrastructure to Python path
sys.path.append(os.path.join(os.path.dirname(__file__), 'infrastructure'))

from infrastructure.stacks.network_stack import NetworkStack
from infrastructure.stacks.security_stack import SecurityStack
from infrastructure.stacks.data_stack import DataStack
from infrastructure.stacks.eks_stack import EksStack
from infrastructure.config.environments import get_environment_config


def create_backend_config(environment: str, region: str) -> dict:
    """Create S3 backend configuration for Terraform state."""
    return {
        "bucket": f"supabase-terraform-state-{environment}-stackai",
        "key": f"supabase/{environment}/terraform.tfstate",
        "region": region,
        "dynamodb_table": f"supabase-terraform-locks-{environment}",
        "encrypt": True
    }


def main():
    """Main application function."""
    
    # Get environment from command line or default to development
    environment = os.getenv("ENVIRONMENT", "development")
    
    print(f"🚀 Deploying Supabase infrastructure for environment: {environment}")
    
    # Load environment configuration
    try:
        env_config = get_environment_config(environment)
        print(f"✅ Loaded configuration for {environment} environment")
    except ValueError as e:
        print(f"❌ Error loading environment config: {e}")
        sys.exit(1)
    
    # Initialize CDKTF app
    app = App()
    
    # Create backend configuration
    backend_config = create_backend_config(environment, env_config["region"])
    
    print(f"📦 Creating infrastructure stacks...")
    
    # Phase 1: Core Infrastructure Stacks
    
    # 1. Network Stack (VPC, Subnets, Gateways)
    print("🌐 Creating Network Stack...")
    network_stack = NetworkStack(app, "NetworkStack", env_config)
    
    # 2. Security Stack (IAM, Security Groups)
    print("🔐 Creating Security Stack...")
    security_stack = SecurityStack(app, "SecurityStack", env_config, network_stack)
    
    # 3. Data Stack (RDS, S3, Secrets)
    print("💾 Creating Data Stack...")
    data_stack = DataStack(app, "DataStack", env_config, network_stack, security_stack)
    
    # 4. EKS Stack (Kubernetes Cluster)
    print("☸️  Creating EKS Stack...")
    eks_stack = EksStack(app, "EksStack", env_config, network_stack, security_stack)
    
    print("✅ All infrastructure stacks created successfully")
    print(f"🎯 Run 'cdktf deploy --auto-approve' to deploy infrastructure")
    
    # Synthesize the stacks
    app.synth()


if __name__ == "__main__":
    main()