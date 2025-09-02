#!/bin/bash
set -e

echo "🔧 Setting up Prerequisites for Supabase CDKTF Deployment"
echo "=========================================================="

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to check version
check_version() {
    local cmd="$1"
    local version_cmd="$2"
    local required="$3"
    
    if command_exists "$cmd"; then
        local current_version=$($version_cmd 2>/dev/null | head -1)
        echo -e "${GREEN}✅ $cmd installed: $current_version${NC}"
    else
        echo -e "${RED}❌ $cmd not found. Required version: $required${NC}"
        return 1
    fi
}

echo -e "${BLUE}📋 Checking System Prerequisites...${NC}"

# Check Python
if ! check_version "python3" "python3 --version" "3.9+"; then
    echo -e "${YELLOW}⚠️  Install Python 3.9+ from https://python.org${NC}"
fi

# Check Node.js
if ! check_version "node" "node --version" "18+"; then
    echo -e "${YELLOW}⚠️  Install Node.js 18+ from https://nodejs.org${NC}"
fi

# Check AWS CLI
if ! check_version "aws" "aws --version" "2.0+"; then
    echo -e "${YELLOW}⚠️  Install AWS CLI v2 from https://aws.amazon.com/cli/${NC}"
fi

# Check kubectl
if ! check_version "kubectl" "kubectl version --client" "1.29+"; then
    echo -e "${YELLOW}⚠️  Install kubectl from https://kubernetes.io/docs/tasks/tools/${NC}"
fi

# Check Helm
if ! check_version "helm" "helm version" "3.0+"; then
    echo -e "${YELLOW}⚠️  Install Helm from https://helm.sh/docs/intro/install/${NC}"
fi

echo -e "${BLUE}📋 Checking AWS Configuration...${NC}"

# Check AWS credentials
if aws sts get-caller-identity >/dev/null 2>&1; then
    ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
    REGION=us-east-1
    echo -e "${GREEN}✅ AWS credentials configured${NC}"
    echo -e "${GREEN}   Account ID: $ACCOUNT_ID${NC}"
    echo -e "${GREEN}   Region: $REGION${NC}"
else
    echo -e "${RED}❌ AWS credentials not configured${NC}"
    echo -e "${YELLOW}⚠️  Run 'aws configure' to set up credentials${NC}"
    exit 1
fi

echo -e "${BLUE}📦 Installing CDKTF CLI...${NC}"

# Install CDKTF CLI globally
if ! command_exists "cdktf"; then
    echo "Installing CDKTF CLI..."
    npm install -g cdktf-cli@latest
    echo -e "${GREEN}✅ CDKTF CLI installed${NC}"
else
    echo -e "${GREEN}✅ CDKTF CLI already installed: $(cdktf --version)${NC}"
fi

echo -e "${BLUE}🏗️  Setting up Environment Variables...${NC}"

# Create environment setup script
cat > .env.local << EOF
# Supabase CDKTF Environment Configuration
export AWS_DEFAULT_REGION=us-east-1
export CDK_DEFAULT_REGION=us-east-1
export CDK_DEFAULT_ACCOUNT=$ACCOUNT_ID
export PROJECT_NAME=supabase-aws-cdktf
export ENVIRONMENT=development

# Terraform Backend Configuration
export TF_VAR_backend_bucket=supabase-terraform-state-development-stackai
export TF_VAR_backend_region=us-east-1
export TF_VAR_backend_dynamodb_table=supabase-terraform-locks-development

# Kubeconfig location
export KUBECONFIG=~/.kube/config
EOF

echo -e "${GREEN}✅ Environment variables configured in .env.local${NC}"
echo -e "${YELLOW}⚠️  Run 'source .env.local' to load environment variables${NC}"

echo -e "${BLUE}🔐 Creating Terraform Backend Resources...${NC}"

# Create S3 bucket for Terraform state
BACKEND_BUCKET="supabase-terraform-state-development-stackai"
if ! aws s3 ls "s3://$BACKEND_BUCKET" >/dev/null 2>&1; then
    echo "Creating Terraform state bucket..."
    aws s3 mb "s3://$BACKEND_BUCKET" --region us-east-1
    
    # Enable versioning
    aws s3api put-bucket-versioning \
        --bucket "$BACKEND_BUCKET" \
        --versioning-configuration Status=Enabled
    
    # Enable encryption
    aws s3api put-bucket-encryption \
        --bucket "$BACKEND_BUCKET" \
        --server-side-encryption-configuration '{
            "Rules": [{
                "ApplyServerSideEncryptionByDefault": {
                    "SSEAlgorithm": "AES256"
                }
            }]
        }'
    
    echo -e "${GREEN}✅ Terraform state bucket created: $BACKEND_BUCKET${NC}"
else
    echo -e "${GREEN}✅ Terraform state bucket exists: $BACKEND_BUCKET${NC}"
fi

# Create DynamoDB table for state locking
DYNAMO_TABLE="supabase-terraform-locks-development"
if ! aws dynamodb describe-table --table-name "$DYNAMO_TABLE" >/dev/null 2>&1; then
    echo "Creating Terraform state lock table..."
    aws dynamodb create-table \
        --table-name "$DYNAMO_TABLE" \
        --attribute-definitions AttributeName=LockID,AttributeType=S \
        --key-schema AttributeName=LockID,KeyType=HASH \
        --provisioned-throughput ReadCapacityUnits=5,WriteCapacityUnits=5 \
        --region us-east-1
    
    # Wait for table to be active
    aws dynamodb wait table-exists --table-name "$DYNAMO_TABLE"
    echo -e "${GREEN}✅ Terraform state lock table created: $DYNAMO_TABLE${NC}"
else
    echo -e "${GREEN}✅ Terraform state lock table exists: $DYNAMO_TABLE${NC}"
fi

echo -e "${BLUE}📚 Installing Python Dependencies...${NC}"

# Install Python dependencies
if [ -f "requirements.txt" ]; then
    pip install -r requirements.txt
    echo -e "${GREEN}✅ Python dependencies installed${NC}"
else
    echo -e "${RED}❌ requirements.txt not found${NC}"
fi

echo -e "${GREEN}🎉 Prerequisites setup completed successfully!${NC}"
echo ""
echo -e "${BLUE}📋 Next Steps:${NC}"
echo "1. Source environment variables: source .env.local"
echo "2. Synthesize infrastructure: cdktf synth"
echo "3. Deploy infrastructure: ./scripts/deploy-infrastructure.sh"
echo ""
echo -e "${YELLOW}⚠️  Make sure to review the generated Terraform configuration before deployment${NC}"