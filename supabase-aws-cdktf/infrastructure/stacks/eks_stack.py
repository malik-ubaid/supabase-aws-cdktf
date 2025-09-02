"""EKS Stack - Kubernetes Cluster, Node Groups, and Add-ons for Supabase."""

import json
from constructs import Construct
from cdktf import TerraformStack, TerraformOutput
from cdktf_cdktf_provider_aws.provider import AwsProvider
from cdktf_cdktf_provider_aws.data_aws_caller_identity import DataAwsCallerIdentity
from cdktf_cdktf_provider_aws.data_aws_iam_policy_document import DataAwsIamPolicyDocument
from cdktf_cdktf_provider_tls.data_tls_certificate import DataTlsCertificate
from cdktf_cdktf_provider_tls.provider import TlsProvider
from cdktf_cdktf_provider_aws.eks_cluster import EksCluster
from cdktf_cdktf_provider_aws.eks_node_group import EksNodeGroup
from cdktf_cdktf_provider_aws.eks_addon import EksAddon
from cdktf_cdktf_provider_aws.launch_template import LaunchTemplate
from cdktf_cdktf_provider_aws.iam_openid_connect_provider import IamOpenidConnectProvider
from cdktf_cdktf_provider_aws.iam_role import IamRole
from cdktf_cdktf_provider_aws.iam_role_policy_attachment import IamRolePolicyAttachment
from cdktf_cdktf_provider_kubernetes.provider import KubernetesProvider
from cdktf_cdktf_provider_kubernetes.service_account import ServiceAccount
from cdktf_cdktf_provider_helm.provider import HelmProvider
from cdktf_cdktf_provider_helm.release import Release

from ..config.constants import RESOURCE_NAMING, EKS_ADDON_VERSIONS


class EksStack(TerraformStack):
    """EKS infrastructure stack for Supabase deployment.
    
    Creates:
    - EKS cluster with private endpoint access
    - Multi-AZ node groups with launch templates
    - Essential Kubernetes add-ons
    - OIDC provider for IRSA
    - Service accounts for AWS integrations
    - External Secrets Operator installation
    """
    
    def __init__(self, scope: Construct, id: str, config: dict, network_stack, security_stack):
        super().__init__(scope, id)
        
        # Store configuration and dependencies
        self.config = config
        self.network_stack = network_stack
        self.security_stack = security_stack
        self.common_tags = config["common_tags"]
        
        # Providers
        AwsProvider(self, "aws", region=config["region"])
        TlsProvider(self, "tls")
        
        # Get current AWS account info
        self.current = DataAwsCallerIdentity(self, "current")
        
        # Create EKS components
        self._create_eks_cluster()
        self._create_oidc_provider()
        self._create_launch_templates()
        self._create_node_groups()
        self._create_eks_addons()
        self._setup_irsa_roles()
        self._setup_kubernetes_provider()
        self._create_service_accounts()
        self._install_external_secrets()
        self._create_outputs()
    
    def _create_eks_cluster(self):
        """Create EKS cluster with security best practices."""
        
        cluster_name = RESOURCE_NAMING["eks_cluster"].format(
            environment=self.config["environment"]
        )
        
        self.eks_cluster = EksCluster(self, "eks_cluster",
            name=cluster_name,
            version=self.config["eks_version"],
            role_arn=self.security_stack.eks_cluster_role.arn,
            
            # VPC configuration
            vpc_config={
                "subnet_ids": [subnet.id for subnet in self.network_stack.private_subnets],
                "endpoint_private_access": True,
                "endpoint_public_access": True,
                "public_access_cidrs": ["0.0.0.0/0"],  # Restrict in production
                "security_group_ids": [self.security_stack.eks_cluster_sg.id]
            },
            
            # Logging configuration
            enabled_cluster_log_types=[
                "api", "audit", "authenticator", "controllerManager", "scheduler"
            ],
            
            # Encryption configuration
            encryption_config={
                "provider": {
                    "key_arn": f"arn:aws:kms:{self.config['region']}:{self.current.account_id}:alias/aws/eks"
                },
                "resources": ["secrets"]
            },
            
            tags={
                **self.common_tags,
                "Name": cluster_name
            }
        )
    
    def _create_oidc_provider(self):
        """Create OIDC provider for IAM Roles for Service Accounts (IRSA)."""
        
        # Get OIDC issuer certificate
        self.oidc_cert = DataTlsCertificate(self, "oidc_cert",
            url=self.eks_cluster.identity.get(0).oidc.get(0).issuer
        )
        
        # Create OIDC provider
        self.oidc_provider = IamOpenidConnectProvider(self, "oidc_provider",
            client_id_list=["sts.amazonaws.com"],
            thumbprint_list=[self.oidc_cert.certificates.get(0).sha1_fingerprint],
            url=self.eks_cluster.identity.get(0).oidc.get(0).issuer,
            tags={
                **self.common_tags,
                "Name": f"supabase-oidc-{self.config['environment']}"
            }
        )
    
    def _create_launch_templates(self):
        """Create launch templates for EKS node groups."""
        
        self.launch_templates = []
        
        for i, node_group in enumerate(self.config["node_groups"]):
            template = LaunchTemplate(self, f"lt_{node_group['name']}",
                name_prefix=f"{node_group['name']}-lt-",
                
                # Block device mapping
                block_device_mappings=[{
                    "device_name": "/dev/xvda",
                    "ebs": {
                        "volume_size": node_group["disk_size"],
                        "volume_type": "gp3",
                        "encrypted": "true",
                        "delete_on_termination": "true"
                    }
                }],
                
                # Metadata options (IMDSv2)
                metadata_options={
                    "http_endpoint": "enabled",
                    "http_tokens": "required",
                    "http_put_response_hop_limit": 1,
                    "instance_metadata_tags": "enabled"
                },
                
                # Network interface configuration
                network_interfaces=[{
                    "associate_public_ip_address": False,
                    "security_groups": [
                        self.security_stack.eks_nodegroup_sg.id
                    ],
                    "delete_on_termination": True
                }],
                
                # Instance tags
                tag_specifications=[{
                    "resource_type": "instance",
                    "tags": {
                        **self.common_tags,
                        "Name": f"{node_group['name']}-node",
                        "NodeGroup": node_group['name'],
                        "CapacityType": node_group['capacity_type']
                    }
                }],
                
                tags={
                    **self.common_tags,
                    "Name": f"{node_group['name']}-launch-template"
                }
            )
            
            self.launch_templates.append(template)
    
    def _create_node_groups(self):
        """Create EKS node groups with launch templates."""
        
        self.node_groups = []
        
        for i, node_group_config in enumerate(self.config["node_groups"]):
            node_group = EksNodeGroup(self, f"ng_{node_group_config['name']}",
                cluster_name=self.eks_cluster.name,
                node_group_name=node_group_config["name"],
                node_role_arn=self.security_stack.eks_nodegroup_role.arn,
                
                # Subnet configuration
                subnet_ids=[subnet.id for subnet in self.network_stack.private_subnets],
                
                # Scaling configuration
                scaling_config={
                    "desired_size": node_group_config["desired_size"],
                    "max_size": node_group_config["max_size"],
                    "min_size": node_group_config["min_size"]
                },
                
                # Update configuration
                update_config={
                    "max_unavailable_percentage": 25
                },
                
                # Instance configuration
                ami_type=node_group_config["ami_type"],
                capacity_type=node_group_config["capacity_type"],
                instance_types=node_group_config["instance_types"],
                
                # Launch template
                launch_template={
                    "id": self.launch_templates[i].id,
                    "version": "$Latest"
                },
                
                # Taints for spot instances
                taint=[] if node_group_config["capacity_type"] == "ON_DEMAND" else [{
                    "key": "spot-instance",
                    "value": "true", 
                    "effect": "NO_SCHEDULE"
                }],
                
                tags={
                    **self.common_tags,
                    "Name": node_group_config["name"],
                    "CapacityType": node_group_config["capacity_type"]
                }
            )
            
            self.node_groups.append(node_group)
    
    def _create_eks_addons(self):
        """Install essential EKS add-ons."""
        
        # VPC CNI Add-on
        self.vpc_cni_addon = EksAddon(self, "vpc_cni",
            cluster_name=self.eks_cluster.name,
            addon_name="vpc-cni",
            addon_version=EKS_ADDON_VERSIONS["vpc-cni"],
            resolve_conflicts_on_create="OVERWRITE",
            tags=self.common_tags
        )
        
        # EBS CSI Driver Add-on
        self.ebs_csi_addon = EksAddon(self, "ebs_csi",
            cluster_name=self.eks_cluster.name,
            addon_name="aws-ebs-csi-driver",
            addon_version=EKS_ADDON_VERSIONS["ebs-csi"],
            resolve_conflicts_on_create="OVERWRITE",
            tags=self.common_tags
        )
        
        # CoreDNS Add-on
        self.coredns_addon = EksAddon(self, "coredns",
            cluster_name=self.eks_cluster.name,
            addon_name="coredns",
            addon_version=EKS_ADDON_VERSIONS["coredns"],
            resolve_conflicts_on_create="OVERWRITE",
            tags=self.common_tags
        )
        
        # EFS CSI Driver Add-on (for shared storage)
        self.efs_csi_addon = EksAddon(self, "efs_csi",
            cluster_name=self.eks_cluster.name,
            addon_name="aws-efs-csi-driver",
            addon_version=EKS_ADDON_VERSIONS["efs-csi"],
            resolve_conflicts_on_create="OVERWRITE",
            tags=self.common_tags
        )
    
    def _setup_irsa_roles(self):
        """Set up IAM Roles for Service Accounts (IRSA)."""
        
        # Extract OIDC issuer URL components
        oidc_url = self.eks_cluster.identity.get(0).oidc.get(0).issuer
        oidc_url_stripped = oidc_url.replace("https://", "")
        oidc_arn = f"arn:aws:iam::{self.current.account_id}:oidc-provider/{oidc_url_stripped}"
        
        # External Secrets Operator Role
        external_secrets_assume_policy = DataAwsIamPolicyDocument(self, "external_secrets_assume_role",
            statement=[{
                "effect": "Allow",
                "principals": [{
                    "type": "Federated",
                    "identifiers": [oidc_arn]
                }],
                "actions": ["sts:AssumeRoleWithWebIdentity"],
                "condition": [{
                    "test": "StringEquals",
                    "variable": f"{oidc_url_stripped}:aud",
                    "values": ["sts.amazonaws.com"]
                }, {
                    "test": "StringEquals",
                    "variable": f"{oidc_url_stripped}:sub", 
                    "values": ["system:serviceaccount:external-secrets:external-secrets"]
                }]
            }]
        )
        
        self.external_secrets_role = IamRole(self, "external_secrets_role",
            name=self.security_stack.external_secrets_role_name,
            assume_role_policy=external_secrets_assume_policy.json,
            tags={
                **self.common_tags,
                "Name": self.security_stack.external_secrets_role_name
            }
        )
        
        IamRolePolicyAttachment(self, "external_secrets_policy_attach",
            role=self.external_secrets_role.name,
            policy_arn=self.security_stack.external_secrets_policy.arn
        )
        
        # ALB Controller Role
        alb_assume_policy = DataAwsIamPolicyDocument(self, "alb_controller_assume_role",
            statement=[{
                "effect": "Allow",
                "principals": [{
                    "type": "Federated",
                    "identifiers": [oidc_arn]
                }],
                "actions": ["sts:AssumeRoleWithWebIdentity"],
                "condition": [{
                    "test": "StringEquals",
                    "variable": f"{oidc_url_stripped}:aud",
                    "values": ["sts.amazonaws.com"]
                }, {
                    "test": "StringEquals", 
                    "variable": f"{oidc_url_stripped}:sub",
                    "values": ["system:serviceaccount:kube-system:aws-load-balancer-controller"]
                }]
            }]
        )
        
        self.alb_controller_role = IamRole(self, "alb_controller_role",
            name=self.security_stack.alb_controller_role_name,
            assume_role_policy=alb_assume_policy.json,
            tags={
                **self.common_tags,
                "Name": self.security_stack.alb_controller_role_name
            }
        )
        
        IamRolePolicyAttachment(self, "alb_controller_policy_attach",
            role=self.alb_controller_role.name,
            policy_arn=self.security_stack.alb_controller_policy.arn
        )
        
        # Cluster Autoscaler Role
        autoscaler_assume_policy = DataAwsIamPolicyDocument(self, "cluster_autoscaler_assume_role",
            statement=[{
                "effect": "Allow",
                "principals": [{
                    "type": "Federated",
                    "identifiers": [oidc_arn]
                }],
                "actions": ["sts:AssumeRoleWithWebIdentity"],
                "condition": [{
                    "test": "StringEquals",
                    "variable": f"{oidc_url_stripped}:aud",
                    "values": ["sts.amazonaws.com"]
                }, {
                    "test": "StringEquals",
                    "variable": f"{oidc_url_stripped}:sub",
                    "values": ["system:serviceaccount:kube-system:cluster-autoscaler"]
                }]
            }]
        )
        
        self.cluster_autoscaler_role = IamRole(self, "cluster_autoscaler_role",
            name=self.security_stack.cluster_autoscaler_role_name,
            assume_role_policy=autoscaler_assume_policy.json,
            tags={
                **self.common_tags,
                "Name": self.security_stack.cluster_autoscaler_role_name
            }
        )
        
        IamRolePolicyAttachment(self, "cluster_autoscaler_policy_attach",
            role=self.cluster_autoscaler_role.name,
            policy_arn=self.security_stack.cluster_autoscaler_policy.arn
        )
    
    def _setup_kubernetes_provider(self):
        """Setup Kubernetes and Helm providers for cluster management."""
        
        # Kubernetes Provider
        KubernetesProvider(self, "kubernetes",
            host=self.eks_cluster.endpoint,
            cluster_ca_certificate=self.eks_cluster.certificate_authority.get(0).data,
            exec=[{
                "apiVersion": "client.authentication.k8s.io/v1beta1",
                "command": "aws",
                "args": [
                    "eks", "get-token",
                    "--cluster-name", self.eks_cluster.name,
                    "--region", self.config["region"]
                ]
            }]
        )
        
        # Helm Provider
        HelmProvider(self, "helm",
            kubernetes={
                "host": self.eks_cluster.endpoint,
                "cluster_ca_certificate": self.eks_cluster.certificate_authority.get(0).data,
                "exec": {
                    "api_version": "client.authentication.k8s.io/v1beta1",
                    "command": "aws",
                    "args": [
                        "eks", "get-token",
                        "--cluster-name", self.eks_cluster.name,
                        "--region", self.config["region"]
                    ]
                }
            }
        )
    
    def _create_service_accounts(self):
        """Create Kubernetes service accounts with IRSA annotations."""
        
        # External Secrets service account
        self.external_secrets_sa = ServiceAccount(self, "external_secrets_sa",
            metadata={
                "name": "external-secrets",
                "namespace": "external-secrets",
                "annotations": {
                    "eks.amazonaws.com/role-arn": self.external_secrets_role.arn
                }
            }
        )
        
        # AWS Load Balancer Controller service account
        self.alb_controller_sa = ServiceAccount(self, "alb_controller_sa",
            metadata={
                "name": "aws-load-balancer-controller",
                "namespace": "kube-system",
                "annotations": {
                    "eks.amazonaws.com/role-arn": self.alb_controller_role.arn
                }
            }
        )
        
        # Cluster Autoscaler service account
        self.cluster_autoscaler_sa = ServiceAccount(self, "cluster_autoscaler_sa",
            metadata={
                "name": "cluster-autoscaler",
                "namespace": "kube-system", 
                "annotations": {
                    "eks.amazonaws.com/role-arn": self.cluster_autoscaler_role.arn
                }
            }
        )
    
    def _install_external_secrets(self):
        """Install External Secrets Operator via Helm."""
        
        self.external_secrets_release = Release(self, "external_secrets",
            name="external-secrets",
            namespace="external-secrets",
            create_namespace=True,
            
            repository="https://charts.external-secrets.io",
            chart="external-secrets",
            version="0.9.11",
            
            # Custom values
            values=[json.dumps({
                "serviceAccount": {
                    "create": False,
                    "name": "external-secrets"
                },
                "securityContext": {
                    "fsGroup": 65534
                },
                "resources": {
                    "limits": {
                        "cpu": "100m",
                        "memory": "128Mi"
                    },
                    "requests": {
                        "cpu": "50m",
                        "memory": "64Mi"
                    }
                }
            })],
            
            depends_on=[
                self.node_groups[0],  # Wait for at least one node group
                self.external_secrets_sa
            ]
        )
    
    def _create_outputs(self):
        """Create stack outputs for use by other phases."""
        
        # EKS Cluster Outputs
        TerraformOutput(self, "eks_cluster_name", value=self.eks_cluster.name)
        TerraformOutput(self, "eks_cluster_endpoint", value=self.eks_cluster.endpoint)
        TerraformOutput(self, "eks_cluster_version", value=self.eks_cluster.version)
        TerraformOutput(self, "eks_cluster_arn", value=self.eks_cluster.arn)
        TerraformOutput(self, "eks_cluster_security_group_id", value=self.eks_cluster.vpc_config.cluster_security_group_id)
        
        # OIDC Provider Outputs
        TerraformOutput(self, "oidc_provider_arn", value=self.oidc_provider.arn)
        TerraformOutput(self, "oidc_provider_url", value=self.oidc_provider.url)
        
        # Node Group Outputs
        TerraformOutput(self, "node_group_names", 
            value=[ng.node_group_name for ng in self.node_groups])
        TerraformOutput(self, "node_group_arns",
            value=[ng.arn for ng in self.node_groups])
        
        # Service Account Role ARNs
        TerraformOutput(self, "external_secrets_role_arn", value=self.external_secrets_role.arn)
        TerraformOutput(self, "alb_controller_role_arn", value=self.alb_controller_role.arn)
        TerraformOutput(self, "cluster_autoscaler_role_arn", value=self.cluster_autoscaler_role.arn)