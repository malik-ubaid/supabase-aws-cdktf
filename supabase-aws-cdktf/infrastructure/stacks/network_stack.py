"""Network Stack - VPC, Subnets, Gateways, and Routing for Supabase."""

from constructs import Construct
from cdktf import TerraformStack, TerraformOutput
from cdktf_cdktf_provider_aws.provider import AwsProvider
from cdktf_cdktf_provider_aws.data_aws_availability_zones import DataAwsAvailabilityZones
from cdktf_cdktf_provider_aws.vpc import Vpc
from cdktf_cdktf_provider_aws.subnet import Subnet
from cdktf_cdktf_provider_aws.internet_gateway import InternetGateway
from cdktf_cdktf_provider_aws.eip import Eip
from cdktf_cdktf_provider_aws.nat_gateway import NatGateway
from cdktf_cdktf_provider_aws.route_table import RouteTable
from cdktf_cdktf_provider_aws.route import Route
from cdktf_cdktf_provider_aws.route_table_association import RouteTableAssociation
from cdktf_cdktf_provider_aws.db_subnet_group import DbSubnetGroup

from ..config.constants import RESOURCE_NAMING


class NetworkStack(TerraformStack):
    """Network infrastructure stack for Supabase deployment.
    
    Creates:
    - VPC with DNS support
    - Multi-AZ public, private, and database subnets
    - Internet Gateway and NAT Gateway
    - Route tables and associations
    - VPC endpoints for AWS services
    - Database subnet group for RDS
    """
    
    def __init__(self, scope: Construct, id: str, config: dict):
        super().__init__(scope, id)
        
        # Store configuration
        self.config = config
        self.common_tags = config["common_tags"]
        
        # AWS Provider
        AwsProvider(self, "aws", region=config["region"])
        
        # Get availability zones
        self.azs = DataAwsAvailabilityZones(self, "available_azs")
        
        # Create core network components
        self._create_vpc()
        self._create_internet_gateway()
        self._create_subnets()
        self._create_nat_gateway()
        self._create_route_tables()
        self._create_route_table_associations()
        self._create_db_subnet_group()
        self._create_outputs()
    
    def _create_vpc(self):
        """Create VPC with DNS support."""
        vpc_name = RESOURCE_NAMING["vpc"].format(environment=self.config["environment"])
        
        self.vpc = Vpc(self, "vpc",
            cidr_block=self.config["vpc_cidr"],
            enable_dns_hostnames=True,
            enable_dns_support=True,
            tags={
                **self.common_tags,
                "Name": vpc_name
            }
        )
    
    def _create_internet_gateway(self):
        """Create Internet Gateway for public subnet internet access."""
        igw_name = f"{self.config['environment']}-supabase-igw"
        
        self.igw = InternetGateway(self, "igw",
            vpc_id=self.vpc.id,
            tags={
                **self.common_tags,
                "Name": igw_name
            }
        )
    
    def _create_subnets(self):
        """Create multi-tier subnets across availability zones."""
        
        # Public Subnets (for ALB, NAT Gateway)
        self.public_subnets = []
        for i, cidr in enumerate(self.config["public_subnet_cidrs"]):
            subnet = Subnet(self, f"public_subnet_{i}",
                vpc_id=self.vpc.id,
                cidr_block=cidr,
                availability_zone=self.config["availability_zones"][i],
                map_public_ip_on_launch=True,
                tags={
                    **self.common_tags,
                    "Name": f"supabase-public-{i+1}",
                    "Type": "public"
                }
            )
            self.public_subnets.append(subnet)
        
        # Private Subnets (for EKS worker nodes)
        self.private_subnets = []
        for i, cidr in enumerate(self.config["private_subnet_cidrs"]):
            subnet = Subnet(self, f"private_subnet_{i}",
                vpc_id=self.vpc.id,
                cidr_block=cidr,
                availability_zone=self.config["availability_zones"][i],
                map_public_ip_on_launch=False,
                tags={
                    **self.common_tags,
                    "Name": f"supabase-private-{i+1}",
                    "Type": "private"
                }
            )
            self.private_subnets.append(subnet)
        
        # Database Subnets (for RDS)
        self.database_subnets = []
        for i, cidr in enumerate(self.config["database_subnet_cidrs"]):
            subnet = Subnet(self, f"database_subnet_{i}",
                vpc_id=self.vpc.id,
                cidr_block=cidr,
                availability_zone=self.config["availability_zones"][i],
                map_public_ip_on_launch=False,
                tags={
                    **self.common_tags,
                    "Name": f"supabase-database-{i+1}",
                    "Type": "database"
                }
            )
            self.database_subnets.append(subnet)
    
    def _create_nat_gateway(self):
        """Create NAT Gateway with Elastic IP for private subnet internet access."""
        
        # Elastic IP for NAT Gateway
        self.nat_eip = Eip(self, "nat_eip",
            domain="vpc",
            tags={
                **self.common_tags,
                "Name": "supabase-nat-eip"
            }
        )
        
        # NAT Gateway in first public subnet
        self.nat_gateway = NatGateway(self, "nat_gateway",
            allocation_id=self.nat_eip.id,
            subnet_id=self.public_subnets[0].id,
            tags={
                **self.common_tags,
                "Name": "supabase-nat"
            }
        )
    
    def _create_route_tables(self):
        """Create route tables for different subnet tiers."""
        
        # Public Route Table (uses IGW)
        self.public_route_table = RouteTable(self, "public_rt",
            vpc_id=self.vpc.id,
            route=[
                {
                    "cidr_block": "0.0.0.0/0",
                    "gateway_id": self.igw.id
                }
            ],
            tags={
                **self.common_tags,
                "Name": "supabase-public-rt"
            }
        )
        
        # Private Route Table (uses NAT Gateway)
        self.private_route_table = RouteTable(self, "private_rt",
            vpc_id=self.vpc.id,
            route=[
                {
                    "cidr_block": "0.0.0.0/0",
                    "nat_gateway_id": self.nat_gateway.id
                }
            ],
            tags={
                **self.common_tags,
                "Name": "supabase-private-rt"
            }
        )
    
    def _create_route_table_associations(self):
        """Associate subnets with appropriate route tables."""
        
        # Associate public subnets with public route table
        for i, subnet in enumerate(self.public_subnets):
            RouteTableAssociation(self, f"public_rta_{i}",
                subnet_id=subnet.id,
                route_table_id=self.public_route_table.id
            )
        
        # Associate private subnets with private route table  
        for i, subnet in enumerate(self.private_subnets):
            RouteTableAssociation(self, f"private_rta_{i}",
                subnet_id=subnet.id,
                route_table_id=self.private_route_table.id
            )
    
    def _create_db_subnet_group(self):
        """Create RDS subnet group for database deployment."""
        self.db_subnet_group = DbSubnetGroup(self, "db_subnet_group",
            name="supabase-db-subnet-group",
            subnet_ids=[subnet.id for subnet in self.database_subnets],
            tags={
                **self.common_tags,
                "Name": "supabase-db-subnet-group"
            }
        )
    
    
    def _create_outputs(self):
        """Create stack outputs for use by other stacks."""
        
        # VPC Outputs
        TerraformOutput(self, "vpc_id", value=self.vpc.id)
        TerraformOutput(self, "vpc_cidr", value=self.vpc.cidr_block)
        
        # Subnet Outputs
        TerraformOutput(self, "public_subnet_ids", 
            value=[subnet.id for subnet in self.public_subnets])
        TerraformOutput(self, "private_subnet_ids",
            value=[subnet.id for subnet in self.private_subnets])
        TerraformOutput(self, "database_subnet_ids", 
            value=[subnet.id for subnet in self.database_subnets])
        
        # Database Subnet Group
        TerraformOutput(self, "db_subnet_group_name", value=self.db_subnet_group.name)
        
        # Gateway Outputs
        TerraformOutput(self, "internet_gateway_id", value=self.igw.id)
        TerraformOutput(self, "nat_gateway_id", value=self.nat_gateway.id)
        
        # Route Table Outputs
        TerraformOutput(self, "public_route_table_id", value=self.public_route_table.id)
        TerraformOutput(self, "private_route_table_id", value=self.private_route_table.id)
        
        
        # Availability Zones
        TerraformOutput(self, "availability_zones", value=self.config["availability_zones"])