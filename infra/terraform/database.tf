# ── RDS PostgreSQL (free tier: db.t3.micro, 20GB) ────────────────

resource "aws_db_subnet_group" "main" {
  name       = "atlas-shop"
  subnet_ids = [aws_subnet.public_a.id, aws_subnet.public_b.id]
}

resource "aws_db_instance" "postgres" {
  identifier        = "atlas-shop-db"
  engine            = "postgres"
  engine_version    = "16"
  instance_class    = "db.t3.micro"
  allocated_storage = 20
  storage_type      = "gp2"

  db_name  = "atlasshop"
  username = "atlas"
  password = var.db_password

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]

  # Cost saving — no multi-AZ, no automated backups for dev
  multi_az               = false
  backup_retention_period = 1
  skip_final_snapshot    = true
  publicly_accessible    = false

  # Free tier — no encryption overhead
  storage_encrypted = false
}

# ── ElastiCache Redis (free tier: cache.t3.micro) ─────────────────

resource "aws_elasticache_subnet_group" "main" {
  name       = "atlas-shop"
  subnet_ids = [aws_subnet.public_a.id, aws_subnet.public_b.id]
}

resource "aws_elasticache_cluster" "redis" {
  cluster_id           = "atlas-shop-redis"
  engine               = "redis"
  node_type            = "cache.t3.micro"
  num_cache_nodes      = 1
  parameter_group_name = "default.redis7"
  engine_version       = "7.0"
  port                 = 6379

  subnet_group_name  = aws_elasticache_subnet_group.main.name
  security_group_ids = [aws_security_group.redis.id]
}
