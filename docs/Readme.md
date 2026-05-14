# 项目快速开始

## MinIO启动

## MinIO 的优势（为什么必须有它）

# 🚀 为什么 Agent 系统特别需要 MinIO？

在 multi-agent（尤其医疗）里：

### 🧠 1. Agent 会产生“中间产物”

- prompt结果
- reasoning trace
- tool output
- report

👉 不可能都塞数据库

------

### 📄 2. 多模态数据（关键）

- 图像
- 音频
- PDF

👉 只能对象存储

------

### 🔁 3. 多 agent 共享

MinIO = “共享文件中心”

------

# ⚠️ 如果不用 MinIO，会发生什么？

你的项目会变成：

- ❌ 文件散落本地
- ❌ 多 agent 不能共享
- ❌ 数据丢失风险高
- ❌ 不支持扩展部署

------

# 🧠 总结（最重要一句）

> MySQL 管“数据是什么”，Redis 管“现在状态”，MinIO 管“文件本体”。

MinIO 专门解决：

> 📦 “大文件 + 长期存储 + 分布式访问”

```
(base) PS D:\minio> .\minio.exe server D:\minio\data
```

## 后端启动

```
uvicorn agentchat.main:app --host 0.0.0.0 --port 7860
```

## 前端启动

```
npm run dev -- --host 0.0.0.0 --port 5173
```

## Docker启动

打开docker desktop后输入localhost:8080，密码：zhang123，进入数据库

![image-20260412172647187](C:\Users\Xiaokang\AppData\Roaming\Typora\typora-user-images\image-20260412172647187.png)