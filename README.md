# OPC UA 机房监控 AI 助手

仿真优先的只读监控原型：本地可用内置生成数据开发界面和规则；安装 Prosys OPC UA Simulation Server 后，可将 OPC 客户端切换到本机仿真服务。监控数据和告警事件写入本地 SQLite，支持查询历史和导出 CSV。可选配置企业微信、钉钉机器人 webhook，在告警触发和恢复时推送。

本项目不包含 Prosys 软件，也不会自动创建 Prosys 的地址空间或节点。NodeId、endpoint 和安全策略都要以本机 Prosys Server 实际显示的内容为准，不能假设示例 endpoint 在所有安装中都一致。

## 运行内置仿真

需要 Python 3.8+。在项目目录运行：

```powershell
python app.py
```

打开 <http://127.0.0.1:8765>。默认使用 `config.json` 的 `"mode": "generated"`，不需要连接 OPC UA Server 或安装第三方 Python 包。它会生成机房温度、湿度、UPS 电压和 4 台服务器在线状态；温度会随时间变化，用于测试告警。

采样在后台每 2 秒运行，不依赖浏览器持续打开。数据库默认位于 `data/monitor.sqlite3`，可用 `MONITOR_DB_PATH` 指定其他位置；`data/` 已加入 Git 忽略。网页提供监控历史 CSV 和告警事件 CSV，告警事件包含开始时间、恢复时间和持续秒数。

### 告警推送

推送为可选项，webhook 地址通过本机环境变量提供，不要写入 `config.json` 或提交到仓库：

```powershell
$env:WECHAT_WORK_WEBHOOK_URL = "企业微信机器人 webhook 地址"
$env:DINGTALK_WEBHOOK_URL = "钉钉机器人 webhook 地址"
python app.py
```

配置的渠道会接收告警触发和恢复通知；失败时会重试并记录服务日志，网页状态会显示最近一次投递结果。短信网关、多账号权限和 PDF 报告尚未接入。当前程序只在运行进程中采样；生产部署还需要将服务配置为受监控的常驻服务，并按现场要求设置数据库备份、访问控制和通知渠道。

运行测试：

```powershell
python -m unittest discover -s tests -v
```

测试报告见 [TEST_REPORT.md](TEST_REPORT.md)。

其他交付文档：

- [USER_MANUAL.md](USER_MANUAL.md)：中文启动、演示和故障排查手册
- [STABILITY_TEST.md](STABILITY_TEST.md)：30 分钟稳定性验收说明

## 切换到 Prosys 仿真 Server

1. 在本机安装并启动 Prosys OPC UA Simulation Server，确认 Server 正在运行。
2. 在 Prosys 客户端/地址空间视图中找到需要的变量，记录它实际提供的 endpoint、NodeId 和数据类型。
3. 编辑项目根目录的 `config.json`：
   - 将 `"mode"` 改为 `"opcua"`。
   - 将 `opcua.endpoint` 改为 Prosys 实际显示的地址。配置里的 `opc.tcp://127.0.0.1:53530/OPCUA/SimulationServer` 只是示例，连接失败时首先核对 Server 显示的 endpoint 和端口。
   - 将每个 `opcua.nodes` 项的空 `node_id` 替换成 Prosys 中复制的实际 NodeId；点名可以按项目约定映射，即使服务器内部节点名不同。
   - `server_1_online` 至 `server_4_online` 适用于布尔值或 `online`/`offline`、`down` 文字状态。若 Prosys 里的点位是其他表示法，请相应调整 `thresholds.*.offline_values`。
4. 安装 OPC UA 客户端依赖并启动：

```powershell
python -m pip install -r requirements.txt
python app.py
```

在 Prosys 中手动调整仿真节点数值/状态，可演示温度、湿度、UPS 越界以及服务器离线。当前客户端按 2 秒周期读取配置节点；仿真模式和 OPC UA 模式共用数据展示、阈值判断和告警说明。

内置仿真模式的看板提供故障演示下拉框，可切换正常、高温、UPS 低电压或任一服务器离线；这些控制只修改本地生成数据，连接 OPC UA 后不会显示，也不会向 OPC UA 写入设备数据。

## 接入真实机房（未来）

仅在获得老师/实验室授权和网络、账号、证书等必要配置后，编辑 `config.json` 中的 `opcua.endpoint` 和 `opcua.nodes.*.node_id` 映射。若真实服务器的 NodeId、数据类型、单位或在线状态编码不同，也需要更新相应映射/阈值配置；业务界面和告警引擎不依赖服务器地址。

程序第一版只读取，不会写 OPC UA 节点或控制设备。遇到证书或安全策略要求时，应按实验室流程配置并验证，不要关闭安全校验来绕过。

## 阈值与 AI

- 温度、湿度、UPS 电压阈值，以及服务器离线值都在 `config.json` 的 `thresholds` 中配置；当前示例阈值仅供演示，须由实验室人员确认。
- AI 解读为可选。设置 `AI_BASE_URL` 和 `AI_MODEL` 后，点击面板按钮才会将当前读数和规则告警发送给 OpenAI-compatible 服务。密钥可通过 `AI_API_KEY` 提供，不要写入配置文件或提交 GitHub。
- 未配置 AI、请求失败、或没有监控数据时，会给出明确提示，不会让模型代替阈值规则判断，也不会假称设备正常。
- 自然语言巡检窗口支持按服务器编号查询和机房状态简报。配置 AI 后，后端通过 `get_monitor_data` 工具读取当前数据，再让模型解释；未配置时由本地工具直接回答。
- 提问前会检查设备控制、索要凭据、提示注入和篡改数据等规则。命中时不会调用模型，拦截原因、时间和输入会写入 SQLite，并显示在安全拦截记录中。

## HTTP 接口

- `GET /api/status`：当前采样、告警、AI/推送配置状态及仿真故障状态。
- `GET /api/history?limit=50`：最近采样与告警事件；`limit` 范围为 1–500。
- `GET /api/security-events?limit=50`：最近安全拦截记录。
- `GET /api/history.csv`、`GET /api/alerts.csv`：导出采样与告警事件 CSV。
- `POST /api/chat`：JSON 请求体 `{"message":"查看2号服务器的在线状态"}`，返回 `text`、`mode`、`error` 或安全拦截结果。
- `POST /api/simulate`：内置仿真模式使用 JSON 请求体 `{"fault":"high_temperature"}`；可选 `normal`、`high_temperature`、`ups_low`、`server_1_offline` 至 `server_4_offline`。OPC UA 模式拒绝此接口。
- `POST /api/analyze`：基于当前采样生成巡检说明。

## GitHub

当前 GitHub 仓库为 `zhangjing-work/opc-work`，公开可见。不要提交真实机房地址、账号、证书或其他敏感信息；API Key 只放在本地环境变量中。若接入真实机房或加入敏感资料，请改用私有仓库。
