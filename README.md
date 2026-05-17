# Shopee Client

Shopee 卖家中心 SDK 与进账报表 API 服务。

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 启动 API 服务
python main.py
```

服务启动后访问 http://localhost:8000/docs 查看 Swagger 文档。

## API 用法

```bash
# 获取指定店铺的进账报表汇总
# shopee_id 在路径中，year/months 可选（默认当年/全年）
curl "http://localhost:8000/api/income/summary/1559774209"
curl "http://localhost:8000/api/income/summary/1559774209?year=2025"
curl "http://localhost:8000/api/income/summary/1559774209?year=2026&months=5&months=9&months=12"
```

## 项目结构

```
main.py              # 启动入口
api/                 # 路由层
service/             # 业务逻辑层
sdk/                 # 数据访问层（核心 SDK）
  __core.py          #   纯 API 封装
  client.py          #   编排（缓存/申请/轮询/下载）
  __models.py        #   数据模型
  __db.py            #   持久化
  utils.py           #   工具函数（PDF 解析）
instance/            # 本地缓存目录（gitignore）
```
