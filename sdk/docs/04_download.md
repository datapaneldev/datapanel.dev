# 04 · 平台内数据访问与 1 分钟线下载

注册账户可以下载 1 分钟线（`bar_1m`）原始文件，用量按套餐字节配额计算；其他数据类型暂仅在平台内计算，不开放原始文件下载。你仍可查询目录、选择数据快照，并在平台内运行特征、训练与回测；自己的代码和研究结果可通过私有产物接口取回。

```bash
python examples/04_data_access.py
datapanel-demo data-access --mode live
```

第一条命令使用离线模拟；第二条使用环境变量 `DATAPANEL_API_KEY` 查询实际规格。输出包含 `market_data_export=bar_1m_only`、可下载类型 `bar_1m*` 与可用规格，不创建作业。

下载 1 分钟线（需注册账户与写权限）：

```python
from datapanel_agent.client import DataPanel
from datapanel_agent.workflows import download

with DataPanel(api_key, "https://datapanel.dev", allow_writes=True) as client:
    result = download(client, selection, "work")  # selection 的 data_type 须为 bar_1m
```

`download` 会提交导出、等待就绪、逐文件流式下载并校验 SHA-256；非 `bar_1m` 类型返回 403。其他类型继续使用 [数据快照](07_snapshot.md) 和 [报价](08_quote.md) 在平台内计算。任务完成后，参照 [私有产物导出](11_private_export.md) 下载自己的结果。不要将目录可见误认为允许导出原始行情。