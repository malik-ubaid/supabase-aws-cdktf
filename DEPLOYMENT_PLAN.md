# Supabase on AWS - CDKTF Deployment Plan

## Executive Summary

This deployment plan outlines the implementation strategy for deploying Supabase on AWS using CDK for Terraform (CDKTF) in Python. The project will create a highly automated, secure, and scalable solution following cloud-native best practices.

## Analysis Summary

### Requirements Analysis
- **Target Platform**: AWS Cloud
- **Framework**: CDKTF Python (preferred over traditional Terraform)
- **Application**: Supabase full stack (12+ microservices)
- **Security**: Zero-trust network model with secrets management
- **Scalability**: Horizontal Pod Autoscaler + Cluster Autoscaler
- **Observability**: Built-in monitoring and logging capabilities

### Existing Infrastructure Analysis

#### Current Terraform Implementations:
1. **netops-aws-iac-restructure**: Basic VPC with multi-tier networking
2. **devops-aws-iac-development**: EKS cluster with advanced configurations

#### Reference Implementations:
1. **supabase-kubernetes**: Helm chart with 12 microservices
2. **supabase-on-aws**: CDK TypeScript implementation
3. **supabase-terraform**: Docker-based Terraform deployment

## Deployment Architecture

### Infrastructure Components

#### 1. Network Layer (VPC)
- **VPC**: Multi-AZ deployment across 3 availability zones
- **Subnets**: 
  - Public subnets (ALB, NAT Gateway)
  - Private subnets (EKS worker nodes)
  - Database subnets (RDS PostgreSQL)
- **Networking**: NAT Gateway, Internet Gateway, Route Tables
- **Security**: Security Groups, NACLs

#### 2. Kubernetes Layer (EKS)
- **Cluster**: Managed EKS cluster (v1.29+)
- **Node Groups**: Multi-AZ worker nodes with auto-scaling
- **Add-ons**: 
  - VPC CNI
  - EBS CSI Driver
  - EFS CSI Driver
  - Cluster Autoscaler
  - External Secrets Operator

#### 3. Data Layer
- **Primary Database**: Amazon RDS PostgreSQL (Multi-AZ)
- **Object Storage**: S3 bucket for file storage
- **Secrets**: AWS Secrets Manager for sensitive configuration

#### 4. Application Layer (Supabase Services)
- **API Gateway**: Kong (routing, auth, rate limiting)
- **Authentication**: GoTrue (JWT-based auth)
- **Database API**: PostgREST (auto-generated REST API)
- **Real-time**: Supabase Realtime (WebSocket subscriptions)
- **Storage**: Supabase Storage API + S3 backend
- **Functions**: Edge Runtime (Deno-based serverless)
- **Analytics**: LogFlare (optional)
- **Admin Dashboard**: Supabase Studio
- **Image Processing**: imgproxy
- **Metadata**: postgres-meta
- **Observability**: Vector (log collection)

#### 5. Security & Secrets Management
- **Secrets Management**: AWS Secrets Manager + External Secrets Operator
- **IAM**: Least privilege roles for all components
- **Network Security**: Security groups, NACLs
- **TLS**: Certificate Manager for SSL termination

## Implementation Plan

### Phase 1: Core Infrastructure (CDKTF)
1. **Network Stack**
   - VPC with public/private/database subnets
   - NAT Gateway, Internet Gateway
   - Route tables and security groups
   - VPC endpoints for AWS services

2. **EKS Stack**
   - EKS cluster with OIDC provider
   - Multi-AZ node groups with launch templates
   - IAM roles and service accounts
   - Essential add-ons (VPC CNI, EBS CSI, EFS CSI)

3. **Data Stack**
   - RDS PostgreSQL with Multi-AZ
   - S3 bucket for object storage
   - AWS Secrets Manager for secrets

### Phase 2: Kubernetes Configuration
1. **External Secrets Operator**
   - Configure ESO to sync AWS secrets
   - Create SecretStore and ExternalSecret resources

2. **Ingress Controller**
   - AWS Load Balancer Controller
   - Application Load Balancer configuration

3. **Cluster Autoscaler**
   - Configure horizontal and vertical scaling

### Phase 3: Supabase Deployment
1. **Helm Chart Customization**
   - Custom values.yaml based on AWS infrastructure
   - External database configuration (RDS)
   - S3 storage backend configuration
   - Secret references via External Secrets

2. **Service Configuration**
   - Configure each Supabase service
   - Set up service mesh (optional)
   - Configure ingress rules

### Phase 4: Security & Monitoring
1. **Security Hardening**
   - Network policies
   - Pod security standards
   - RBAC configuration

2. **Observability Setup**
   - CloudWatch integration
   - Log aggregation
   - Metrics collection

## Directory Structure

```
supabase-aws-cdktf/
├── cdktf.json                    # CDKTF configuration
├── requirements.txt              # Python dependencies
├── main.py                       # Main CDKTF app entry point
├── pyproject.toml               # Python project configuration
├── infrastructure/
│   ├── __init__.py
│   ├── stacks/
│   │   ├── __init__.py
│   │   ├── network_stack.py     # VPC, subnets, networking
│   │   ├── security_stack.py    # IAM, security groups
│   │   ├── data_stack.py        # RDS, S3, Secrets Manager
│   │   ├── eks_stack.py         # EKS cluster and node groups
│   │   └── monitoring_stack.py  # CloudWatch, observability
│   ├── constructs/
│   │   ├── __init__.py
│   │   ├── vpc_construct.py     # Reusable VPC construct
│   │   ├── eks_construct.py     # Reusable EKS construct
│   │   └── security_construct.py # Reusable security construct
│   └── config/
│       ├── __init__.py
│       ├── environments.py      # Environment-specific configs
│       └── constants.py         # Global constants
├── kubernetes/
│   ├── helm/
│   │   ├── supabase/
│   │   │   ├── values-dev.yaml
│   │   │   ├── values-prod.yaml
│   │   │   └── custom-values.yaml
│   │   └── external-secrets/
│   │       └── values.yaml
│   ├── manifests/
│   │   ├── external-secrets/
│   │   │   ├── secret-store.yaml
│   │   │   └── external-secrets.yaml
│   │   ├── ingress/
│   │   │   └── supabase-ingress.yaml
│   │   └── monitoring/
│   │       └── service-monitors.yaml
│   └── scripts/
│       ├── setup-external-secrets.sh
│       ├── deploy-supabase.sh
│       └── verify-deployment.sh
├── scripts/
│   ├── deploy.sh                # Main deployment script
│   ├── destroy.sh               # Cleanup script
│   ├── init-secrets.sh          # Initialize secrets in AWS
│   └── verify-deployment.sh     # Post-deployment verification
├── docs/
│   ├── architecture.md          # Architecture documentation
│   ├── security.md             # Security documentation
│   └── troubleshooting.md      # Common issues and solutions
├── tests/
│   ├── unit/
│   └── integration/
└── README.md                    # Main documentation
```

## Technology Choices Justification

### CDKTF Python vs Traditional Terraform
- **Type Safety**: Python provides better IDE support and type checking
- **Reusability**: Object-oriented constructs for modular infrastructure
- **Maintainability**: Better code organization and testing capabilities
- **Integration**: Seamless integration with AWS CDK patterns

### AWS Services Selection
- **EKS**: Managed Kubernetes for reduced operational overhead
- **RDS PostgreSQL**: Managed database with automated backups and Multi-AZ
- **S3**: Cost-effective object storage with high availability
- **Secrets Manager**: Secure secrets storage with automatic rotation
- **ALB**: Layer 7 load balancing with advanced routing

### Supabase Components
- **External Database**: Use RDS instead of in-cluster PostgreSQL for production reliability
- **S3 Backend**: Replace MinIO with S3 for object storage
- **External Secrets**: Secure secret management instead of hardcoded values

## Security Considerations

### Network Security
- Private subnets for all compute resources
- Network ACLs and Security Groups with least privilege
- VPC endpoints to avoid internet traffic for AWS services

### Identity & Access Management
- IRSA (IAM Roles for Service Accounts) for pod-level permissions
- Least privilege IAM policies
- Service account isolation per service

### Secrets Management
- All secrets stored in AWS Secrets Manager
- External Secrets Operator for secure injection
- No hardcoded credentials in any configuration

### Kubernetes Security
- Pod Security Standards enforcement
- Network Policies for microsegmentation
- RBAC with minimal permissions

## Scalability Design

### Horizontal Scaling
- **HPA**: CPU/memory-based scaling for Supabase services
- **Cluster Autoscaler**: Automatic node provisioning
- **Multi-AZ**: Distribution across availability zones

### Performance Optimization
- **ALB**: Intelligent traffic routing
- **EFS**: Shared storage for stateful services
- **EBS**: High-performance storage for databases

## Deployment Steps

### Prerequisites
1. AWS CLI configured with appropriate permissions
2. Python 3.9+ with pip
3. Node.js 18+ for CDKTF
4. kubectl and helm CLI tools
5. Domain name for ingress (optional)

### Step 1: Initialize CDKTF Project
```bash
# Install CDKTF CLI
npm install -g cdktf-cli

# Initialize project
cdktf init --template=python --project-name=supabase-aws-cdktf
cd supabase-aws-cdktf

# Install Python dependencies
pip install -r requirements.txt
```

### Step 2: Deploy Infrastructure
```bash
# Synthesize Terraform configuration
cdktf synth

# Deploy infrastructure stacks
cdktf deploy NetworkStack --auto-approve
cdktf deploy SecurityStack --auto-approve
cdktf deploy DataStack --auto-approve
cdktf deploy EksStack --auto-approve
```

### Step 3: Configure Kubernetes
```bash
# Update kubeconfig
aws eks update-kubeconfig --region eu-west-1 --name supabase-eks-cluster

# Install External Secrets Operator
helm repo add external-secrets https://charts.external-secrets.io
helm install external-secrets external-secrets/external-secrets -n external-secrets --create-namespace

# Configure secret stores
kubectl apply -f kubernetes/manifests/external-secrets/
```

### Step 4: Deploy Supabase
```bash
# Add Supabase Helm repository
helm repo add supabase https://helm.supabase.com
helm repo update

# Deploy Supabase with custom values
helm install supabase supabase/supabase \
  -f kubernetes/helm/supabase/values-dev.yaml \
  -n supabase --create-namespace
```

### Step 5: Verification
```bash
# Verify all pods are running
kubectl get pods -n supabase

# Test API endpoint
curl -X GET "https://your-domain.com/rest/v1/" \
  -H "apikey: YOUR_ANON_KEY"

# Run automated tests
./scripts/verify-deployment.sh
```

## Migration Strategy

### From Existing Terraform to CDKTF

#### Network Migration (netops-aws-iac-restructure)
- Convert VPC module to CDKTF VpcConstruct
- Migrate subnet configurations with proper tagging
- Update route table and NAT Gateway configurations
- Add VPC endpoints for AWS services

#### EKS Migration (devops-aws-iac-development)
- Convert EKS cluster to CDKTF EksConstruct
- Migrate node group configurations
- Update IAM roles and policies
- Add missing add-ons (External Secrets, ALB Controller)

#### Key Changes Required:
1. **Module Structure**: Convert Terraform modules to Python classes
2. **State Management**: Consolidate multiple state files
3. **Secret Management**: Replace hardcoded values with AWS Secrets Manager
4. **Security**: Implement comprehensive security policies
5. **Monitoring**: Add observability components

## Risk Mitigation

### Deployment Risks
- **State Management**: Use remote S3 backend with DynamoDB locking
- **Resource Dependencies**: Proper dependency management in CDKTF
- **Rollback Strategy**: Infrastructure versioning and backup plans

### Security Risks
- **Secrets Exposure**: All secrets managed through AWS Secrets Manager
- **Network Isolation**: Private subnets and security groups
- **Access Control**: RBAC and IAM with least privilege

### Operational Risks
- **Monitoring**: Comprehensive logging and alerting
- **Backup Strategy**: Automated RDS backups and S3 versioning
- **Disaster Recovery**: Multi-AZ deployment with automated failover

## Success Criteria

### Functional Requirements
- [ ] All Supabase services deployed and accessible
- [ ] External PostgreSQL database connectivity
- [ ] S3 object storage integration
- [ ] Authentication and authorization working
- [ ] API endpoints responding correctly

### Non-Functional Requirements
- [ ] Auto-scaling configured and tested
- [ ] Security policies implemented
- [ ] Secrets properly managed
- [ ] Monitoring and logging operational
- [ ] Infrastructure deployed via code
- [ ] Comprehensive documentation

## Timeline Estimate

- **Day 1**: Infrastructure setup (VPC, EKS, RDS, S3)
- **Day 2**: Kubernetes configuration and Supabase deployment
- **Day 3**: Security hardening, testing, and documentation

## Next Steps

1. Review and approve this deployment plan
2. Set up development environment and AWS credentials
3. Begin Phase 1 implementation (Core Infrastructure)
4. Iterative development and testing
5. Production deployment and handover

## Cost Optimization

### Resource Sizing
- **EKS**: t3.medium nodes for development, m5.large for production
- **RDS**: db.t3.micro for development, db.r5.large for production
- **Storage**: gp3 EBS volumes, S3 standard storage class

### Cost Controls
- **Spot Instances**: Use for non-critical workloads
- **Auto-scaling**: Minimize idle resources
- **Resource Tagging**: Enable cost allocation and tracking