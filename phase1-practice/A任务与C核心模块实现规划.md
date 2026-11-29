# 成员 A 任务与成员 C 核心模块技术实现规划

> **适用项目**：羽毛球 MES 系统（`badminton-mes`）第一阶段工程实训  
> **工作分支**：`phase-A`（基于最新 `origin/main` 创建并已推送远端 `origin/phase-A`）  
> **上位依据**：[第一阶段任务规划与四人分工.md](./第一阶段任务规划与四人分工.md)、[A-B并行开发冲突清单与合入顺序.md](./A-B并行开发冲突清单与合入顺序.md)  
> **适用范围**：任务 A 全量 + 任务 C 指定核心模块（**实时数据大屏展示** + **Log4j2 + Apache POI + Jackson/Fastjson2 必做组件**）

---

## 目录

- [1. 职责边界与合并优势](#1-职责边界与合并优势)
- [2. 代码基线核查与关键避坑清单](#2-代码基线核查与关键避坑清单)
- [3. 已初始化目录结构与归属映射](#3-已初始化目录结构与归属映射)
- [4. 分周与 Gate 推进排期（W1–W6）](#4-分周与-gate-推进排期w1w6)
- [5. 任务 A 详细实现方案（A1–A6）](#5-任务-a-详细实现方案a1a6)
- [6. 任务 C 核心模块详细实现方案（C1–C4）](#6-任务-c-核心模块详细实现方案c1c4)
- [7. Git 分支协作与各 Gate 验收自检清单](#7-git-分支协作与各-gate-验收自检清单)

---

## 1. 职责边界与合并优势

### 1.1 个人负责范围

| 模块域 | 具体任务内容 | 对应课程 PPT / Gate |
| :--- | :--- | :--- |
| **任务 A（分布式重构与容器基建）** | 会话基础设施迁移至 `common/security/`；15 容器 Compose 编排；RabbitMQ 双链路（报工→计件入账/大屏刷新、完工→ERP同步+DLQ）；Java RMI 计件核算 + 动态代理监控；Tomcat 外置部署 WebService WAR；`rag-service` 拆分与 `DistributedLock`；选做组件（Commons Lang3、Guava） | 阶段一（4-3）、Gate 0 / 2 / 3 / 4 / 5 / 6 / 7 |
| **任务 C 核心 1（Log4j2）** | `build.gradle` 全局排除 Logback 并引入 `spring-boot-starter-log4j2`；落地 `log4j2-spring.xml` 分级滚动归档（`app.log` / `error.log` / `perf.log`） | 阶段三（10.17 常用组件复用）、Gate 1 |
| **任务 C 核心 2（Apache POI）** | `common/office/` 封装 `.xlsx`、`.docx`、`.pptx` 三格式真实业务导出，并提供前端下载入口与 LibreOffice 验收 | 阶段三（10.17 常用组件复用） |
| **任务 C 核心 3（Jackson / Fastjson2）** | 明确 Jackson 3（Spring Boot 4 默认 `tools.jackson.databind.ObjectMapper`）与 Fastjson2（`com.alibaba.fastjson2`）双轨分工，落地设备报文解析与大屏高频序列化 | 阶段三（10.17 常用组件复用） |
| **任务 C 核心 4（实时数据大屏）** | 后端 `module/report/dashboard/`（`/ws/dashboard` 实时推送 + 概览 API + MQ 事件驱动）；前端 `/screen` 全屏大屏（KPI 卡、4 类 ECharts 6.1.0 图表、GeoJSON 地图、脉冲动效、导出快捷入口）；选做组件（Commons IO、Guava） | 阶段三（10.15 实时数据大屏展示）、Gate 5 |

### 1.2 明确排除边界（避免越界冲突）

- **不触碰成员 B 独占目录与任务**：`deploy/phase1/mysql/`、`deploy/phase1/nginx/`、`common/datasource/`、`common/cache/`、`common/neo4j/`、`module/*/dal/repository/`、`module/*/dal/redis/`、`resources/db/migration/`、`ReportServiceApplication` 及 MySQL 主从/读写分离/Memcached/Nginx LB。
- **暂不纳入本规划的 C 其余项**：`frontend-web/nginx.conf` 的 gzip 静态缓存、`vite.config.ts` 分包及 `application.yml` 中 `server.compression.*`（当前按约定仅聚焦任务 A 与 C 的实时大屏 + 三大必做组件；若后续统一接管前端压缩优化再按相同目录协议增量补充）。
- **不触碰成员 D 独占目录**：`tools/ops-log-analyzer/` 与汇报/测试归档目录。

### 1.3 A + C 核心模块同人负责的工程优势

1. **W1 连续解除全组双阻塞**：Gate 0（`LoginSessionRedisDAO` 搬迁）与 Gate 1（`Log4j2` 依赖基线）均在自己手中，可在 W1 前三天连续原子合入 `main`，B、C、D 全部基于同一稳定基线推进。
2. **MQ → 实时大屏端到端闭环可控**：`mes.report.approved` 事件的生产端（`SceneWorkReportTransactionalService`）与大屏刷新消费端（`DashboardRefreshListener`）同人设计，JSON 契约与 1–2 秒内跳变链路零沟通损耗。
3. **`build.gradle` 依赖统一治理**：Gate 1 排除 Logback 后，后续引入 `spring-boot-starter-amqp`、`poi-ooxml`、`fastjson2`、`commons-lang3`、`commons-io`、`guava` 时可自行一次性验证 `./gradlew test` 与依赖树无 SLF4J 冲突。

---

## 2. 代码基线核查与关键避坑清单

以下结论均基于当前 `origin/main` 实际代码核查得出，编码前必须严格遵守：

| # | 核查发现与风险点 | 代码依据 | 强制落地方案 |
| :--- | :--- | :--- | :--- |
| **1** | **STOMP 订阅拦截器会拦截 `/topic/dashboard`（关键实测发现）** | `KanbanWebSocketConfig.java`（L92-126）在全局 `clientInboundChannel` 中仅放行 `/topic/report/kanban/{workshop|line}/{id}` 和 `/topic/report/mini_app/realtime/{workshop|line}/{id}`，其余 STOMP 订阅直接抛出 `MessagingException("非法订阅主题")` | `/ws/dashboard` 采用 **Spring 原生 WebSocket**（`@EnableWebSocket` + `WebSocketConfigurer` + `DashboardWebSocketHandler` + `DashboardHandshakeInterceptor`），与 STOMP 配置物理隔离、零修改 `KanbanWebSocketConfig.java`，前端无需引入 STOMP 客户端且可直接由 `Fastjson2` 序列化帧数据。（注：若 `report-service` 单独启用大屏端点或需共用 STOMP，须提前与 B 协调在 `KanbanWebSocketConfig` 白名单放行 `/topic/dashboard`。） |
| **2** | **Spring Boot 4.0.7 的 Jackson 包名变更** | `LoginSessionRedisDAO.java`（L13）使用的是 Jackson 3 的 `tools.jackson.databind.ObjectMapper` | 保持 Web 层与会话层继续使用 Spring Boot 4 默认 Jackson 3（`tools.jackson.*`），禁止混用旧版 `com.fasterxml.jackson.*`；`Fastjson2` 独立封装在 `common/json/` 供大屏与 `integration` 报文使用。 |
| **3** | **Logback 排除必须全局生效** | `backend-java/build.gradle` 当前引入了 `spring-boot-starter-webmvc` / `data-jpa` / `data-redis` / `websocket` | 必须在 `build.gradle` 添加 `configurations.configureEach { exclude group: 'org.springframework.boot', module: 'spring-boot-starter-logging' }`；后续每加入 `spring-boot-starter-amqp` 等 starter 后，立即执行 `./gradlew dependencies --configuration runtimeClasspath \| grep -i logback` 确认无输出。 |
| **4** | **`rag-service` 拆分与 `dev-migration` 边界** | `db/migration/` 中有 `V2026110801__create_rag_tenant_binding.sql` 与 `V2026111301__create_rag_conversation.sql`；`db/dev-migration/` 中另有 `R__Insert_Rag_Tenant_Binding.sql` 与 `R__ZZZZZ_Insert_Admin_Rag_Binding.sql` | 生产迁移脚本移入 `db/migration-rag/` 后，`application.yml` 主服务通过 `MES_FLYWAY_LOCATIONS` 排除它们，而 `application-rag.yml` 仅扫描 `classpath:db/migration-rag`（`baseline-on-migrate: true` / `table: flyway_schema_history_rag` 独立历史表，防止与主服务 `flyway_schema_history` 抢表锁）。dev 种子数据由主库在开发环境先初始化，避免 `rag-service` 重复执行全量 `dev-migration`。 |
| **5** | **Feature Flag 默认关闭保护 181 个现有单测** | `build.gradle` 的 `test` 任务排除 `integration`、`stress` 标签运行全量单元与切片测试 | `mes.mq.enabled=false`、`mes.wage.calc.mode=local`、`mes.erp.mode=mock`、`mes.scheduling.distributed-lock.enabled=false` 作为默认配置；所有 RabbitMQ 配置类、监听器与消费者必须加 `@ConditionalOnProperty(name = "mes.mq.enabled", havingValue = "true")`。 |
| **6** | **Docker 内 RMI 回调宿主机 IP 不可达** | RMI Stub 默认携带容器内网 IP | `rmi-service` 容器启动命令必须传入 `-Djava.rmi.server.hostname=${RMI_SERVER_HOST}`（容器网桥内为 `rmi-service`，宿主机直连调试为 `127.0.0.1`），并固定导出端口。 |
| **7** | **Tomcat 10.1 Jakarta EE 命名空间** | Spring Boot 4 / Tomcat 10.1 基于 Jakarta EE 11 | `webservice-tomcat/` 全部注解使用 `jakarta.jws.WebService`、`jakarta.jws.WebMethod`、`jakarta.jws.WebParam`，禁止使用 `javax.jws.*`。 |
| **8** | **MQ 消费者线程无 `SecurityContextHolder`** | `WageWorkRecordServiceImpl.importRecords(reqVO)` 内部调用 `SecurityContextHolder.getRequiredLoginUserId()` | 新增重载 `importRecords(WageWorkRecordImportReqVO reqVO, Long operatorId)`，由消息体显式携带 `operatorId` 传入，绝不在消费线程伪造 `SecurityContextHolder`。 |
| **9** | **共享文件最小化冻结协议** | `WageSettlementServiceImpl.java`（L115 `calculateSettlement`）、`application.yml` | `WageSettlementServiceImpl` 只将注入的 `WageSettlementCalculator` 替换为 `WageCalculationRemotePort`（1 行改动后即冻结），不修改 `WageSettlementCalculator` 任何一行（防止与 B 的缓存改造冲突）；`application.yml` 只按 `mes.mq` → `mes.wage` → `mes.erp` 区块顺序追加。 |

---

## 3. 已初始化目录结构与归属映射

已在 `phase-A` 分支完成以下目录与引导文件创建（不涉及任何 B/D 独占目录）：

```text
badminton-mes/
├── deploy/phase1/                                       # 【A】Gate 2：15 容器编排与启停脚本
│   └── README.md
├── backend-java/src/main/
│   ├── java/com/badminton/mes/
│   │   ├── common/
│   │   │   ├── mq/.gitkeep                              # 【A】Gate 2/5：事件契约、afterCommit 发布器、队列配置
│   │   │   ├── scheduling/.gitkeep                      # 【A】Gate 6：Redis 分布式锁（供 AndonTimeoutScheduler）
│   │   │   ├── office/.gitkeep                          # 【C】POI Excel / Word / PPT 三格式导出封装
│   │   │   └── json/.gitkeep                            # 【C】Fastjson2 报文解析与大屏高频序列化封装
│   │   └── module/report/
│   │       └── dashboard/.gitkeep                       # 【C】Gate 5：原生 WS /ws/dashboard、概览 API、MQ 刷新消费
│   └── resources/db/
│       └── migration-rag/.gitkeep                       # 【A】Gate 6：rag-service 独立 Flyway 迁移目录
├── rmi-service/                                         # 【A】Gate 3：独立 Gradle 模块（JDK 21，连主库查计件规则）
│   ├── README.md
│   └── src/main/java/com/badminton/mes/rmi/
│       ├── api/.gitkeep                                 # 共享 Remote 接口与 Serializable DTO
│       ├── server/.gitkeep                              # UnicastRemoteObject 与 Registry 启动
│       └── client/.gitkeep                              # RmiInvocationMonitor 动态代理与测试客户端
├── webservice-tomcat/                                   # 【A】Gate 4：独立 Maven WAR 模块（Tomcat 10.1）
│   ├── README.md
│   └── src/main/
│       ├── java/com/badminton/mes/ws/client/.gitkeep    # SOAP→HTTP 转发客户端（BackendApiClient）
│       └── webapp/WEB-INF/.gitkeep                      # web.xml 与 JAX-WS/CXF 端点配置
└── frontend-web/src/views/screen/                       # 【C】实时数据大屏独立路由视图
    ├── components/.gitkeep                              # 指标卡、4 类 ECharts 图表、GeoJSON 地图组件
    └── assets/.gitkeep                                  # 地图 GeoJSON 数据与大屏静态资产
```

> 注：W1 执行 Gate 0 时，`LoginSessionRedisDAO` 与 `LoginRedisKeyConstants` 将从 `module/system/dal/redis/` 移入已有目录 `backend-java/src/main/java/com/badminton/mes/common/security/`；W1 执行 Gate 1 时，`log4j2-spring.xml` 将放入已有目录 `backend-java/src/main/resources/`。

---

## 4. 分周与 Gate 推进排期（W1–W6）

| 周次 | 所属 Gate | 交付内容与关键目标 | 依赖与阻塞解除对象 |
| :--- | :--- | :--- | :--- |
| **W1 第 1 天** | **Gate 0** | 搬迁 `LoginSessionRedisDAO` 与 5 个登录 Key 常量到 `common/security/`，全量更新 import 并验证测试全绿 | 解除 B（`report-service` 鉴权）、C（大屏 WS 鉴权）、D（全接口测试） |
| **W1 第 3 天** | **Gate 1** | 落地 `Log4j2`（全局 exclude Logback + `log4j2-spring.xml` 三档日志），验证 `app.log`/`error.log`/`perf.log` 生成与 `./gradlew test` 全绿 | 解除 D（日志分析 CLI 输入）与 B/A 后续加依赖 |
| **W1 第 5 天** | **Gate 2** | 落地 `deploy/phase1/docker-compose.phase1.yml`（15 容器 + 目录级挂载）、`start/stop-phase1.sh`、`common/mq/` 骨架及冻结事件 DTO | 解除 B（主从/Memcached/Nginx 联调）与大屏后端容器可达 |
| **W1 末** | — | 初始化 C4 大屏前端 `/screen` 路由骨架与自适应布局 + 后端 `GET /api/report/dashboard/overview` 聚合接口 | 为 W2 图表渲染提供静态数据支撑 |
| **W2** | **Gate 3** | 完成 `rmi-service` + `WageCalculationRemotePort`（`local`/`rmi`）+ `ErpRmiDataSource` + `ErpModeValidator` + `RmiInvocationMonitor`；完成 C4 大屏 4 类 ECharts 统计图与 GeoJSON 地图 | A 与 B 在 Gate 3 验证计件规则始终直连 `MASTER` |
| **W3** | **Gate 4** | 完成 `webservice-tomcat/` WAR 打包与双 Tomcat（`18081`/`18082`）部署、`wsimport` 客户端验证；完成 C4 原生 WebSocket `/ws/dashboard` 与 C2 Apache POI Excel 导出 | 向 B 交付 `18081`/`18082` 双 Tomcat 节点供 Nginx 负载均衡 |
| **W4** | **Gate 5** | 完成 A5 RabbitMQ 场景 ①②（报工→计件+大屏、完工→ERP+DLQ）；完成 C4 大屏接入 MQ 秒级刷新；完成 C2 POI Word/PPT 导出与 C3 Fastjson2 接入 | **W4 末联合验收**：提交报工后 1–2 秒内大屏自动跳变 + 工资入账 |
| **W5** | **Gate 6** | 完成 `RagServiceApplication` + `application-rag.yml` + `db/migration-rag/` 拆分，以及 `DistributedLock` 接入 `AndonTimeoutScheduler`；补全 Commons Lang3 / IO / Guava 选做组件定位与异常兜底 | 配合 D 验证双实例下安灯定时任务互斥与 `rag-service` 独立运行 |
| **W6** | **Gate 7** | 全量端到端回归、清理调试日志与无用分支、冻结演示配置，配合 D 输出演示脚本与验收截图 | 最终课程答辩冻结 |

---

## 5. 任务 A 详细实现方案（A1–A6）

### A1（Gate 0）：会话基础设施迁入 `common/security/`

1. **迁移范围**：
   - 将 `module/system/dal/redis/LoginSessionRedisDAO.java` 移至 `common/security/LoginSessionRedisDAO.java`（实现已有 `common/security/LoginSessionReader`）。
   - 从 `module/system/dal/redis/SystemRedisKeyConstants.java` 拆出 `LOGIN_TOKEN`、`LOGIN_USER_INDEX`、`LOGIN_SESSION_TTL`、`LOGIN_FAIL`、`LOGIN_FAIL_TTL`、`LOGIN_FAIL_MAX` 及 `loginTokenKey`、`loginUserIndexKey`、`loginFailKey` 到 `common/security/LoginRedisKeyConstants.java`；`SystemRedisKeyConstants` 保留微信绑定与人脸锁相关常量。
2. **已知引用更新点**（经全仓库检索）：
   - 源码：`AuthServiceImpl.java`、`AuthenticationSupport.java`、`UserServiceImpl.java`。
   - 测试：`LoginSessionRedisDAOTest.java`、`AuthServiceImplTest.java`、`AuthServiceImplFaceLoginTest.java`、`UserServiceImplTest.java`、`FaceSettingsWorkflowTest.java`、`WechatUserBindingServiceImplTest.java`、`ModuleConcurrencyStressTest.java`、`ATeamNormalPathTest.java`、`ATeamBoundaryTest.java`、`ATeamExceptionTest.java`。
3. **交付后冻结**：Gate 0 合并后即冻结 `LoginSessionRedisDAO.java`，后续不在此类追加业务逻辑。

### A2（Gate 2）：15 容器编排底座与 MQ 契约骨架

1. **容器编排（`deploy/phase1/docker-compose.phase1.yml`）**：
   - 沿用现有 `docker-compose.yml` 的 `MES_DOCKER_MIRROR`（默认 `docker.m.daocloud.io/library`）与 `TZ: Asia/Shanghai` 约定。
   - **5 个自有业务进程**：`backend-1`（`18091`）、`backend-2`（`18092`）、`report-service`（`18093`）、`rag-service`（`18094`）、`rmi-service`（`11099`）。
   - **2 个外置 Tomcat + 1 个 LB + 1 个前端**：`tomcat-1`（`18081`）、`tomcat-2`（`18082`）、`nginx-lb`（`18080`）、`frontend`（`80`）。
   - **6 个中间件容器**：`mysql-master`（`13307`）、`mysql-slave`（`13308`）、`redis`（`16379`）、`memcached`（`11211`）、`rabbitmq`（`5672` / `15672`，`rabbitmq:3-management-alpine`）、`neo4j`（`7474` / `7687`，可用 profile `neo4j` 或轻量健康检查）。
   - **目录级挂载（Gate 2 强制验证项）**：`mysql-master`/`mysql-slave` 挂载 `./mysql:/etc/mysql/conf.d:ro` 与 `./mysql/init:/docker-entrypoint-initdb.d:ro`；`nginx-lb` 挂载 `./nginx/conf.d:/etc/nginx/conf.d:ro`；禁止单文件挂载。
   - 编写 `start-phase1.sh`（支持镜像拉取提示、按依赖等待 `healthy`、打印管理台地址）与 `stop-phase1.sh`。
2. **MQ 骨架（`common/mq/`）**：
   - `DomainEvent` 统一基类 / 接口（含 `eventId`、`occurredAt`、`operatorId`、`traceId`）。
   - `DomainEventPublisher`：基于 `TransactionSynchronizationManager.registerSynchronization` 实现 `publishAfterCommit()`，无事务上下文时直接发送，复用 `WorkOrderCache.evictAfterCommit` 同款事务同步模式。
   - **冻结拓扑命名与事件 DTO**：
     - Exchange：`mes.domain.exchange`（Topic）与 `mes.completion.exchange`（Direct）+ `mes.completion.dlx`（Dead Letter Exchange）。
     - Queue：`wage.work_record`（Routing Key `mes.report.approved`）、`dashboard.refresh`（Routing Key `mes.report.approved` / `mes.dashboard.#`）、`mes.completion.erp.queue`（Routing Key `erp.sync`，绑定 `x-dead-letter-exchange: mes.completion.dlx`）→ 失败 3 次进 `mes.completion.erp.dlq`。
     - `ReportApprovedEvent` DTO 字段：`eventId`、`sourceReportId`、`workOrderId`、`taskId`、`dispatchDetailId`、`processId`、`productId`、`employeeId`、`workshopId`、`lineId`、`workDate`、`qualifiedQuantity`、`defectQuantity`、`auditTime`、`operatorId`。

### A3（Gate 3）：Java RMI 计件核算服务化 + 动态代理监控

1. **`rmi-service/` 独立 Gradle 模块**：
   - `api/`：`WageCalculationRemoteService extends Remote`，提供 `calculatePieceRate(WageRmiCalculateRequest)` 与 `queryPieceRateRules(Set<Long> processIds, LocalDate start, LocalDate end)`；入参出参全部实现 `Serializable` 且带 `serialVersionUID`。
   - `server/`：`WageCalculationRemoteServiceImpl extends UnicastRemoteObject`，通过独立轻量 JDBC（HikariCP / `DriverManagerDataSource`）**直连 MySQL 主库**读取 `wage_piece_rate_rule` 表执行纯内存计算（产品专用规则优先、生效日期倒序、精度 `BigDecimal` 与现有 `WageSettlementCalculator` 保持一致），绑定 `LocateRegistry.createRegistry(11099)`。
   - `client/`：`RmiInvocationMonitor implements InvocationHandler`，通过 `Proxy.newProxyInstance` 拦截所有 RMI Stub 方法，基于 Log4j2 输出 `[RMI 调用] WageCalculationRemoteService#方法名 参数数=N 耗时=M ms 状态=OK/ERR`。
2. **`backend-java` 侧策略接线**：
   - 新增 `WageCalculationRemotePort` 接口（位于 `module/wage/service/`），定义 `WageCalculationResult calculate(Long settlementId, List<WageWorkRecordEntity> records, LocalDate periodStart, LocalDate periodEnd)`。
   - `LocalWageCalculationStrategy`（`@ConditionalOnProperty(name = "mes.wage.calc.mode", havingValue = "local", matchIfMissing = true)`）：直接委托现有 `WageSettlementCalculator.calculate(...)`。
   - `RmiWageCalculationStrategy`（`@ConditionalOnProperty(name = "mes.wage.calc.mode", havingValue = "rmi")`）：通过 `RmiInvocationMonitor` 包装的 Stub 调用远程计算并映射回 `WageSettlementDetailEntity` 列表，**事务边界仍保留在 `WageSettlementServiceImpl.calculateSettlement()` 内**，远程异常直接触发本地事务回滚。
   - `WageSettlementServiceImpl` 仅修改构造器注入类型 1 处并冻结。
   - `module/integration/service/ErpRmiDataSource.java` 实现 `ErpDataSource`（`@ConditionalOnProperty(name = "mes.erp.mode", havingValue = "rmi")`），同步将 `ErpModeValidator.SUPPORTED_MODES` 扩充为 `Set.of("mock", "remote", "rmi")`。

### A4（Gate 4）：Tomcat 外置部署 JAX-WS Web Service

1. **`webservice-tomcat/` 独立 Maven 模块（`<packaging>war</packaging>`）**：
   - 使用 Apache CXF（或 Jakarta EE JAX-WS RI）暴露 `@WebService(serviceName = "MesWorkOrderService", targetNamespace = "http://ws.mes.badminton.com/")`。
   - 两个核心方法（全部使用 `jakarta.jws.*`）：
     - `WorkOrderStatusResp queryWorkOrderStatus(@WebParam(name = "workOrderNo") String workOrderNo)`：通过轻量 JDBC 只读查询工单状态，演示跨语言 SOAP 查询。
     - `WorkOrderCreateResp createWorkOrder(@WebParam(name = "request") WorkOrderCreateReq req)`：经 `BackendApiClient`（JDK `java.net.http.HttpClient`，支持可配置 Bearer Token / 内部签名与超时）转发至 `POST /api/integration/work_orders`，保留原有 `uk_external_source_order` 幂等约束与写入审计日志。
2. **双 Tomcat 挂载与验证**：
   - 构建产出 `target/mes-ws.war` 挂载至 `tomcat-1`（`18081`）与 `tomcat-2`（`18082`）的 `/usr/local/tomcat/webapps/mes-ws.war`。
   - 两个端口的 `http://127.0.0.1:18081/mes-ws/services/workOrder?wsdl` 与 `18082` 均可直接打开，配合 B 的 `nginx-lb` 完成多 Tomcat 负载均衡。

### A5（Gate 5）：RabbitMQ 双主链路与 DLQ 死信队列

1. **场景 ①：现场报工审核 → 异步计件工资入账 + 大屏实时刷新**：
   - 切入点：`SceneWorkReportTransactionalService.submit()` 写入 `prod_report`、`prod_barcode_use_record`、`prod_task` 后，在事务内通过 `DomainEventPublisher.publishAfterCommit(ReportApprovedEvent)` 注册提交后发送（当 `mes.mq.enabled=true` 时投递 `mes.report.approved`）。
   - 消费者 A（`backend-api` 内 `WageWorkRecordMqConsumer`）：监听 `wage.work_record` 队列，将事件组装为 `WageWorkRecordImportReqVO`，调用 `WageWorkRecordService.importRecords(reqVO, event.getOperatorId())`；依赖数据库 `source_report_id` 唯一约束天然幂等。
   - 消费者 B（`module/report/dashboard/DashboardRefreshMqConsumer`）：监听 `dashboard.refresh` 队列（详情见第 6 节 C4）。
2. **场景 ②：完工审核 → 异步 ERP 同步 + 死信队列（DLQ）**：
   - 切入点：`SceneCompletionOrderServiceImpl.audit()`（L157）目前同步调用 `completionOrderPublishService.publishApproved(...)`；在 `mes.mq.enabled=true` 时改为保留本地状态更新与发布，将外部 HTTP 推送触发异步化到 `mes.completion.erp.queue`。
   - 重试与 DLQ：配置 Spring AMQP `RetryInterceptorBuilder`（最大重试 3 次，指数退避）+ `RepublishMessageRecoverer` 或原生 `x-dead-letter-exchange: mes.completion.dlx`，第 3 次失败后自动投递至 `mes.completion.erp.dlq`，并在 RabbitMQ `15672` 管理台直观展示 DLQ 堆积用于现场验收。

### A6（Gate 6）：`rag-service` 拆分与 `DistributedLock` 分布式锁

1. **`RagServiceApplication` 服务拆分**：
   - 启动类放在 `com.badminton.mes.RagServiceApplication`，注解 `@SpringBootApplication(scanBasePackages = {"com.badminton.mes.common", "com.badminton.mes.module.rag"})`。
   - 新增 `application-rag.yml`（端口 `18094`、`spring.flyway.locations: classpath:db/migration-rag`、`spring.flyway.table: flyway_schema_history_rag`、`spring.flyway.baseline-on-migrate: true`）。
   - 将 `V2026110801__create_rag_tenant_binding.sql` 与 `V2026111301__create_rag_conversation.sql` 迁入 `resources/db/migration-rag/`，同步更新主配置 `MES_FLYWAY_LOCATIONS` 排除 `rag` 表重复迁移（或主服务显式保留时跳过，确保双库互不抢锁；具体在 Gate 6 时与 `docker-compose.phase1.yml` 环境变量统一绑定）。
2. **`common/scheduling/DistributedLock`**：
   - 基于 `StringRedisTemplate` 实现 `tryLock(String key, String token, Duration ttl)`（`SET key token NX PX`）与 `unlock(String key, String token)`（Lua 脚本原子比对后删除，防止误删他实例锁）。
   - 接入 `AndonTimeoutScheduler.processTimeoutEvents()`（通过 `mes.scheduling.distributed-lock.enabled` 开关控制，默认 `false`），双实例部署下同一分钟窗口只有抢到 `mes:lock:andon:timeout` 的实例执行扫描并打印 `[DistributedLock] acquired ...` 日志。

---

## 6. 任务 C 核心模块详细实现方案（C1–C4）

### C1（Gate 1）：Log4j2 全量替代与结构化日志规范

1. **Gradle 依赖改造（`backend-java/build.gradle`）**：
   - 添加全局排除：
     ```groovy
     configurations.configureEach {
         exclude group: 'org.springframework.boot', module: 'spring-boot-starter-logging'
     }
     ```
   - 新增依赖：
     ```groovy
     implementation 'org.springframework.boot:spring-boot-starter-log4j2'
     ```
   - 依赖检查：`./gradlew dependencies --configuration runtimeClasspath | grep -i logback` 必须为空，且 `./gradlew test` 全部通过。
2. **日志策略配置（`backend-java/src/main/resources/log4j2-spring.xml`）**：
   - 使用 `RollingFile` + `TimeBasedTriggeringPolicy`（按天滚动）+ `SizeBasedTriggeringPolicy`（单文件上限 100MB）+ `.gz` 自动压缩归档：
     - `logs/app.log`：INFO 及以上全量业务日志，统一字段格式 `%d{yyyy-MM-dd HH:mm:ss.SSS}|%-5level|%t|%X{traceId:-}|%X{userId:-}|%logger{36}|%msg%n`（管道符分隔，直接适配成员 D 的 `Apache Commons CSV` 日志分析 CLI）。
     - `logs/error.log`：`ThresholdFilter(level="ERROR", onMatch="ACCEPT", onMismatch="DENY")`，单独归档异常堆栈。
     - `logs/perf.log`：通过专属 Logger（如 `com.badminton.mes.perf`）或 `MarkerFilter(marker="PERF")` 专门记录接口耗时（`method|uri|status|durationMs`）、RMI 代理耗时、POI 导出耗时与 WebSocket 推送耗时，配套轻量 `OncePerRequestFilter` / `HandlerInterceptor` 采集 HTTP 请求耗时并写入 MDC `traceId` 与 `durationMs`。

### C2：Apache POI 多格式真实导出（`.xlsx` / `.docx` / `.pptx`）

1. **依赖引入（`backend-java/build.gradle`）**：
   - 引入 `org.apache.poi:poi-ooxml:5.3.0`（或当前稳定 5.x 版本）+ `org.apache.commons:commons-io`。
   - 确保运行环境无头模式可用（`java.awt.headless=true`），Ubuntu Docker 镜像或宿主机安装中文字体（如 `fonts-noto-cjk` 或 `fonts-wqy-zenhei`）以防 LibreOffice 渲染中文方块乱码。
2. **统一导出服务（`common/office/OfficeExportService`）**：
   - **Excel（`.xlsx`，`XSSFWorkbook` / `SXSSFWorkbook`）**：
     - 业务场景：**生产订单进度 + 计件工资汇总报表**。
     - 工艺亮点：多级合并表头（`CellRangeAddress`）、表头背景填充与边框样式、列宽自适应、数值千分位格式，以及**真实 Excel 公式**（如 `SUM(F4:F20)` 汇总合格产量与计件金额）。
   - **Word（`.docx`，`XWPFDocument`）**：
     - 业务场景：**单批次质量检验报告**（串联质检记录与不良明细）。
     - 工艺亮点：一级/二级标题段落、批次元信息摘要、动态生成检验项明细表（含加粗表头与状态标注）、质检结论与签字栏段落。
   - **PPT（`.pptx`，`XMLSlideShow`）**：
     - 业务场景：**羽毛球生产日报 / 周报摘要幻灯片**。
     - 工艺亮点：封面页（标题+周期+生成时间）、KPI 概览页（计划量/完工量/良率/安灯汇总卡片矩形块）、工序产量对比表格页、异常与改进建议页（共 4 页结构化幻灯片）。
3. **接口暴露（位于 `module/report/dashboard/DashboardExportController`）**：
   - `GET /api/report/dashboard/export/excel`
   - `GET /api/report/dashboard/export/word?batchNo=...`
   - `GET /api/report/dashboard/export/ppt`
   - 统一设置 `Content-Type` 与 `Content-Disposition: attachment; filename*=UTF-8''...`（利用 `Apache Commons IO` 安全流拷贝与临时资源关闭）。

### C3：Jackson 与 Fastjson2 双轨协同

1. **职责分工（答辩可清晰阐述架构取舍）**：
   - **Jackson 3（Spring Boot 4 默认 `tools.jackson.databind.ObjectMapper`）**：负责全部标准 HTTP REST API DTO 序列化/反序列化、全局日期时间格式与前端分页契约稳定性。
   - **Fastjson2（`com.alibaba.fastjson2:fastjson2:2.0.53`）**：通过 `common/json/Fastjson2Codec.java` 封装，专职处理两类高吞吐/外部异构场景：
     1. **大屏高频增量快照序列化**：`DashboardPushService` 每次通过 `/ws/dashboard` 推送时使用 `JSON.toJSONString(payload)` 减少高频对象分配与 GC 压力，并支持增量字段裁剪。
     2. **设备上报批量报文解析**：在 `module/integration/` 新增设备批量计数报文解析器（或 `DashboardDeviceTelemetryParser`），利用 Fastjson2 `JSONPath` / `TypeReference` 高性能解析外部设备批量 JSON 数组并做字段规范校验。

### C4：实时数据大屏展示（后端 + 前端 `/screen`）

#### 1. 后端实现（`backend-java/src/main/java/com/badminton/mes/module/report/dashboard/`）

- **连接与鉴权（零侵入现有 STOMP）**：
  - `DashboardWebSocketConfig implements WebSocketConfigurer`（`@EnableWebSocket`）：注册原生端点 `/ws/dashboard`，挂接 `DashboardHandshakeInterceptor`。
  - 握手鉴权：从 Query 参数 `?token=...` 或 Header `Authorization: Bearer ...` 提取 token（兼容浏览器原生 `new WebSocket(...)` 无法自定义 Header 的特性），调用已搬迁至 `common/security/` 的 `LoginSessionReader.resolve(token)` 完成鉴权并将 `LoginUser` 存入 WebSocket `attributes`。
  - `DashboardWebSocketHandler extends TextWebSocketHandler`：维护在线大屏连接池（`ConcurrentHashMap<String, WebSocketSession>`），支持心跳 `PING`/`PONG` 与广播发送。
- **聚合快照与增量推送**：
  - `DashboardSnapshotService`：基于现有 `ReportQueryRepository`、设备状态与安灯统计聚合大屏完整快照（核心 KPI、各工序产量、24 小时产出/良率曲线、不良品原因占比、设备稼动率、地域/产线分布数据），并借助 `Guava` `RateLimiter` 对高频刷新接口防抖限流、用 `ImmutableMap` 构建只读统计维度。
  - `DashboardPushService`：提供全量快照与基于版本/哈希比对的**增量变更负载**（`type: "FULL" | "DELTA"`, `changedSections`, `serverTime`），通过 `Fastjson2Codec` 序列化后广播。
  - **双驱动刷新机制**：
    1. **事件驱动（主路径，1–2 秒跳变）**：`DashboardRefreshMqConsumer`（`@ConditionalOnProperty(name = "mes.mq.enabled", havingValue = "true")`）监听 `dashboard.refresh` 队列，收到 `ReportApprovedEvent` 后立即重算快照并推送 `/ws/dashboard`。
    2. **定时兜底（默认 30s）**：在无 MQ 环境下保底刷新；同时保留 `POST /api/report/dashboard/mock-push`（仅管理员/dev）或由真实报工触发演示。
- **REST 概览与导出接口（`DashboardScreenController`）**：
  - `GET /api/report/dashboard/overview`：供 `/screen` 首屏秒级渲染（先 REST 渲染、再建 WS 增量订阅）。

#### 2. 前端实现（`frontend-web/src/views/screen/`）

- **路由注册（`frontend-web/src/router/`）**：
  - 新增顶级全屏路由 `/screen`（不嵌套 `BasicLayout`，无侧边栏/顶栏，保留登录守卫与角色校验），并在工作台/看板菜单提供“进入实时大屏”跳转入口。
- **视觉与布局架构（`1920×1080` 自适应缩放）**：
  - `ScreenContainer.vue`：基于 `transform: scale(...)` 的等比自适应容器（居中留黑边或铺满，严格 `overflow: hidden` 无滚动条），支持右上角一键全屏、WS 连接状态指示灯、实时时钟与 **POI 一键导出下拉菜单（Excel / Word / PPT）**。
- **大屏数据板块（ECharts 6.1.0）**：
  - **顶部 5 项核心 KPI 指标卡**：当日计划量、实时完工量、整体良率（%）、在线设备数、待处理安灯数（数字跳变过渡动画）。
  - **4 类核心统计图表**：
    1. **各工序产量对比柱状图**（计划 vs 实绩双柱 + 达成率提示）。
    2. **24 小时产出与良率双轴折线图**（左侧柱/折线产出、右侧百分比良率）。
    3. **不良品原因占比环形图**（空心环图 + 图例百分比 + 中心总不良数）。
    4. **设备综合稼动率仪表盘**（Gauge + 在线/停机/维护状态徽标）。
  - **中心主视觉地图（GeoJSON）**：
    - 在 `frontend-web/src/views/screen/assets/` 存放本地化的标准中国/华东区域 GeoJSON（避免运行期依赖外部 CDN 请求），通过 `echarts.registerMap('mes-china', geoJson)` 注册。
    - 展示**羽毛球成品订单发往全国各省市流向飞线图 + 产线基地脉冲散点（`effectScatter`）**，鼠标悬浮展示对应区域发货量/在制关联批次详情。
- **原生 WebSocket 客户端（`useDashboardSocket.ts`）**：
  - 连接 `ws(s)://<host>/ws/dashboard?token=<accessToken>`，支持指数退避断线重连（2s → 5s → 10s）、心跳保活（每 25s 发 `PING`）与增量字段局部合并更新，仅刷新发生变化的 ECharts 实例。

### 选做组件复用落点汇总（A + C 合计覆盖 ≥ 3 个）

| 组件库 | 归属任务 | 真实业务落点 |
| :--- | :--- | :--- |
| **`Apache Commons Lang3`** | 任务 A | `rmi-service` / `common/mq/` 报文字段空值安全校验（`StringUtils`、`Validate`）、工单/流水编码拼接 |
| **`Apache Commons IO`** | 任务 C | `common/office/` 导出流拷贝、临时缓冲清理与文件名安全编码（`IOUtils`） |
| **`Google Guava`** | 任务 A + C | A：`common/mq/` 消费端近期 `eventId` 局部防重缓存（`CacheBuilder`）与参数校验（`Preconditions`）；C：大屏聚合接口频控限流（`RateLimiter`）与不可变维度映射（`ImmutableMap`） |

---

## 7. Git 分支协作与各 Gate 验收自检清单

### 7.1 `phase-A` 分支工作流

1. 日常开发均在本地/远端 `phase-A` 分支进行，按小步功能拆分提交；提交遵循 `<type>(phase1-gate{N}): <简述>` 格式。
2. 当 `main` 合入 B 或 D 的最新改动后，在 `phase-A` 及时同步：
   ```bash
   git fetch origin
   git rebase origin/main
   ```
3. 按 Gate 向 `main` 提交 PR / 合入前，务必执行越界与测试双检：
   ```bash
   cd backend-java && ./gradlew test
   git diff --stat origin/main...HEAD
   ```
   确认改动清单全部落在任务 A 与任务 C 指定目录内，不误动 B/D 独占目录。

### 7.2 分阶段验收命令速查

| Gate | 核心验证命令 / 观察指标 |
| :--- | :--- |
| **G0（会话搬迁）** | `cd backend-java && ./gradlew test && ./gradlew compileJava`；`grep -rn "system.dal.redis.LoginSessionRedisDAO" --include="*.java" .` 无输出 |
| **G1（Log4j2）** | `./gradlew dependencies --configuration runtimeClasspath \| grep -i logback` 无输出；启动后 `ls -l logs/` 存在 `app.log`、`error.log`、`perf.log` |
| **G2（编排+MQ骨架）** | `docker compose -f deploy/phase1/docker-compose.phase1.yml ps` 全 `healthy`；确认 `mysql` / `nginx` 为目录挂载 |
| **G3（RMI）** | 切换 `mes.wage.calc.mode=local` 与 `rmi` 计算同周期工资结果 `diff` 无差异；`app.log` 出现 `[RMI 调用]` 代理耗时记录；计件规则查询日志落 `MASTER` |
| **G4（WebService）** | `http://127.0.0.1:18081/mes-ws/services/workOrder?wsdl` 与 `18082` 均返回 `200`；`wsimport` 客户端调用 `createWorkOrder` 成功落库 |
| **G5（MQ+大屏+POI）** | 提交现场报工后 1–2 秒内 `/screen` 大屏数字与图表自动跳变；RabbitMQ `15672` 可见 `wage.work_record` 消费及异常后 `mes.completion.erp.dlq` 堆积；`.xlsx` / `.docx` / `.pptx` 在 LibreOffice 正常打开无乱码 |
| **G6（rag+分布式锁）** | `curl :18094/api/rag/conversations` 正常；`rag-service` 与 `backend-1` 同步重启无 Flyway 抢锁；双实例下安灯定时扫描同一周期仅 1 个实例获得锁并执行 |
