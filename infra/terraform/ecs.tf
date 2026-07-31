# ── ECS Cluster ───────────────────────────────────────────────────

resource "aws_ecs_cluster" "main" {
  name = "atlas-shop"

  setting {
    name  = "containerInsights"
    value = "disabled" # saves cost
  }
}

# ── IAM roles ─────────────────────────────────────────────────────

resource "aws_iam_role" "ecs_task_execution" {
  name = "atlas-shop-ecs-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_task_execution" {
  role       = aws_iam_role.ecs_task_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Allow ECS to pull from ECR and write to CloudWatch
resource "aws_iam_role_policy" "ecs_task_execution_extra" {
  name = "atlas-shop-ecr-logs"
  role = aws_iam_role.ecs_task_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken", "ecr:BatchCheckLayerAvailability",
                    "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = "*"
      }
    ]
  })
}

# ── CloudWatch log groups ─────────────────────────────────────────

resource "aws_cloudwatch_log_group" "services" {
  for_each          = toset(local.services)
  name              = "/atlas-shop/${each.key}"
  retention_in_days = 7 # keep costs low
}

# ── Secrets Manager ───────────────────────────────────────────────

resource "aws_secretsmanager_secret" "db_password" {
  name                    = "atlas-shop/db-password"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "db_password" {
  secret_id     = aws_secretsmanager_secret.db_password.id
  secret_string = var.db_password
}

resource "aws_secretsmanager_secret" "jwt_secret" {
  name                    = "atlas-shop/jwt-secret"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "jwt_secret" {
  secret_id     = aws_secretsmanager_secret.jwt_secret.id
  secret_string = var.jwt_secret
}

resource "aws_secretsmanager_secret" "resend_api_key" {
  name                    = "atlas-shop/resend-api-key"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "resend_api_key" {
  secret_id     = aws_secretsmanager_secret.resend_api_key.id
  secret_string = var.resend_api_key
}

# ── Local values ──────────────────────────────────────────────────

locals {
  db_url    = "postgresql://atlas:${var.db_password}@${aws_db_instance.postgres.address}:5432/atlasshop"
  redis_url = "redis://${aws_elasticache_cluster.redis.cache_nodes[0].address}:6379"
  account_id = data.aws_caller_identity.current.account_id
  ecr_base   = "${local.account_id}.dkr.ecr.${var.aws_region}.amazonaws.com"
}

data "aws_caller_identity" "current" {}

# ── Task definitions ──────────────────────────────────────────────

resource "aws_ecs_task_definition" "user_service" {
  family                   = "atlas-shop-user-service"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "user-service"
    image     = "${local.ecr_base}/atlas-shop/user-service:latest"
    essential = true
    portMappings = [{ containerPort = 8001, protocol = "tcp" }]
    environment = [
      { name = "DATABASE_URL", value = local.db_url },
      { name = "JWT_SECRET",   value = var.jwt_secret },
      { name = "FRONTEND_URL", value = "http://${aws_lb.main.dns_name}" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/atlas-shop/user-service"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "product_service" {
  family                   = "atlas-shop-product-service"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "product-service"
    image     = "${local.ecr_base}/atlas-shop/product-service:latest"
    essential = true
    portMappings = [{ containerPort = 8002, protocol = "tcp" }]
    environment = [
      { name = "DATABASE_URL", value = local.db_url },
      { name = "JWT_SECRET",   value = var.jwt_secret },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/atlas-shop/product-service"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "order_service" {
  family                   = "atlas-shop-order-service"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "order-service"
    image     = "${local.ecr_base}/atlas-shop/order-service:latest"
    essential = true
    portMappings = [{ containerPort = 8003, protocol = "tcp" }]
    environment = [
      { name = "DATABASE_URL",          value = local.db_url },
      { name = "REDIS_URL",             value = local.redis_url },
      { name = "JWT_SECRET",            value = var.jwt_secret },
      { name = "PRODUCT_SERVICE_URL",   value = "http://${aws_lb.main.dns_name}/internal/products" },
      { name = "PAYMENT_SERVICE_URL",   value = "http://${aws_lb.main.dns_name}/internal/payments" },
      { name = "NOTIFICATION_SERVICE_URL", value = "http://${aws_lb.main.dns_name}/internal/notify" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/atlas-shop/order-service"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "payment_service" {
  family                   = "atlas-shop-payment-service"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "payment-service"
    image     = "${local.ecr_base}/atlas-shop/payment-service:latest"
    essential = true
    portMappings = [{ containerPort = 8004, protocol = "tcp" }]
    environment = [
      { name = "DATABASE_URL",              value = local.db_url },
      { name = "PAYMENT_SERVICE_FAIL_RATE", value = "0.0" },
      { name = "SERVICE_VERSION",           value = "v1.0.0" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/atlas-shop/payment-service"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "notification_service" {
  family                   = "atlas-shop-notification-service"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "notification-service"
    image     = "${local.ecr_base}/atlas-shop/notification-service:latest"
    essential = true
    portMappings = [{ containerPort = 8005, protocol = "tcp" }]
    environment = [
      { name = "RESEND_API_KEY", value = var.resend_api_key },
      { name = "FROM_EMAIL",     value = "Atlas Shop <onboarding@resend.dev>" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/atlas-shop/notification-service"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "recommendation_service" {
  family                   = "atlas-shop-recommendation-service"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "recommendation-service"
    image     = "${local.ecr_base}/atlas-shop/recommendation-service:latest"
    essential = true
    portMappings = [{ containerPort = 8006, protocol = "tcp" }]
    environment = [
      { name = "REDIS_URL", value = local.redis_url },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/atlas-shop/recommendation-service"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "api_gateway" {
  family                   = "atlas-shop-api-gateway"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "api-gateway"
    image     = "${local.ecr_base}/atlas-shop/api-gateway:latest"
    essential = true
    portMappings = [{ containerPort = 8000, protocol = "tcp" }]
    environment = [
      { name = "USER_SERVICE_URL",           value = "http://user-service.atlas-shop.local:8001" },
      { name = "PRODUCT_SERVICE_URL",        value = "http://product-service.atlas-shop.local:8002" },
      { name = "ORDER_SERVICE_URL",          value = "http://order-service.atlas-shop.local:8003" },
      { name = "PAYMENT_SERVICE_URL",        value = "http://payment-service.atlas-shop.local:8004" },
      { name = "NOTIFICATION_SERVICE_URL",   value = "http://notification-service.atlas-shop.local:8005" },
      { name = "RECOMMENDATION_SERVICE_URL", value = "http://recommendation-service.atlas-shop.local:8006" },
      { name = "REDIS_URL",                  value = local.redis_url },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/atlas-shop/api-gateway"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

# ── ECS Services ──────────────────────────────────────────────────

resource "aws_ecs_service" "user_service" {
  name            = "user-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.user_service.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_a.id, aws_subnet.public_b.id]
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.user_service.arn
    container_name   = "user-service"
    container_port   = 8001
  }

  depends_on = [aws_lb_listener.main]
}

resource "aws_ecs_service" "product_service" {
  name            = "product-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.product_service.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_a.id, aws_subnet.public_b.id]
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.product_service.arn
    container_name   = "product-service"
    container_port   = 8002
  }

  depends_on = [aws_lb_listener.main]
}

resource "aws_ecs_service" "order_service" {
  name            = "order-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.order_service.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_a.id, aws_subnet.public_b.id]
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.order_service.arn
    container_name   = "order-service"
    container_port   = 8003
  }

  depends_on = [aws_lb_listener.main]
}

resource "aws_ecs_service" "payment_service" {
  name            = "payment-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.payment_service.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_a.id, aws_subnet.public_b.id]
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.payment_service.arn
    container_name   = "payment-service"
    container_port   = 8004
  }

  depends_on = [aws_lb_listener.main]
}

resource "aws_ecs_service" "notification_service" {
  name            = "notification-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.notification_service.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_a.id, aws_subnet.public_b.id]
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.notification_service.arn
    container_name   = "notification-service"
    container_port   = 8005
  }

  depends_on = [aws_lb_listener.main]
}

resource "aws_ecs_service" "recommendation_service" {
  name            = "recommendation-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.recommendation_service.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_a.id, aws_subnet.public_b.id]
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.recommendation_service.arn
    container_name   = "recommendation-service"
    container_port   = 8006
  }

  depends_on = [aws_lb_listener.main]
}

resource "aws_ecs_service" "api_gateway" {
  name            = "api-gateway"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.api_gateway.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_a.id, aws_subnet.public_b.id]
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.api_gateway.arn
    container_name   = "api-gateway"
    container_port   = 8000
  }

  depends_on = [aws_lb_listener.main]
}
