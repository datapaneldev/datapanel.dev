# 隐私、去敏与数据保留 / Privacy, de-identification and data retention

[简体中文](#简体中文) · [English](#english) · [日本語](#日本語) · [한국어](#한국어)

## 简体中文

### 推荐的研发方式：核心逻辑留在本地

为保护你的知识产权，我们建议这样分工：

- **研发主线放在你自己的电脑上**，搭配本地运行的大模型。核心代码、因子与策略逻辑、参数和研究笔记只保存在本地。
- 需要算力时，先让本地大模型**去敏、混淆**，再把任务**拆成多个互相独立的实验**，每个实验只带完成这一步所需的最少代码和数据，看不出完整策略。
- 通过 DataPanel SDK 把这些实验提交到平台的数据与算力上运行，拿回结果后在本地拼回、分析和决策。
- **DataPanel 不需要、也不建议你把核心逻辑上传到平台。** 平台只需要能运行的实验代码，不需要你的完整研究。

### 上传前先去敏

你用自己的大模型（Claude、Codex、ChatGPT 等）读取、生成或修改准备上传到 DataPanel 的代码、研究想法或数据说明时，这些内容会发送给你所用的大模型服务商。**建议在交给自己的大模型之前先做去敏处理**：

- 删除 API key、交易所或券商账户、密码、令牌和私钥；DataPanel 的 API key 只放在环境变量里，不写进代码或对话。
- 把真实账户名、客户名称、内部主机名、文件路径、IP 地址替换成占位符。
- 能抽象表达的策略细节（具体阈值、私有参数、仓位规模）尽量用占位值或相对描述，只在提交到 DataPanel 时再填真实值。
- 上传自己的数据集时，去掉能识别个人身份的字段；必须保留的，先做脱敏或聚合。

DataPanel 网页上的 AI 助手也由外部大模型支持：你在对话里写的内容，以及你让它查看的数据集结构、统计和最多 20 行样例，会发送给这个大模型。不要让它查看必须完全由你掌控的数据。

### 每个账户相互隔离

- 每个账户有独立的工作环境。你上传的代码、文件、数据集，以及计算结果和模型，只能用你账户的 API key 读取；每次下载都会重新验证权限。
- 上传的代码加密保存；计算任务在不能联网的隔离沙箱中运行。
- 你的代码、数据和结果不会提供给其他用户或第三方，不会出售，也不会用于训练 DataPanel 自己的模型；公开行情目录不包含任何用户内容。

### 闲置 7 天自动删除

从 **2026-12-29** 起，你的工作数据会自动清理：

| 内容 | 什么时候删除 |
| --- | --- |
| 上传的代码、数据选择快照、研究会话文件 | 连续 7 天未被使用 |
| 上传的数据集（含计算区的副本） | 连续 7 天未被使用 |
| 计算结果、模型文件 | 作业结束 7 天后 |

- 「使用」包括：上传、用于报价或作业、下载导出、为数据集创建快照。
- 正在运行的作业、还在有效期内的报价、正在进行的导出所用到的内容不会被删除，等它们结束后再计算闲置时间。
- 删除后无法恢复，需要长期保存的结果和模型请及时下载到自己的环境。你也可以随时自己调用删除接口提前删除。
- 账单、额度和作业状态等记录（不含代码和数据内容）为结算和审计保留。平台的加密备份按备份周期轮换，其中的副本在约一个月内随轮换消失。

## English

### Recommended workflow: keep your core logic local

To protect your intellectual property, we recommend this split:

- **Run your main research on your own computer**, with a locally hosted language model. Keep core code, factor and strategy logic, parameters and research notes only on your machine.
- When you need compute, have your local model **de-identify and obfuscate** the code first, then **split the work into several independent experiments**. Each experiment carries only the minimum code and data needed for that step, so no single one reveals the full strategy.
- Submit those experiments through the DataPanel SDK to run on the platform's data and compute, then bring the results back and combine, analyse and decide locally.
- **DataPanel does not need, and does not recommend, that you upload your core logic.** The platform needs only runnable experiment code, not your whole research.

### De-identify before you upload

When your own AI assistant (Claude, Codex, ChatGPT and others) reads, writes or edits code, research ideas or dataset descriptions that you plan to upload to DataPanel, that text is sent to your AI provider. **De-identify it before your assistant sees it:**

- Remove API keys, exchange or broker accounts, passwords, tokens and private keys. Keep your DataPanel API key in an environment variable, never in code or chat.
- Replace real account names, client names, internal host names, file paths and IP addresses with placeholders.
- Where you can, describe private strategy details (exact thresholds, private parameters, position sizes) with placeholders or relative terms, and fill in the real values only when you submit to DataPanel.
- In your own datasets, drop fields that identify people; mask or aggregate any you must keep.

The AI assistant on the DataPanel website also runs on an external language model: what you type, and the dataset schema, statistics and up to 20 sample rows you ask it to look at, are sent to that model. Do not ask it about data that must stay fully under your control.

### Every account is isolated

- Each account has its own working environment. Your uploaded code, files and datasets, and your results and model files, can be read only with your account's API keys, and every download is authorised again.
- Uploaded code is stored encrypted. Jobs run in an isolated sandbox without network access.
- Your code, data and results are not given to other users or third parties, not sold, and not used to train DataPanel's own models. The public market-data catalog contains no user content.

### Deleted after 7 days without use

From **2026-12-29**, working data is cleaned up automatically:

| Item | Deleted |
| --- | --- |
| Uploaded code, data-selection snapshots, research-session files | after 7 days without use |
| Uploaded datasets (including the compute-region copy) | after 7 days without use |
| Job results and model files | 7 days after the job ends |

- "Use" means uploading, using it in a quote or job, downloading/exporting it, or creating a snapshot of the dataset.
- Anything held by a running job, an unexpired quote or an export in progress is not deleted; its idle time starts once those finish.
- Deletion cannot be undone. Download results and models you want to keep. You can also delete anything yourself at any time through the delete endpoints.
- Billing, quota and job-status records (without code or data content) are kept for settlement and audit. Encrypted platform backups rotate; copies in them disappear with rotation within about a month.

## 日本語

- **アップロード前に匿名化を。** 自分の AI アシスタント（Claude、Codex、ChatGPT など）にコードや研究アイデアを読ませる・書かせると、その内容は利用中の AI 事業者に送信されます。API キー、口座情報、パスワード、内部ホスト名やパス、個人を特定できる項目は事前に削除またはプレースホルダーに置き換えてください。DataPanel サイトの AI アシスタントも外部の言語モデルを利用します。
- **アカウントごとに分離。** アップロードしたコード・ファイル・データセット、結果とモデルは自分のアカウントの API キーでのみ読み取れます。コードは暗号化保存され、ジョブはネットワークのない隔離サンドボックスで実行されます。他のユーザーや第三者への提供・販売・自社モデルの学習への利用はしません。
- **7 日間未使用で自動削除（2026-12-29 から）。** アップロードしたコード、データ選択スナップショット、研究セッションのファイル、データセットは 7 日間使われないと削除されます。結果とモデルはジョブ終了の 7 日後に削除されます。実行中のジョブなどで使用中のものは削除されません。削除後は復元できないため、残したいものはダウンロードしてください。

## 한국어

- **업로드 전에 비식별화하세요.** 자신의 AI 어시스턴트(Claude, Codex, ChatGPT 등)에게 코드나 연구 아이디어를 읽거나 작성하게 하면 그 내용이 해당 AI 제공업체로 전송됩니다. API 키, 계좌 정보, 비밀번호, 내부 호스트 이름과 경로, 개인을 식별할 수 있는 항목은 미리 삭제하거나 자리표시자로 바꾸세요. DataPanel 사이트의 AI 어시스턴트도 외부 언어 모델을 사용합니다.
- **계정별로 격리됩니다.** 업로드한 코드·파일·데이터셋과 결과·모델은 본인 계정의 API 키로만 읽을 수 있습니다. 코드는 암호화되어 저장되고, 작업은 네트워크가 없는 격리 샌드박스에서 실행됩니다. 다른 사용자나 제3자에게 제공하거나 판매하지 않으며 DataPanel 자체 모델 학습에 사용하지 않습니다.
- **7일 동안 사용하지 않으면 자동 삭제(2026-12-29부터).** 업로드한 코드, 데이터 선택 스냅샷, 연구 세션 파일, 데이터셋은 7일 동안 사용되지 않으면 삭제됩니다. 결과와 모델은 작업 종료 7일 후 삭제됩니다. 실행 중인 작업 등에서 사용 중인 항목은 삭제되지 않습니다. 삭제 후에는 복구할 수 없으니 보관할 항목은 다운로드하세요.
