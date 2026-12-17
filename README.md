# mqtt-metrics-demo

用于 Browser MCP 多标签页测试的单向 MQTT 指标发布器。仅在允许公开指标的 Linux 测试机上运行。

## 本地运行

需要 Python 3.10+、系统 CA 证书和出站 TCP 8883。进入仓库根目录后执行以下命令。

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    DRY_RUN=1 RUN_SECONDS=10 .venv/bin/python agent.py
    RUN_SECONDS=1800 .venv/bin/python agent.py

DRY_RUN=1 只向本地终端输出，不连接网络。默认 DRY_RUN=0，RUN_SECONDS=1800，允许时长为 5 至 1800 秒。每 5 秒采集一次，首次采样在第 5 秒。可用 Ctrl+C 或 SIGTERM 提前结束。正常结束不自动重启。

## 观察数据

从启动日志复制 topic。用独立 MQTTX 客户端连接 broker.emqx.io，端口 8883，启用 TLS 并校验证书，订阅该 topic。每次启动的主题不同。消息为 JSON，包含 seq、ts、cpu_pct、memory_pct、disk_root_pct。QoS 1，retain=false。公共服务不提供数据保密或来源可信保证。

## GitHub Actions

main 分支 push 自动执行 10 秒离线验证。Actions 中手动运行 MQTT metrics，勾选 publish 后才在线发布。duration 填 30 可短测，填 1800 可测半小时。上报的是 runner 指标。在线模式结束时若没有任何一次发布得到确认，程序以非零状态退出。检查日志中的 samples、acked 和 skipped。

## systemd

将程序及虚拟环境安装到 /opt/mqtt-metrics，虚拟环境路径为 /opt/mqtt-metrics/.venv。将 deploy/mqtt-metrics.service 复制到 /etc/systemd/system/，执行 sudo systemctl daemon-reload 和 sudo systemctl start mqtt-metrics。用 sudo journalctl -u mqtt-metrics -f 查看日志。服务默认运行半小时后停止。
