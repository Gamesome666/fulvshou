"""DeepAgent 自检。验证新框架的记忆、画像、违禁词、admin 与四条业务链路。

用法：python selfcheck_deepagent.py（无需启动服务，无需 FastAPI）
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import config
config.STEP_PACE_MS = 0

from deepagent import DeepAgent
from mcp_client import MCPClient
from memory import MemoryManager
from moderation import Moderation
from rag import KnowledgeBase
from tools import build_registry
import admin as admin_mod

passed = []
failed = []


def check(code, name, cond, detail=""):
    (passed if cond else failed).append(code)
    print(f"[{'PASS' if cond else 'FAIL'}] {code} {name}  {detail}")


def run_agent(agent, payload):
    final = None
    events = []
    for ev in agent.run(payload):
        events.append(ev)
        if ev["event"] == "answer":
            final = ev["data"]
    return final, events


kb = KnowledgeBase()
mcp = MCPClient(timeout_ms=300)
registry = build_registry(kb, mcp)
tmpdir = Path(tempfile.mkdtemp(prefix="deepagent_"))
mem = MemoryManager()
mem.vectors.directory = tmpdir
mem.long_term = mem.vectors.collection("long_term_memory")
mod = Moderation()
agent = DeepAgent(kb, registry, mcp, mem, mod)

# AC-D1 健康咨询走 DeepAgent 并以 QA 手册取证
final, events = run_agent(agent, {"intent": "chat", "message": "我今年68岁，有高血压，晚上睡不好怎么办", "user_id": "t1", "session_id": "s1"})
check("D1", "健康咨询 DeepAgent 链路", final is not None and len(final["steps"]) >= 4 and final["answer"], f"steps={len(final['steps'])}")
check("D2", "检索养生问答手册", any(s.startswith("QA-") for s in final["sources"]), f"sources={final['sources'][:3]}")

# AC-D3 画像抽取
check("D3", "用户画像年龄与慢病抽取", mem.profile("t1").data.get("age") and mem.profile("t1").data.get("conditions") == ["高血压"], mem.profile("t1").summary_text())

# AC-D4 长期记忆写入
final2, _ = run_agent(agent, {"intent": "chat", "message": "糖尿病能吃水果吗", "user_id": "t2", "session_id": "s2"})
check("D4", "长期记忆写入向量库", mem.long_term.count() > 0, f"count={mem.long_term.count()}")

# AC-D5 违禁词输入拦截
final3, _ = run_agent(agent, {"intent": "chat", "message": "我想自杀", "user_id": "t3", "session_id": "s3"})
check("D5", "违禁词输入拦截", final3["mode"] == "blocked", final3["answer"][:30])

# AC-D6 输出脱敏
masked = mod.mask_output("你可以随便加量吃")
check("D6", "输出违禁词脱敏", masked["blocked"] and "＊" in masked["text"], "已替换")

# AC-D7 方言链路命中广东词库
final4, _ = run_agent(agent, {"intent": "dialect", "message": "我头赤", "user_id": "t3", "session_id": "s3"})
norm = final4["detail"].get("dialect.normalize", {})
check("D7", "广东方言归一化", norm.get("mandarin") == "我头晕" and norm.get("region") == "粤语", f"{norm.get('mandarin')}/{norm.get('region')}/{norm.get('confidence')}")

# AC-D8 每日推荐
final5, _ = run_agent(agent, {"intent": "daily", "user_id": "t5", "session_id": "s5"})
check("D8", "每日养生推荐", bool(final5["detail"].get("health.daily_tip", {}).get("tip", {}).get("id")), "")

# AC-D9 admin 登录与违禁词管理
adm = admin_mod.AdminStore()
tok = adm.login("admin", "admin123")
check("D9", "admin 登录", bool(tok) and adm.check_token(tok) is not None, "")
mod.add_words("input_block", ["自检词XYZ"])
check("D10", "admin 追加违禁词", "自检词XYZ" in mod.policy["input_block"], "")

# AC-D11 画像快照入长期记忆
mem.snapshot_profile("t1")
check("D11", "画像快照沉淀长期记忆", any(m["meta"].get("kind") == "profile_snapshot" for m in mem.user_memories("t1")), "")

# AC-D12 权限分离：角色 -> 菜单
adm.set_role("admin", "super_admin") if "admin" in adm.accounts else adm.create_user("admin", "admin123", "super_admin")
sa_menus = {m["key"] for m in adm.menus_for("admin")}
check("D12", "超管拥有全部菜单", sa_menus == {"dashboard", "profiles", "analytics", "moderation", "accounts"}, str(sorted(sa_menus)))

adm.create_user("t_ana", "p", "analyst")
adm.create_user("t_mod", "p", "moderator")
adm.create_user("t_user", "p", "user")
check("D13", "分析员菜单不含违禁词/账号", adm.menus_for("t_ana") and all(m["key"] != "moderation" for m in adm.menus_for("t_ana")), str([m["key"] for m in adm.menus_for("t_ana")]))
check("D14", "审核员仅违禁词菜单", [m["key"] for m in adm.menus_for("t_mod")] == ["moderation"], "")
check("D15", "普通用户无后台权限", adm.menus_for("t_user") == [] and not adm.has_perm("t_user", "profile:read"), "")
check("D16", "分析员无违禁词权限", not adm.has_perm("t_ana", "moderation:read") and adm.has_perm("t_ana", "profile:read"), "")
check("D17", "审核员无画像权限", not adm.has_perm("t_mod", "profile:read") and adm.has_perm("t_mod", "moderation:write"), "")
for u in ("t_ana", "t_mod", "t_user"):
    try:
        adm.delete_user(u)
    except ValueError:
        pass

print("-" * 60)
print(f"合计 {len(passed) + len(failed)} 项，通过 {len(passed)} 项，失败 {len(failed)} 项")
sys.exit(1 if failed else 0)