# 第八阶段部署选择 · 2026-12-23 核对

先选已有、允许长期运行的 Linux 设备，专用实例和本地持久盘，不扩大账号权限。**尚未找到已经从目标主机验证、无需绑卡且能保证全天候的零费用公有云。** 以下是公开条款筛选，不是端到端验证或购买建议；人民币、日本税费和用户实际电价未用假定汇率换算。

| 方案 | FastAPI、后台、TLS/WS、持久化、恢复 | 额度、账单及部署门槛 |
| --- | --- | --- |
| 已有常开 Linux 或小主机（首选） | Python/Uvicorn 单实例与 systemd，私网 + 已获准信任的 HTTPS/WSS，SQLite 本地盘及离机备份。网断、休眠、停电都会中断；设备重启自动启动待实测 | 不增加云账单；5–15W 设备持续 30 天约 3.6–10.8 kWh，乘本机电价。外部私网账户须另行授权。Tailscale Personal 非商业计划可免费；托管证书会把主机域名记入公开证书透明度日志，未经认可不启用。可导出备份迁移 |
| Railway Free / Hobby | 运行 Python 容器，支持 TLS/WS、卷/快照和重启；免费 0.5GB 卷，无出站可睡眠；所有官方区域在美国、荷兰或新加坡，均需先审查 BingX 适用性。不把客户限制推定为公开行情禁止，也不绕过实际拒绝 | 免费每月 $5 用量、无卡，耗尽停止直到新周期；不人为保活。Hobby $5/月起，需要支付方式，包含 $5 使用额，超量计费。示例 0.5GB 平均内存、0.1 vCPU、2GB 卷、10GB 出站约 $7.80 用量/月，未含其他费用；设硬上限时监控可能停止。迁移时先下载独立 SQLite 备份 |
| Oracle Always Free | 东京或大阪为主区候选；A1 免费等效 2 OCPU/12GB，200GB 卷及 5 个备份；Linux 自行管理守护、证书、WSS、访问控制和备份 | 需要验证卡，区域容量可能无货，低负载可被回收。保持免费、不升级，不能承诺长期可用。离机备份后方可安全退出 |
| Sakura 东京 VPS / AWS Lightsail 东京 | 常驻 Linux、本地 SSD、systemd、TLS/WSS、自维护。保留离机备份，不以宿主快照替代恢复演练 | Sakura 1GB/50GB ¥990/月，2GB/100GB ¥1,958/月（日元、含税；月付最短 3 个月，信用卡试用有转正式风险）。Lightsail 1GB/40GB $7/月或 2GB/60GB $12/月起，IPv4 Linux，快照 $0.05/GB 月，另核查超额流量和税。均需付费批准 |
| Render Free | Web 服务可支持 HTTPS/WS，但 15 分钟无入站休眠，免费不支持持久盘 | 没有可靠 SQLite 恢复条件，**不采用** |

以 [七期原证据](acceptance/evidence/v07/metric-completeness/continuous-v3-reverified.json)为粗基线：应用峰值约 240 MiB RSS，平均约 0.024 vCPU，数据库约 44.4 MiB 加 4.2 MiB WAL。未包括宿主机、代理、额外回测负载；不可外推到月成本。1 GB 只能作为候选下限，2 GB 留更多余量。记录目标准入、自动重启、内存峰值、CPU、流量、持久盘大小、备份成本及用尽行为，才确定容量。

获准后从目标主机验证 BingX 公开 REST 业务码、字段、时间、精度与八周期，以及实际 WebSocket、心跳和断线恢复；从日本真机测试到该主机的 HTTPS/WSS。不能访问即停，不更换代理绕过限制。手机在线和云端持续运行是两个检查项。托管模型维持关闭。

来源：[Railway 免费](https://docs.railway.com/pricing/free-plan)、[计费](https://docs.railway.com/pricing/plans)、[地区](https://docs.railway.com/deployments/regions)、[网络](https://docs.railway.com/networking/public-networking/specs-and-limits)、[卷](https://docs.railway.com/volumes/reference)、[硬限额](https://docs.railway.com/pricing/cost-control)；[Oracle 免费](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)、[日本 FAQ](https://www.oracle.com/jp/cloud/free/faq/)；[Sakura 规格](https://vps.sakura.ad.jp/specification/)、[付款流程](https://vps.sakura.ad.jp/flow/)、[东京受理](https://vps.sakura.ad.jp/contents/info/202610-pendingapply/)；[AWS 价格](https://aws.amazon.com/jp/lightsail/pricing/)、[快照](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-faq-snapshots.html)；[Render 免费](https://render.com/docs/free)；[Tailscale 免费计划](https://tailscale.com/docs/account/manage-plans/free-plans-discounts)、[证书公开范围](https://tailscale.com/docs/how-to/set-up-https-certificates)；[BingX 适用范围](https://bingx.com/en/support/articles/11263347398927)、[使用协议](https://bingx.com/en/support/articles/360033286474/)。
