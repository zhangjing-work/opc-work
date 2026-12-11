# 稳定性测试说明

项目提供内置仿真稳定性检查脚本，可周期调用状态接口、巡检接口和安全拦截接口，并输出通过/失败报告。

默认执行 30 分钟：

```powershell
python scripts\stability_check.py
```

短时验证：

```powershell
python scripts\stability_check.py --duration 60 --interval 2
```

脚本使用临时 SQLite 数据库，不影响正式 `data/monitor.sqlite3`。

验收标准：

- 默认运行 1800 秒；
- 状态接口持续返回 7 个读数；
- 聊天接口持续可用；
- 安全拦截接口持续可用；
- 不出现未预期失败；
- 最终报告中的 `passed` 为 `true`。

脚本当前验证内置仿真模式。若要验证真实 Prosys/OPC UA 模式，需要先完成 NodeId 配置，并将脚本模式改为实际联调环境。
