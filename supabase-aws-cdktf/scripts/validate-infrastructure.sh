#!/bin/bash
set -e

echo "🔍 Validating Supabase Infrastructure Deployment"
echo "==============================================="

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
ENVIRONMENT=${ENVIRONMENT:-"development"}
REGION=${AWS_DEFAULT_REGION:-"us-east-1"}

echo -e "${BLUE}📋 Validation Configuration:${NC}"
echo "Environment: $ENVIRONMENT"
echo "Region: $REGION"
echo ""

# Function to validate resource exists
validate_resource() {
    local resource_type="$1"
    local resource_id="$2"
    local validation_cmd="$3"
    local description="$4"
    
    echo -e "${BLUE}🔍 Validating $description...${NC}"
    
    if eval "$validation_cmd" >/dev/null 2>&1; then
        echo -e "${GREEN}✅ $description: $resource_id${NC}"
        return 0
    else
        echo -e "${RED}❌ $description: $resource_id${NC}"
        return 1
    fi
}

# Get infrastructure outputs
echo -e "${BLUE}📊 Retrieving Infrastructure Outputs...${NC}"

if ! OUTPUTS=$(cdktf output --json 2>/dev/null); then
    echo -e "${RED}❌ Failed to retrieve infrastructure outputs${NC}"
    echo -e "${YELLOW}⚠️  Ensure infrastructure deployment completed successfully${NC}"
    exit 1
fi

# Extract key values
VPC_ID=$(echo "$OUTPUTS" | jq -r '.NetworkStack.vpc_id.value // empty')
EKS_CLUSTER_NAME=$(echo "$OUTPUTS" | jq -r '.EksStack.eks_cluster_name.value // empty')
RDS_ENDPOINT=$(echo "$OUTPUTS" | jq -r '.DataStack.rds_endpoint.value // empty')
S3_BUCKET_NAME=$(echo "$OUTPUTS" | jq -r '.DataStack.s3_bucket_name.value // empty')
SECRETS_NAME=$(echo "$OUTPUTS" | jq -r '.DataStack.secrets_manager_secret_name.value // empty')

echo -e "${GREEN}✅ Infrastructure outputs retrieved${NC}"
echo ""

# Validation counter
VALIDATION_ERRORS=0

echo -e "${BLUE}🌐 Validating Network Stack...${NC}"

# Validate VPC
if ! validate_resource "VPC" "$VPC_ID" "aws ec2 describe-vpcs --vpc-ids $VPC_ID" "VPC"; then
    ((VALIDATION_ERRORS++))
fi

# Validate Subnets
PUBLIC_SUBNETS=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" "Name=tag:Role,Values=public" --query "Subnets[*].SubnetId" --output text)
if [ -n "$PUBLIC_SUBNETS" ]; then
    echo -e "${GREEN}✅ Public Subnets: $PUBLIC_SUBNETS${NC}"
else
    echo -e "${RED}❌ No public subnets found${NC}"
    ((VALIDATION_ERRORS++))
fi

PRIVATE_SUBNETS=$(aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" "Name=tag:Role,Values=private" --query "Subnets[*].SubnetId" --output text)
if [ -n "$PRIVATE_SUBNETS" ]; then
    echo -e "${GREEN}✅ Private Subnets: $PRIVATE_SUBNETS${NC}"
else
    echo -e "${RED}❌ No private subnets found${NC}"
    ((VALIDATION_ERRORS++))
fi

# Validate Internet Gateway
IGW_ID=$(aws ec2 describe-internet-gateways --filters "Name=attachment.vpc-id,Values=$VPC_ID" --query "InternetGateways[0].InternetGatewayId" --output text)
if ! validate_resource "IGW" "$IGW_ID" "aws ec2 describe-internet-gateways --internet-gateway-ids $IGW_ID" "Internet Gateway"; then
    ((VALIDATION_ERRORS++))
fi

# Validate NAT Gateway
NAT_GW_ID=$(aws ec2 describe-nat-gateways --filter "Name=vpc-id,Values=$VPC_ID" --query "NatGateways[0].NatGatewayId" --output text)
if ! validate_resource "NAT" "$NAT_GW_ID" "aws ec2 describe-nat-gateways --nat-gateway-ids $NAT_GW_ID" "NAT Gateway"; then
    ((VALIDATION_ERRORS++))
fi

echo ""
echo -e "${BLUE}🔐 Validating Security Stack...${NC}"

# Validate Security Groups
SECURITY_GROUPS=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=supabase-*" --query "SecurityGroups[*].GroupId" --output text)
if [ -n "$SECURITY_GROUPS" ]; then
    echo -e "${GREEN}✅ Security Groups: $SECURITY_GROUPS${NC}"
else
    echo -e "${RED}❌ No Supabase security groups found${NC}"
    ((VALIDATION_ERRORS++))
fi

# Validate IAM Roles
IAM_ROLES=("supabase-eks-cluster-role-$ENVIRONMENT" "supabase-eks-nodegroup-role-$ENVIRONMENT" "supabase-external-secrets-role-$ENVIRONMENT")
for role in "${IAM_ROLES[@]}"; do
    if ! validate_resource "IAM Role" "$role" "aws iam get-role --role-name $role" "IAM Role $role"; then
        ((VALIDATION_ERRORS++))
    fi
done

echo ""
echo -e "${BLUE}💾 Validating Data Stack...${NC}"

# Validate RDS Instance
RDS_INSTANCE="supabase-postgres-$ENVIRONMENT"
if ! validate_resource "RDS" "$RDS_INSTANCE" "aws rds describe-db-instances --db-instance-identifier $RDS_INSTANCE" "RDS PostgreSQL Instance"; then
    ((VALIDATION_ERRORS++))
else
    RDS_STATUS=$(aws rds describe-db-instances --db-instance-identifier "$RDS_INSTANCE" --query "DBInstances[0].DBInstanceStatus" --output text)
    echo -e "${GREEN}   Status: $RDS_STATUS${NC}"
fi

# Validate S3 Bucket
if ! validate_resource "S3" "$S3_BUCKET_NAME" "aws s3api head-bucket --bucket $S3_BUCKET_NAME" "S3 Storage Bucket"; then
    ((VALIDATION_ERRORS++))
fi

# Validate Secrets Manager
if ! validate_resource "Secrets" "$SECRETS_NAME" "aws secretsmanager describe-secret --secret-id $SECRETS_NAME" "Secrets Manager Secret"; then
    ((VALIDATION_ERRORS++))
fi

echo ""
echo -e "${BLUE}☸️  Validating EKS Stack...${NC}"

# Validate EKS Cluster
if ! validate_resource "EKS" "$EKS_CLUSTER_NAME" "aws eks describe-cluster --name $EKS_CLUSTER_NAME" "EKS Cluster"; then
    ((VALIDATION_ERRORS++))
else
    EKS_STATUS=$(aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --query "cluster.status" --output text)
    echo -e "${GREEN}   Status: $EKS_STATUS${NC}"
    
    EKS_VERSION=$(aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --query "cluster.version" --output text)
    echo -e "${GREEN}   Version: $EKS_VERSION${NC}"
fi

# Validate Node Groups
NODE_GROUPS=$(aws eks list-nodegroups --cluster-name "$EKS_CLUSTER_NAME" --query "nodegroups" --output text)
if [ -n "$NODE_GROUPS" ]; then
    echo -e "${GREEN}✅ Node Groups: $NODE_GROUPS${NC}"
    
    for ng in $NODE_GROUPS; do
        NG_STATUS=$(aws eks describe-nodegroup --cluster-name "$EKS_CLUSTER_NAME" --nodegroup-name "$ng" --query "nodegroup.status" --output text)
        echo -e "${GREEN}   $ng Status: $NG_STATUS${NC}"
    done
else
    echo -e "${RED}❌ No node groups found${NC}"
    ((VALIDATION_ERRORS++))
fi

# Validate EKS Add-ons
echo -e "${BLUE}🔌 Validating EKS Add-ons...${NC}"
ADDONS=$(aws eks list-addons --cluster-name "$EKS_CLUSTER_NAME" --query "addons" --output text)
if [ -n "$ADDONS" ]; then
    echo -e "${GREEN}✅ EKS Add-ons: $ADDONS${NC}"
    
    for addon in $ADDONS; do
        ADDON_STATUS=$(aws eks describe-addon --cluster-name "$EKS_CLUSTER_NAME" --addon-name "$addon" --query "addon.status" --output text)
        echo -e "${GREEN}   $addon Status: $ADDON_STATUS${NC}"
    done
else
    echo -e "${YELLOW}⚠️  No EKS add-ons found${NC}"
fi

echo ""
echo -e "${BLUE}🔗 Testing Kubernetes Connectivity...${NC}"

# Update kubeconfig
if aws eks update-kubeconfig --region "$REGION" --name "$EKS_CLUSTER_NAME" >/dev/null 2>&1; then
    echo -e "${GREEN}✅ Kubeconfig updated${NC}"
else
    echo -e "${YELLOW}⚠️  Failed to update kubeconfig${NC}"
    ((VALIDATION_ERRORS++))
fi

# Test cluster connectivity
if kubectl get nodes >/dev/null 2>&1; then
    echo -e "${GREEN}✅ Cluster connectivity verified${NC}"
    
    # Show node status
    echo -e "${BLUE}📋 Node Status:${NC}"
    kubectl get nodes -o wide
    
    # Show running pods
    echo -e "${BLUE}📋 System Pods Status:${NC}"
    kubectl get pods --all-namespaces | head -10
    
else
    echo -e "${YELLOW}⚠️  Cluster not accessible yet - may need more time to initialize${NC}"
    echo -e "${YELLOW}   Try running: aws eks update-kubeconfig --region $REGION --name $EKS_CLUSTER_NAME${NC}"
fi

echo ""
echo -e "${BLUE}💰 Estimating Monthly Costs...${NC}"
echo "Approximate monthly costs for $ENVIRONMENT environment:"
echo "• EKS Cluster: \$73/month"
echo "• EC2 Instances (t3.medium x3): \$98/month"
echo "• RDS db.t3.micro: \$16/month"
echo "• NAT Gateway: \$45/month"
echo "• S3 Storage: \$3/month (100GB)"
echo "• Total Estimated: ~\$235/month"
echo ""
echo -e "${YELLOW}⚠️  Actual costs may vary based on usage patterns${NC}"

echo ""
echo -e "${BLUE}📋 Validation Summary:${NC}"
if [ $VALIDATION_ERRORS -eq 0 ]; then
    echo -e "${GREEN}🎉 All validations passed! Infrastructure is ready for Phase 2.${NC}"
    echo ""
    echo -e "${BLUE}🎯 Next Steps:${NC}"
    echo "1. Configure External Secrets Operator"
    echo "2. Install AWS Load Balancer Controller"
    echo "3. Deploy Supabase services via Helm"
    echo ""
    echo -e "${GREEN}✅ Ready to proceed with Phase 2 deployment${NC}"
    exit 0
else
    echo -e "${RED}❌ Validation completed with $VALIDATION_ERRORS errors${NC}"
    echo -e "${YELLOW}⚠️  Please resolve the issues above before proceeding${NC}"
    exit 1
fi