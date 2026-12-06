-- MySQL 初始化脚本（仅建库，表结构由应用启动时 SQLAlchemy 自动创建）
-- 数据种子由 backend/scripts/init_db.py 导入

CREATE DATABASE IF NOT EXISTS customer_service
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

-- 应用用户授权（root 建库后授予业务用户权限）
GRANT ALL PRIVILEGES ON customer_service.* TO 'cs_user'@'%';
FLUSH PRIVILEGES;
