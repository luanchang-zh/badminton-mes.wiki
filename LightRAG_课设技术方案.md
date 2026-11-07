# 基于 LightRAG 的多用户 RAG / GraphRAG 课设技术方案

## 一、方案概述

**核心思路：Fork LightRAG，进行轻量二开，实现单 HTTP 服务、多用户独立知识库。**

- 采用**单进程、静态多实例**架构，面向个位数演示用户。
- 每位用户绑定一个固定的 `LightRAG` 实例和 `Workspace`。
- 复用 LightRAG 原有的文档处理、向量化、知识图谱构建与检索能力。
- 通过 HTTP API 与自建业务系统集成，**不限定业务后端的语言或框架**。
- 不修改 LightRAG 核心 RAG / GraphRAG 算法。

## 二、技术选型

| 模块 | 技术选型 | 作用 |
| --- | --- | --- |
| 前端 | 自建 Web 前端 | 登录、文件管理、知识库问答、图谱展示 |
| 业务服务 | 自定义 HTTP 服务 | 用户鉴权、权限控制、调用其他服务 |
| RAG / GraphRAG 引擎 | LightRAG（轻量二开） | 文档处理、向量索引、实体关系抽取、图谱检索 |
| 关系与向量存储 | PostgreSQL + pgvector | 用户信息、知识库元数据、向量、文档状态 |
| 图数据库 | Neo4j | 实体、关系和知识图谱查询 |
| 模型服务 | LLM + Embedding API | 实体关系抽取、向量生成、问答 |

## 三、系统架构

```text
                 自建 Web 前端
                       |
                       v
                   业务服务
             鉴权、权限与 HTTP 调用
                       |
                       v
                LightRAG（二开）
                 单 HTTP Server
                       |
                按已认证用户路由
                       |
           +-----------+-----------+
           |           |           |
           v           v           v
      LightRAG A  LightRAG B  LightRAG C
      Workspace A Workspace B Workspace C
           |           |           |
           +-----------+-----------+
                       |
                +------+------+
                |             |
                v             v
           PostgreSQL       Neo4j
            + pgvector    知识图谱
            向量 / 状态   实体 / 关系
```

> 上图仅表示逻辑架构。多个 LightRAG 实例可共享数据库服务，但实际读写必须按各自 Workspace 隔离。

## 四、LightRAG 轻量二开方案

### 4.1 改造原则

只修改 **HTTP Server 初始化、路由注册和生命周期管理**，尽可能保留官方现有模块：

- `create_document_routes()`：文件上传、解析、状态管理、删除。
- `create_query_routes()`：普通 RAG / GraphRAG 查询与流式输出。
- `create_graph_routes()`：知识图谱查询及相关管理。
- `DocumentManager`：每个用户独立管理文件目录。

### 4.2 实现流程

1. Fork LightRAG 项目，并固定使用经测试的版本。
2. 配置 PostgreSQL、pgvector、Neo4j，以及 LLM / Embedding API。
3. 启动时为预设的每个用户创建一个独立 `LightRAG` 对象。
4. 为每个用户配置固定 `Workspace` 和 `DocumentManager`。
5. 为各实例注册带用户前缀的 HTTP 路由，例如：
   - `/tenant/user_a/query`
   - `/tenant/user_a/documents/upload`
   - `/tenant/user_a/graphs`
6. 业务服务鉴权后，**由服务端决定**应该访问哪个用户的内部接口。
7. 启动时初始化各实例存储；关闭时等待后台任务并释放资源。

### 4.3 二开代码结构（示意）

```python
# 仅展示设计思路，不是可直接运行的完整代码
users = ["user_a", "user_b", "user_c"]

for user_id in users:
    rag = build_rag(workspace=user_id)
    doc_manager = DocumentManager(
        args.input_dir,
        workspace=user_id,
    )

    prefix = f"/tenant/{user_id}"

    app.include_router(
        create_document_routes(rag, doc_manager, api_key),
        prefix=prefix,
    )
    app.include_router(
        create_query_routes(rag, api_key, args.top_k),
        prefix=prefix,
    )
    app.include_router(
        create_graph_routes(rag, api_key),
        prefix=prefix,
    )
```

原版 HTTP Server 在启动阶段创建单个 `LightRAG` 对象并传给路由工厂。上述方案利用路由工厂的参数化特性复用现有 API，同时需要适配原版的启动、关闭和后台任务管理。

**不实现**动态实例池、LRU、自动扩缩容、分布式任务调度等复杂工程化功能。

## 五、RAG / GraphRAG 课设任务

| 课设任务 | 实现方案 |
| --- | --- |
| 任务二：私人 RAG 知识库 | LightRAG `naive` 模式；实现文件上传、查询、删除、重新索引和问答 |
| 任务三：GraphRAG 知识图谱 | LightRAG `local`、`global`、`hybrid`、`mix` 等模式；使用 Neo4j 存储图谱并展示 |

LightRAG 自动负责：

- 文档解析、切块；
- 调用 Embedding 模型并写入向量数据库；
- 调用 LLM 抽取实体、关系；
- 合并实体关系并构建知识图谱；
- 使用向量索引与知识图谱完成检索增强问答。

模型服务需另外配置；LightRAG **不自带大模型权重**。

## 六、必须验证的关键问题

### 6.1 用户与数据隔离

- 用户只能访问自己的内部路由；**禁止让前端自行决定 `user_id` 或 `Workspace`**。
- 检查 `POSTGRES_WORKSPACE`、`NEO4J_WORKSPACE` 等配置是否覆盖实例级 Workspace。
- 验证 PostgreSQL 中的文档、向量、缓存、状态，以及 Neo4j 中的实体与关系都不会串用户。
- LightRAG HTTP 服务仅开放给可信业务服务，避免用户绕过鉴权直接调用内部 API。

### 6.2 后台任务和实例生命周期

- 每个实例分别初始化和释放存储连接。
- 文件上传、删除、重新索引等异步任务必须始终绑定正确的实例。
- 测试两个用户同时上传、查询、删除时，任务状态及数据不混用。
- 关闭服务前处理尚未结束的后台任务；重启后验证处理状态。

### 6.3 文件更新与检索一致性

- 文档更新应调用相应的删除或重新索引流程，而不是只替换磁盘文件。
- 上传成功不代表图谱和向量索引已构建完成；前端需要展示异步处理状态。
- GraphRAG 的自动抽取结果可能存在错误，至少进行抽样核验。

## 七、推荐开发顺序

1. **验证基础能力**：部署原版 LightRAG，接入模型、PostgreSQL、Neo4j，跑通单用户文件上传和检索。
2. **实现静态多实例二开**：预设 2 个用户，创建独立 Workspace，注册独立路由。
3. **验证隔离**：交叉查询、并发上传、删除、重新索引，确保没有串数据。
4. **接入业务服务与前端**：实现权限控制、文件管理、问答和图谱展示。
5. **完成课设演示**：准备多用户隔离、普通 RAG、GraphRAG、图谱可视化和文件更新演示案例。

## 八、最终结论

**推荐方案：LightRAG（静态多实例二开）+ PostgreSQL / pgvector + Neo4j + 自建前端和业务服务。**

- **接口集成**：模块间通过 HTTP API 调用，不限制业务后端技术栈。
- **用户规模**：个位数演示用户，单进程即可，不追求大规模多租户工程化。
- **二开范围**：主要集中在 HTTP Server 初始化、路由注册和生命周期管理。
- **算法复用**：向量化、实体关系抽取、图谱构建及检索均复用 LightRAG。

> **可行性说明**：该方案来自对 LightRAG v1.5.7 源码的静态检查，属于可实施的设计思路，尚未经过完整多实例运行与并发隔离验证。建议先以两个用户做最小验证，再开发其余课设功能。

## 参考源码

- [LightRAG 官方仓库](https://github.com/HKUDS/LightRAG)
- [LightRAG HTTP Server](https://github.com/HKUDS/LightRAG/blob/v1.5.7/lightrag/api/lightrag_server.py)
- [LightRAG Core](https://github.com/HKUDS/LightRAG/blob/v1.5.7/lightrag/lightrag.py)
- [LightRAG HTTP API 文档](https://github.com/HKUDS/LightRAG/blob/main/docs/LightRAG-API-Server.md)

---

## 附录：多用户二开的轻量工程化优化（新增）

在前述 **单进程 + 静态多实例 + 独立 Workspace** 方案不变的前提下，追加以下五项工程化优化。目标是提高可维护性、资源管理和隔离可靠性，仍然只面向个位数固定用户，不引入动态实例池或分布式架构。

### 优化 1：统一实例注册表（TenantRegistry）

将原来散落在服务器启动逻辑中的 `LightRAG` 和 `DocumentManager` 对象集中管理，明确每个用户对应的实例、Workspace 与文件目录。

```python
from dataclasses import dataclass

@dataclass
class TenantContext:
    workspace: str
    rag: LightRAG
    doc_manager: DocumentManager

class TenantRegistry:
    def __init__(self):
        self.tenants: dict[str, TenantContext] = {}

    def get(self, user_id: str) -> TenantContext:
        return self.tenants[user_id]
```

- **启动时创建**所有固定用户的实例，并放入注册表；不需要运行时动态扩容、LRU 或自动回收。
- **注册路由时**从注册表取对应对象，继续复用官方 `create_query_routes()`、`create_document_routes()`、`create_graph_routes()`。
- **关闭服务时**由注册表统一遍历实例、等待任务并释放资源。
- 路由归属由**可信业务服务鉴权后**决定，不允许普通用户直接指定其他用户的租户路径。

### 优化 2：声明式用户配置

通过独立配置文件描述固定用户与 Workspace 的映射，不把用户名和目录路径写死在初始化代码中。

```yaml
# config/tenants.yaml
tenants:
  - user_id: user_1
    workspace: ws_001
  - user_id: user_2
    workspace: ws_002
  - user_id: user_3
    workspace: ws_003
```

- 启动时读取配置，生成 `TenantContext` 并注册固定路由。
- 新增演示用户时只需增加配置并重启服务。
- `user_id` 使用业务系统可信的内部标识；`workspace` 使用固定、安全、唯一的名称。
- 此配置只负责**实例映射**，不代替用户注册、身份认证或权限系统。

### 优化 3：统一生命周期管理（FastAPI Lifespan）

将原本只初始化和关闭一个 `rag` 实例的逻辑，改成统一管理所有固定租户。

```text
应用构建阶段：加载租户配置 → 构造实例 → 注册带租户前缀的路由
服务启动阶段：逐个 initialize_storages() → 验证状态 → 开放请求
服务关闭阶段：停止接收新任务 → 等待/安全取消后台任务
                → 逐个 finalize_storages() → 最后清理共享状态
```

- **路由必须在应用构建时注册**，不要在开始处理请求后再动态修改路由表。
- 文档上传可能触发异步解析、向量化和图谱索引；不能因 HTTP 请求已返回就释放实例。
- 关闭时先处理所有租户的后台任务，再释放数据库连接；共享状态只清理一次。
- 初期固定单进程运行，避免额外引入跨进程的实例与任务协调。

### 优化 4：启动时进行隔离配置校验

坚持 **配置错误即拒绝启动**，而不是等用户上传文件后才发现不同 Workspace 写到同一个位置。

校验内容：

1. `user_id`、`workspace` 不能重复，Workspace 必须满足 LightRAG 的命名约束。
2. 检查文件上传目录、工作目录是否按 Workspace 独立，避免同名文件互相覆盖。
3. 检查 `NEO4J_WORKSPACE`、`POSTGRES_WORKSPACE` 等全局环境配置是否覆盖实例级 Workspace；多用户模式下不应意外强制所有实例使用同一名称。
4. 核对 PostgreSQL 各类存储、Neo4j 图存储实际使用的 Workspace，并确保后台任务状态按租户隔离。
5. 租户 API 不直接暴露给普通用户，业务服务应确保每次请求只能到达该用户所属的静态路由。

**特别注意：** Neo4j 的 Workspace Label 属于**应用层逻辑隔离**，不是数据库自身的强制访问权限；应限制普通用户直接连接 Neo4j。

### 优化 5：简单的并发与资源限制

用户很少时，不需要引入消息队列或复杂调度器，只需避免多个用户同时索引大文件时耗尽模型 API 配额和内存。

- **每个 Workspace 限制待处理文档数量**：优先复用 LightRAG 现有的 `MAX_PENDING_DOCUMENTS` 等容量控制，按实例配置合理上限。
- **全局 LLM 并发上限（可选）**：如果多个实例共享模型 API 配额，可在共享模型调用封装层添加简单的 `asyncio.Semaphore`。不要仅在上传 HTTP 接口加锁，因为异步索引会在请求返回后继续调用模型。
- **保持单进程**：本课设不引入分布式限流、动态实例池或跨进程资源调度。
- **先测再调**：用 2～3 个用户同时上传、查询和删除，观察是否有资源争用、任务饥饿或跨用户数据混用。

### 本次优化的实施边界

这五项优化仅增强**多用户实例管理层**，不改变前文技术选型、系统架构和 RAG / GraphRAG 课设功能，也不修改 LightRAG 的向量化、实体关系抽取、图谱构建与检索算法。实现后应以两个测试用户验证：路由访问控制、跨用户查询隔离、同名文件、并发上传/删除、重启后数据恢复。
