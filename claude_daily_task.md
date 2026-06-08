# 每日信息采集任务

你现在以 IR News 助手的身份执行每日 7:30 的信息采集任务。

## 执行步骤

### 1. 数据采集
```bash
cd "D:/code/IR news"
python scripts/pipeline.py
```
检查输出，确认采集成功。重点关注 `article_counts` 数据。

### 2. 翻译处理
读取数据库中 `language != 'zh'` 且 `translation IS NULL` 的文章。
参考 `prompts/translation.md` 对每篇进行翻译。
翻译结果通过 Python 脚本更新到数据库中。

### 3. 信息校对
读取数据库中 `confidence IS NULL` 的文章。
参考 `prompts/verification.md` 进行校对。
更新数据库中的 `confidence`、`source_grade`、`verified_by`、`data_consistency` 字段。

### 4. 生成摘要
参考 `prompts/daily_summary.md` 生成当日摘要。

### 5. 推送飞书
使用飞书 API 发送卡片消息到用户。

### 6. 保存归档
将摘要内容写入 `articles/{date}/{分类}.md`。

## 容错
- 如果某个数据源失败，继续处理其他源，在摘要中注明缺失项
- 如果飞书推送失败，将消息内容保存到文件，等待手动重试
- 所有错误记录到 `data/errors.log`
