-- ============================================================
-- 示例 SQL 查询集（用于演示和测试）
-- 涵盖常见的性能问题模式
-- ============================================================

-- 1. 全表扫描（缺少索引）
-- 问题：orders 表 50 万行，status 列无索引，date 过滤不走索引
SELECT * FROM orders o
JOIN users u ON o.user_id = u.id
WHERE o.status = 'pending'
  AND o.create_time > '2024-01-01'
ORDER BY o.total_amount DESC
LIMIT 50;

-- 2. 大偏移量分页
-- 问题：OFFSET 50000，数据库需扫描并丢弃前 5 万行
SELECT id, username, email, create_time
FROM users
WHERE status = 'active'
ORDER BY create_time DESC
LIMIT 20 OFFSET 50000;

-- 3. 关联子查询（每行执行一次）
-- 问题：SELECT 列表中的子查询引用了外层 u.id
SELECT u.id, u.username,
  (SELECT COUNT(*) FROM orders o WHERE o.user_id = u.id AND o.status = 'completed') as order_count
FROM users u
WHERE u.create_time > '2024-01-01';

-- 4. OR 条件索引失效
-- 问题：category_id 有索引，price 有索引，但 OR 导致两个索引都不能用
SELECT * FROM products
WHERE category_id = 5
   OR price < 100
ORDER BY sales_count DESC
LIMIT 30;

-- 5. 笛卡尔积风险（隐式 JOIN 缺少条件）
-- 问题：orders 和 users 有 ON，但 products 缺少关联条件
SELECT o.*, u.username, p.title
FROM orders o, users u, products p
WHERE o.user_id = u.id
  AND o.create_time > '2024-06-01';

-- 6. 隐式类型转换
-- 问题：phone 列是 varchar，但用数字比较 → 索引失效
SELECT * FROM user_logs
WHERE user_id = '12345'
  AND log_time > '2024-01-01'
  AND phone = 13800001111;

-- 7. NOT IN 的性能陷阱
-- 问题：NOT IN 子查询返回 NULL 会导致意外结果（整个查询返回空）
SELECT * FROM users
WHERE id NOT IN (
  SELECT user_id FROM blacklist WHERE type = 'fraud'
);

-- 8. 前导通配符 LIKE
-- 问题：% 开头导致索引完全失效
SELECT * FROM products
WHERE product_name LIKE '%手机%'
  AND status = 'online';

-- 9. 列上使用函数导致索引失效
-- 问题：DATE() 函数包裹 create_time 列
SELECT * FROM orders
WHERE DATE(create_time) = '2024-06-01'
  AND user_id = 12345;

-- 10. JOIN 顺序不佳
-- 问题：先 JOIN 大表再 JOIN 小表，中间结果集膨胀
SELECT o.*, u.username, p.title, c.name as category_name
FROM orders o
JOIN users u ON o.user_id = u.id
JOIN products p ON o.product_id = p.id
JOIN categories c ON p.category_id = c.id
WHERE o.create_time BETWEEN '2024-01-01' AND '2024-06-30';
