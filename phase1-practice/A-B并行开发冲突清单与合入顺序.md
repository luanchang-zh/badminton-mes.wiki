# A/B 并行开发冲突清单与合入顺序约定

> 适用项目：羽毛球 MES 系统（`badminton-mes`）第一阶段实训
> 配套文档：[第一阶段任务规划与四人分工.md](./第一阶段任务规划与四人分工.md)（下文简称「主规划」）
> 适用成员：**成员 A**（分布式重构 + 服务拆分 + 容器基建）、**成员 B**（存储 + 性能 + 只读服务），成员 C / D 作为验证方

---

## 目录

- [1. 这份文档解决什么问题](#1-这份文档解决什么问题)
- [2. 先后关系](#2-先后关系)
  - [2.1 A 阻塞 B](#21-a-阻塞-b)
  - [2.2 B 阻塞 A](#22-b-阻塞-a)
  - [2.3 上游阻塞：C 的 build.gradle](#23-上游阻塞c-的-buildgradle)
- [3. 七个冲突点与处置](#3-七个冲突点与处置)
- [4. 合入主分支的分批计划（Gate）](#4-合入主分支的分批计划gate)
  - [4.1 Gate 总览](#41-gate-总览)
  - [4.2 Gate 0：会话基础设施搬迁（W1 第 1 天）](#42-gate-0会话基础设施搬迁w1-第-1-天)
  - [4.3 Gate 1：Log4j2 依赖基线（W1 第 3 天）](#43-gate-1log4j2-依赖基线w1-第-3-天)
  - [4.4 Gate 2：容器编排与跨进程契约（W1 第 5 天）](#44-gate-2容器编排与跨进程契约w1-第-5-天)
    - [4.4.1 挂载验证：B 新增配置不需 A 改 compose](#441-挂载验证b-新增配置不需-a-改-compose)
  - [4.5 Gate 3：能力骨架（W2 末）](#45-gate-3能力骨架w2-末)
  - [4.6 Gate 4：对外服务与负载均衡（W3 末）](#46-gate-4对外服务与负载均衡w3-末)
  - [4.7 Gate 5：MQ 主链路与只读服务拆分（W4 末）](#47-gate-5mq-主链路与只读服务拆分w4-末)
  - [4.8 Gate 6：知识库拆分与性能数据（W5 末）](#48-gate-6知识库拆分与性能数据w5-末)
  - [4.9 Gate 7：冻结（W6）](#49-gate-7冻结w6)
- [5. 分支与提交规范](#5-分支与提交规范)
  - [5.4 一个 Gate 内的拆分提交](#54-一个-gate-内的拆分提交)
- [6. 三条纪律](#6-三条纪律)

---

## 1. 这份文档解决什么问题

主规划按「目录所有权」把 A 和 B 的工作切开，消除了大部分冲突。但还剩两类问题它没有回答：

1. **谁等谁**：A 的某些产出是 B 的输入（反之亦然），排期表上看不出来，实际会互相卡住。
2. **什么时候可以合**：如果两个人各自在分支上开发 6 周，最后一次性合并，冲突量会爆炸，且无法定位问题是哪次改动引入的。

本文件的答案是一套 **Gate（准入检查点）机制**：

> **每个 Gate 未通过，不许开始下一阶段的编码。**

这一条不是流程洁癖，而是三个具体收益：

- **小切口先合**：影响面最大但改动最小的两件事（会话搬迁、日志依赖）最先合进 `main`，后面所有人都在一个稳定基线上开发；
- **冲突提前暴露**：`application.yml`、`build.gradle` 这类共享文件的冲突在最容易解决的时候（改动还少）出现；
- **回滚粒度可控**：任何一次合入出问题，只回退一个 Gate，不影响其他 Gate 的成果。

---

## 2. 先后关系

### 2.1 A 阻塞 B

| # | A 的前置动作 | 完成时间 | B 依赖它做什么 | 代码依据 |
| :-- | :--- | :--- | :--- | :--- |
| 1 | `LoginSessionRedisDAO` + 5 个登录 Key 常量搬到 `common/security/` | W1 第 1 天 | `ReportServiceApplication` 的 `scanBasePackages` 只含 `common` + `module.report`，扫不到 `system` 包 → `AuthInterceptor` 拿不到 `LoginSessionReader` 实现 → 所有 `/api/**` 返回 500 | `LoginSessionRedisDAO implements LoginSessionReader`，但实现在 `module/system/dal/redis/` |
| 2 | compose 15 容器骨架 + **环境变量约定表** | W1 第 5 天 | B 才能启动 `mysql-master` / `mysql-slave` / `memcached` / `nginx-lb`。`report-service` 的服务块由 A 写在 compose 里，B 必须提前提供 `SPRING_PROFILES_ACTIVE=report`、从库 JDBC URL、端口等变量 | `deploy/phase1/docker-compose.phase1.yml` |
| 3 | `common/mq/` 骨架 + **事件 DTO 与队列命名冻结** | W1 第 5 天 | B 的 `report-service` 消费端要按 A 定义的 JSON 结构反序列化 `dashboard.refresh` 消息；字段名一改，消费端就要改 | 主规划 2.7.2 主链路 |
| 4 | `WageSettlementServiceImpl` 注入类型改 1 行并冻结 | W2 | B 之后不再动这个文件，避免与 A 的行级冲突 | 构造器注入 `WageSettlementCalculator` → `WageCalculationStrategy` |

> **第 1 条是唯一的硬阻塞。** B 的 `report-service` 拆分（W4 核心交付）在验收上完全依赖它。B 在 W1 只能做「骨架 + 配置文件」，不能做「启动验证」。

### 2.2 B 阻塞 A

| # | B 的前置动作 | 完成时间 | A 依赖它做什么 | 说明 |
| :-- | :--- | :--- | :--- | :--- |
| 5 | MySQL 主从容器就绪 + 复制跑通（**从库表结构靠 binlog 重放获得，不从库跑 Flyway**） | W1~W2 | A 的 `webservice-tomcat`（W3）是**独立数据源直连从库的独立进程**，从库没表就查不到数据 | 从库若自己执行 Flyway DDL，会生成主库没有的本地 GTID，导致 `SOURCE_AUTO_POSITION=1` 复制异常。正解：主库跑 Flyway → DDL 进 binlog → 从库 `START REPLICA` 后重放获得表结构。验证步骤见 [4.4 节](#44-gate-2容器编排与跨进程契约w1-第-5-天) |
| 6 | 读写分离路由接线完成 | W2 末 | A 在 W4 联调「报工 → 计件工资」时，需要证明工资相关查询确实走从库 | A 不必等 B 就能写代码，但**联合验收必须 B 先完成** |

> **关于 `rmi-service` 的数据源**：它连**主库**（计件规则决定工资金额，不能容忍主从延迟），因此不依赖从库就绪，只依赖 B 的 `mysql-master` 可用即可 —— 详见 [3.3](#33--冲突-3计件规则读取路径不一致技术隐患)。

### 2.3 上游阻塞：C 的 build.gradle

`backend-java/build.gradle` 的 Log4j2 全局 exclude（`exclude group: 'org.springframework.boot', module: 'spring-boot-starter-logging'`）由 **C** 在 W1 第 3 天完成。

- A 要加 `spring-boot-starter-amqp`
- B 要加 `xmemcached` / `commons-pool2`

**两人都必须等 C 改完再动 `build.gradle`**，否则三个人在三处改同一个 `configurations` 块。

> A 还有一层额外风险：`spring-boot-starter-amqp` 会间接带入自己的 logging 依赖。A 加完必须自己跑一次 `./gradlew test`，不能只依赖 C 的验证。

---

## 3. 七个冲突点与处置

### 3.1 🔴 冲突 1：`deploy/phase1/` 归属（最高危）

**问题**：原方案把 `deploy/phase1/` 整个目录判给 A，但 B 要写 `mysql/master.cnf`、`slave.cnf`、`nginx/lb-*.conf`。两人会往同一目录写文件；更严重的是 compose 是**单个文件**，B 一旦进去改 `mysql` 块的 `command` / `volumes`，必然与 A 撞车。

**处置：目录三级细分 + 目录级挂载**

| 路径 | 归属 | 说明 |
| :--- | :--- | :--- |
| `deploy/phase1/docker-compose.phase1.yml` | **A 独占** | B 永不编辑 |
| `deploy/phase1/*.sh` | **A 独占** | `start-phase1.sh` / `stop-phase1.sh` |
| `deploy/phase1/mysql/master/` | **B 独占** | 只挂给 `mysql-master` 的 `/etc/mysql/conf.d` |
| `deploy/phase1/mysql/slave/` | **B 独占** | 只挂给 `mysql-slave` 的 `/etc/mysql/conf.d` |
| `deploy/phase1/mysql/init/` | **B 独占** | 只挂给 `mysql-master` 的 `/docker-entrypoint-initdb.d` |
| `deploy/phase1/nginx/`（`lb-*.conf`）、`deploy/phase1/nginx/conf.d/` | **B 独占** | A 挂载 `./nginx/conf.d:/etc/nginx/conf.d:ro` |

> **硬约束**：A 写 compose 时**必须用目录级 volume 挂载，不能用单文件挂载**。单文件挂载会导致「B 每加一个配置就要找 A 改 compose」，等于变相共享文件。

#### 为什么 `mysql/` 必须再分子目录（不然主从起不来）

MySQL 的 `/etc/mysql/conf.d/*.cnf` 是**按文件名字母序全部加载**。若把 `master.cnf` 和 `slave.cnf` 平铺在同一目录并整目录挂给两个容器：

```text
master.cnf  → server-id = 1
slave.cnf   → server-id = 2   ← 字母序在后，覆盖前面的值
```

结果**两个容器都是 `server-id = 2`**，复制当场失败，且报错只表现为 `Replica_IO_Running: No`，极难定位。

正确布局：

```text
deploy/phase1/mysql/
├── master/master.cnf          # 只挂给 mysql-master
├── slave/slave.cnf            # 只挂给 mysql-slave
├── init/01-replication.sql    # 只挂给 mysql-master
└── README.md
```

对应 compose 片段（A 按此写）：

```yaml
  mysql-master:
    volumes:
      - mysql-master-data:/var/lib/mysql
      - ./mysql/master:/etc/mysql/conf.d:ro
      - ./mysql/init:/docker-entrypoint-initdb.d:ro

  mysql-slave:
    volumes:
      - mysql-slave-data:/var/lib/mysql
      - ./mysql/slave:/etc/mysql/conf.d:ro
      # 从库不挂 init：它不建 repl 账号，表结构靠 binlog 重放获得
```

这样仍然满足「B 加文件不用 A 改 compose」——往 `mysql/master/` 里加 `zz-tuning.cnf` 无需改 compose，G2 的挂载验证照样通过。

### 3.2 🔴 冲突 2：`WageSettlementServiceImpl` / `WageSettlementCalculator`

**问题**：

- A（W2）要改 `WageSettlementServiceImpl` 的构造器注入类型（1 行）；
- B（W2）想让计件规则查询走 Memcached，而规则查询入口是 `WageSettlementCalculator.calculate()` → `ruleRepository.findCandidates(...)`。B 最自然的改法就是往 `WageSettlementCalculator` 里加缓存逻辑——**而这个类正是 A 的 `local` 实现要委托的对象**。

**处置**：

| 文件 | 归属 | 约束 |
| :--- | :--- | :--- |
| `WageSettlementServiceImpl.java` | **A**（W2 改 1 行后冻结） | B 之后不动 |
| `WageSettlementCalculator.java` | **B 也不动** | 由 A 的 `LocalWageCalculationStrategy` 委托调用，一行不改 |
| 计件规则缓存 | **B** 下沉到 `PieceRateRuleRepository` 层 | 用 Repository 装饰器或包装类实现，绝不进 `WageSettlementCalculator` |

这样 A 的 RMI 路径和 B 的缓存路径完全独立，互不干涉。

### 3.3 🟡 冲突 3：计件规则读取路径不一致（技术隐患）

**问题**：若 A 的 `rmi-service` 走从库读 `wage_piece_rate_rule`，而 B 的 Memcached 在主/从库之上又加了一层缓存，两条路径的「规则版本」可能不同，**同一批报工在不同时刻可能算出不同金额**。

**处置：`rmi-service` 的计件规则查询连主库，不加缓存。**

理由（要能答辩讲出来）：

1. 计件规则直接决定工资金额，**金额准确性优先于读压力**；
2. 规则量小（`wage_piece_rate_rule` 按工序分组，通常几十到几百条），主库压力可忽略；
3. 规则只在工艺工程师维护时变更，读频率远低于报工数据，不值得为它引入主从延迟风险。

`rmi-service` 只有一个职责（计件核算），因此**整个服务连主库，不做双数据源**——多配一个从库 DataSource 只会让「哪条路径算了什么」变得难以验证。若后续要给它加报表类只读查询，那部分再单独走从库。

#### 这条结论对 B 的直接影响（必须知道）

B 的读写分离演示样本**不能用计件规则查询**——它永远命中 `MASTER`，看起来像「读写分离没生效」，实际是设计如此。改用下面两个样本：

| 演示样本 | 路径 | 为什么合适 |
| :--- | :--- | :--- |
| 报表实时产量 | `GET /api/report/realtime_production` | 纯只读、`@Transactional(readOnly = true)`、`report-service` 直连从库 |
| 工单分页 | `GET /api/production/work_orders/page` | 数据量大、读多写少，能体现从库减压效果 |

答辩时如果老师问「为什么计件规则不走从库」，回答：**「计件规则决定工资金额，主从延迟会导致同一批报工算出不同金额。规则表只有几百条，主库压力可以忽略，所以这里用准确性换读压力。」**

### 3.4 🟡 冲突 4：`application.yml` 相邻追加

**问题**：A 加 `mes.mq.*` / `mes.wage.calc.mode` / `mes.erp.mode`，B 加 `mes.cache.*` / `mes.datasource.*`，同一文件同一片区域。

**处置**：按前缀分块、块间空行、只追加不重排。**块顺序一次定死，谁都不许插到别人块中间**：

```yaml
mes:
  security: ...       # 已存在，不动
  mq: ...             # A
  wage:               # A
    calc:
      mode: local
  erp:                # A（在既有的 erp 块内加 rmi 取值）
  cache: ...          # B
  datasource: ...     # B
  report: ...         # 已存在，不动
```

`server.compression.*`（C 的）在 `server:` 块内，与 `mes:` 块天然分离。

### 3.5 🟡 冲突 5：DataSource bean 拓扑（影响全部测试）

**问题**：B 引入 `LazyConnectionDataSourceProxy` 包住 `RoutingDataSource`，会改变 DataSource bean 的装配结构。即使用开关默认关闭，如果实现方式是「Proxy → Routing → 单库」的链路，测试里的 `@DataJpaTest` / H2 配置可能受影响。

**处置**：

1. **开关关闭时必须保持原 bean 拓扑** —— 直接把原始 DataSource 交给 JPA，不做任何包装；
2. 用 `@ConditionalOnProperty` 在**配置类级别**分流，而不是在 bean 内部用 `if` 判断；
3. A 在提测时一并验证，不能只由 B 自测。

### 3.6 🟢 冲突 6：`build.gradle`

C 主导、A/B 只追加，冲突面小。唯一风险是 A 的 `spring-boot-starter-amqp` 会间接带入 logging 依赖，如果 C 的 exclude 写得不够全局，A 引入后会重新出现 SLF4J 多绑定。

**处置**：A 加完依赖后**必须自己跑一次 `./gradlew test`**。

### 3.7 🟢 冲突 7：跨模块 service 文件

| 文件 | A 的用途 | B 的用途 | 归属 |
| :--- | :--- | :--- | :--- |
| `SceneCompletionOrderServiceImpl` | MQ 场景②：`audit()` 里替换同步 `publishApproved` | 无 | **A 独占** |
| `WageWorkRecordServiceImpl` | MQ 场景①：消费端调 `importRecords(reqVO, operatorId)` 重载 | 若有缓存需求走 `dal` 层 | **A 独占** |
| `WorkOrderServiceImpl` | 无 | 缓存失效调用点 | **B 独占** |
| `ErpRmiDataSource`（新增） | 实现已有 `ErpDataSource` 策略接口 | 无 | **A 独占** |

**结论**：真正的高风险文件只有两个——`WageSettlementServiceImpl`（已冻结）和 `application.yml`（分块）。其余全部靠目录隔离即可。

---

## 4. 合入主分支的分批计划（Gate）

### 4.1 Gate 总览

| Gate | 时间 | 提交人 | 合并内容 | 能否跳过 |
| :--- | :--- | :--- | :--- | :--- |
| **G0** | W1 第 1 天 | A | 会话基础设施搬迁 | ❌ 不可 |
| **G1** | W1 第 3 天 | C | Log4j2 依赖基线 | ❌ 不可 |
| **G2** | W1 第 5 天 | A + B | 容器编排 + 跨进程契约 | ❌ 不可 |
| **G3** | W2 末 | A、B 各一次 | RMI 骨架 / 读写分离 + 缓存 | ❌ 不可 |
| **G4** | W3 末 | A、B 各一次 | WebService WAR + 2 Tomcat / Nginx 三算法 | ❌ 不可 |
| **G5** | W4 末 | A、B | MQ 场景①② / `report-service` 拆分 | ❌ 不可 |
| **G6** | W5 末 | A、B | `rag-service` 拆分 / Neo4j + 压测数据 | ⚠️ 可合并 |
| **G7** | W6 | 全员 | 冻结演示分支 | — |

> **G0 与 G1 是「小切口优先」策略**：影响面最大、改动最小的两件事最先合，让后面所有人都在稳定基线上开发。G2 之后才开始按功能分批。

---

### 4.2 Gate 0：会话基础设施搬迁（W1 第 1 天）

**提交人**：A（单独提交，不与任何其他改动混在一起）

**合并内容**：

1. `LoginSessionRedisDAO` 从 `module/system/dal/redis/` 移到 `common/security/`；
2. 5 个登录 Key 常量（`LOGIN_TOKEN` / `LOGIN_USER_INDEX` / `LOGIN_SESSION_TTL` / `LOGIN_FAIL` / `LOGIN_FAIL_TTL`）从 `SystemRedisKeyConstants` 拆到 `common/security/LoginRedisKeyConstants`；
3. 修正全部 import（约 6~8 处）；
4. `SystemRedisKeyConstants` 保留其余非常量，只删登录部分。

**准入条件（必须全部满足才可合并）**：

```bash
# 1. 现有全部测试通过（181 个测试源文件）
cd backend-java && ./gradlew test

# 2. 编译无警告残留（未使用的旧 import）
./gradlew compileJava

# 3. 全仓库搜索确认无残留引用
cd .. && grep -rn "system.dal.redis.LoginSessionRedisDAO" --include=*.java .
# 期望：无输出
```

**验证人**：D（跑一次登录接口，确认会话写入与读取正常）

**失败处置**：`git revert` 这一个 commit 即可，不影响其他工作。

**为什么单独成一个 Gate**：这是全局阻塞项，但改动本身只有「移文件 + 改 import」。如果它和别的改动混在一起合，出问题不好定位；单独合则一眼能看全。

---

### 4.3 Gate 1：Log4j2 依赖基线（W1 第 3 天）

**提交人**：C（单独提交）

**合并内容**：

1. `build.gradle` 加全局 exclude + `spring-boot-starter-log4j2`；
2. `resources/log4j2-spring.xml`（`app.log` / `error.log` / `perf.log` 三档，按天滚动）。

**准入条件**：

```bash
cd backend-java

# 1. 依赖树中确认没有 logback
./gradlew dependencies --configuration runtimeClasspath | grep -i logback
# 期望：无输出

# 2. 全部测试通过（日志格式变化可能破坏断言）
./gradlew test

# 3. 启动一次，确认三个日志文件生成
./gradlew bootRun &
sleep 30 && ls -l logs/
# 期望：app.log / error.log / perf.log 均存在
```

**验证人**：D（确认日志格式可被后续 CSV 工具解析）

**失败处置**：`git revert`。**此 Gate 未通过时，A 和 B 不许加任何新依赖。**

---

### 4.4 Gate 2：容器编排与跨进程契约（W1 第 5 天）

**提交人**：A、B **各提交一次**（A 先合，B 后合）

**A 的合并内容**：

1. `deploy/phase1/docker-compose.phase1.yml`（15 容器，含 B 与 C 的服务块，**用目录级挂载**）；
2. `start-phase1.sh` / `stop-phase1.sh`；
3. `common/mq/DomainEventPublisher` + 配置类（`@ConditionalOnProperty("mes.mq.enabled")`，默认关）；
4. **MQ 事件 DTO 与队列命名冻结**（这是 B 的消费端契约）；
5. `application.yml` 的 `mes.mq.*` 块。

**B 的合并内容**：

1. `deploy/phase1/mysql/master/master.cnf`、`deploy/phase1/mysql/slave/slave.cnf`、`deploy/phase1/mysql/init/01-replication.sql`、`deploy/phase1/mysql/README.md`；
2. `deploy/phase1/nginx/lb-*.conf`（三套，此时可以是初版）、`deploy/phase1/nginx/conf.d/.gitkeep`；
3. `common/datasource/`、`common/cache/` 空骨架（`@ConditionalOnProperty`，默认关）；
4. `application.yml` 的 `mes.cache.*` / `mes.datasource.*` 块。

> **B 的这项可以提前单独合入**：`deploy/phase1/` 下的配置文件是纯新增文件、位于 B 独占目录、不涉及任何共享文件的改动，因此**不必等 G0/G1**，可在 W1 第 1~2 天合入，让 A 能立刻写 compose。拆分方式见 [5.4 拆分提交](#54-一个-gate-内的拆分提交)。

**准入条件**：

```bash
cd deploy/phase1

# 1. 全部容器 healthy
docker compose -f docker-compose.phase1.yml ps
# 期望：所有服务 STATUS 为 healthy（neo4j 可除外）

# 2. 从库复制正常
docker compose exec mysql-slave mysql -uroot -p"$MYSQL_ROOT_PASSWORD" \
  -e "SHOW REPLICA STATUS\G" | grep -E "Replica_IO_Running|Replica_SQL_Running"
# 期望：两个都是 Yes

# 3. report-service 骨架能启动且鉴权通过（验证 G0 生效）
docker compose up -d report-service
curl -s http://127.0.0.1:18093/api/report/realtime_production | head -c 200
# 期望：返回 401（未带 token）而不是 500（bean 找不到）

# 4. 开关全关时测试仍绿
cd ../../backend-java && ./gradlew test
```

**验证人**：D（按手册在干净机器上按同样步骤跑一次）

**为什么这个 Gate 关键**：A 和 B 的 compose 与配置文件在这里第一次汇合。**目录级挂载的约定必须在这一步验证生效**，验证步骤见下节。

#### 4.4.1 挂载验证：B 新增配置不需 A 改 compose

这一步必须在 G2 当场做，不能推迟——如果 A 用了单文件挂载，问题会潜伏到 W2 才爆发。

```bash
cd deploy/phase1

# ① 确认 compose 用的是目录挂载，不是单文件挂载
grep -A4 "mysql-master:" docker-compose.phase1.yml | grep -E "\.cnf|mysql/"
# 期望：出现 "./mysql/master:/etc/mysql/conf.d:ro"
# 失败：出现 "./mysql/master/master.cnf:/etc/mysql/conf.d/master.cnf" （单文件挂载，必须整改）

# ② B 往自己的子目录新增一个配置片段（模拟真实场景：给从库加慢查询阈值）
cat > mysql/slave/zz-gate2-test.cnf <<'EOF'
[mysqld]
long_query_time = 0.5
EOF

# ③ 只重启 mysql-slave，不碰 compose
docker compose -f docker-compose.phase1.yml restart mysql-slave

# ④ 确认新配置已生效
docker compose -f docker-compose.phase1.yml exec mysql-slave \
  mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SHOW VARIABLES LIKE 'long_query_time';"
# 期望：Value = 0.500000

# ⑤ 清理测试文件
rm mysql/slave/zz-gate2-test.cnf
docker compose -f docker-compose.phase1.yml restart mysql-slave

# ⑤.1 确认 server-id 没被对方配置覆盖（分目录的根本目的）
docker compose -f docker-compose.phase1.yml exec mysql-master \
  mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SELECT @@server_id;"
# 期望：1
docker compose -f docker-compose.phase1.yml exec mysql-slave \
  mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SELECT @@server_id, @@read_only;"
# 期望：2, 1

# ⑥ Nginx 同理验证
cat > nginx/lb-zz-test.conf <<'EOF'
# gate2 挂载连通性测试，内容不重要
EOF
docker compose -f docker-compose.phase1.yml exec nginx-lb ls /etc/nginx/conf.d/
# 期望：能看到 lb-zz-test.conf
rm nginx/lb-zz-test.conf
```

**通过标准**：步骤 ③ 与 ⑥ 全程**没有编辑 `docker-compose.phase1.yml`**，新配置依然生效。

**不通过时**：A 必须把单文件挂载改成目录挂载，重新提交。这个整改很便宜（改 compose 几行），但拖到 W2 之后就会演变成「B 每次改配置都要找 A」的持续摩擦。

**失败处置**：A 的部分与 B 的部分**分别回退**（因为是两次提交），保留能跑的那一半。

---

### 4.5 Gate 3：能力骨架（W2 末）

**提交人**：A、B 各提交一次

**A 的合并内容**：

1. `rmi-service/` 独立模块（`WageCalculationRemoteService` + 服务端 + Registry 启动）；
2. `WageCalculationRemotePort` 接口 + `Local` / `Rmi` 两实现；
3. `WageSettlementServiceImpl` 注入类型改 1 行（**改完即冻结**）；
4. `RmiInvocationMonitor` 动态代理；
5. `ErpModeValidator.SUPPORTED_MODES` 加 `rmi`。

**B 的合并内容**：

1. 读写分离路由接线（开关可开）；
2. Memcached 客户端 + 2 个热点（工艺路线、产品基础资料）；
3. 计件规则缓存**下沉到 `PieceRateRuleRepository` 层**（不碰 `WageSettlementCalculator`）。

**准入条件**：

```bash
cd backend-java

# 1. 开关全关时测试绿（关键：证明改造没有破坏原有行为）
./gradlew test

# 2. RMI：两种模式结果一致
curl -s -X POST http://127.0.0.1:18091/api/wage/settlements/calculate \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"periodStart":"2026-07-01","periodEnd":"2026-07-31"}' > /tmp/local.json
# 切换 mes.wage.calc.mode=rmi 重启后重复一次 > /tmp/rmi.json
diff <(jq -S .data /tmp/local.json) <(jq -S .data /tmp/rmi.json)
# 期望：无差异

# 3. RMI 日志出现代理记录
grep "RMI 调用" logs/app.log | tail -3

# 4. 读写分离真实性：从库 read_only 下只读接口仍成功
docker compose -f ../deploy/phase1/docker-compose.phase1.yml exec mysql-slave \
  mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SET GLOBAL read_only=ON;"
curl -s "http://127.0.0.1:18091/api/production/work_orders/page?pageNo=1&pageSize=10" \
  -H "Authorization: Bearer $TOKEN" | head -c 200
# 期望：正常返回数据（证明读走了从库）

# 5. 确认计件规则查询在 MASTER（设计如此，不是 bug）
grep "wage_piece_rate_rule" logs/app.log | grep -E "MASTER|SLAVE" | tail -3
# 期望：MASTER。若出现 SLAVE 说明 A 配错了数据源

# 6. 缓存命中日志
grep "Memcached" logs/app.log | tail -5

# 7. 恢复从库可写（不能忘，否则影响后续 Gate）
docker compose -f ../deploy/phase1/docker-compose.phase1.yml exec mysql-slave \
  mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SET GLOBAL read_only=OFF;"
```

> **读写分离的演示样本只能用这两个**：「报表实时产量」与「工单分页」。**计件规则查询永远命中 `MASTER`**（第 5 步已验证），拿它当读写分离样本会误判成「没生效」。原因见 [3.3](#33--冲突-3计件规则读取路径不一致技术隐患)。
>
> **第 7 步不能忘**：忘了恢复 `read_only=OFF`，后续手工写入从库会失败，G4 之后的主从验证会出现意外报错。

**验证人**：D（两项各跑一次，截图归档到 `reports/01` 与 `reports/02`）

**失败处置**：A 与 B 分别回退。**注意**：若 A 的改动已合入且 B 的改动待合，B 必须先把 `main` 最新代码拉到本地重跑测试，再提交。

---

### 4.6 Gate 4：对外服务与负载均衡（W3 末）

**提交人**：A、B 各提交一次

**A 的合并内容**：

1. `webservice-tomcat/` Maven 模块 → `mes-ws.war`；
2. `MesWorkOrderWebService` + `BackendApiClient`；
3. compose 中 `tomcat-1` / `tomcat-2` 的 WAR 挂载。

**B 的合并内容**：

1. Nginx 三算法配置定稿；
2. `X-Upstream-Addr` 响应头注入；
3. compose 中 `backend-1` / `backend-2` 双实例可用。

**准入条件**：

```bash
# 1. 两个端口都能打开 WSDL
curl -s -o /dev/null -w "%{http_code}\n" "http://127.0.0.1:18081/mes-ws/services/workOrder?wsdl"
curl -s -o /dev/null -w "%{http_code}\n" "http://127.0.0.1:18082/mes-ws/services/workOrder?wsdl"
# 期望：都是 200

# 2. wsimport 生成客户端并真实调用
wsimport -keep -p com.badminton.ws.client \
  http://127.0.0.1:18081/mes-ws/services/workOrder?wsdl

# 3. 三种负载算法切换验证
for algo in round-robin least-conn ip-hash; do
  cp deploy/phase1/nginx/lb-$algo.conf deploy/phase1/nginx/conf.d/active.conf
  docker compose -f deploy/phase1/docker-compose.phase1.yml exec nginx-lb nginx -s reload
  for i in $(seq 5); do
    curl -s -o /dev/null -D - http://127.0.0.1:18080/api/system/auth/registration_roles \
      | grep -i "X-Upstream-Addr"
  done
  echo "--- $algo done ---"
done
# 期望：round-robin 交替出现两个节点；ip-hash 固定同一节点

# 4. 开关全关时测试仍绿
cd backend-java && ./gradlew test
```

**验证人**：D（三种算法各留 5 次请求的响应头截图）

**失败处置**：分别回退。Nginx 配置回退只需换回上一版 `active.conf`，不影响代码。

---

### 4.7 Gate 5：MQ 主链路与只读服务拆分（W4 末）

**提交人**：A、B 各提交一次（**建议 A 先合，B 后合**）

**A 的合并内容**：

1. MQ 场景①：报工审核 → `wage.work_record` 队列 → `backend-api` 消费调 `importRecords(reqVO, operatorId)`；
2. MQ 场景②：完工审核 → `mes.completion.erp.queue` + DLQ；
3. 消费端 `operatorId` 从消息体取（不伪造 ThreadLocal）。

**B 的合并内容**：

1. `ReportServiceApplication` + `application-report.yml`；
2. 3 处 JPA → 裸 SQL（`RepairDefectSourceProvider`、`ProductTraceServiceImpl`）；
3. `report-service` 消费 `dashboard.refresh` 队列。

**准入条件**：

```bash
# 1. 开关全开时全链路通
./gradlew test

# 2. 报工 → 计件工资（场景①）
curl -s -X POST http://127.0.0.1:18091/api/scene/work_reports \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"requestNo":"GATE5-001","dispatchDetailId":1,...}'
sleep 2
docker compose -f deploy/phase1/docker-compose.phase1.yml exec rabbitmq \
  rabbitmqctl list_queues name messages messages_consumed
# 期望：wage.work_record 的 messages_consumed 增长，messages 归零

# 3. DLQ 可堆积（故意让消费者抛错一次）
docker compose -f deploy/phase1/docker-compose.phase1.yml exec rabbitmq \
  rabbitmqctl list_queues name messages | grep dlq

# 4. report-service 独立启动且接口可用
curl -s "http://127.0.0.1:18093/api/report/realtime_production" \
  -H "Authorization: Bearer $TOKEN" | head -c 300

# 5. 报工后大屏 2 秒内跳变（D 人工观察 + 截图）
```

**验证人**：D（这是全组唯一一次联合验收，A/B/C 三方同时在场）

**失败处置**：**先回退 B，再排查 A**。理由：`report-service` 是新进程，出问题容易隔离；MQ 链路涉及主后端，回退影响面大。

**为什么 A 先合**：B 的消费端依赖 A 的事件 DTO（G2 已冻结，但实现细节可能微调）。A 先合能让 B 对着真实消息调试。

---

### 4.8 Gate 6：知识库拆分与性能数据（W5 末）

**提交人**：A、B 各提交一次（**可以合并为一次提交**，这两个改动互不依赖）

**A 的合并内容**：

1. `RagServiceApplication` + `application-rag.yml`；
2. `db/migration-rag/` 迁移脚本分离；
3. `common/scheduling/DistributedLock` + `AndonTimeoutScheduler` 接入。

**B 的合并内容**：

1. Neo4j（选做，**可以不交**）；
2. 索引优化脚本；
3. 三组压测数据（文档，不进代码）。

**准入条件**：

```bash
# 1. rag-service 独立启动且接口可用
curl -s "http://127.0.0.1:18094/api/rag/conversations" -H "Authorization: Bearer $TOKEN" | head -c 200

# 2. Flyway 不抢锁：两个服务同时启动无冲突
docker compose -f deploy/phase1/docker-compose.phase1.yml restart rag-service backend-1
docker compose -f deploy/phase1/docker-compose.phase1.yml logs rag-service | grep -i flyway
# 期望：只见 migration-rag 的记录

# 3. 分布式锁生效：双实例下定时任务只执行一次
grep "安灯超时扫描" logs/backend-1/app.log | tail -5
grep "安灯超时扫描" logs/backend-2/app.log | tail -5
# 期望：同一时间点只有一个实例有执行记录

# 4. 测试绿
./gradlew test
```

**验证人**：D

**失败处置**：Neo4j 部分直接丢弃（选做项），其余回退。

---

### 4.9 Gate 7：冻结（W6）

**提交人**：A（打 tag）

```bash
git tag -a phase1-demo -m "第一阶段验收冻结版本"
git push origin phase1-demo
```

**冻结后的规则**：

- 只允许改 `deploy/phase1/` 的演示参数与 `.env`，**不允许改 Java 代码**；
- 任何必要的 bug 修复必须走独立 commit，并在 tag 上追加 `phase1-demo.1`；
- W6 起 `main` 分支只接受 D 的文档提交。

---

## 5. 分支与提交规范

### 5.1 分支命名

| 场景 | 分支名 | 示例 |
| :--- | :--- | :--- |
| Gate 0 | `hotfix/session-to-common` | — |
| Gate 1 | `chore/log4j2-baseline` | — |
| Gate 2~6（A） | `feat/phase1-g{N}-a` | `feat/phase1-g3-a` |
| Gate 2~6（B） | `feat/phase1-g{N}-b` | `feat/phase1-g3-b` |

### 5.2 提交信息格式

```
<type>(phase1-gate{N}): <简述>

- 改了什么
- 验证命令与结果
```

`type` 取值：`feat` / `fix` / `refactor` / `chore` / `docs`

**示例**：

```
feat(phase1-gate3): 新增 RMI 计件核算远程服务与策略路由

- 新增 rmi-service 独立模块，暴露 WageCalculationRemoteService
- 新增 WageCalculationRemotePort 接口与 local/rmi 两实现
- WageSettlementServiceImpl 注入类型改为 WageCalculationStrategy
- 验证：./gradlew test 通过；local 与 rmi 两种模式结果 diff 无差异
```

### 5.3 合并前的自检（每个人自己跑，不留给对方）

```bash
# 1. 拉最新 main 并 rebase（避免无意义的 merge commit）
git fetch origin && git rebase origin/main

# 2. 全量测试
cd backend-java && ./gradlew test

# 3. 确认没有意外改动别人的目录
git diff --stat origin/main...HEAD
# 人工检查：文件清单是否全部在自己独占的目录内
```

**第 3 步是本规范的核心**。如果 `git diff --stat` 里出现别人独占目录的文件，说明越界了，必须拆出去。

---

### 5.4 一个 Gate 内的拆分提交

有的 Gate 里同时包含「零风险新增」和「动共享文件」两类改动。它们不该在同一个 commit 里：前者应该立刻合（解锁别人），后者要等前置 Gate。

| Gate | 可提前合的零风险部分 | 必须等前置条件的部分 | 等谁 |
| :--- | :--- | :--- | :--- |
| **G2（B）** | `deploy/phase1/mysql/`、`deploy/phase1/nginx/` 全部配置文件 | `common/datasource/`、`common/cache/` 代码 + `application.yml` 追加 | A 的 G0、C 的 G1 |
| **G2（A）** | `common/mq/` 的接口与 DTO（不含 AMQP 依赖） | `docker-compose.phase1.yml`、`RabbitMqConfig` | B 的 `mysql/` `nginx/` 配置文件、C 的 G1 |
| **G3（B）** | 读写分离骨架（`AbstractRoutingDataSource`，`spring-jdbc` 已有） | Memcached 真实实现（需 `xmemcached` 依赖） | C 的 G1 |

**判定标准**（三条全满足就可提前合）：

1. 全是**新增文件**，不改任何已存在文件；
2. 全部落在**自己的独占目录**内；
3. **不新增任何 Gradle 依赖**。

**B 的 G2 拆分提交示例**：

```bash
# 分支一：配置文件（W1 第 1~2 天，立刻合，不等任何人）
git checkout -b feat/phase1-g2-b-config
git add deploy/phase1/mysql deploy/phase1/nginx
git commit -m "feat(phase1-gate2): 新增 MySQL 主从与 Nginx 负载均衡配置基线"

# 分支二：代码骨架（等 A 的 G0 + C 的 G1 合并后再开）
git checkout -b feat/phase1-g2-b-code
# common/datasource/ + common/cache/ + application.yml
```

> **为什么值得拆**：A 的 compose 依赖 B 的挂载目录存在。如果把配置文件压在 G2 一起交，A 在 W1 第 1~4 天写不了 compose，整条链往后推。

---

## 6. 三条纪律

### 6.1 Gate 是硬门禁，不是建议

> **本 Gate 未通过，不许开始下一阶段的编码。**

违反这一条的实际后果：W1 的 `application.yml` 冲突拖到 W4 才发现，届时两边各加了几十行，手工合并 1200 行的 `WageSettlementServiceImpl` 需要半天，而且很难判断哪一行是谁的语义。

### 6.2 冻结优先于沟通

「改完跟对方说一声」在 6 周的项目里不可靠。真正可靠的是三者：

| 机制 | 覆盖对象 |
| :--- | :--- |
| **目录所有权** | 99% 的文件 |
| **单文件冻结** | `MesApplication.java`、`WageSettlementServiceImpl.java`、`build.gradle` 的 `configurations` 块 |
| **Feature Flag 默认关** | 所有新增能力，保证 `main` 任何时候都能跑测试 |

### 6.3 只有一次联合验收

**W4 末的 Gate 5**（报工 → 计件工资 → 大屏跳变）是唯一的联合验收点。在它之前：

- A 用 `mock` 数据自测 MQ；
- B 用直连从库自测 `report-service`；
- 不要提前联调——提前联调会把「各人的 bug」混成「链路 bug」，排查成本翻倍。

---

## 附：Gate 与主规划章节对照

| Gate | 主规划对应章节 |
| :--- | :--- |
| G0 | [2.6.3 三个必须先做的前置改造](./第一阶段任务规划与四人分工.md#263-三个必须先做的前置改造) |
| G1 | [3.4 优先级 0：Log4j2](./第一阶段任务规划与四人分工.md#34-成员-c核心开发-3实时数据大屏前端压缩优化与必做组件复用) |
| G2 | [2.6.2 五个业务进程的最终形态](./第一阶段任务规划与四人分工.md#262-五个业务进程的最终形态)、[3.6.3 五个共享文件的改动协议](./第一阶段任务规划与四人分工.md#363-五个共享文件的改动协议) |
| G3 | [3.2 优先级 3：RMI](./第一阶段任务规划与四人分工.md#32-成员-a核心开发-1分布式重构与容器基础设施)、[3.3 优先级 1~2](./第一阶段任务规划与四人分工.md#33-成员-b核心开发-2高性能存储缓存负载均衡与性能调优) |
| G4 | [3.2 优先级 4：WebService](./第一阶段任务规划与四人分工.md#32-成员-a核心开发-1分布式重构与容器基础设施)、[3.3 优先级 3：Nginx](./第一阶段任务规划与四人分工.md#33-成员-b核心开发-2高性能存储缓存负载均衡与性能调优) |
| G5 | [2.7 消息队列设计与 MQ 主链路](./第一阶段任务规划与四人分工.md#27-消息队列设计与-mq-主链路)、[3.3 优先级 4：report-service](./第一阶段任务规划与四人分工.md#33-成员-b核心开发-2高性能存储缓存负载均衡与性能调优) |
| G6 | [3.2 优先级 5：rag 拆分](./第一阶段任务规划与四人分工.md#32-成员-a核心开发-1分布式重构与容器基础设施) |
| G7 | [4. 并行排期与联调里程碑](./第一阶段任务规划与四人分工.md#4-并行排期与联调里程碑) |
