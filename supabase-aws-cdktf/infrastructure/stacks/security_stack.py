"""Security Stack - IAM Roles, Policies, and Security Groups for Supabase."""

import json
from constructs import Construct
from cdktf import TerraformStack, TerraformOutput
from cdktf_cdktf_provider_aws.provider import AwsProvider
from cdktf_cdktf_provider_aws.data_aws_caller_identity import DataAwsCallerIdentity
from cdktf_cdktf_provider_aws.data_aws_iam_policy_document import DataAwsIamPolicyDocument
from cdktf_cdktf_provider_aws.iam_role import IamRole
from cdktf_cdktf_provider_aws.iam_role_policy_attachment import IamRolePolicyAttachment
from cdktf_cdktf_provider_aws.iam_policy import IamPolicy
from cdktf_cdktf_provider_aws.security_group import SecurityGroup
from cdktf_cdktf_provider_aws.security_group_rule import SecurityGroupRule

from ..config.constants import RESOURCE_NAMING, SECURITY_SETTINGS


class SecurityStack(TerraformStack):
    """Security infrastructure stack for Supabase deployment.
    
    Creates:
    - IAM roles for EKS cluster and node groups
    - IAM roles for Kubernetes service accounts (IRSA)
    - Security groups for all components
    - IAM policies with least privilege access
    """
    
    def __init__(self, scope: Construct, id: str, config: dict, network_stack):
        super().__init__(scope, id)
        
        # Store configuration and dependencies
        self.config = config
        self.network_stack = network_stack
        self.common_tags = config["common_tags"]
        
        # AWS Provider
        AwsProvider(self, "aws", region=config["region"])
        
        # Get current AWS account info
        self.current = DataAwsCallerIdentity(self, "current")
        
        # Create security components
        self._create_eks_cluster_role()
        self._create_eks_nodegroup_role()
        self._create_external_secrets_role()
        self._create_alb_controller_role()
        self._create_cluster_autoscaler_role()
        self._create_security_groups()
        self._create_outputs()
    
    def _create_eks_cluster_role(self):
        """Create IAM role for EKS cluster service."""
        
        # Trust policy for EKS service
        assume_role_policy = DataAwsIamPolicyDocument(self, "eks_cluster_assume_role",
            statement=[{
                "effect": "Allow",
                "principals": [{
                    "type": "Service",
                    "identifiers": ["eks.amazonaws.com"]
                }],
                "actions": ["sts:AssumeRole"]
            }]
        )
        
        # EKS Cluster Role
        self.eks_cluster_role = IamRole(self, "eks_cluster_role",
            name=f"supabase-eks-cluster-role-{self.config['environment']}",
            assume_role_policy=assume_role_policy.json,
            tags={
                **self.common_tags,
                "Name": f"supabase-eks-cluster-role-{self.config['environment']}"
            }
        )
        
        # Attach AWS managed policy for EKS cluster
        IamRolePolicyAttachment(self, "eks_cluster_policy",
            role=self.eks_cluster_role.name,
            policy_arn="arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
        )
        
        # Custom policy for CloudWatch logging
        cloudwatch_policy = DataAwsIamPolicyDocument(self, "eks_cloudwatch_policy",
            statement=[{
                "effect": "Allow",
                "actions": [
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                    "logs:DescribeLogGroups",
                    "logs:DescribeLogStreams"
                ],
                "resources": ["*"]
            }]
        )
        
        IamPolicy(self, "eks_cloudwatch_iam_policy",
            name=f"supabase-eks-cloudwatch-policy-{self.config['environment']}",
            policy=cloudwatch_policy.json
        )
        
        IamRolePolicyAttachment(self, "eks_cloudwatch_policy_attachment",
            role=self.eks_cluster_role.name,
            policy_arn=f"arn:aws:iam::{self.current.account_id}:policy/supabase-eks-cloudwatch-policy-{self.config['environment']}"
        )
    
    def _create_eks_nodegroup_role(self):
        """Create IAM role for EKS node groups."""
        
        # Trust policy for EC2 service
        assume_role_policy = DataAwsIamPolicyDocument(self, "eks_nodegroup_assume_role",
            statement=[{
                "effect": "Allow",
                "principals": [{
                    "type": "Service",
                    "identifiers": ["ec2.amazonaws.com"]
                }],
                "actions": ["sts:AssumeRole"]
            }]
        )
        
        # EKS Node Group Role
        self.eks_nodegroup_role = IamRole(self, "eks_nodegroup_role",
            name=f"supabase-eks-nodegroup-role-{self.config['environment']}",
            assume_role_policy=assume_role_policy.json,
            tags={
                **self.common_tags,
                "Name": f"supabase-eks-nodegroup-role-{self.config['environment']}"
            }
        )
        
        # Attach AWS managed policies for node groups
        managed_policies = [
            "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
            "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy", 
            "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
            "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore",
            "arn:aws:iam::aws:policy/CloudWatchAgentServerPolicy"
        ]
        
        for i, policy_arn in enumerate(managed_policies):
            IamRolePolicyAttachment(self, f"nodegroup_policy_{i}",
                role=self.eks_nodegroup_role.name,
                policy_arn=policy_arn
            )
    
    def _create_external_secrets_role(self):
        """Create IAM role for External Secrets Operator."""
        
        # Will be updated with OIDC provider info in EKS stack
        self.external_secrets_role_name = f"supabase-external-secrets-role-{self.config['environment']}"
        
        # Policy for Secrets Manager access
        secrets_policy = DataAwsIamPolicyDocument(self, "external_secrets_policy",
            statement=[
                {
                    "effect": "Allow",
                    "actions": [
                        "secretsmanager:GetSecretValue",
                        "secretsmanager:DescribeSecret"
                    ],
                    "resources": [
                        f"arn:aws:secretsmanager:{self.config['region']}:{self.current.account_id}:secret:supabase-secrets-{self.config['environment']}*"
                    ]
                },
                {
                    "effect": "Allow",
                    "actions": [
                        "kms:Decrypt"
                    ],
                    "resources": ["*"],
                    "condition": [{
                        "test": "StringEquals",
                        "variable": "kms:ViaService",
                        "values": [f"secretsmanager.{self.config['region']}.amazonaws.com"]
                    }]
                }
            ]
        )
        
        self.external_secrets_policy = IamPolicy(self, "external_secrets_iam_policy",
            name=f"supabase-external-secrets-policy-{self.config['environment']}",
            policy=secrets_policy.json,
            tags=self.common_tags
        )
    
    def _create_alb_controller_role(self):
        """Create IAM role for AWS Load Balancer Controller."""
        
        self.alb_controller_role_name = f"supabase-alb-controller-role-{self.config['environment']}"
        
        # Policy for ALB Controller
        alb_policy = DataAwsIamPolicyDocument(self, "alb_controller_policy",
            statement=[
                {
                    "effect": "Allow",
                    "actions": [
                        "iam:CreateServiceLinkedRole",
                        "ec2:DescribeAccountAttributes",
                        "ec2:DescribeAddresses",
                        "ec2:DescribeAvailabilityZones",
                        "ec2:DescribeInternetGateways",
                        "ec2:DescribeVpcs",
                        "ec2:DescribeSubnets",
                        "ec2:DescribeSecurityGroups",
                        "ec2:DescribeInstances",
                        "ec2:DescribeNetworkInterfaces",
                        "ec2:DescribeTags",
                        "ec2:GetCoipPoolUsage",
                        "ec2:DescribeCoipPools",
                        "elasticloadbalancing:DescribeLoadBalancers",
                        "elasticloadbalancing:DescribeLoadBalancerAttributes",
                        "elasticloadbalancing:DescribeListeners",
                        "elasticloadbalancing:DescribeListenerCertificates",
                        "elasticloadbalancing:DescribeSSLPolicies",
                        "elasticloadbalancing:DescribeRules",
                        "elasticloadbalancing:DescribeTargetGroups",
                        "elasticloadbalancing:DescribeTargetGroupAttributes",
                        "elasticloadbalancing:DescribeTargetHealth",
                        "elasticloadbalancing:DescribeTags"
                    ],
                    "resources": ["*"]
                },
                {
                    "effect": "Allow",
                    "actions": [
                        "cognito-idp:DescribeUserPoolClient",
                        "acm:ListCertificates",
                        "acm:DescribeCertificate",
                        "iam:ListServerCertificates",
                        "iam:GetServerCertificate",
                        "waf-regional:GetWebACL",
                        "waf-regional:GetWebACLForResource",
                        "waf-regional:AssociateWebACL",
                        "waf-regional:DisassociateWebACL",
                        "wafv2:GetWebACL",
                        "wafv2:GetWebACLForResource",
                        "wafv2:AssociateWebACL",
                        "wafv2:DisassociateWebACL",
                        "shield:DescribeProtection",
                        "shield:GetSubscriptionState",
                        "shield:DescribeSubscription",
                        "shield:CreateProtection",
                        "shield:DeleteProtection"
                    ],
                    "resources": ["*"]
                },
                {
                    "effect": "Allow",
                    "actions": [
                        "ec2:CreateSecurityGroup",
                        "ec2:CreateTags"
                    ],
                    "resources": ["*"]
                },
                {
                    "effect": "Allow",
                    "actions": [
                        "elasticloadbalancing:CreateLoadBalancer",
                        "elasticloadbalancing:CreateTargetGroup"
                    ],
                    "resources": ["*"],
                    "condition": [{
                        "test": "Null",
                        "variable": "aws:RequestedRegion",
                        "values": ["false"]
                    }]
                }
            ]
        )
        
        self.alb_controller_policy = IamPolicy(self, "alb_controller_iam_policy",
            name=f"supabase-alb-controller-policy-{self.config['environment']}",
            policy=alb_policy.json,
            tags=self.common_tags
        )
    
    def _create_cluster_autoscaler_role(self):
        """Create IAM role for Cluster Autoscaler."""
        
        self.cluster_autoscaler_role_name = f"supabase-cluster-autoscaler-role-{self.config['environment']}"
        
        # Policy for Cluster Autoscaler
        autoscaler_policy = DataAwsIamPolicyDocument(self, "cluster_autoscaler_policy",
            statement=[{
                "effect": "Allow",
                "actions": [
                    "autoscaling:DescribeAutoScalingGroups",
                    "autoscaling:DescribeAutoScalingInstances", 
                    "autoscaling:DescribeLaunchConfigurations",
                    "autoscaling:DescribeTags",
                    "autoscaling:SetDesiredCapacity",
                    "autoscaling:TerminateInstanceInAutoScalingGroup",
                    "ec2:DescribeLaunchTemplateVersions"
                ],
                "resources": ["*"]
            }]
        )
        
        self.cluster_autoscaler_policy = IamPolicy(self, "cluster_autoscaler_iam_policy",
            name=f"supabase-cluster-autoscaler-policy-{self.config['environment']}",
            policy=autoscaler_policy.json,
            tags=self.common_tags
        )
    
    def _create_security_groups(self):
        """Create security groups for all components."""
        
        # EKS Cluster Additional Security Group
        self.eks_cluster_sg = SecurityGroup(self, "eks_cluster_sg",
            name=f"supabase-eks-cluster-sg-{self.config['environment']}",
            description="Additional security group for EKS cluster",
            vpc_id=self.network_stack.vpc.id,
            tags={
                **self.common_tags,
                "Name": f"supabase-eks-cluster-sg-{self.config['environment']}"
            }
        )
        
        # EKS Node Group Security Group
        self.eks_nodegroup_sg = SecurityGroup(self, "eks_nodegroup_sg",
            name=f"supabase-eks-nodegroup-sg-{self.config['environment']}",
            description="Security group for EKS worker nodes",
            vpc_id=self.network_stack.vpc.id,
            tags={
                **self.common_tags,
                "Name": f"supabase-eks-nodegroup-sg-{self.config['environment']}"
            }
        )
        
        # Allow all traffic between cluster and nodes
        SecurityGroupRule(self, "cluster_to_nodes",
            type="ingress",
            from_port=0,
            to_port=65535,
            protocol="-1",
            security_group_id=self.eks_nodegroup_sg.id,
            source_security_group_id=self.eks_cluster_sg.id
        )
        
        SecurityGroupRule(self, "nodes_to_cluster", 
            type="egress",
            from_port=0,
            to_port=65535,
            protocol="-1",
            security_group_id=self.eks_nodegroup_sg.id,
            source_security_group_id=self.eks_cluster_sg.id
        )
        
        # Allow nodes to communicate with each other
        SecurityGroupRule(self, "nodes_internal",
            type="ingress",
            from_port=0,
            to_port=65535,
            protocol="-1",
            security_group_id=self.eks_nodegroup_sg.id,
            source_security_group_id=self.eks_nodegroup_sg.id
        )
        
        # Allow HTTPS outbound for pulling images and packages
        SecurityGroupRule(self, "nodes_https_egress",
            type="egress", 
            from_port=443,
            to_port=443,
            protocol="tcp",
            security_group_id=self.eks_nodegroup_sg.id,
            cidr_blocks=["0.0.0.0/0"]
        )
        
        # Allow HTTP outbound for package downloads
        SecurityGroupRule(self, "nodes_http_egress",
            type="egress",
            from_port=80,
            to_port=80,
            protocol="tcp",
            security_group_id=self.eks_nodegroup_sg.id,
            cidr_blocks=["0.0.0.0/0"]
        )
        
        # RDS Security Group
        self.rds_sg = SecurityGroup(self, "rds_sg",
            name=f"supabase-rds-sg-{self.config['environment']}",
            description="Security group for RDS PostgreSQL",
            vpc_id=self.network_stack.vpc.id,
            tags={
                **self.common_tags,
                "Name": f"supabase-rds-sg-{self.config['environment']}"
            }
        )
        
        # Allow PostgreSQL access from EKS nodes only
        SecurityGroupRule(self, "rds_from_eks",
            type="ingress",
            from_port=5432,
            to_port=5432,
            protocol="tcp",
            security_group_id=self.rds_sg.id,
            source_security_group_id=self.eks_nodegroup_sg.id
        )
        
        # ALB Security Group
        self.alb_sg = SecurityGroup(self, "alb_sg",
            name=f"supabase-alb-sg-{self.config['environment']}",
            description="Security group for Application Load Balancer",
            vpc_id=self.network_stack.vpc.id,
            tags={
                **self.common_tags,
                "Name": f"supabase-alb-sg-{self.config['environment']}"
            }
        )
        
        # Allow HTTP and HTTPS from internet
        SecurityGroupRule(self, "alb_http_ingress",
            type="ingress",
            from_port=80,
            to_port=80,
            protocol="tcp",
            security_group_id=self.alb_sg.id,
            cidr_blocks=["0.0.0.0/0"]
        )
        
        SecurityGroupRule(self, "alb_https_ingress",
            type="ingress",
            from_port=443,
            to_port=443,
            protocol="tcp",
            security_group_id=self.alb_sg.id,
            cidr_blocks=["0.0.0.0/0"]
        )
        
        # Allow ALB to reach EKS services
        supabase_ports = [8000, 3000, 9999, 4000, 5000, 9000, 8080, 5001]
        for port in supabase_ports:
            SecurityGroupRule(self, f"alb_to_eks_{port}",
                type="ingress",
                from_port=port,
                to_port=port,
                protocol="tcp",
                security_group_id=self.eks_nodegroup_sg.id,
                source_security_group_id=self.alb_sg.id
            )
        
        # VPC Endpoints Security Group
        self.vpc_endpoints_sg = SecurityGroup(self, "vpc_endpoints_sg",
            name=f"supabase-vpc-endpoints-sg-{self.config['environment']}",
            description="Security group for VPC endpoints",
            vpc_id=self.network_stack.vpc.id,
            tags={
                **self.common_tags,
                "Name": f"supabase-vpc-endpoints-sg-{self.config['environment']}"
            }
        )
        
        # Allow HTTPS from private subnets to VPC endpoints
        SecurityGroupRule(self, "vpc_endpoints_https",
            type="ingress",
            from_port=443,
            to_port=443,
            protocol="tcp",
            security_group_id=self.vpc_endpoints_sg.id,
            source_security_group_id=self.eks_nodegroup_sg.id
        )
    
    def _create_outputs(self):
        """Create stack outputs for use by other stacks."""
        
        # IAM Role ARNs
        TerraformOutput(self, "eks_cluster_role_arn", value=self.eks_cluster_role.arn)
        TerraformOutput(self, "eks_nodegroup_role_arn", value=self.eks_nodegroup_role.arn)
        TerraformOutput(self, "external_secrets_role_name", value=self.external_secrets_role_name)
        TerraformOutput(self, "alb_controller_role_name", value=self.alb_controller_role_name)
        TerraformOutput(self, "cluster_autoscaler_role_name", value=self.cluster_autoscaler_role_name)
        
        # Security Group IDs
        TerraformOutput(self, "eks_cluster_sg_id", value=self.eks_cluster_sg.id)
        TerraformOutput(self, "eks_nodegroup_sg_id", value=self.eks_nodegroup_sg.id)
        TerraformOutput(self, "rds_sg_id", value=self.rds_sg.id)
        TerraformOutput(self, "alb_sg_id", value=self.alb_sg.id)
        TerraformOutput(self, "vpc_endpoints_sg_id", value=self.vpc_endpoints_sg.id)
        
        # Policy ARNs
        TerraformOutput(self, "external_secrets_policy_arn", value=self.external_secrets_policy.arn)
        TerraformOutput(self, "alb_controller_policy_arn", value=self.alb_controller_policy.arn)
        TerraformOutput(self, "cluster_autoscaler_policy_arn", value=self.cluster_autoscaler_policy.arn)