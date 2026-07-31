# ── Application Load Balancer ─────────────────────────────────────

resource "aws_lb" "main" {
  name               = "atlas-shop"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb.id]
  subnets            = [aws_subnet.public_a.id, aws_subnet.public_b.id]
}

# ── Target groups ─────────────────────────────────────────────────

resource "aws_lb_target_group" "api_gateway" {
  name        = "atlas-api-gateway"
  port        = 8000
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"

  health_check {
    path                = "/health"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    interval            = 30
  }
}

resource "aws_lb_target_group" "user_service" {
  name        = "atlas-user-service"
  port        = 8001
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check { path = "/health" }
}

resource "aws_lb_target_group" "product_service" {
  name        = "atlas-product-service"
  port        = 8002
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check { path = "/health" }
}

resource "aws_lb_target_group" "order_service" {
  name        = "atlas-order-service"
  port        = 8003
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check { path = "/health" }
}

resource "aws_lb_target_group" "payment_service" {
  name        = "atlas-payment-service"
  port        = 8004
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check { path = "/health" }
}

resource "aws_lb_target_group" "notification_service" {
  name        = "atlas-notification-svc"
  port        = 8005
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check { path = "/health" }
}

resource "aws_lb_target_group" "recommendation_service" {
  name        = "atlas-recommendation-svc"
  port        = 8006
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "ip"
  health_check { path = "/health" }
}

# ── Listener with path-based routing ─────────────────────────────

resource "aws_lb_listener" "main" {
  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"

  # Default: api-gateway handles everything
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.api_gateway.arn
  }
}

# Internal service routing rules
resource "aws_lb_listener_rule" "users" {
  listener_arn = aws_lb_listener.main.arn
  priority     = 10
  action { type = "forward"; target_group_arn = aws_lb_target_group.user_service.arn }
  condition { path_pattern { values = ["/users/*", "/auth/*"] } }
}

resource "aws_lb_listener_rule" "products" {
  listener_arn = aws_lb_listener.main.arn
  priority     = 20
  action { type = "forward"; target_group_arn = aws_lb_target_group.product_service.arn }
  condition { path_pattern { values = ["/products/*", "/admin/products*"] } }
}

resource "aws_lb_listener_rule" "orders" {
  listener_arn = aws_lb_listener.main.arn
  priority     = 30
  action { type = "forward"; target_group_arn = aws_lb_target_group.order_service.arn }
  condition { path_pattern { values = ["/orders/*", "/cart/*", "/admin/orders*"] } }
}

resource "aws_lb_listener_rule" "payments" {
  listener_arn = aws_lb_listener.main.arn
  priority     = 40
  action { type = "forward"; target_group_arn = aws_lb_target_group.payment_service.arn }
  condition { path_pattern { values = ["/payments/*"] } }
}

resource "aws_lb_listener_rule" "notifications" {
  listener_arn = aws_lb_listener.main.arn
  priority     = 50
  action { type = "forward"; target_group_arn = aws_lb_target_group.notification_service.arn }
  condition { path_pattern { values = ["/notify/*"] } }
}

resource "aws_lb_listener_rule" "recommendations" {
  listener_arn = aws_lb_listener.main.arn
  priority     = 60
  action { type = "forward"; target_group_arn = aws_lb_target_group.recommendation_service.arn }
  condition { path_pattern { values = ["/recommendations/*"] } }
}
