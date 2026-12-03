# 迁移版本目录

初始版本通过 SQLAlchemy `Base.metadata.create_all()`（`scripts/init_db.py`）创建。
接入正式 PostgreSQL 后执行：

```bash
alembic revision --autogenerate -m "init schema"
alembic upgrade head
```
