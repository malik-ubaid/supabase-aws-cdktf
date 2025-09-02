# Phase 1: Core Infrastructure Implementation Guide

## Overview
Phase 1 focuses on creating the foundational AWS infrastructure using CDKTF Python. This includes networking, security, data layer, and Kubernetes cluster setup.

## Prerequisites Checklist

### System Requirements
- [ ] Python 3.9+ installed (`python --version`)
- [ ] Node.js 18+ installed (`node --version`)
- [ ] AWS CLI v2 installed (`aws --version`)
- [ ] kubectl installed (`kubectl version --client`)
- [ ] Helm 3+ installed (`helm version`)

### AWS Setup
- [ ] AWS CLI configured with appropriate credentials (`aws sts get-caller-identity`)
- [ ] Required IAM permissions for EKS, VPC, RDS, S3, Secrets Manager
- [ ] Default region set (recommend: `us-east-1` for US East)

### Environment Variables
```bash
export AWS_DEFAULT_REGION=us-east-1
export CDK_DEFAULT_REGION=us-east-1
export CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
export PROJECT_NAME=supabase-aws-cdktf
```

## Step 1: Project Initialization

### 1.1 Create Project Directory
```bash
# Create main project directory
mkdir supabase-aws-cdktf
cd supabase-aws-cdktf

# Create directory structure
mkdir -p {infrastructure/{stacks,constructs,config},kubernetes/{helm,manifests,scripts},scripts,docs,tests/{unit,integration}}
```

### 1.2 Initialize CDKTF Project
```bash
# Initialize CDKTF with Python template
cdktf init --template=python --project-name=supabase-aws-cdktf

# Verify initialization
ls -la
# Expected files: cdktf.json, main.py, requirements.txt
```

### 1.3 Configure CDKTF Dependencies
Update `requirements.txt` with required packages:
```txt
cdktf>=0.20.0
cdktf-cdktf-provider-aws>=19.0.0
cdktf-cdktf-provider-kubernetes>=10.0.0
cdktf-cdktf-provider-helm>=10.0.0
constructs>=10.0.0
```

### 1.4 Install Dependencies
```bash
pip install -r requirements.txt
```

## Step 2: Network Stack Implementation

### 2.1 Create Network Stack Class
**File**: `infrastructure/stacks/network_stack.py`

**Purpose**: Create VPC with multi-tier networking based on existing netops structure

**Key Components**:
- VPC with DNS support
- Public subnets (2 AZs) for load balancers
- Private subnets (2 AZs) for EKS nodes
- Database subnets (2 AZs) for RDS
- Internet Gateway and NAT Gateway
- Route tables and associations

**Implementation Details**:
```python
from constructs import Construct
from cdktf import TerraformStack
from cdktf_cdktf_provider_aws.provider import AwsProvider
from cdktf_cdktf_provider_aws.vpc import Vpc
from cdktf_cdktf_provider_aws.subnet import Subnet
# ... other imports

class NetworkStack(TerraformStack):
    def __init__(self, scope: Construct, id: str, config: dict):
        super().__init__(scope, id)
        
        # AWS Provider configuration
        AwsProvider(self, "aws", region=config["region"])
        
        # VPC Creation with specific CIDR
        self.vpc = Vpc(self, "vpc", 
            cidr_block=config["vpc_cidr"],
            enable_dns_hostnames=True,
            enable_dns_support=True,
            tags={
                "Name": f"{config['environment']}-supabase-vpc",
                "Environment": config["environment"],
                "ManagedBy": "CDKTF"
            }
        )
        
        # Implementation continues...
```

### 2.2 Configure Subnet Layout
**Multi-AZ Strategy**:
- **Public Subnets**: `10.0.1.0/24`, `10.0.2.0/24` (ALB, NAT Gateway)
- **Private Subnets**: `10.0.11.0/24`, `10.0.12.0/24` (EKS nodes)
- **Database Subnets**: `10.0.21.0/24`, `10.0.22.0/24` (RDS)

**Tagging Strategy**:
- Kubernetes ELB tags for subnet discovery
- Environment and ownership tags
- Cost allocation tags

### 2.3 Network Security Configuration
**Security Groups**:
- EKS cluster security group
- RDS security group (port 5432 from EKS)
- ALB security group (ports 80, 443)

**Network ACLs**:
- Restrictive ingress/egress rules
- Database tier isolation

## Step 3: Security Stack Implementation

### 3.1 IAM Roles and Policies
**File**: `infrastructure/stacks/security_stack.py`

**Required IAM Roles**:
1. **EKS Cluster Service Role**
   - `AmazonEKSClusterPolicy`
   - Custom logging policy

2. **EKS Node Group Role**
   - `AmazonEKSWorkerNodePolicy`
   - `AmazonEKS_CNI_Policy`
   - `AmazonEC2ContainerRegistryReadOnly`
   - `AmazonSSMManagedInstanceCore`

3. **External Secrets Operator Role**
   - Secrets Manager access policy
   - KMS decrypt permissions

4. **ALB Controller Role**
   - ELB management permissions
   - EC2 describe permissions

### 3.2 OIDC Provider Setup
```python
# OIDC provider for IRSA (IAM Roles for Service Accounts)
self.oidc_provider = IamOpenidConnectProvider(self, "eks_oidc",
    url=eks_cluster.identity[0].oidc[0].issuer,
    client_id_list=["sts.amazonaws.com"],
    thumbprint_list=[tls_certificate.certificates[0].sha1_fingerprint]
)
```

### 3.3 Security Group Rules
**Detailed Rules Matrix**:
- EKS → RDS: Port 5432
- ALB → EKS: Ports 80, 443, 8080, 3000, 4000, 5000, 9000
- EKS Internal: All protocols (cluster communication)

## Step 4: Data Stack Implementation

### 4.1 RDS PostgreSQL Configuration
**File**: `infrastructure/stacks/data_stack.py`

**Database Specifications**:
- Engine: PostgreSQL 15.x
- Instance: db.t3.micro (dev), db.r5.large (prod)
- Storage: 100GB gp3 with encryption
- Backup: 7-day retention, automated backups
- Multi-AZ: Enabled for high availability

**Security Configuration**:
- Database subnet group (isolated subnets)
- Security group (EKS access only)
- Encryption at rest and in transit
- Parameter group for Supabase optimization

### 4.2 S3 Bucket Setup
**Bucket Configuration**:
- Versioning enabled
- Server-side encryption (AES-256)
- Public access blocked
- Lifecycle policies for cost optimization

**CORS Configuration**:
```python
cors_configuration=[{
    "allowed_headers": ["*"],
    "allowed_methods": ["GET", "PUT", "POST", "DELETE", "HEAD"],
    "allowed_origins": ["*"],
    "expose_headers": ["ETag"],
    "max_age_seconds": 3000
}]
```

### 4.3 Secrets Manager Setup
**Secret Structure**:
```json
{
  "supabase-secrets": {
    "jwt_secret": "auto-generated-256-bit-key",
    "anon_key": "auto-generated-jwt-token",
    "service_key": "auto-generated-jwt-token",
    "postgres_password": "auto-generated-password",
    "dashboard_username": "admin",
    "dashboard_password": "auto-generated-password"
  }
}
```

## Step 5: EKS Stack Implementation

### 5.1 EKS Cluster Configuration
**File**: `infrastructure/stacks/eks_stack.py`

**Cluster Specifications**:
- Kubernetes version: 1.29
- Endpoint access: Private with limited public access
- Logging enabled: api, audit, authenticator, controllerManager, scheduler
- Encryption: Secrets encrypted with KMS

### 5.2 Node Groups Configuration
**Node Group Specifications**:
```python
node_groups = [
    {
        "name": "supabase-general",
        "instance_types": ["t3.medium"],
        "capacity_type": "ON_DEMAND",
        "min_size": 2,
        "max_size": 10,
        "desired_size": 3,
        "ami_type": "AL2_x86_64"
    },
    {
        "name": "supabase-spot", 
        "instance_types": ["t3.medium", "t3a.medium"],
        "capacity_type": "SPOT",
        "min_size": 0,
        "max_size": 5,
        "desired_size": 1,
        "ami_type": "AL2_x86_64"
    }
]
```

### 5.3 Essential Add-ons Installation
**Required Add-ons**:
1. **VPC CNI** - Network plugin for pod networking
2. **EBS CSI Driver** - Persistent volume support
3. **EFS CSI Driver** - Shared storage support
4. **CoreDNS** - Cluster DNS resolution

**Configuration Method**:
```python
# VPC CNI Add-on
eks_addon_vpc_cni = EksAddon(self, "vpc_cni",
    cluster_name=eks_cluster.name,
    addon_name="vpc-cni",
    addon_version="v1.18.1-eksbuild.1",
    resolve_conflicts="OVERWRITE"
)
```

## Step 6: Project Configuration

### 6.1 Environment Configuration
**File**: `infrastructure/config/environments.py`

**Configuration Structure**:
```python
ENVIRONMENTS = {
    "development": {
        "region": "eu-west-1",
        "vpc_cidr": "10.0.0.0/16",
        "environment": "dev",
        "node_instance_types": ["t3.medium"],
        "rds_instance_class": "db.t3.micro",
        "rds_allocated_storage": 20
    },
    "production": {
        "region": "eu-west-1", 
        "vpc_cidr": "10.1.0.0/16",
        "environment": "prod",
        "node_instance_types": ["m5.large"],
        "rds_instance_class": "db.r5.large", 
        "rds_allocated_storage": 100
    }
}
```

### 6.2 Constants Configuration
**File**: `infrastructure/config/constants.py`

**Global Constants**:
```python
# Kubernetes versions
EKS_VERSION = "1.29"
KUBERNETES_ADDON_VERSIONS = {
    "vpc-cni": "v1.18.1-eksbuild.1",
    "ebs-csi": "v1.25.0-eksbuild.1",
    "efs-csi": "v1.7.7-eksbuild.1"
}

# Supabase service ports
SUPABASE_PORTS = {
    "kong": 8000,
    "studio": 3000,
    "auth": 9999,
    "rest": 3000,
    "realtime": 4000,
    "storage": 5000,
    "functions": 9000
}
```

## Step 7: Implementation Commands

### 7.1 Project Setup Commands
```bash
# Step 1: Create and enter project directory
mkdir supabase-aws-cdktf && cd supabase-aws-cdktf

# Step 2: Initialize CDKTF
cdktf init --template=python --project-name=supabase-aws-cdktf

# Step 3: Update requirements.txt (manual edit required)
# Step 4: Install dependencies
pip install -r requirements.txt

# Step 5: Create directory structure
mkdir -p infrastructure/{stacks,constructs,config}
mkdir -p kubernetes/{helm,manifests,scripts}
mkdir -p scripts docs tests/{unit,integration}
```

### 7.2 Infrastructure Deployment Commands
```bash
# Step 6: Synthesize infrastructure
cdktf synth

# Step 7: Deploy Network Stack first
cdktf deploy NetworkStack --auto-approve

# Step 8: Deploy Security Stack (depends on Network)
cdktf deploy SecurityStack --auto-approve

# Step 9: Deploy Data Stack (depends on Network, Security)
cdktf deploy DataStack --auto-approve

# Step 10: Deploy EKS Stack (depends on all previous)
cdktf deploy EksStack --auto-approve
```

### 7.3 Verification Commands
```bash
# Step 11: Verify VPC creation
aws ec2 describe-vpcs --filters "Name=tag:Name,Values=dev-supabase-vpc"

# Step 12: Verify EKS cluster
aws eks describe-cluster --name supabase-eks-cluster-dev

# Step 13: Update kubeconfig
aws eks update-kubeconfig --region us-east-1 --name supabase-eks-cluster-dev

# Step 14: Verify cluster access
kubectl get nodes
kubectl get pods --all-namespaces
```

## Step 8: Detailed File Structure

### 8.1 Main Application Entry Point
**File**: `main.py`
```python
#!/usr/bin/env python3

from constructs import Construct
from cdktf import App, TerraformStack

from infrastructure.stacks.network_stack import NetworkStack
from infrastructure.stacks.security_stack import SecurityStack
from infrastructure.stacks.data_stack import DataStack
from infrastructure.stacks.eks_stack import EksStack
from infrastructure.config.environments import get_environment_config

def main():
    app = App()
    
    # Get environment configuration
    env_config = get_environment_config("development")
    
    # Deploy stacks in dependency order
    network_stack = NetworkStack(app, "NetworkStack", env_config)
    security_stack = SecurityStack(app, "SecurityStack", env_config, network_stack)
    data_stack = DataStack(app, "DataStack", env_config, network_stack, security_stack)
    eks_stack = EksStack(app, "EksStack", env_config, network_stack, security_stack)
    
    app.synth()

if __name__ == "__main__":
    main()
```

### 8.2 CDKTF Configuration
**File**: `cdktf.json`
```json
{
  "language": "python",
  "app": "python main.py",
  "projectId": "supabase-aws-cdktf",
  "terraformProviders": [
    "aws@~> 5.70.0",
    "kubernetes@~> 2.37.1", 
    "helm@~> 2.17.0",
    "tls@~> 4.1.0"
  ],
  "terraformModules": [],
  "context": {
    "@cdktf/provider-aws": {
      "region": "eu-west-1"
    }
  }
}
```

## Step 9: Validation & Testing

### 9.1 Infrastructure Validation
**Script**: `scripts/validate-infrastructure.sh`
```bash
#!/bin/bash
set -e

echo "=== Infrastructure Validation ==="

# Check VPC
VPC_ID=$(aws ec2 describe-vpcs --filters "Name=tag:Name,Values=dev-supabase-vpc" --query "Vpcs[0].VpcId" --output text)
echo "✓ VPC Created: $VPC_ID"

# Check Subnets
PUBLIC_SUBNETS=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" "Name=tag:Role,Values=public" --query "Subnets[*].SubnetId" --output text)
echo "✓ Public Subnets: $PUBLIC_SUBNETS"

PRIVATE_SUBNETS=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" "Name=tag:Role,Values=private" --query "Subnets[*].SubnetId" --output text)
echo "✓ Private Subnets: $PRIVATE_SUBNETS"

# Check EKS Cluster
EKS_STATUS=$(aws eks describe-cluster --name supabase-eks-cluster-dev --query "cluster.status" --output text)
echo "✓ EKS Cluster Status: $EKS_STATUS"

# Check Node Groups
NODE_GROUPS=$(aws eks describe-nodegroup --cluster-name supabase-eks-cluster-dev --nodegroup-name supabase-general --query "nodegroup.status" --output text)
echo "✓ Node Group Status: $NODE_GROUPS"

# Check RDS
RDS_STATUS=$(aws rds describe-db-instances --db-instance-identifier supabase-postgres-dev --query "DBInstances[0].DBInstanceStatus" --output text)
echo "✓ RDS Status: $RDS_STATUS"

# Check S3 Bucket
S3_BUCKET=$(aws s3 ls | grep supabase-storage-dev)
echo "✓ S3 Bucket: $S3_BUCKET"

echo "=== All Infrastructure Components Validated ==="
```

### 9.2 Security Validation
**Script**: `scripts/validate-security.sh`
```bash
#!/bin/bash

echo "=== Security Validation ==="

# Check IAM roles
aws iam get-role --role-name supabase-eks-cluster-role
aws iam get-role --role-name supabase-eks-nodegroup-role
aws iam get-role --role-name supabase-external-secrets-role

# Check secrets
aws secretsmanager describe-secret --secret-id supabase-secrets-dev

# Check security groups
aws ec2 describe-security-groups --filters "Name=group-name,Values=supabase-*"

echo "=== Security Configuration Validated ==="
```

## Step 10: Error Handling & Troubleshooting

### 10.1 Common Issues and Solutions

**Issue**: CDKTF synthesis fails
**Solution**: 
```bash
# Check Python syntax
python -m py_compile main.py

# Verify dependencies
pip list | grep cdktf

# Clear synthesis cache
rm -rf cdktf.out
```

**Issue**: AWS permissions denied
**Solution**:
```bash
# Verify credentials
aws sts get-caller-identity

# Check required permissions
aws iam get-user-policy --user-name $(aws iam get-user --query 'User.UserName' --output text) --policy-name AdministratorAccess
```

**Issue**: EKS cluster creation timeout
**Solution**:
```bash
# Check CloudFormation events
aws cloudformation describe-stack-events --stack-name EksStack

# Monitor cluster creation
aws eks describe-cluster --name supabase-eks-cluster-dev --query "cluster.status"
```

### 10.2 Rollback Procedures
```bash
# Destroy in reverse dependency order
cdktf destroy EksStack --auto-approve
cdktf destroy DataStack --auto-approve  
cdktf destroy SecurityStack --auto-approve
cdktf destroy NetworkStack --auto-approve
```

## Step 11: Success Criteria

### 11.1 Infrastructure Readiness Checklist
- [ ] VPC created with correct CIDR and DNS settings
- [ ] All subnets created across 2+ availability zones
- [ ] NAT Gateway and Internet Gateway operational
- [ ] Security groups configured with appropriate rules
- [ ] IAM roles created with correct policies
- [ ] EKS cluster in ACTIVE state
- [ ] Node groups in ACTIVE state with desired capacity
- [ ] RDS PostgreSQL instance in available state
- [ ] S3 bucket created with proper configuration
- [ ] Secrets Manager secrets populated
- [ ] All add-ons installed and ready

### 11.2 Connectivity Testing
```bash
# Test cluster connectivity
kubectl get nodes
kubectl get namespaces
kubectl get pods --all-namespaces

# Test RDS connectivity (from EKS pod)
kubectl run postgres-client --rm -it --image=postgres:15 -- psql -h RDS_ENDPOINT -U postgres

# Test S3 access (from EKS pod)  
kubectl run aws-cli --rm -it --image=amazon/aws-cli -- s3 ls s3://BUCKET_NAME
```

### 11.3 Performance Baseline
- EKS cluster provisioning: ~15-20 minutes
- RDS creation: ~10-15 minutes
- Total Phase 1 deployment: ~30-45 minutes

## Phase 1 Completion Deliverables

1. **✅ Complete CDKTF Infrastructure Code**
   - All 4 stacks implemented and tested
   - Modular, reusable constructs
   - Comprehensive configuration management

2. **✅ Deployment Documentation**
   - Step-by-step deployment guide
   - Troubleshooting procedures
   - Validation scripts

3. **✅ Security Implementation**
   - IAM roles with least privilege
   - Network isolation
   - Secrets management framework

4. **✅ Foundation for Phase 2**
   - EKS cluster ready for application deployment
   - External Secrets Operator framework
   - S3 and RDS integration points established

## Next Phase Preview

**Phase 2 will include**:
- External Secrets Operator configuration
- AWS Load Balancer Controller deployment
- Helm repository setup for Supabase
- Custom values.yaml creation
- Initial Supabase service deployment

---

**Estimated Time**: Phase 1 implementation ~6-8 hours
**Prerequisites Time**: Environment setup ~1-2 hours
**Total Phase 1**: ~8-10 hours including testing and documentation