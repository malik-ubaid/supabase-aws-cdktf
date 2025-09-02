# Phase 1 Testing and Validation Guide

## Testing Overview
This document provides comprehensive testing procedures for Phase 1 infrastructure deployment, including manual verification steps, automated testing scripts, and troubleshooting procedures.

## Pre-Deployment Testing

### 1. Environment Validation
```bash
# Verify all prerequisites are installed
./scripts/setup-prerequisites.sh

# Source environment variables
source .env.local

# Verify environment configuration
python3 -c "
from infrastructure.config.environments import get_environment_config
config = get_environment_config('development')
print('✅ Environment config loaded successfully')
print(f'Region: {config[\"region\"]}')
print(f'VPC CIDR: {config[\"vpc_cidr\"]}')
"
```

### 2. CDKTF Syntax Validation
```bash
# Validate Python syntax
find infrastructure/ -name "*.py" -exec python3 -m py_compile {} \;
echo "✅ Python syntax validation passed"

# Synthesize without deployment
cdktf synth
echo "✅ CDKTF synthesis successful"

# Check generated Terraform
ls -la cdktf.out/stacks/*/
echo "✅ Terraform files generated"
```

### 3. AWS Permissions Testing
```bash
# Test required AWS permissions
aws sts get-caller-identity
aws iam list-attached-role-policies --role-name $(aws sts get-caller-identity --query 'Arn' --output text | cut -d'/' -f2) || echo "Using root credentials"

# Test specific service access
aws ec2 describe-regions --region eu-west-1
aws eks list-clusters --region eu-west-1
aws rds describe-db-engine-versions --engine postgres --region us-east-1 | head -5
aws s3 ls
aws secretsmanager list-secrets --region us-east-1 | head -5

echo "✅ AWS service access verified"
```

## Deployment Testing

### 4. Phased Deployment Testing
```bash
# Deploy and test each stack individually

# Phase 1a: Network Stack
echo "🌐 Testing Network Stack deployment..."
cdktf deploy NetworkStack --auto-approve

# Verify VPC creation
VPC_ID=$(cdktf output NetworkStack --json | jq -r '.vpc_id.value')
aws ec2 describe-vpcs --vpc-ids $VPC_ID
echo "✅ Network Stack deployed and verified"

# Phase 1b: Security Stack  
echo "🔐 Testing Security Stack deployment..."
cdktf deploy SecurityStack --auto-approve

# Verify IAM roles
aws iam get-role --role-name supabase-eks-cluster-role-development
echo "✅ Security Stack deployed and verified"

# Phase 1c: Data Stack
echo "💾 Testing Data Stack deployment..."
cdktf deploy DataStack --auto-approve

# Verify RDS and S3
aws rds describe-db-instances --db-instance-identifier supabase-postgres-development
aws s3 ls | grep supabase-storage-development
echo "✅ Data Stack deployed and verified"

# Phase 1d: EKS Stack
echo "☸️  Testing EKS Stack deployment..."
cdktf deploy EksStack --auto-approve

# Verify EKS cluster
aws eks describe-cluster --name supabase-eks-cluster-development
echo "✅ EKS Stack deployed and verified"
```

### 5. Comprehensive Infrastructure Testing
```bash
# Run full validation script
./scripts/validate-infrastructure.sh

# Expected output:
# ✅ All validations passed! Infrastructure is ready for Phase 2.
```

## Post-Deployment Testing

### 6. Kubernetes Cluster Testing
```bash
# Update kubeconfig
aws eks update-kubeconfig --region us-east-1 --name supabase-eks-cluster-development

# Test cluster connectivity
kubectl cluster-info
kubectl get nodes -o wide
kubectl get pods --all-namespaces

# Test node functionality
kubectl run test-pod --image=busybox --rm -it --restart=Never -- /bin/sh
# Inside pod: nslookup kubernetes.default.svc.cluster.local
# Should resolve successfully
```

### 7. Network Connectivity Testing
```bash
# Test internet connectivity from nodes
kubectl run connectivity-test --image=busybox --rm -it --restart=Never -- /bin/sh
# Inside pod run:
# nslookup google.com
# wget -O- https://httpbin.org/ip

# Test RDS connectivity
kubectl run postgres-test --image=postgres:15 --rm -it --restart=Never -- /bin/bash
# Inside pod run:
# export PGPASSWORD='password-from-secrets'
# psql -h RDS_ENDPOINT -U postgres -d postgres -c 'SELECT version();'
```

### 8. AWS Services Integration Testing
```bash
# Test S3 access from EKS
kubectl run aws-cli-test --image=amazon/aws-cli --rm -it --restart=Never -- /bin/bash
# Inside pod run:
# aws s3 ls s3://BUCKET_NAME/
# echo "test" | aws s3 cp - s3://BUCKET_NAME/test.txt

# Test Secrets Manager access
kubectl run secrets-test --image=amazon/aws-cli --rm -it --restart=Never -- /bin/bash
# Inside pod run:
# aws secretsmanager get-secret-value --secret-id supabase-secrets-development --region us-east-1
```

### 9. External Secrets Operator Testing
```bash
# Verify External Secrets Operator installation
kubectl get pods -n external-secrets
kubectl get crd | grep external-secrets

# Test secret synchronization (once configured in Phase 2)
# This will be expanded in Phase 2 documentation
```

## Performance Testing

### 10. Resource Performance Validation
```bash
# Check cluster resource usage
kubectl top nodes
kubectl describe nodes

# Check pod resource allocation
kubectl describe pods -n external-secrets

# Monitor cluster autoscaler logs
kubectl logs -n kube-system deployment/cluster-autoscaler

# Test node scaling (create resource pressure)
kubectl run stress-test --image=progrium/stress --rm -it --restart=Never -- --cpu 2 --timeout 300s
# Monitor if cluster autoscaler provisions new nodes
```

### 11. Network Performance Testing
```bash
# Test inter-pod network performance
kubectl run network-test-1 --image=networkstatic/iperf3 --rm -it --restart=Never -- -s
# In another terminal:
kubectl run network-test-2 --image=networkstatic/iperf3 --rm -it --restart=Never -- -c NETWORK_TEST_1_IP

# Test external network performance
kubectl run external-network-test --image=busybox --rm -it --restart=Never -- /bin/sh
# Inside pod: wget -O /dev/null -T 10 http://httpbin.org/delay/1
```

## Security Testing

### 12. Security Validation Testing
```bash
# Test pod security context
kubectl run security-test --image=busybox --rm -it --restart=Never --overrides='
{
  "spec": {
    "securityContext": {
      "runAsNonRoot": true,
      "runAsUser": 1000,
      "fsGroup": 2000
    }
  }
}' -- id

# Test network policies (if implemented)
kubectl get networkpolicies --all-namespaces

# Test RBAC
kubectl auth can-i '*' '*' --as=system:serviceaccount:default:default
# Should return "no"

kubectl auth can-i get pods --as=system:serviceaccount:external-secrets:external-secrets
# Should return "yes" for external-secrets namespace
```

### 13. Secrets Security Testing
```bash
# Verify secrets are not exposed in pod environment
kubectl run env-test --image=busybox --rm -it --restart=Never -- env | grep -i password || echo "✅ No passwords in environment"

# Test IRSA functionality
kubectl run irsa-test --image=amazon/aws-cli --rm -it --restart=Never --serviceaccount=external-secrets --namespace=external-secrets -- sts get-caller-identity
# Should show assumed role ARN
```

## Load Testing

### 14. Infrastructure Load Testing
```bash
# Create multiple test workloads
for i in {1..10}; do
    kubectl run load-test-$i --image=busybox --requests="cpu=100m,memory=128Mi" --limits="cpu=200m,memory=256Mi" -- sleep 3600
done

# Monitor cluster behavior
kubectl get nodes
kubectl top nodes
kubectl get hpa --all-namespaces

# Cleanup test workloads
kubectl delete pods -l run=load-test
```

## Error Scenarios Testing

### 15. Failure Recovery Testing
```bash
# Test node failure recovery
# Terminate one EC2 instance manually in AWS Console
# Monitor cluster autoscaler response
kubectl get nodes --watch

# Test pod eviction and rescheduling
kubectl drain NODE_NAME --ignore-daemonsets --delete-emptydir-data
kubectl uncordon NODE_NAME

# Test add-on recovery
kubectl delete pod -n kube-system -l app=aws-node
# Should automatically recreate
```

### 16. Backup and Recovery Testing
```bash
# Test RDS backup functionality
aws rds describe-db-snapshots --db-instance-identifier supabase-postgres-development

# Test S3 versioning
echo "test-version-1" | aws s3 cp - s3://BUCKET_NAME/version-test.txt
echo "test-version-2" | aws s3 cp - s3://BUCKET_NAME/version-test.txt
aws s3api list-object-versions --bucket BUCKET_NAME --prefix version-test.txt

# Test secrets backup
aws secretsmanager get-secret-value --secret-id supabase-secrets-development --version-stage AWSCURRENT
```

## Monitoring and Observability Testing

### 17. CloudWatch Integration Testing
```bash
# Check EKS cluster logs
aws logs describe-log-groups --log-group-name-prefix "/aws/eks/supabase-eks-cluster-development"

# Check RDS logs
aws rds describe-db-log-files --db-instance-identifier supabase-postgres-development

# Test CloudWatch metrics
aws cloudwatch get-metric-statistics \
    --namespace AWS/EKS \
    --metric-name cluster_failed_request_count \
    --dimensions Name=ClusterName,Value=supabase-eks-cluster-development \
    --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%S) \
    --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
    --period 300 \
    --statistics Sum
```

## Cost Validation Testing

### 18. Cost Monitoring Setup
```bash
# Check current AWS costs
aws ce get-cost-and-usage \
    --time-period Start=$(date -d '1 day ago' +%Y-%m-%d),End=$(date +%Y-%m-%d) \
    --granularity DAILY \
    --metrics BlendedCost \
    --group-by Type=DIMENSION,Key=SERVICE

# Verify resource tagging for cost allocation
aws resourcegroupstaggingapi get-resources \
    --tag-filters Key=Project,Values=supabase Key=Environment,Values=development
```

## Automated Testing Suite

### 19. Complete Test Suite Execution
```bash
# Create comprehensive test script
cat > scripts/run-all-tests.sh << 'EOF'
#!/bin/bash
set -e

echo "🧪 Running Complete Phase 1 Test Suite"
echo "======================================"

# 1. Pre-deployment tests
echo "1️⃣ Running pre-deployment tests..."
./scripts/setup-prerequisites.sh

# 2. Deployment tests
echo "2️⃣ Running deployment tests..."
./scripts/deploy-infrastructure.sh

# 3. Post-deployment validation
echo "3️⃣ Running post-deployment validation..."
./scripts/validate-infrastructure.sh

# 4. Functionality tests
echo "4️⃣ Running functionality tests..."
# Add specific test commands here

echo "✅ All Phase 1 tests completed successfully!"
EOF

chmod +x scripts/run-all-tests.sh
```

## Test Results Documentation

### 20. Test Results Template
```bash
# Create test results template
cat > TEST_RESULTS_PHASE_1.md << 'EOF'
# Phase 1 Test Results

## Test Execution Summary
- **Date**: $(date)
- **Environment**: development
- **Region**: us-east-1
- **Tester**: [Your Name]

## Infrastructure Components Status

### Network Stack
- [ ] VPC Created
- [ ] Public Subnets (2 AZs)
- [ ] Private Subnets (2 AZs) 
- [ ] Database Subnets (2 AZs)
- [ ] Internet Gateway
- [ ] NAT Gateway
- [ ] Route Tables Configured

### Security Stack
- [ ] EKS Cluster IAM Role
- [ ] EKS Node Group IAM Role
- [ ] External Secrets IAM Role
- [ ] Security Groups Created
- [ ] OIDC Provider

### Data Stack
- [ ] RDS PostgreSQL Instance
- [ ] S3 Storage Bucket
- [ ] Secrets Manager Secret
- [ ] Database Parameter Group

### EKS Stack
- [ ] EKS Cluster Active
- [ ] Node Groups Active
- [ ] EKS Add-ons Installed
- [ ] Service Accounts Created
- [ ] External Secrets Operator

## Performance Metrics
- Deployment Time: ___ minutes
- Cluster Ready Time: ___ minutes
- Node Ready Time: ___ minutes

## Security Validation
- [ ] No hardcoded secrets
- [ ] All traffic through private subnets
- [ ] IRSA configured correctly
- [ ] Security groups restrictive

## Issues Encountered
[Document any issues and resolutions]

## Sign-off
- [ ] All tests passed
- [ ] Ready for Phase 2
- [ ] Documentation complete

Tester Signature: ________________
Date: ________________
EOF
```

## Troubleshooting Common Issues

### Issue 1: CDKTF Synthesis Failures
**Symptoms**: `cdktf synth` fails with Python import errors
**Solution**:
```bash
# Check Python path
python3 -c "import sys; print('\n'.join(sys.path))"

# Reinstall dependencies
pip install --force-reinstall -r requirements.txt

# Clear synthesis cache
rm -rf cdktf.out .gen
cdktf get
```

### Issue 2: AWS Permission Denied
**Symptoms**: AWS API calls fail with access denied
**Solution**:
```bash
# Check current identity
aws sts get-caller-identity

# Verify region configuration
aws configure get region

# Test specific permissions
aws iam simulate-principal-policy \
    --policy-source-arn $(aws sts get-caller-identity --query Arn --output text) \
    --action-names ec2:CreateVpc eks:CreateCluster rds:CreateDBInstance
```

### Issue 3: EKS Cluster Creation Timeout
**Symptoms**: EKS cluster stuck in CREATING state
**Solution**:
```bash
# Check CloudFormation events
aws cloudformation describe-stack-events --stack-name EksStack

# Check VPC configuration
aws ec2 describe-subnets --subnet-ids $(cdktf output NetworkStack --json | jq -r '.private_subnet_ids.value[]')

# Verify security groups
aws ec2 describe-security-groups --group-ids $(cdktf output SecurityStack --json | jq -r '.eks_cluster_sg_id.value')
```

### Issue 4: Node Groups Not Joining Cluster
**Symptoms**: Node groups in CREATE_FAILED state
**Solution**:
```bash
# Check node group events
aws eks describe-nodegroup --cluster-name $(cdktf output EksStack --json | jq -r '.eks_cluster_name.value') --nodegroup-name supabase-general

# Check launch template configuration
aws ec2 describe-launch-templates

# Verify IAM roles
aws iam get-role --role-name supabase-eks-nodegroup-role-development
```

### Issue 5: RDS Connection Issues
**Symptoms**: Cannot connect to RDS from EKS
**Solution**:
```bash
# Check RDS status
aws rds describe-db-instances --db-instance-identifier supabase-postgres-development

# Verify security group rules
aws ec2 describe-security-groups --group-ids $(cdktf output SecurityStack --json | jq -r '.rds_sg_id.value')

# Test connectivity from EKS
kubectl run postgres-test --image=postgres:15 --rm -it --restart=Never -- bash
# Inside pod: nc -zv RDS_ENDPOINT 5432
```

## Performance Benchmarks

### Expected Deployment Times
- **Network Stack**: 3-5 minutes
- **Security Stack**: 2-3 minutes  
- **Data Stack**: 10-15 minutes (RDS creation)
- **EKS Stack**: 15-20 minutes (cluster + node groups)
- **Total Phase 1**: 30-45 minutes

### Resource Readiness Indicators
```bash
# VPC Ready: VPC State = available
aws ec2 describe-vpcs --vpc-ids $VPC_ID --query 'Vpcs[0].State'

# RDS Ready: DBInstanceStatus = available  
aws rds describe-db-instances --db-instance-identifier supabase-postgres-development --query 'DBInstances[0].DBInstanceStatus'

# EKS Ready: ClusterStatus = ACTIVE
aws eks describe-cluster --name supabase-eks-cluster-development --query 'cluster.status'

# Nodes Ready: All nodes in Ready state
kubectl get nodes --no-headers | awk '{print $2}' | sort -u
```

## Security Testing Checklist

### Network Security
- [ ] All compute resources in private subnets
- [ ] No direct internet access to databases
- [ ] Security groups follow least privilege
- [ ] NACLs configured appropriately
- [ ] VPC Flow Logs enabled (optional)

### Identity Security  
- [ ] IAM roles use least privilege policies
- [ ] No hardcoded credentials anywhere
- [ ] IRSA configured for service accounts
- [ ] AssumeRole policies properly scoped

### Data Security
- [ ] RDS encryption at rest enabled
- [ ] S3 bucket public access blocked
- [ ] Secrets Manager encryption enabled
- [ ] No sensitive data in logs

## Compliance Testing

### AWS Well-Architected Framework
- [ ] **Security**: Encryption, access controls, monitoring
- [ ] **Reliability**: Multi-AZ, auto-scaling, backup
- [ ] **Performance**: Right-sizing, monitoring
- [ ] **Cost Optimization**: Spot instances, auto-scaling
- [ ] **Operational Excellence**: IaC, monitoring, automation

### Best Practices Validation
- [ ] Resource tagging consistent
- [ ] Naming conventions followed
- [ ] Documentation complete
- [ ] Backup strategies implemented
- [ ] Monitoring configured

## Phase 1 Sign-off Criteria

### Functional Requirements ✅
- [ ] All infrastructure deployed successfully
- [ ] No deployment errors or warnings
- [ ] All AWS resources in expected state
- [ ] Kubernetes cluster accessible
- [ ] External Secrets Operator installed

### Non-Functional Requirements ✅
- [ ] Deployment time within expected range
- [ ] Security validations passed
- [ ] Cost estimates within budget
- [ ] Performance benchmarks met
- [ ] Documentation complete

### Ready for Phase 2 ✅
- [ ] EKS cluster fully operational
- [ ] External Secrets framework ready
- [ ] S3 and RDS integration points established
- [ ] IAM roles configured for service accounts
- [ ] Network routing properly configured

## Final Validation Command
```bash
# Run complete validation
./scripts/validate-infrastructure.sh && echo "🎉 Phase 1 PASSED - Ready for Phase 2!"
```

---

**Phase 1 Testing Complete** ✅  
**Total Test Duration**: ~2-3 hours including deployment  
**Next**: Phase 2 - Kubernetes Configuration and Supabase Deployment