CREATE DATABASE IF NOT EXISTS knowledge_base_ai
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'kb_user'@'localhost' IDENTIFIED BY 'kb_password';
CREATE USER IF NOT EXISTS 'kb_user'@'%' IDENTIFIED BY 'kb_password';

GRANT ALL PRIVILEGES ON knowledge_base_ai.* TO 'kb_user'@'localhost';
GRANT ALL PRIVILEGES ON knowledge_base_ai.* TO 'kb_user'@'%';

FLUSH PRIVILEGES;

