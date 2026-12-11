# 植档 · 城市老树认养手册续问

虚构的柏畔街区有几片行道树认养地，住户登记树下清理、浇水与异常上报。先前的认养人会把春季浇水条目留给秋季的新认养人，也会从相邻地块群聊转回错误的页段。植档从地块认养簿和按季节修订的手册提取任务，给接班人留下只对当前认养有效的交接回执。

查询围绕行道树认养的养护交接条目，交付继承地块且注明季节版的交接答案。交接关系终止后不重用上一轮条目。

## 启动和复盘

需要 Python 3.11.2。以下命令在仓库根目录运行。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call current-plot-season --role viewer --body '{"code":"PL-ASH"}'
python3 -m unittest
docker compose up -d --build --wait
curl http://127.0.0.1:19839/health
```

服务 HTTP 的 `POST /session` 接受 `role` 和 `password` 并发放短期令牌。以 `Authorization: Bearer` 提交到 `POST /commands/<命令>`。`GET /commands` 列出当前权限范围。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-demo`、`operator-demo`、`viewer-demo`。

## 业务命令

| 模块 | 命令 | 用途 |
|---|---|---|
| 行道树认养地块 | `current-plot-season` | 用地块时令和在册设施解释适用季节范围。 |
| 认养接力记录 | `stewardship-on-day` | 校验掌握地块任务的在册接班人，暂停和终止立即撤销范围。 |
| 地块照管条目 | `lookup-plot-instructions` | 限定地块季节和在用设施，按事项选择最新条目，发生同版冲突时拒绝输出；续问含实测深度时按毫米/厘米归一，走稀疏深度索引命中同一条目。 |
| 接班事项对话 | `follow-plot-handoff` | 从仍有效的接班关系在同地块续问，不能通过请求覆盖地块、认养人或季节。 |
| 交接人签收回执 | `handoff-note-status` | 确认交接签收人、已读条目印本和查询关联仍然一致，输出供联络台归档的答复。 |
| 现场实测读数 | `record-field-reading` | 按地块和日期密封一笔实测深度；同地块同日只留一笔，晚到记录不会盖掉当天读数。 |
| 复勘派单 | `decide-plot-resurvey` | 片区当日深度最大、同深时公交站口优先，唯一约束保证重试和并发只派一趟。 |
| 续问答复 | `answer-plot-handoff` | 凭原对话线程输出同片区两处当天交代、同一趟复勘去处与仍在等待的地块。 |

深度续问把 `8毫米`/`0.8厘米`、`12毫米`/`1.2厘米`（含中文数字与 `mm`/`cm`）归一成整数毫米。冬册 512 条在用条目中只有 2 条带实测深度，深度查询经 `handbook_measures` 稀疏索引只载入命中行，单问内存峰值不超过 96 KiB。现场读数与复勘决定经 `field_readings`、`plot_resurveys` 唯一约束保持密封与幂等。

在线算法采用地块作用域、季节任务重排、条目冲突拒答和接班确认。有效记录、修订证据和操作回执经 SQLite WAL 持久化；命令执行和审计提交在同一事务。接口可用相应 `get-*`、`browse-*` 和 `revisions-*` 命令复核旧值与修订来源。

`fixtures/day.json` 包含虚构业务样例、操作和预期响应。第二次运行 `seed` 保留在线修订。`demo` 使用独立临时数据库并逐步输出 JSON。

容器包含 API、HTTP 网关、后台检查、SQLite 一致性备份与审计处理。默认数据库为 `data/service.sqlite3`。本地操作与容器的配置方法见 [运行手册](docs/operating.md)。项目采用 [MIT License](LICENSE)。
