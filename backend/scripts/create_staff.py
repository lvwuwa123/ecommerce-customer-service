"""创建或更新后台坐席账号。

用法（在 backend 目录下，或容器内 /app 目录）：

    python scripts/create_staff.py <username> <password> [nickname]

行为：
- 账号不存在：创建，is_superuser=True、is_active=True。
- 账号已存在：重置密码并补齐后台权限（需加 --force 才会覆盖已有密码）。

容器内执行示例：

    docker cp backend/scripts/create_staff.py ecs-backend:/app/scripts/create_staff.py
    docker exec -w /app ecs-backend env PYTHONPATH=/app \
        python scripts/create_staff.py agent2 'YourStrongPwd' 坐席02

注意：容器内必须带 PYTHONPATH=/app，否则会报 ModuleNotFoundError: No module named 'app'。
"""
import asyncio
import sys

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import get_password_hash
from app.models.user import User


async def main(username: str, password: str, nickname: str, force: bool) -> None:
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()

        if user is None:
            db.add(
                User(
                    username=username,
                    email=f"{username}@example.com",
                    hashed_password=get_password_hash(password),
                    nickname=nickname,
                    is_active=True,
                    is_superuser=True,
                )
            )
            await db.commit()
            print(f"[created] 坐席账号 {username} 已创建（nickname={nickname}）")
            return

        changed = []
        if not user.is_superuser:
            user.is_superuser = True
            changed.append("is_superuser")
        if not user.is_active:
            user.is_active = True
            changed.append("is_active")
        if force:
            user.hashed_password = get_password_hash(password)
            changed.append("password")

        if changed:
            await db.commit()
            print(f"[updated] 账号 {username} 已更新：{', '.join(changed)}")
        else:
            print(f"[skipped] 账号 {username} 已存在且权限正常（加 --force 可重置密码）")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--force"]
    force = "--force" in sys.argv
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)

    username = args[0].strip()
    password = args[1]
    nickname = args[2] if len(args) > 2 else "人工坐席"

    if len(password) < 8:
        print("密码长度至少 8 位")
        sys.exit(1)

    asyncio.run(main(username, password, nickname, force))
