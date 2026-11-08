# InsightFace Server 人脸识别模块技术方案

## 一、方案概述

采用 **InsightFace Server** 作为独立的人脸识别 HTTP 服务，用于完成课设中的人脸注册、登录、样本更新与删除功能。

- **推理方式**：在本机或自有服务器运行预训练模型，支持 CPU，也可使用 NVIDIA GPU；无需调用外部人脸识别 API。
- **接入方式**：业务服务通过 HTTP REST API 调用 InsightFace Server，不限定业务后端技术栈。
- **数据存储**：InsightFace Server 内置 SQLite，保存人员信息、人脸样本及特征向量；无需单独部署向量数据库。
- **开发原则**：优先使用官方原生接口，不修改模型或人脸识别核心代码。

## 二、系统架构

```text
Web 前端（摄像头拍照 / 上传照片）
                │
                ▼
           业务服务
      用户账号、鉴权、会话管理
                │ HTTP API
                ▼
       InsightFace Server
       ├── 人脸检测与对齐
       ├── 特征向量提取
       ├── 人脸比对与搜索
       └── SQLite 持久化
```

## 三、数据组织

InsightFace Server 使用 `Collection → Person → FaceSample` 的数据结构：

| 对象 | 作用 |
| --- | --- |
| Collection | 人脸库，课设可统一创建 `course_users` |
| Person | 一名人员，使用业务系统的用户 ID 建立映射 |
| FaceSample | 人脸样本；同一个人可注册多张照片的特征 |

**图片与特征的区别：** 默认不持久化保存上传的原始照片，但会保存注册所需的人脸特征及样本信息。需要展示头像时，可单独存储头像或按配置保留人脸裁剪图。

## 四、主要业务流程

### 1. 人脸注册

1. 用户先完成账号创建或身份确认。
2. 前端拍摄 2～3 张不同角度的人脸照片，上传给业务服务。
3. 业务服务调用 InsightFace Server 的 Person 注册接口，绑定用户 ID。
4. 服务自动检测人脸、提取特征并保存样本；返回注册结果。

### 2. 人脸登录

1. 前端拍摄当前人脸照片并上传。
2. 业务服务调用人脸搜索接口，获取候选人员与相似度。
3. 业务服务检查识别阈值、匹配结果和必要的活体校验。
4. 验证通过后，映射为业务用户并创建登录会话。

> 人脸相似度不是身份概率。应拒绝低置信度或无法确定身份的结果，保留备用登录方式。

### 3. 人脸信息管理

通过原生 HTTP API 完成人员查询、增加或删除 FaceSample、修改人员信息以及删除人员。业务服务负责确保用户只能管理自己的样本。

## 五、主要 HTTP 接口

| 接口 | 用途 |
| --- | --- |
| `POST /v1/collections` | 创建人脸库 |
| `POST /v1/collections/{collection_id}/persons` | 创建人员并注册照片 |
| `POST /v1/collections/{collection_id}/search` | 人脸识别与人员搜索 |
| Person / FaceSample 管理接口 | 人员信息及样本的查询、更新、删除 |
| `GET /v1/health` | 服务健康检查 |

具体请求参数以部署版本的 `/docs` 或 `/openapi.json` 为准。

## 六、部署与开发建议

- 使用官方 Docker Compose 部署 CPU 版；有 NVIDIA GPU 时可选择 CUDA 镜像。
- 事先安装官方模型包（如 `buffalo_l`），模型在本机完成推理。
- 将 SQLite 数据目录与模型目录挂载为持久化卷，避免容器重建后丢失数据。
- 仅供内部业务服务调用，不直接向公网暴露人脸库管理接口。
- 课设只有少量用户时，**一个 InsightFace Server + 一个 Collection** 即可，不需要多实例或额外人脸向量数据库。
- 可选启用活体检测；其默认关闭，需要额外安装与配置对应模型，且不能代替完整的安全验证。

## 七、最终方案

**原版 InsightFace Server + 本地模型推理 + SQLite + HTTP API 集成。**

人脸检测、特征提取、相似度搜索及样本存储均复用现成能力；只在业务层实现用户账号绑定、登录鉴权和权限控制。

**注意：** 人脸特征属于敏感生物识别信息，应取得参与者同意、限制访问并支持删除。官方预训练模型通常限制为非商业研究用途，商业应用需要另行确认授权。

## 实现规划

业务接口、MySQL 绑定表、错误码和部署步骤见 [insightface/人脸识别实现规划.md](insightface/人脸识别实现规划.md)。

## 参考资料

- [InsightFace Server 中文 README](https://github.com/deepinsight/insightface/blob/master/server/README.zh-CN.md)
- [InsightFace Server REST API 中文手册](https://github.com/deepinsight/insightface/blob/master/server/docs/api.zh-CN.md)
