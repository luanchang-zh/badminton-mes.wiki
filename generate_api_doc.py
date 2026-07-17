# -*- coding: utf-8 -*-
"""Scan Controllers and generate wiki frontend-backend API markdown.

Usage (from repo root):
    python wiki/generate_api_doc.py
"""
from __future__ import annotations

import re
from collections import OrderedDict
from pathlib import Path

WIKI_ROOT = Path(__file__).resolve().parent
REPO_ROOT = WIKI_ROOT.parent
JAVA_ROOT = REPO_ROOT / "backend-java" / "src" / "main" / "java"
TSV_PATH = WIKI_ROOT / "_api_extract.tsv"
OUT_PATH = WIKI_ROOT / "24-前后端接口文档.md"

MAPPING_RE = re.compile(
    r"@(Get|Post|Put|Delete|Patch)Mapping(?:\s*\(\s*(?:value\s*=\s*)?\"([^\"]*)\")?",
)
BASE_RE = re.compile(r'@RequestMapping\s*\(\s*(?:value\s*=\s*)?"([^"]+)"')
CLASS_RE = re.compile(r"public\s+class\s+(\w+)")
CLASS_ROLES_RE = re.compile(
    r"@RequiresRoles\s*\(\s*\{([^}]*)\}\s*\)\s*(?:@\w+(?:\([^)]*\))?\s*)*public\s+class",
    re.S,
)
METHOD_ROLES_RE = re.compile(r"@RequiresRoles\s*\(\s*\{([^}]*)\}\s*\)", re.S)
REQ_BODY_RE = re.compile(r"@RequestBody(?:\([^)]*\))?\s+(?:@Valid\s+)?(\w+)")
REQ_BODY_VALID_BEFORE = re.compile(r"@Valid\s+@RequestBody(?:\([^)]*\))?\s+(\w+)")
SUMMARY_RE = re.compile(r'@Operation\s*\(\s*summary\s*=\s*"([^"]+)"')
PUBLIC_METHOD_START = re.compile(r"public\s+")

ROLE_LABELS = OrderedDict(
    [
        ("ADMIN", "管理员"),
        ("PMC", "PMC计划员"),
        ("WORKSHOP_MANAGER", "车间主管"),
        ("TEAM_LEADER", "班组长"),
        ("OPERATOR", "操作工"),
        ("INSPECTOR", "质检员"),
        ("CRAFT_ENGINEER", "工艺工程师"),
    ]
)

KNOWN_ROLES = set(ROLE_LABELS.keys())


def strip_generics_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def normalize_roles(raw: str) -> list[str]:
    """Extract role codes from @RequiresRoles({...}) body; keep full list, no truncation."""
    if not raw:
        return []
    # RoleCodeConstants.ADMIN / ADMIN / "ADMIN"
    tokens = re.findall(
        r"RoleCodeConstants\.(\w+)|(?:^|[,{\s])([A-Z][A-Z0-9_]*)|\"([A-Z][A-Z0-9_]*)\"",
        raw,
    )
    roles: list[str] = []
    for a, b, c in tokens:
        code = a or b or c
        if not code:
            continue
        if code in ("RequiresRoles", "RoleCodeConstants"):
            continue
        if code not in KNOWN_ROLES and not code.isupper():
            continue
        if code not in roles:
            roles.append(code)
    return roles


def format_roles(roles: list[str]) -> str:
    if not roles:
        return "登录即可"
    # Write every role completely, e.g. ADMIN/PMC/WORKSHOP_MANAGER
    return "/".join(roles)


def parse_method_signature(src: str) -> tuple[str, str, str] | None:
    """Parse `public ReturnType name(params) {` with nested generics."""
    m = PUBLIC_METHOD_START.search(src)
    if not m:
        return None
    i = m.end()
    start = i
    depth = 0
    while i < len(src):
        c = src[i]
        if c == "<":
            depth += 1
        elif c == ">":
            depth -= 1
        elif c.isspace() and depth == 0:
            ret = src[start:i].strip()
            rest = src[i:].lstrip()
            hm = re.match(r"(\w+)\s*\(", rest)
            if hm and ret:
                handler = hm.group(1)
                paren = rest.find("(")
                j = paren + 1
                pdepth = 1
                while j < len(rest) and pdepth:
                    if rest[j] == "(":
                        pdepth += 1
                    elif rest[j] == ")":
                        pdepth -= 1
                    j += 1
                params = rest[paren + 1 : j - 1]
                return strip_generics_spaces(ret), handler, params
        i += 1
        if i - start > 300:
            break
    return None


def extract_from_file(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    class_m = CLASS_RE.search(text)
    if not class_m:
        return []
    controller = class_m.group(1)
    base_m = BASE_RE.search(text)
    base = base_m.group(1) if base_m else ""

    module = "common"
    m = re.search(r"[\\/]module[\\/]([^\\/]+)[\\/]", str(path))
    if m:
        module = m.group(1)

    class_roles: list[str] = []
    crm = CLASS_ROLES_RE.search(text)
    if crm:
        class_roles = normalize_roles(crm.group(1))

    rows = []
    for map_m in MAPPING_RE.finditer(text):
        http = map_m.group(1).upper()
        sub = map_m.group(2) or ""
        if not sub:
            window = text[map_m.start() : map_m.start() + 200]
            pm = re.search(r'"([^"]+)"', window)
            if pm:
                close = window.find(")")
                if close == -1 or pm.start() < close:
                    sub = pm.group(1)

        full_path = (base + sub).replace("//", "/")
        after = text[map_m.end() : map_m.end() + 1800]

        summary = ""
        sm = SUMMARY_RE.search(after)
        parsed = parse_method_signature(after)
        if sm and (not parsed or sm.start() < after.find("public")):
            summary = sm.group(1)

        before = text[max(0, map_m.start() - 500) : map_m.start()]
        jdoc = re.findall(r"/\*\*([\s\S]*?)\*/", before)
        if jdoc and not summary:
            first = re.sub(r"\s*\*\s*", " ", jdoc[-1])
            first = re.sub(r"\s+", " ", first).strip()
            first = first.split("。")[0].split(".")[0].strip()
            if first.startswith("@"):
                first = ""
            if 2 <= len(first) <= 80:
                summary = first

        # method-level roles: look between mapping and method body
        method_roles: list[str] = []
        # Prefer roles immediately before public method in the after window
        pub = after.find("public ")
        role_window = after[: pub if pub != -1 else len(after)]
        # also include a few lines before mapping in case annotation order is Roles then Mapping
        role_window = before[-200:] + role_window
        # last @RequiresRoles before method wins (method-level)
        role_matches = list(METHOD_ROLES_RE.finditer(role_window))
        if role_matches:
            method_roles = normalize_roles(role_matches[-1].group(1))
        roles = method_roles if method_roles else class_roles

        ret = ""
        handler = ""
        req_body = ""
        if parsed:
            ret, handler, params = parsed
            bm = REQ_BODY_VALID_BEFORE.search(params) or REQ_BODY_RE.search(params)
            if bm:
                req_body = bm.group(1)

        rows.append(
            {
                "module": module,
                "controller": controller,
                "method": http,
                "path": full_path,
                "summary": summary,
                "req_body": req_body,
                "return_type": ret,
                "handler": handler,
                "roles": roles,
            }
        )
    return rows


def scan_all() -> list[dict]:
    rows: list[dict] = []
    for path in sorted(JAVA_ROOT.rglob("*Controller.java")):
        rows.extend(extract_from_file(path))
    return rows


def write_tsv(rows: list[dict]) -> None:
    lines = ["module|controller|method|path|summary|reqBody|returnType|handler|roles"]
    for r in rows:
        lines.append(
            "|".join(
                [
                    r["module"],
                    r["controller"],
                    r["method"],
                    r["path"],
                    r["summary"].replace("|", "/"),
                    r["req_body"],
                    r["return_type"].replace("|", "/"),
                    r["handler"],
                    ",".join(r["roles"]),
                ]
            )
        )
    TSV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


module_names = OrderedDict(
    [
        ("system", "系统认证与用户"),
        ("production", "生产管理与基础资料"),
        ("craft", "工艺管理"),
        ("barcode", "条码应用"),
        ("scene", "现场执行"),
        ("quality", "质量管理"),
        ("equipment", "设备管理"),
        ("device", "设备对接"),
        ("andon", "安灯管理"),
        ("wage", "计件工资"),
        ("report", "报表追溯与看板"),
        ("integration", "系统集成 / 外部接口"),
    ]
)

module_bases = {
    "system": "/api/system",
    "production": "/api/production",
    "craft": "/api/craft",
    "barcode": "/api/barcode",
    "scene": "/api/scene",
    "quality": "/api/quality",
    "equipment": "/api/equipment",
    "device": "/api/device",
    "andon": "/api/andon",
    "wage": "/api/wage",
    "report": "/api/report",
    "integration": "/api/integration",
}


def get_desc(r: dict) -> str:
    if r["summary"]:
        return r["summary"].replace("|", "/")
    h = (r["handler"] or "").strip()
    simple = {
        "create": "新增",
        "update": "修改",
        "delete": "删除",
        "get": "详情",
        "page": "分页查询",
        "enable": "启用",
        "disable": "停用",
        "submit": "提交",
        "approve": "审核通过",
        "reject": "驳回",
        "login": "登录",
        "logout": "登出",
        "getProfile": "当前用户信息",
        "changePassword": "修改密码",
        "processLogs": "处理过程日志",
        "bind": "绑定账号",
        "unbind": "解绑账号",
        "central": "中央看板",
        "line": "产线看板",
        "workshop": "车间看板",
        "trace": "产品追溯",
        "production": "产量分析",
        "realtime": "实时看板",
        "summary": "汇总",
        "details": "明细",
        "overview": "总览",
        "tasks": "任务列表",
        "barcode": "按条码追溯",
        "products": "按产品追溯",
    }
    if h in simple:
        return simple[h]
    if h:
        return re.sub(r"([A-Z])", r" \1", h).strip()
    path = r["path"]
    tail = path.rstrip("/").split("/")[-1]
    if r["method"] == "GET":
        if tail == "page":
            return "分页查询"
        if "{" in path:
            return "详情查询"
        return "查询"
    if r["method"] == "POST":
        return "新增/提交"
    if r["method"] == "PUT":
        return "更新/动作"
    if r["method"] == "DELETE":
        return "删除"
    return r["method"]


def get_data_type(ret: str) -> str:
    if not ret:
        return "-"
    ret = strip_generics_spaces(ret)
    if ret.startswith("CommonResult<") and ret.endswith(">"):
        inner = ret[len("CommonResult<") : -1].strip()
        if inner == "?":
            return "Object（未声明具体类型）"
        return inner
    return ret


def write_markdown(rows: list[dict]) -> None:
    lines: list[str] = []
    A = lines.append

    A("# 前后端接口文档")
    A("")
    A("> 编写日期：2026-07-17  ")
    A(
        f"> 数据来源：`backend-java` 全部 `*Controller.java` 静态扫描（共 **{len(rows)}** 个接口）  "
    )
    A("> 基址：默认 `http://localhost:8080`，无 context-path  ")
    A("> 前端 axios `baseURL`：`/api`（开发环境由 Vite 代理到后端）  ")
    A("> 相关设计：[认证与权限管理设计](15-认证与权限管理设计.md)、[外部写入接口设计](19-外部写入接口设计.md)")
    A("")
    A(
        "本文档覆盖当前后端已实现的 REST 接口契约，供 Web 前端、微信小程序与联调使用。"
        "字段级 VO 以各模块 `controller/vo` 包为准。"
        "**角色列完整列出 `@RequiresRoles` 中的全部角色编码（含 2 个、3 个及更多），不做省略；**"
        "规则为「任一角色命中即可」访问。"
    )
    A("")
    A("---")
    A("")
    A("## 1. 通用约定")
    A("")
    A("### 1.1 统一响应 `CommonResult<T>`")
    A("")
    A("```json")
    A("{")
    A('  "code": "00000",')
    A('  "message": "成功",')
    A('  "userTip": null,')
    A('  "data": {}')
    A("}")
    A("```")
    A("")
    A("| 字段 | 类型 | 说明 |")
    A("| --- | --- | --- |")
    A("| `code` | string | 5 位业务码，成功固定 `00000` |")
    A("| `message` | string | 错误/成功描述（排查用） |")
    A("| `userTip` | string \\| null | 面向用户的提示，成功一般为 null |")
    A("| `data` | T \\| null | 业务数据；失败时为 null |")
    A("")
    A('前端拦截器在 `code === "00000"` 时直接解包返回 `data`；非成功码抛 `ApiError`。')
    A("")
    A("### 1.2 分页 `PageResult<T>` / `PageParam`")
    A("")
    A("请求（Query，继承 `PageParam`）：")
    A("")
    A("| 字段 | 类型 | 约束 | 默认 |")
    A("| --- | --- | --- | --- |")
    A("| `pageNo` | int | ≥1 | 1 |")
    A("| `pageSize` | int | 1~100 | 10 |")
    A("")
    A("响应 `data`：")
    A("")
    A("```json")
    A("{")
    A('  "list": [],')
    A('  "total": 0,')
    A('  "pageNo": 1,')
    A('  "pageSize": 10')
    A("}")
    A("```")
    A("")
    A("### 1.3 认证与白名单")
    A("")
    A("- 请求头：`Authorization: Bearer {token}`")
    A("- 拦截范围：`/api/**` 默认需登录")
    A("- 免登录白名单：")
    A("  - `POST /api/system/auth/login`")
    A("  - `POST /api/system/mini_app/auth/login`")
    A("  - `POST /api/system/mini_app/auth/bind`")
    A("- 本地联调可设 `MES_SECURITY_AUTH_DISABLED=true` 关闭鉴权（仅受控环境）")
    A(
        "- 角色注解 `@RequiresRoles`：方法级优先于类级；**列出的全部角色中命中任一即可**；"
        "未声明则仅需登录"
    )
    A("")
    A("### 1.4 角色编码（完整七种）")
    A("")
    A("| 编码 | 中文名 |")
    A("| --- | --- |")
    for code, label in ROLE_LABELS.items():
        A(f"| `{code}` | {label} |")
    A("")
    A(
        "接口表「角色」列示例：`ADMIN/PMC/WORKSHOP_MANAGER` 表示管理员、PMC、车间主管三者均可访问"
        "（三个角色全部写出，不写「等」）。"
    )
    A("")
    A("### 1.5 通用错误码与 HTTP 映射")
    A("")
    A("| code | HTTP | 含义 |")
    A("| --- | --- | --- |")
    A("| `00000` | 200 | 成功 |")
    A("| `A0400` | 400 | 参数校验失败 |")
    A("| `A0427` | 400 | JSON 解析失败 |")
    A("| `A0230` | 401 | 未登录/会话失效 |")
    A("| `A0301` | 403 | 角色权限不足 |")
    A("| `B0001` | 500 | 系统异常 |")
    A("| 模块业务码 | 400 等 | 各模块 `*ErrorCodeConstants` |")
    A("")
    A("### 1.6 路径与命名风格")
    A("")
    A("- 资源路径：`/api/{module}/{resources}`")
    A(
        "- 风格：**模块间不统一**——"
        "`barcode` / `scene` / `production` / `report` / `wage` / `integration` 多用 **snake_case**；"
        "`equipment` / `device` / `quality` / 部分 `andon` 动作用 **kebab-case**"
    )
    A("- 写操作：`POST` 创建、`PUT` 修改/状态机动作、`DELETE` 删除（多为逻辑删）")
    A("- 分页统一：`GET .../page`")
    A("- 创建成功常返回 `Long` 主键；更新/删除常返回 `Void`（`data: null`）")
    A("- 报表导出接口可能直接返回文件流（`blob`），不走 `CommonResult` 解包")
    A("")
    A("### 1.7 模块路径总览")
    A("")
    A("| 模块 | 基础路径 | 接口数 |")
    A("| --- | --- | --- |")
    for m, name in module_names.items():
        cnt = sum(1 for r in rows if r["module"] == m)
        A(f"| {name} | `{module_bases[m]}` | {cnt} |")
    A("")
    A("---")
    A("")
    A("## 2. 接口层审查结论")
    A("")
    A("### 2.1 做得好的地方")
    A("")
    A(
        "1. **分层清晰**：Controller 普遍只做参数绑定、角色注解、调用 Service、包装 `CommonResult`。"
    )
    A("2. **统一响应模型**：全站 `CommonResult` + `PageResult`，与前端 `ApiResult` / `PageResult` 对齐。")
    A("3. **不直接暴露 Entity**：响应均为 `*RespVO` / 基础类型。")
    A("4. **请求体校验齐全**：`@RequestBody` 均配合 `@Valid`。")
    A("5. **全局异常处理完备**：参数校验、JSON 解析、业务异常、401/403 映射齐全。")
    A("6. **默认拒绝鉴权**：除登录相关白名单外 `/api/**` 全需 token。")
    A("7. **构造器注入**：无字段 `@Autowired` 反模式。")
    A("")
    A("### 2.2 问题与风险（按优先级）")
    A("")
    A("| 级别 | 问题 | 说明 | 建议 |")
    A("| --- | --- | --- | --- |")
    A(
        "| **P1** | 路径命名风格分裂 | snake_case 与 kebab-case 混用"
        "（如 `/work_orders` vs `/repair-orders`） | 新接口统一风格；前端按模块封装 |"
    )
    A(
        "| **P1** | 部分资源无 `@RequiresRoles` | 设备台账/类别/制造商/故障/报修、"
        "追溯/实时生产/看板、产品状态、返修工单等 | 业务写接口应补角色矩阵 |"
    )
    A("| **P2** | 零 OpenAPI 注解 | 无 `@Tag`/`@Operation` | 可补 springdoc |")
    A(
        "| **P2** | 路径变量命名不一致 | `{id}` / `{sop_id}` / `{detailId}` 混用 | 新接口统一 |"
    )
    A(
        "| **P2** | 看板返回 `CommonResult<?>` | 类型不明确 | 改为明确 `RespVO` |"
    )
    A(
        "| **P3** | 类级 `@Validated` 覆盖不全 | 依赖 Spring 6.1 内建方法校验 | 升级时回归 |"
    )
    A("")
    A("### 2.3 与前端对齐检查要点")
    A("")
    A("- 成功判断：业务码 `00000`，不要只看 HTTP 200。")
    A("- 401/`A0230`：清 token 并跳转登录。")
    A("- 403/`A0301`：当前角色不在接口角色列表中。")
    A("- 分页字段：`list` / `total` / `pageNo` / `pageSize`。")
    A("- 写接口 `Void` 时 `data` 为 `null`。")
    A("- 前端 `baseURL=/api`，业务路径勿再加 `/api` 前缀。")
    A("")
    A("---")
    A("")
    A("## 3. 接口清单（按模块）")
    A("")
    A(
        "表格列说明：**角色** 为 `@RequiresRoles` 完整列表，用 `/` 连接全部角色编码；"
        "`登录即可` 表示仅需有效 token、未声明角色限制。"
    )
    A("")

    idx = 1
    for m, name in module_names.items():
        mod_rows = [r for r in rows if r["module"] == m]
        mod_rows.sort(key=lambda r: (r["controller"], r["path"], r["method"]))
        A(f"### 3.{idx} {name}（{len(mod_rows)}）")
        A("")
        idx += 1
        by_ctrl: OrderedDict[str, list] = OrderedDict()
        for r in mod_rows:
            by_ctrl.setdefault(r["controller"], []).append(r)
        for ctrl, cr in by_ctrl.items():
            A(f"#### `{ctrl}`")
            A("")
            A("| 方法 | 路径 | 说明 | 角色 | 请求体 | 响应 data |")
            A("| --- | --- | --- | --- | --- | --- |")
            for r in cr:
                desc = get_desc(r).replace("|", "/")
                roles = format_roles(r["roles"])
                req = f"`{r['req_body']}`" if r["req_body"] else "-"
                ret = get_data_type(r["return_type"])
                ret_s = f"`{ret}`" if ret and ret != "-" else "-"
                A(
                    f"| `{r['method']}` | `{r['path']}` | {desc} | `{roles}` | {req} | {ret_s} |"
                )
            A("")

    A("---")
    A("")
    A("## 4. 关键联调示例")
    A("")
    A("### 4.1 登录")
    A("")
    A("```http")
    A("POST /api/system/auth/login")
    A("Content-Type: application/json")
    A("")
    A("{")
    A('  "employeeNo": "admin",')
    A('  "password": "******"')
    A("}")
    A("```")
    A("")
    A("```http")
    A("GET /api/system/auth/profile")
    A("Authorization: Bearer {token}")
    A("```")
    A("")
    A("### 4.2 典型分页 / 创建")
    A("")
    A("```http")
    A("GET /api/production/work_orders/page?pageNo=1&pageSize=10")
    A("Authorization: Bearer {token}")
    A("```")
    A("")
    A("```http")
    A("POST /api/production/work_orders")
    A("Authorization: Bearer {token}")
    A("Content-Type: application/json")
    A("")
    A("{ /* WorkOrderSaveReqVO */ }")
    A("```")
    A("")
    A("创建工单角色要求：`ADMIN/PMC`（完整写出，不省略）。")
    A("")
    A("### 4.3 前端调用约定")
    A("")
    A("```ts")
    A("// frontend-web/src/utils/request.ts  baseURL = '/api'")
    A("request.get('/production/work_orders/page', { params: { pageNo: 1, pageSize: 10 } })")
    A("// => GET /api/production/work_orders/page?pageNo=1&pageSize=10")
    A("```")
    A("")
    A("---")
    A("")
    A("## 5. 源码与维护")
    A("")
    A("| 资源 | 路径 |")
    A("| --- | --- |")
    A("| 认证与权限设计 | [15-认证与权限管理设计.md](15-认证与权限管理设计.md) |")
    A("| 外部写入接口设计 | [19-外部写入接口设计.md](19-外部写入接口设计.md) |")
    A("| 统一响应 | `backend-java/.../common/core/CommonResult.java` |")
    A("| 鉴权拦截 | `backend-java/.../common/security/AuthInterceptor.java` |")
    A("| 角色常量 | `backend-java/.../common/security/RoleCodeConstants.java` |")
    A("| 前端请求封装 | `frontend-web/src/utils/request.ts` |")
    A("| 扫描原始表 | `wiki/_api_extract.tsv` |")
    A("| 文档生成脚本 | `wiki/generate_api_doc.py` |")
    A("")
    A("重新生成：")
    A("")
    A("```bash")
    A("python wiki/generate_api_doc.py")
    A("```")
    A("")

    OUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    rows = scan_all()
    write_tsv(rows)
    write_markdown(rows)
    with_roles = sum(1 for r in rows if r["roles"])
    three_plus = sum(1 for r in rows if len(r["roles"]) >= 3)
    empty_ret = sum(1 for r in rows if not r["return_type"])
    print(
        f"endpoints={len(rows)} with_roles={with_roles} roles>=3={three_plus} "
        f"empty_return={empty_ret} out={OUT_PATH.name} bytes={OUT_PATH.stat().st_size}"
    )
    # sample multi-role lines
    samples = [r for r in rows if len(r["roles"]) >= 3][:5]
    for r in samples:
        print(f"  sample: {r['method']} {r['path']} -> {format_roles(r['roles'])}")


if __name__ == "__main__":
    main()
