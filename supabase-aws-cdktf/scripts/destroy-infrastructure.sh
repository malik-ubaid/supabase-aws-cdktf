#!/bin/bash
set -e

echo "🧹 Destroying Supabase Infrastructure on AWS"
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

echo -e "${BLUE}📋 Destruction Configuration:${NC}"
echo "Environment: $ENVIRONMENT"
echo "Region: $REGION"
echo ""

echo -e "${RED}⚠️  WARNING: This will permanently destroy all infrastructure!${NC}"
echo -e "${RED}⚠️  This action cannot be undone!${NC}"
echo ""

# Confirmation prompt
read -p "Are you sure you want to destroy the infrastructure? Type 'destroy' to confirm: " confirm
if [ "$confirm" != "destroy" ]; then
    echo -e "${YELLOW}❌ Destruction cancelled${NC}"
    exit 0
fi

echo -e "${RED}🔥 Starting infrastructure destruction...${NC}"

# Function to destroy stack with error handling
destroy_stack() {
    local stack_name="$1"
    local description="$2"
    
    echo -e "${BLUE}🧹 Destroying $description...${NC}"
    
    if cdktf destroy "$stack_name" --auto-approve; then
        echo -e "${GREEN}✅ $description destroyed successfully${NC}"
        sleep 10  # Wait for AWS resources to clean up
    else
        echo -e "${YELLOW}⚠️  $description destruction had issues - check manually${NC}"
    fi
}

# Pre-destruction cleanup
echo -e "${BLUE}🧹 Pre-destruction Cleanup...${NC}"

# Delete any Load Balancers created by Kubernetes
if kubectl get svc --all-namespaces -o jsonpath='{.items[?(@.spec.type=="LoadBalancer")].metadata.name}' 2>/dev/null | grep -q .; then
    echo "Cleaning up LoadBalancer services..."
    kubectl delete svc --all-namespaces --field-selector spec.type=LoadBalancer --wait=true
    sleep 30
fi

# Clean up any persistent volumes
if kubectl get pv 2>/dev/null | grep -q "Bound"; then
    echo "Cleaning up Persistent Volumes..."
    kubectl delete pv --all --wait=true
    sleep 30
fi

# Destroy stacks in reverse dependency order
echo -e "${BLUE}🔥 Destroying Infrastructure Stacks...${NC}"

# Step 1: Destroy EKS Stack (longest to destroy)
destroy_stack "EksStack" "EKS Infrastructure (Cluster, Node Groups)"

# Step 2: Destroy Data Stack  
destroy_stack "DataStack" "Data Infrastructure (RDS, S3, Secrets)"

# Step 3: Destroy Security Stack
destroy_stack "SecurityStack" "Security Infrastructure (IAM, Security Groups)"

# Step 4: Destroy Network Stack
destroy_stack "NetworkStack" "Network Infrastructure (VPC, Subnets)"

echo ""
echo -e "${BLUE}🧹 Additional Cleanup...${NC}"

# Clean up any remaining ENIs (Elastic Network Interfaces)
echo "Checking for orphaned ENIs..."
ORPHANED_ENIS=$(aws ec2 describe-network-interfaces --filters "Name=status,Values=available" "Name=description,Values=*EKS*" --query "NetworkInterfaces[*].NetworkInterfaceId" --output text)
if [ -n "$ORPHANED_ENIS" ]; then
    echo "Deleting orphaned ENIs: $ORPHANED_ENIS"
    for eni in $ORPHANED_ENIS; do
        aws ec2 delete-network-interface --network-interface-id "$eni" || true
    done
fi

# Clean up any remaining security groups
echo "Checking for orphaned security groups..."
ORPHANED_SGS=$(aws ec2 describe-security-groups --filters "Name=group-name,Values=supabase-*" --query "SecurityGroups[*].GroupId" --output text)
if [ -n "$ORPHANED_SGS" ]; then
    echo "Found orphaned security groups: $ORPHANED_SGS"
    echo -e "${YELLOW}⚠️  Manual cleanup may be required for security groups${NC}"
fi

# Clean up Terraform backend (optional)
echo ""
echo -e "${BLUE}🗑️  Backend Cleanup (Optional)...${NC}"
read -p "Do you want to delete Terraform state bucket and DynamoDB table? (y/N): " cleanup_backend

if [[ "$cleanup_backend" =~ ^[Yy]$ ]]; then
    BACKEND_BUCKET="supabase-terraform-state-$ENVIRONMENT-stackai"
    DYNAMO_TABLE="supabase-terraform-locks-$ENVIRONMENT"
    
    # Empty and delete S3 bucket
    if aws s3 ls "s3://$BACKEND_BUCKET" >/dev/null 2>&1; then
        echo "Emptying S3 bucket..."
        aws s3 rm "s3://$BACKEND_BUCKET" --recursive
        echo "Deleting S3 bucket..."
        aws s3 rb "s3://$BACKEND_BUCKET"
        echo -e "${GREEN}✅ S3 bucket deleted: $BACKEND_BUCKET${NC}"
    fi
    
    # Delete DynamoDB table
    if aws dynamodb describe-table --table-name "$DYNAMO_TABLE" >/dev/null 2>&1; then
        echo "Deleting DynamoDB table..."
        aws dynamodb delete-table --table-name "$DYNAMO_TABLE"
        echo -e "${GREEN}✅ DynamoDB table deleted: $DYNAMO_TABLE${NC}"
    fi
fi

echo ""
echo -e "${GREEN}🎉 Infrastructure Destruction Completed!${NC}"
echo ""
echo -e "${BLUE}📋 Post-Destruction Checklist:${NC}"
echo "1. Verify all resources deleted in AWS Console"
echo "2. Check AWS billing dashboard for any remaining charges"
echo "3. Remove kubeconfig context: kubectl config delete-context arn:aws:eks:$REGION:*:cluster/$EKS_CLUSTER_NAME"
echo "4. Clean up local files if needed"
echo ""
echo -e "${YELLOW}⚠️  Monitor AWS billing for 24-48 hours to ensure all resources are terminated${NC}"