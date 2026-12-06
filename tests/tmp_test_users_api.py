"""用户管理 API 实测脚本（初版 CRUD 覆盖）。

说明（入库时的调整）：
1. 原脚本硬编码了后台坐席明文密码，公开仓库不宜提交 → 改为从环境变量读取。
2. 系统已改为「账号只停用、不删除」，原脚本里断言 DELETE 返回 200 的检查
   与设计相反 → 已改为断言 DELETE 返回 405、账号与历史数据仍然保留。
   其余 CRUD 覆盖（列表/搜索/筛选/分页、创建、冲突与格式校验、更新、重置密码、
   停用后登录与令牌失效、自我保护）保持原样。
   更完整的端到端覆盖（含历史会话/工单保留）见 tests/test_users_api.py。

用法（先启动后端，默认 http://localhost:8000）：

    export STAFF_USERNAME=agent2
    export STAFF_PASSWORD='你的坐席密码'
    python tests/tmp_test_users_api.py

可选环境变量：
    API_BASE         后端地址，默认 http://localhost:8000/api/v1
    STAFF_USERNAME   后台坐席账号（必填）
    STAFF_PASSWORD   后台坐席密码（必填）

注意：脚本会创建临时账号 crudtest1；由于不支持删除，收尾只把它停用，
      测试数据需自行在数据库清理。
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("API_BASE", "http://localhost:8000/api/v1").rstrip("/")
USERNAME = os.environ.get("STAFF_USERNAME", "").strip()
PASSWORD = os.environ.get("STAFF_PASSWORD", "")

if not USERNAME or not PASSWORD:
    print("请先设置环境变量 STAFF_USERNAME 与 STAFF_PASSWORD（不要把密码写进代码）")
    sys.exit(2)

TOKEN = None
results = []


def call(method, path, body=None, token=True):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token and TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


def check(name, cond, extra=""):
    results.append((name, bool(cond), extra))
    print(("PASS " if cond else "FAIL ") + name + (f"  | {extra}" if extra else ""))


# 1) 登录
st, d = call("POST", "/auth/login", {"username": USERNAME, "password": PASSWORD}, token=False)
TOKEN = d["access_token"] if st == 200 else None
check("登录后台坐席", st == 200 and TOKEN, f"status={st}")
if not TOKEN:
    print("登录失败，后续检查无法进行")
    sys.exit(1)

# 2) 未登录访问
st, _ = call("GET", "/users", token=False)
check("未登录访问 /users 被拒(401)", st == 401, f"status={st}")

# 3) 列表
st, d = call("GET", "/users")
check("用户列表", st == 200 and d["total"] >= 1, f"total={d.get('total')}")
check("列表不含密码哈希", "hashed_password" not in json.dumps(d))

# 4) 搜索 / 筛选
st, d = call("GET", "/users?keyword=agent")
check("关键字搜索", st == 200, f"total={d.get('total')}")
st, d = call("GET", "/users?role=staff")
check("按角色筛选 staff", st == 200 and all(u["is_superuser"] for u in d["users"]))
st, d = call("GET", "/users?role=user")
check("按角色筛选 user", st == 200 and all(not u["is_superuser"] for u in d["users"]))
st, d = call("GET", "/users?is_active=true")
check("按状态筛选", st == 200 and all(u["is_active"] for u in d["users"]))

# 5) 分页
st, d = call("GET", "/users?limit=1&offset=0")
first = d["users"][0]["id"] if d.get("users") else None
st2, d2 = call("GET", "/users?limit=1&offset=1")
second = d2["users"][0]["id"] if d2.get("users") else None
check("分页 limit/offset", st == 200 and len(d["users"]) == 1 and first != second, f"{first} vs {second}")

# 6) 创建
st, d = call("POST", "/users", {
    "username": "crudtest1", "password": "TestPass123",
    "nickname": "测试账号", "email": "crudtest1@example.com",
    "is_active": True, "is_superuser": False,
})
check("创建用户(201)", st == 201 and d["user"]["username"] == "crudtest1", f"status={st}")
new_id = d["user"]["id"] if st == 201 else None

# 7) 重复用户名 / 重复邮箱
st, _ = call("POST", "/users", {"username": "crudtest1", "password": "TestPass123", "is_active": True, "is_superuser": False})
check("重复用户名被拒(409)", st == 409, f"status={st}")
st, _ = call("POST", "/users", {"username": "crudtest2", "password": "TestPass123", "email": "crudtest1@example.com", "is_active": True, "is_superuser": False})
check("重复邮箱被拒(409)", st == 409, f"status={st}")

# 8) 弱密码 / 非法用户名 / 非法邮箱
st, _ = call("POST", "/users", {"username": "crudtest3", "password": "123", "is_active": True, "is_superuser": False})
check("弱密码被拒(422)", st == 422, f"status={st}")
st, _ = call("POST", "/users", {"username": "bad name!", "password": "TestPass123", "is_active": True, "is_superuser": False})
check("非法用户名被拒(422)", st == 422, f"status={st}")
st, _ = call("POST", "/users", {"username": "crudtest4", "password": "TestPass123", "email": "notanemail", "is_active": True, "is_superuser": False})
check("非法邮箱被拒(422)", st == 422, f"status={st}")

# 9) 详情 / 不存在
st, d = call("GET", f"/users/{new_id}")
check("用户详情", st == 200 and d["user"]["id"] == new_id)
st, _ = call("GET", "/users/999999")
check("不存在用户(404)", st == 404, f"status={st}")

# 10) 更新
st, d = call("PUT", f"/users/{new_id}", {"nickname": "已改名", "email": "changed@example.com", "is_superuser": True})
check("更新用户", st == 200 and d["user"]["nickname"] == "已改名" and d["user"]["is_superuser"] is True, f"status={st}")

# 11) 空更新也 OK
st, d = call("PUT", f"/users/{new_id}", {})
check("空更新不报错", st == 200, f"status={st}")

# 12) 自我保护
me_id = call("GET", "/auth/me")[1]["user"]["id"]
st, _ = call("PUT", f"/users/{me_id}", {"is_active": False})
check("不能停用自己(400)", st == 400, f"status={st}")
st, _ = call("PUT", f"/users/{me_id}", {"is_superuser": False})
check("不能取消自己后台权限(400)", st == 400, f"status={st}")
st, _ = call("DELETE", f"/users/{me_id}")
check("删除自己被拒(405)", st == 405, f"status={st}")

# 13) 重置密码后新密码可登录、旧密码失效
st, _ = call("PUT", f"/users/{new_id}", {"password": "NewPass4567"})
check("重置密码", st == 200, f"status={st}")
st, _ = call("POST", "/auth/login", {"username": "crudtest1", "password": "NewPass4567"}, token=False)
check("新密码可登录后台", st == 200, f"status={st}")
st, _ = call("POST", "/auth/login", {"username": "crudtest1", "password": "TestPass123"}, token=False)
check("旧密码已失效(401)", st == 401, f"status={st}")

# 14) 停用后立即无法登录
st, _ = call("PUT", f"/users/{new_id}", {"is_active": False})
check("停用账号", st == 200, f"status={st}")
st, _ = call("POST", "/auth/login", {"username": "crudtest1", "password": "NewPass4567"}, token=False)
check("停用后无法登录(403)", st == 403, f"status={st}")

# 15) 删除：系统设计为「只停用不删除」，DELETE 必须 405，账号与历史保留
st, d = call("DELETE", f"/users/{new_id}")
check("DELETE 被拒绝(405)", st == 405, f"status={st}")
check("405 提示改用停用", isinstance(d, dict) and "停用" in str(d.get("detail", "")))
st, d = call("GET", f"/users/{new_id}")
check("删除后账号仍在(200)", st == 200 and d["user"]["username"] == "crudtest1", f"status={st}")
st, d = call("GET", "/users?keyword=crudtest1")
check("账号仍在列表中（历史保留）", st == 200 and d["total"] == 1, f"total={d.get('total')}")

# 16) 收尾：停用测试账号（不支持删除，历史保留）
st, d = call("PUT", f"/users/{new_id}", {"is_active": False, "is_superuser": False})
check("收尾：测试账号停用并取消后台权限", st == 200, f"status={st}")

# 17) 普通用户账号不能登录后台
st, _ = call("POST", "/auth/login", {"username": "demo", "password": "demo123"}, token=False)
check("普通账号 demo 不能登录后台", st in (401, 403), f"status={st}")

print("\n==== 汇总 ====")
passed = sum(1 for _, ok, _ in results if ok)
print(f"{passed}/{len(results)} 通过")
for name, ok, extra in results:
    if not ok:
        print(f"  未通过：{name}  {extra}")
sys.exit(0 if passed == len(results) else 1)
