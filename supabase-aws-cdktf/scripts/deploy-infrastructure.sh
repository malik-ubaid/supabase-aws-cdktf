#!/bin/bash
set -e

echo "🚀 Deploying Supabase Infrastructure on AWS"
echo "============================================"

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
ENVIRONMENT=${ENVIRONMENT:-"development"}
REGION=${AWS_DEFAULT_REGION:-"us-east-1"}

echo -e "${BLUE}📋 Deployment Configuration:${NC}"
echo "Environment: $ENVIRONMENT"
echo "Region: $REGION"
echo "Account: $(aws sts get-caller-identity --query Account --output text)"
echo ""

# Verify prerequisites
echo -e "${BLUE}🔍 Verifying Prerequisites...${NC}"

# Check AWS credentials
if ! aws sts get-caller-identity >/dev/null 2>&1; then
    echo -e "${RED}❌ AWS credentials not configured${NC}"
    exit 1
fi

# Check CDKTF installation
if ! command -v cdktf >/dev/null 2>&1; then
    echo -e "${RED}❌ CDKTF CLI not installed${NC}"
    exit 1
fi

# Check Python dependencies
if ! python3 -c "import cdktf" >/dev/null 2>&1; then
    echo -e "${RED}❌ CDKTF Python dependencies not installed${NC}"
    echo "Run: pip install -r requirements.txt"
    exit 1
fi

echo -e "${GREEN}✅ Prerequisites verified${NC}"

# Function to deploy stack with error handling
deploy_stack() {
    local stack_name="$1"
    local description="$2"
    
    echo -e "${BLUE}🔨 Deploying $description...${NC}"
    
    if cdktf deploy "$stack_name" --auto-approve; then
        echo -e "${GREEN}✅ $description deployed successfully${NC}"
        
        # Wait a moment for AWS resources to stabilize
        echo "⏳ Waiting for resources to stabilize..."
        sleep 30
    else
        echo -e "${RED}❌ Failed to deploy $description${NC}"
        echo -e "${YELLOW}⚠️  Check the logs above for detailed error information${NC}"
        exit 1
    fi
}

# Function to verify deployment
verify_deployment() {
    local stack_name="$1"
    local description="$2"
    
    echo -e "${BLUE}🔍 Verifying $description...${NC}"
    
    # Get stack outputs
    if cdktf output "$stack_name" >/dev/null 2>&1; then
        echo -e "${GREEN}✅ $description verification passed${NC}"
    else
        echo -e "${YELLOW}⚠️  $description verification warning - check manually${NC}"
    fi
}

echo -e "${BLUE}📦 Synthesizing Infrastructure...${NC}"

# Synthesize all stacks
if cdktf synth; then
    echo -e "${GREEN}✅ Infrastructure synthesis completed${NC}"
else
    echo -e "${RED}❌ Infrastructure synthesis failed${NC}"
    exit 1
fi

echo ""
echo -e "${BLUE}🏗️  Starting Infrastructure Deployment...${NC}"
echo "This process will take approximately 30-45 minutes"
echo ""

# Phase 1 Deployment Sequence (order matters due to dependencies)

# Step 1: Deploy Network Stack
deploy_stack "NetworkStack" "Network Infrastructure (VPC, Subnets, Gateways)"
verify_deployment "NetworkStack" "Network Stack"

# Step 2: Deploy Security Stack  
deploy_stack "SecurityStack" "Security Infrastructure (IAM, Security Groups)"
verify_deployment "SecurityStack" "Security Stack"

# Step 3: Deploy Data Stack
deploy_stack "DataStack" "Data Infrastructure (RDS, S3, Secrets Manager)"
verify_deployment "DataStack" "Data Stack"

# Step 4: Deploy EKS Stack
deploy_stack "EksStack" "EKS Infrastructure (Cluster, Node Groups, Add-ons)"
verify_deployment "EksStack" "EKS Stack"

echo ""
echo -e "${GREEN}🎉 Phase 1 Infrastructure Deployment Completed Successfully!${NC}"
echo ""

# Post-deployment configuration
echo -e "${BLUE}⚙️  Configuring Kubernetes Access...${NC}"

# Update kubeconfig
CLUSTER_NAME=$(cdktf output EksStack --json | jq -r '.eks_cluster_name.value')
if aws eks update-kubeconfig --region "$REGION" --name "$CLUSTER_NAME"; then
    echo -e "${GREEN}✅ Kubeconfig updated for cluster: $CLUSTER_NAME${NC}"
else
    echo -e "${YELLOW}⚠️  Failed to update kubeconfig - configure manually${NC}"
fi

# Test cluster connectivity
echo -e "${BLUE}🔗 Testing Cluster Connectivity...${NC}"
if kubectl get nodes >/dev/null 2>&1; then
    echo -e "${GREEN}✅ Cluster connectivity verified${NC}"
    kubectl get nodes
else
    echo -e "${YELLOW}⚠️  Cluster not accessible yet - may need a few minutes to initialize${NC}"
fi

echo ""
echo -e "${BLUE}📊 Deployment Summary:${NC}"
echo -e "${GREEN}✅ Network Stack: VPC, Subnets, NAT Gateway${NC}"
echo -e "${GREEN}✅ Security Stack: IAM Roles, Security Groups${NC}"
echo -e "${GREEN}✅ Data Stack: RDS PostgreSQL, S3 Bucket, Secrets Manager${NC}"
echo -e "${GREEN}✅ EKS Stack: Kubernetes Cluster, Node Groups, Add-ons${NC}"

echo ""
echo -e "${BLUE}🎯 Infrastructure Outputs:${NC}"
cdktf output --json | jq '
{
  "vpc_id": .NetworkStack.vpc_id.value,
  "eks_cluster_name": .EksStack.eks_cluster_name.value,
  "rds_endpoint": .DataStack.rds_endpoint.value,
  "s3_bucket_name": .DataStack.s3_bucket_name.value,
  "secrets_manager_secret_name": .DataStack.secrets_manager_secret_name.value
}'

echo ""
echo -e "${GREEN}🎉 Phase 1 Complete - Ready for Phase 2 (Kubernetes Configuration)${NC}"
echo ""
echo -e "${BLUE}📋 Next Steps:${NC}"
echo "1. Verify all resources in AWS Console"
echo "2. Run validation script: ./scripts/validate-infrastructure.sh"  
echo "3. Proceed to Phase 2: Kubernetes configuration and Supabase deployment"
echo ""
echo -e "${YELLOW}⚠️  Important: Keep this terminal session open for deployment logs${NC}"