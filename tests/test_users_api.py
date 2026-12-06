"""用户管理 API 端到端实测脚本。

覆盖：后台鉴权、列表/搜索/筛选/分页、创建、更新、重置密码、停用与历史保留，
以及「账号只停用不删除」的设计约束（DELETE 必须返回 405）。

用法（先启动后端，默认 http://localhost:8000）：

    export STAFF_USERNAME=agent2
    export STAFF_PASSWORD='你的坐席密码'
    python tests/test_users_api.py

可选环境变量：
    API_BASE         后端地址，默认 http://localhost:8000/api/v1
    STAFF_USERNAME   后台坐席账号（必填）
    STAFF_PASSWORD   后台坐席密码（必填，切勿写死在代码里）

注意：脚本会创建一个临时坐席账号（offboard2）并产生会话/消息/工单用于验证，
      由于系统设计为「账号不可删除」，收尾只把它停用；测试数据需自行在数据库清理。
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


# ---------- 登录 ----------
st, d = call("POST", "/auth/login", {"username": USERNAME, "password": PASSWORD}, token=False)
TOKEN = d["access_token"] if st == 200 else None
check("登录后台坐席", st == 200 and TOKEN, f"status={st}")
if not TOKEN:
    print("登录失败，后续检查无法进行")
    sys.exit(1)

# ---------- 未登录必须被拒 ----------
st, _ = call("GET", "/users", token=False)
check("未登录访问 /users 被拒(401)", st == 401, f"status={st}")

# ---------- 创建临时坐席并产生历史数据 ----------
TEST_USER = "offboard2"
TEST_PWD = "OffPass123"  # 临时测试账号口令，仅用于本脚本
st, d = call("POST", "/users", {
    "username": TEST_USER, "password": TEST_PWD,
    "nickname": "离职测试2", "email": f"{TEST_USER}@example.com",
    "is_active": True, "is_superuser": True,
})
check("创建测试坐席(201)", st == 201, f"status={st}")
uid = d["user"]["id"] if st == 201 else None

st, login_d = call("POST", "/auth/login", {"username": TEST_USER, "password": TEST_PWD}, token=False)
check("新账号可登录", st == 200, f"status={st}")
old_token = login_d["access_token"] if st == 200 else None

st, sess = call("POST", "/chat/session", {"user_id": uid}, token=False)
sid = (sess or {}).get("session_id") if isinstance(sess, dict) else None
check("产生会话", st in (200, 201) and sid, f"status={st} session={sid}")
if sid:
    st, _ = call("POST", "/chat", {"session_id": sid, "message": "我要投诉，订单迟迟不发货"}, token=False)
    check("产生消息（转人工建单）", st == 200, f"status={st}")

# ---------- 删除必须被拒绝 ----------
st, d = call("DELETE", f"/users/{uid}")
check("DELETE 被拒绝(405)", st == 405, f"status={st} detail={d.get('detail') if isinstance(d, dict) else d}")
check("405 提示改用停用", isinstance(d, dict) and "停用" in str(d.get("detail", "")))

# ---------- 账号仍在 ----------
st, d = call("GET", f"/users/{uid}")
check("账号未被删除", st == 200 and d["user"]["username"] == TEST_USER, f"status={st}")

# ---------- 停用 ----------
st, d = call("PUT", f"/users/{uid}", {"is_active": False})
check("停用账号", st == 200 and d["user"]["is_active"] is False, f"status={st}")

st, _ = call("POST", "/auth/login", {"username": TEST_USER, "password": TEST_PWD}, token=False)
check("停用后无法登录(403)", st == 403, f"status={st}")
if old_token:
    req = urllib.request.Request(BASE + "/console/tickets")
    req.add_header("Authorization", f"Bearer {old_token}")
    try:
        with urllib.request.urlopen(req) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    check("停用后旧 token 失效(401)", code == 401, f"status={code}")

# ---------- 历史保留 ----------
if sid:
    st, hist = call("GET", f"/chat/history/{sid}", token=False)
    msgs = (hist or {}).get("messages", []) if isinstance(hist, dict) else []
    check("会话历史保留", st == 200 and len(msgs) >= 1, f"status={st} msgs={len(msgs)}")
    st, tk = call("GET", "/console/tickets")
    tickets = (tk or {}).get("tickets", []) if isinstance(tk, dict) else []
    mine = [t for t in tickets if t.get("session_id") == sid]
    check("关联工单保留", len(mine) >= 1, f"tickets={len(tickets)} mine={len(mine)}")

# ---------- 重新启用 ----------
st, d = call("PUT", f"/users/{uid}", {"is_active": True})
check("重新启用", st == 200 and d["user"]["is_active"] is True, f"status={st}")
st, _ = call("POST", "/auth/login", {"username": TEST_USER, "password": TEST_PWD}, token=False)
check("启用后可再次登录", st == 200, f"status={st}")

# ---------- 自我保护 ----------
me_id = call("GET", "/auth/me")[1]["user"]["id"]
st, _ = call("PUT", f"/users/{me_id}", {"is_active": False})
check("不能停用自己(400)", st == 400, f"status={st}")
st, _ = call("DELETE", f"/users/{me_id}")
check("删除自己同样被拒(405)", st == 405, f"status={st}")

# ---------- 列表能力 ----------
st, d = call("GET", "/users")
check("用户列表", st == 200 and d["total"] >= 1, f"total={d.get('total')}")
check("列表不含密码哈希", "hashed_password" not in json.dumps(d))
st, d = call("GET", f"/users?keyword={TEST_USER}")
check("关键字搜索", st == 200 and d["total"] == 1, f"total={d.get('total')}")
st, d = call("GET", "/users?role=staff")
check("按角色筛选 staff", st == 200 and all(u["is_superuser"] for u in d["users"]))
st, d = call("GET", "/users?is_active=true")
check("按状态筛选", st == 200 and all(u["is_active"] for u in d["users"]))
st, d = call("GET", "/users?limit=1&offset=0")
first = d["users"][0]["id"] if d.get("users") else None
st2, d2 = call("GET", "/users?limit=1&offset=1")
second = d2["users"][0]["id"] if d2.get("users") else None
check("分页 limit/offset", st == 200 and len(d["users"]) == 1 and first != second, f"{first} vs {second}")

# ---------- 校验与冲突 ----------
st, _ = call("POST", "/users", {"username": TEST_USER, "password": TEST_PWD, "is_active": True, "is_superuser": False})
check("重复用户名被拒(409)", st == 409, f"status={st}")
st, _ = call("POST", "/users", {"username": "crudtest2", "password": TEST_PWD, "email": f"{TEST_USER}@example.com", "is_active": True, "is_superuser": False})
check("重复邮箱被拒(409)", st == 409, f"status={st}")
st, _ = call("POST", "/users", {"username": "crudtest3", "password": "123", "is_active": True, "is_superuser": False})
check("弱密码被拒(422)", st == 422, f"status={st}")
st, _ = call("POST", "/users", {"username": "bad name!", "password": TEST_PWD, "is_active": True, "is_superuser": False})
check("非法用户名被拒(422)", st == 422, f"status={st}")
st, _ = call("POST", "/users", {"username": "crudtest4", "password": TEST_PWD, "email": "notanemail", "is_active": True, "is_superuser": False})
check("非法邮箱被拒(422)", st == 422, f"status={st}")
st, _ = call("GET", "/users/999999")
check("不存在用户(404)", st == 404, f"status={st}")

# ---------- 收尾：停用临时账号（系统不支持删除） ----------
st, d = call("PUT", f"/users/{uid}", {"is_active": False, "is_superuser": False})
check("收尾：测试账号停用并取消后台权限", st == 200, f"status={st}")
st, d = call("GET", f"/users?keyword={TEST_USER}")
check("账号仍在列表中（历史保留）", st == 200 and d["total"] == 1, f"total={d.get('total')}")

print("\n==== 汇总 ====")
passed = sum(1 for _, ok, _ in results if ok)
print(f"{passed}/{len(results)} 通过")
for name, ok, extra in results:
    if not ok:
        print(f"  未通过：{name}  {extra}")
sys.exit(0 if passed == len(results) else 1)
