# 自动化测试与验收记录

## 测试环境

- 系统：Windows
- Python：项目要求 Python 3.8+
- 工作区：隔离工作区
- 数据源：内置仿真模式
- 数据库：测试使用临时 SQLite 文件，不写入项目正式数据库

## 已执行检查

### 单元测试

使用以下命令：

```powershell
python -m unittest discover -s tests -v
```

共执行 30 项测试并全部通过，测试覆盖内置仿真、告警规则、提示安全、Agent、本地/AI 分支、通知、历史记录和 HTTP 接口。

### HTTP 冒烟测试

已验证：

- `GET /api/status` 返回 7 个设备读数；
- `POST /api/chat` 可使用本地监控数据回答服务器状态；
- `POST /api/simulate` 可切换高温、UPS 低压和服务器离线；
- 提示注入会被拦截并写入安全事件；
- 告警历史可通过 CSV 接口导出；
- 停止旧进程后，页面和接口可由项目工作区独立启动。

### 短时稳定性检查

执行：

```powershell
python scripts\stability_check.py --duration 12 --interval 1
```

实际结果：运行约 12.81 秒，完成 11 次周期检查，失败项为 0，报告 `passed: true`。完整验收仍需按 [STABILITY_TEST.md](STABILITY_TEST.md) 执行 30 分钟检查。

## 尚待完成

以下内容不能由本地仿真自动代替：

1. Prosys OPC UA Server 点位与实际 NodeId 联调；
2. Prosys 断连、恢复和数据质量连续运行验证；
3. 真实 OPC UA 模式下的 30 分钟稳定性测试；
4. 在另一台全新电脑按 README 完成部署复现；
5. 答辩 PPT、演示视频、正式使用手册和班级交付压缩包。
