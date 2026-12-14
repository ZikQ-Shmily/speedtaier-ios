# 全球网测 iOS 节点库

[当前目录](./serverlist_decrypted.json) 适配 Speedtaier。数据取自全球网测 iOS 公开分发的节点配置。首次导入的 596 条记录与 2026 年 12 月 5 日的历史表按名称、地区、运营商、IP 和端口逐条核对过。目录记录不代表实时在线状态。

## 取用最新版本

[下载最新节点库（JSON）](https://raw.githubusercontent.com/ZikQ-Shmily/speedtaier-ios/main/serverlist_decrypted.json)，无需登录 GitHub。需要固定某次更新时，可从[文件历史](https://github.com/ZikQ-Shmily/speedtaier-ios/commits/main/serverlist_decrypted.json)选择对应版本。

每条记录保留六个字符串字段。名称为 `name`，地址和端口为 `ip`、`port`，省份、城市和运营商为 `p`、`c`、`o`。

## 更新时间和校验

[GitHub Actions](https://github.com/ZikQ-Shmily/speedtaier-ios/actions/workflows/update-serverlist.yml) 每 6 小时检查一次，计划在北京时间 03:17、09:17、15:17、21:17 运行。GitHub 排队可能推迟开始时间。也可在工作流页选择 **Run workflow**。每次检查只下载目录，不对节点发起网络探测。

- 先验证 HTTPS、文件格式、节点编号、公网 IPv4、端口和重复项。只使用 iOS 配置，下载失败时保留原文件。
- 按名称、省份、城市和运营商比对。仅顺序变化时不提交。通过校验后写入临时文件并复读，最后原子替换。Git 历史保留旧版。
- 地址或端口变化数加上新增、移除两者中的较大值，若超过旧版记录数的 10%，工作流会报错并停止发布。此时先人工复核上游变动，避免异常数据覆盖已有目录。

## 维护

工作流使用仓库 Actions Secret `SERVERLIST_DES_KEY` 处理上游文件格式。推送使用当前任务的内置 `GITHUB_TOKEN`，只提交目录文件。不需要本机在线或向仓库存入个人 GitHub 令牌。

安装 Python 3.9+ 和带 DES 支持的 OpenSSL 后，可在仓库目录执行 `python3 -m unittest -v` 运行离线测试。需要本地刷新时，在环境里提供上述 Secret，再执行 `python3 update_serverlist.py`。
