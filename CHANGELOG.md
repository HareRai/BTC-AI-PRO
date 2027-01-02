# 更新日志


## v1.0.0 · 经授权独立安卓时间参考研究（未发布）

- a4e8662 真实安卓仍因未来报价被拒绝；宿主、安卓网络时钟偏差仅诊断，不用于校正。新增独立非发布原生授时实验、保守区间条件重放及原额度冲突专项测试；所有结果固定禁止实时准入及策略发布。
- 原95秒、2秒、8秒、19/95限额、原策略与全部风控不变。正式时间权威、持续行情和可覆盖签名仍待验证。

## v1.0.0 · 持续决策关键路径减负与严格阶段证据（未发布）

- cbf1e03 实际APK及离线16项、真实初始独立重放通过；持续会话多次瞬时准入，240秒内无独立分钟快照。380笔成交均领先模拟器205–259ms；系统授时帮助返回255导致实际刷新未执行，不能宣称已校时。
- 复用完全同一行情准入函数的只读就绪分支，避免无用八周期历史深拷贝；真实第一/第二分析仍复制并逐项核验原证据。固定阶段拒因、真实Worker时间/原生回执延迟和水位、刷新与决策追踪，日志在关键校验之后。仅修正官方帮助返回255的已证实测试前检差异；原时间、95秒、2秒交接、8秒决策、500ms节奏、REST限额、策略及风控不变。

## v1.0.0 · 安卓模拟器自动授时诊断（未发布）

- 201de9b 实际离线16项通过，首次在线450帧后未来报价拒绝，独立重放一致；原始444帧中439笔成交全部领先接收650–685ms，模拟器相对宿主机约落后0.78秒，未证实宿主机或交易所UTC准确性。
- 仅隔离验收模拟器在真实在线采集前进行一次有界的系统自动网络时间刷新，记录宿主授时、系统设置、时间服务及前后原始时钟区间。未手动设置时钟，不以成功刷新代替时间证明，不改变App或准入规则、95秒预算、策略及风控。

## v1.0.0 · 安卓独立验收模拟器启动/ADB稳定确认（未发布）

- 485cd91 APK、移动全量及原生实验通过；实际模拟器启动后root调用ADB closed，尚未安装或在线采集，不能判断未来报价修复。
- 仅验收设施固定单个模拟器serial、实测boot/package service/UID连续确认，原90秒root阶段内最多两次请求并保存原始响应，拒绝未验证连接。原离线防火墙、真实在线、市场时钟及全部风控不变。

## v1.0.0 · 双通道首次未来报价拒绝与真实时钟诊断（未发布）

- f710be7 真实离线16项及事务断点通过，在线原始完整重放确认最新成交晚于冻结设备时钟341ms，392笔均领先501–518ms；未生成实时快照。
- 细分未来报价/陈旧报价/心跳拒因；原95秒硬预算与15秒Worker交接预留不变，仅双通道首个3秒等待耗尽且最新成交仍在未来时，增加一次最长3秒的同会话观察机会（无新增REST、重连或校时），仍要求真实非未来行情。记录设备/宿主时钟区间仅诊断。在线验收仍待进行。

## v1.0.0 · 安卓真实在线恢复通过及本机事务时效加固（未发布）

- `3e44a10` 实际 Android 模拟器在线13项、独立公开初始输入重放、离线12项与临时同签名覆盖通过；实际OS断网至新快照372.990秒，漏5个完整分钟。三个实时快照均关键周期冲突而观望，未发布策略单。
- 滚动私有事务在 SQLite 写锁、累计风控、两行插入、回滚和关闭后重验当前原生证据，过期不标记本分钟完成；隔离模拟存储断点自检纳入实际离线安卓验收。真实发布仍关闭，原签名及完整生命周期仍待验证。

## v1.0.0 · 安卓首次严格准入定位与独立原始重放（未发布）

- 真实安卓网络前检与19/19 REST双时钟节奏通过，430帧后首次 Worker 严格准入拒绝，OWNER_CLOSE 为后续清理；尚未恢复真实快照。旧记录缺少实际输入，不能确定内部拒因。
- 增加固定拒绝分类、仅独立测试包保留真实公开初始输入及同一 bundled WASM 重放验收。原策略、八周期双读、时间、风险、限额、预算与受控重连不变；真实安卓在线、原始签名仍待验证。

## v1.0.0 · 安卓在线验收前置网络与 Java 8 实验构建修复（未发布）

- 上轮 APK、临时同签名覆盖、实际 WebView 及全部核心测试通过；在线测试点击前因目标 App 的默认网络暂不可用而失败，尚未开始采集。将网络稳定前检放在正确的实际点击前，维持原40秒等待/10秒连续验证，严格记录真实网络迁移，不改市场与风控门。
- 修复共享读取器 Java 8 语法及独立实验包编译依赖；双时钟、边界、限额、95秒及原策略全部保持。实际在线与原签名仍待验证。

## v1.0.0 · 安卓实时双时钟请求节奏修复（未发布）

- 实际安卓 19/19 REST 已完成，首次独立核验仍失败；证据显示 wall 3499ms / elapsed 3500ms，不符合原双时钟3500ms下限。
- 在实际请求时间戳采集处统一等待双时钟达标，贯穿首次采集及同会话刷新；原95秒预算、限额、边界、真实数据、原策略与全部风控不变。新增有限失败原因与专项回归；实际在线恢复及用户原签名仍待验收。

## v1.0.0 · 安卓持续行情原生终止证据修复（未发布）

- 实际 v17 编译、临时同签名升级及 WebView 撤销已通过，真实安卓在线首次 contracts 读取取消，未通过验收；保留独立原始归档。
- 增加不可覆盖首次终止原因、原生缓冲拒收类型及边界计数、实际公开 REST 双时钟和设备网络/状态迁移证据；保留全部原准入、容量、时效、限额、超时、重连及风控。
- 新增18项原边界离线回归；重新验证真实安卓在线，禁止把诊断通过当成持续策略恢复或正式签名交付。


## v1.0.0 · 安卓持续分析接入候选（未发布）

- 保持原安全重连、八周期闭合双读、原策略/风控；仅已完成二阶段决策标记当前分钟。未完成可在当前分钟重试，不补造遗漏分钟。
- 仅允许原生当前回执完成后展示八周期趋势和六类策略结构/风险状态；断线、行情门不满足或分钟变化撤销。可执行策略单存储与发布继续关闭。
- 增加 v17 验证构建、临时签名覆盖演练和真实 Android 在线恢复验证；实际用户 v16 原签名仍需恢复，禁止提供不兼容签名作为升级包。详见[接入专项](docs/acceptance/evidence/v08/rolling-android-integration-20261231.md)。


## v1.0.0 · 经授权的120分钟严格安全与有界重连验收（未发布）

- 受控真实断线复核双会话及原始重放通过，实际冷却300.554秒。用户批准独立120分钟严格安全长测，一次真实计时，断线与重新准入计入中断，不计为实时可用。原单会话失败记录、全部风控、原预算和限额保留；仅明确WS结束可在专项中走原5/10/20分钟有界重连，其他证据异常终止。新专项待实际长测及复验，未开放策略发布。详见[验收口径](docs/acceptance/evidence/v08/dual-safe-soak-20261231.md)。

## v1.0.0 · 双通道断线恢复专项（未发布）

- 严格长测连续 91 次分钟双阶段复核后遭遇真实 WS 连接关闭；11 个不可用报价样本全部阻断，原长测未通过。新增独立受控断线复核：保持原 5 分钟冷却、95 秒初始预算和全新八周期双读，验证旧 Worker 失效与新会话，保留原始证据并重放。原长测、风控与策略不变；专项尚待真实在线结果。见[失败及专项说明](docs/acceptance/evidence/v08/dual-reconnect-20261231.md)。

## v1.0.0 · 原严格长测真实失败与独立长时隔离研究（未发布）

- 原120分钟严格复验首次准入后46.526秒再现真实同根1m WS累计量下降，121秒判失败；保持原测试、隔离、策略与风控；无策略发布。
- 独立研究新增真正120分钟、121连续收盘窗口及至少7199个一秒报价证明样本，所有原时限/完整性/交叉证据、同会话原始帧回放和拒绝条件保留。不替代原严格验收，不自动启用新准入。详见[真实失败与研究证据](docs/acceptance/evidence/v08/multiple-period-quarantine-20261230/README.md)。

## v1.0.0 · 1h真实收盘专项与后端最新尾行核验（未发布）

- 真实八周期连续独立观察8/8，捕获两次1m累计量回退（未解除隔离，不是正式持续准入）。1h收盘+9/+12.5秒双读失败，+22/+25.5秒及+36/+39.5秒各通过且与独立1m完全一致。
- 仅5m/15m/30m/1h原生、Worker、后端实际请求增加22秒首读最低时序；后端新确认尾行增加独立精确复读，异常整页阻断，原九频道及全部限额/准入不变。启动原120分钟严格同会话复验与断线演练。真实长测、正式策略发布和签名真机仍待验收。详见[实际证据](docs/acceptance/evidence/v08/multiple-period-quarantine-20261230/README.md)。

## v1.0.0 · 15m/30m真实收盘修订专项（未发布）

- 实际两个自然边界、20个REST原始响应：早期双读均失败，+22/+25.5秒及+36/+39.5秒独立双读和已确认1m交叉核对一致。安卓调度与Worker仅把已实测5m/15m/30m增加首读22秒守卫，原准入门、限额、时间预算和精确一致性均保留。其他周期不推测。
- 独立只读研究在原8秒预算内加入八周期交叉核验，并把最终观察回执的报价冲突检查置于同一锁；启动1h独立自然边界测量。无策略发布；不等同实时持续准入。详见[专项证据](docs/acceptance/evidence/v08/multiple-period-quarantine-20261230/README.md)。

## v1.0.0 · 5m收盘稳定性读取时序（未发布）

- 连续三个真实5m收盘边界：+9/+12.5秒双读全部不一致，+22/+25.5秒与+36/+39.5秒各三次独立双读一致，30个原始REST响应重放通过。安卓持续核验新增5m首读至少收盘后22秒的守卫；后端Worker独立核查实际请求时刻。保留原预算、限额、双读一致性、重叠、时效及九频道安全门；任何后续不一致仍阻断。
- [真实专项与回归](docs/acceptance/evidence/v08/multiple-period-quarantine-20261230/README.md)。真实持续策略、长测、签名与真机尚未通过，不开放策略发布。
- 真实滚动研究随后在30m收盘后9/12.5秒双读失败。通过独立1m聚合交叉核验定位最新收盘行修订；已启动15m/30m分周期真实固定时序研究，不推测其他周期稳定性。跨周期核查仅作额外证据，绝不以聚合替代独立真实K线。

## v1.0.0 · 八周期成交量回退隔离恢复（未发布）

- 真实30m累计成交量回退阻断首次准入；保留原始失败证据。安卓持续核验的持久化异常坐标扩展至八周期，恢复须同时满足原五分钟冷却、受影响K线收盘、全新严格独立证据会话。相同开盘时间的不同周期不得相互清除；原有限额和自动重连预算不变。
- [回退专项与独立研究](docs/acceptance/evidence/v08/multiple-period-quarantine-20261230/README.md)：本地回归通过；独立的形成中行情诊断/真实收盘权威隔离研究与严格实时准入分开，不发布策略。线上长测、安卓真机、签名仍待验收。
- 新披露依赖审计缺陷 GHSA-p9q2-3w37-w9wr：仅更新 minimatch 至 11.0.25 及其必要传递依赖，本地 npm audit 零漏洞；远端 CI 需独立通过。

## v1.0.0 · 真实恢复专项复验（未发布）

- [双轮真实原始证据](docs/acceptance/evidence/v08/natural-volume-recovery-20261230/README.md)：首轮恢复后再次异常导致失败；第二轮五分钟隔离、受影响收盘坐标双读、八周期新会话、六类策略评估和额外 60 秒同会话观察通过。两轮均未发布策略。
- 完整核心 CI 通过；继续按原标准进行 120 分钟严格长测。上述恢复专项不代表正式发布、真机持续在线或同签名升级通过。


## v1.0.0 · 实时异常隔离重连冷却修复（未发布）

- 真实 15 分钟恢复专项发现冷却期间不停重连，导致新的 1m 成交量异常持续累积。故障连接彻底关闭，原五分钟隔离同时以单调时钟和壁钟约束；冷却期间不拨号，独立的真实已收盘历史继续维护。
- 全新会话后仍需受影响收盘坐标双读、现有归档与代际核验、八周期和风控准入。新增[真实失败原始证据与专项](docs/acceptance/evidence/v08/volume-reconnect-quiet-20261230/README.md)，不降低门槛、不开放策略发布。真实恢复、连续长测、签名与真机仍待验收。
- 安卓持续分析收据区分“核验未完成”“已完成但不合格”“候选仅事务回滚演练”，不把缺失/失效的第二次证据误报为观望结论。见[专项回归](docs/acceptance/evidence/v08/rolling-decision-completion-20261230/README.md)。


## v1.0.0 · 前台持续实时核验原生控制器（未发布）

- 复用原首次 95 秒严格采集，原生同会话增量 WS、独立串行滑窗限额续读、固定序号回执及两阶段私有决策接入页面。刷新或旧水位失败即阻断；不发布真实策略单。
- 集中保留[本地专项记录](docs/acceptance/evidence/v08/rolling-controller-20261230/README.md)及严格线上长测的失败首因摘要。正式连续策略发布、自动重连、签名与真机仍待验收。

## v1.0.0 · 持续会话内部两阶段决策（未发布）

- 初始冻结证据不能直接算当前策略；基于后续同一原生会话两次独立证据调用原策略与风险逻辑。新数据、收盘、过期、重放或新 REST 更新阻断旧决策；原生精确 ACK 水位及非发布 Worker 状态专项，不输出可执行策略单。
- 根据核心 CI 的格式差异修正两文件，重跑独立诊断并归档结果。完整移动端集成与签名交付仍未通过。

## v1.0.0 · 实时数据失效诊断补强（未发布）

- 断线时保留首个有限类别用于真实长测留证，区分成交量回退、时间异常、响应异常、心跳/传输问题；不记录原始帧，不改变准入或重连门槛。

## v1.0.0 · 第八阶段内部持续会话专项（未发布）

- 原严格初次采集之后增加内部同连接有序增量证据、滚动独立收盘双读及原风险核验，切断旧会话和过期数据；新增离线 Python/Java/WASM 回归入口。未开放页面持续发布。
- 保存 [120 分钟真实长测失败原始证据及专项结果](docs/acceptance/evidence/v08/continuous-observation-20261229/README.md)，不修改验收阈值，不替代真机。

## v1.0.0 交付候选（开发中）

- 断线时旧 WS 报价即时标记为缓存陈旧，保留报价时间水位；新连接不得借用上一条旧实时报价恢复就绪。追加同候选 120 分钟隔离真实行情和独立重连长测入口，不启用生产资源。

- 后端收到拒绝的 WS 帧立即撤销同会话就绪并按原退避重连；成形中 K 线的 WS/REST 写入和会话代际复核使用同一内存锁，拒绝旧会话 REST 覆盖。保留原收盘历史、时效与风控门槛，补充六项并发及故障回归。

- 修复后端报价内存发布的 WS/REST 双线程检查与赋值竞态，保留原时间与风险门槛；两种旧报价迟写顺序新增回归，手机重放同源方法同步初始化锁。

- 更新 Expo CLI 传递依赖 node-forge 1.4.5 → 1.6.0，保留原所有直接依赖及审计门槛；独立锁文件解析和审计 0 漏洞，完整构建另行核验。

- 修复安卓直连展示层 WS/REST 竞态：共享前台会话报价水位，拒绝倒序与同毫秒冲突；只有实际采纳且仍有效的推送才延后 REST，旧代际回调不得更新新会话。原实时策略准入、时效和限流门槛不变。

- 离线演示先展示策略单或观望原因，再展示八周期指标；保留醒目的模拟声明。
- 安卓新增浅色和深色外观，可在设置中手动切换或跟随系统；K 线和回测图表同步配色。

- 增加私有部署的单实例启动、配置预检、受控 HTTPS/WSS 模板与验收矩阵。
- 提供只读行情 WebSocket，与 REST 共用已校验报价，不增加交易所订阅或交易能力。
- 核对第八阶段部署费用、真机和签名边界；尚未部署生产或发布正式版。
- 修复安卓公开风控读取取消时已确认的成交量倒退原因未进入单次前台复核计划的问题；原限流、风控和不发布边界不变。
- 安卓实时行情收集增加原始K线解析器拒绝的精确时间诊断：周期、开盘/接收毫秒、周期余数和超前量；原门限及不发布状态不变。
- 真机确认为1m开盘时间比本机接收时间超前383ms。只在无私有方案的采集诊断中隔离正确对齐、提前不超过500ms的单条合法形状消息，原始未来值永不参与计算；须3秒内取得同一根独立合法新帧，否则仍拒绝。

- 修复实时采集结束时，逐笔时间提示与冻结原始帧之间可能插入更新的竞态；在同一接收锁内核对并冻结，不更改时钟、成交量、风控或报价时效限制。

- 对已确认的1m累计成交量倒退，公开无私有方案的单次前台自动复核改为全新八周期已收盘历史双读；受影响根必须明确重新确认，历史分析与完整实时准入独立显示。不使用旧异常数据，不发布策略。

- 历史自动复核保持原3500ms单调请求间距，并等待实际原始壁钟请求间距与不同响应毫秒，防止跨周期真实读取时序拒绝；其他路径不变。

- 独立收盘历史的1m双读在原请求节奏之后选择安全分钟窗口，保留原95秒期限与所有时序/数据核验；失败不补读、不发布。原实时及普通读取保持不变。

## v0.7.0 · PR #10 第四次专项修复

- 将报告正文逐项与可信事实对账，并核查整份报告身份、标题和内容；保留原后端及安卓运行时与历史证据。
- 加入 312 项独立变异回归与额外正文负例。见[验真说明](docs/acceptance/PHASE_07_BODY_VERIFICATION.md)。

## v0.7.0 · PR #10 第三次专项修复

- 将已计算的净收益、平均盈亏比、盈利因子等按统计区间投影到回测分析报告；原计算口径和历史产物不变。
- 增加指标完整性清单、独立账本和严格的区间／数值／单位变异校验。见[专项指标矩阵](docs/acceptance/PHASE_07_BACKTEST_MATRIX.md)。

## v0.7.0 · PR #10 第二次专项修复

- 保留各训练、验证、留出及滚动测试已计算的胜率；区分 0% 和无交易，旧结果不改写。
- 增加从统计、SQLite、API 到 Local/Mock 的数值断言，以及安卓展示与长测校验回归。详见 [第七阶段记录](docs/acceptance/PHASE_07.md)。

## v0.7.0 · PR #10 独立复验修复

- 历史模拟解释按全区间、训练、验证、留出与滚动窗口分别呈现；没有对应统计时明确不可用。旧版错误标签在读取报告时修正，不修改历史回测产物。
- 分别陈列六类原有策略的实际评估、拒绝以及风险阻断情况，不改变策略或风控门槛。
- 安卓重新打开与重新进入前台时只读恢复已提交的任务；报告详情重试不触发新调用。新增 0010 迁移保存任务恢复映射。
- 修复版长测、回归与 ARM64 预览验证见 [第七阶段验收记录](docs/acceptance/PHASE_07.md)，不代表独立验收已经通过。

## v0.7.0 · 第七阶段开发候选

- 新增默认本地的中文八周期、策略、风控与历史模拟解释，安卓分析及设置入口。
- 预留严格校验的 OpenAI 证据排序，模拟与真实用量分离；真实调用默认禁用。
- 新增不可变快照、报告与用量账本、缓存和任务取消；详细验收进度以 [第七阶段报告](docs/acceptance/PHASE_07.md) 为准。

## v0.6.0 · PR #9 独立验收修复

- 风险监控完成健康状态和行情采样后再读取统一 UTC 评估时钟，保留真实未来报价、旧价及断线阻断。
- 安卓在前台提示、本地调度和系统展示前重查静默时段，保留站内消息及严重风险例外。
- 修复前的长测及 APK 不是本次凭证；同提交的新长测、测试 APK 和独立复验需分别核对。

## v0.6.0 · 开发者自检 · 2026-12-21

- 增加监控调度、行情和服务风险预警、六类价格提醒、不可变信号记录、策略单归档以及授权 API。沿用第四阶段六类策略与风险门槛。
- 迁移 0008 引入持久队列、站内信和发送尝试记录。修复监控暂停过早结束风险记录、跨断档误判穿越和过期提示问题。
- 安卓新增监控中心、历史筛选、通知设置、前台本地通知及 HTTPS 地址选择。提供独立 ARM64 测试包。无远程推送、实体设备或生产部署验收结论。
- [真实长测、回归和故障证据](docs/acceptance/PHASE_06.md)。市场未产生正式策略单，不推断收益。

## v0.5.0 · PR #8 已合并 · 2026-12-21

- PR #8 复验修复（minute-3）。多空市价、限价、条件单按上一分钟量预估，执行分钟收盘验证流动性。零量不成交，持仓退出保留风险，期末无法确认退出则拒绝完成。
- 区分开盘可执行与分钟内触发。挂单入场和撤单竞争默认先撤，同时可能止损时保留损失。新增执行事件、交易明细、安卓展示和事件 CSV，旧报告继续按原版本解释。详见[成交模型](docs/EXECUTION_MODEL.md)。
- [修复后证据](docs/acceptance/PHASE_05.md)保留四组真实历史回放与 30 日 5m 重复运行结果。未修改策略参数，所有账户均无交易。旧版 120 分钟长测只对应原运行版本。
- 确认 PR #7 已合并，记录历史研究的实施顺序、数据时间语义、验收边界和基准提交。

## v0.4.0 · PR #7 修复后重新验证 · 2026-12-20 UTC

- [验收报告与原始证据](docs/acceptance/PHASE_04.md) 对照 `5596bb2` 和 `504cabf`。多空反转后两例有效数均归零，14 次字段篡改全部被拒绝。
- 后端 225 项、另 12 个子测试、安卓 20 项、跨端 12 份快照和 ARM64 调试编译通过。新增 54 项后端回归。
- 在修复后的 42 个运行文件上重新采集 BingX 公开行情。7201 秒零断线，限流计数增加 18，独立断线恢复 33.067 秒，未解决争议 0。真实候选与正式发布均为 0，未为发布放宽条件。

## v0.4.0 · PR #7 最终验收修复 · 2026-12-20

- 六类持续规则独立版本化，监控按已收盘行情复核原计划。区分待入场取消和已有观察事件的终止，历史快照不变。
- 发布前重新构建信号、编号、时点、量能、评分、风险和证据，拒绝时返回结构化原因。安卓图层直接过滤非活动记录。
- 增加多空反转、量能、逐字段故障注入及跨端回归。以下旧长测只对应修复前源码。

## v0.4.0 · 开发与真实行情长测完成，待最终验收 · 2026-12-20

- [真实行情证据及限制](docs/acceptance/PHASE_04.md) 已归档。计时 7201 秒，九项订阅、八周期更新，零断线，31 次限流，另行断线演练 52.061 秒恢复。真实候选及正式策略均为 0。
- 代码 CI 通过后端 171 项、安卓 19 项、跨端 12 个合成快照和 ARM64 调试编译。未进行真机或正式部署验证。

## v0.4.0 · 安卓策略核验与长测复核 · 2026-12-20

- 安卓新增快照风险字段、分批总量、评分合计、八周期证据及报价时效检查。候选过期或监控暂停时隐藏，历史费率标注为发布时数据。
- 增加独立 JSONL 核验工具和异常日志测试，检查提交、来源文件、连续时长、逐分钟数据和重连证据。

## v0.4.0 · 真实行情长测准备 · 2026-12-20

- 独立工作流使用单个公共 WS 会话验证 120 分钟连续性及断线恢复，额外记录调度进度、订阅、报价时间与采集错误。只归档 JSONL，失败时保留已取得的样本。禁止在已有行情或策略数据的库上启动长测。

## v0.4.0 · 第四阶段开发（PR #7，未验收） · 2026-12-20

- 新增六类策略候选、闭合行情准入、成本与仓位独立校验、风险设置、SQLite 0006 不可变策略快照及状态事件；安卓策略中心与核验后复制。默认不生成正式策略、不提供交易执行。
- 合并最新成交和确认后分钟价格范围再评估生命周期，避免历史目标触及覆盖同次实时止损；有多个新阈值命中时标记顺序不确定。增加多空回归、调度器持久化回归及后端到安卓快照契约 CI 检查。
- 补充策略、接口、数据库、风险设置及阶段验收指南；此提交时真实行情长测与正式环境验收尚未完成。

## 历史回放修复 · 2026-12-20

- 已确认、无争议且 OHLCV 数值相同的重复抓取保留首次确认及可用时间。混合页仅写入需要更新的行。争议恢复原值仍需独立复核。

## v0.3.0 验收修复 · 2026-12-20

- 逐对识别关键冲突与短期逆势，分离区域历史参考和形成后验证，增加等高等低、供需与摆动回撤。
- 图表绑定同版行情并校验完整 OHLCV。CI 强制执行后端85%和分析90%覆盖率。

## v0.3.0 · 2026-12-20 · 待独立验收

- 迁移0005保存可用时间及旧版本。新增只读分析、指标增量缓存、结构、区域、背离、分类及中文多周期解释。
- 安卓分析页、离线图层、六种副图。修正真实样本 MFI 平价方向的浮点误差，新增独立对账、时间截断及历史重放测试。
- 直连仅最新价。无持仓量推断、交易策略或执行接口。

## v0.2.0 · 2026-12-19 · 已验收，PR #4 合并于 1e53a41

- 最终验收修复（PR #4）沿用 v0.2.0。REST 逐次记录请求发起与响应接收时刻，跨收盘边界整页重取，完整性和重叠校验前不写确认序列或进度。
- 迁移 0004 对缺乏请求时间证据的旧记录保留原值并标为待核验。冲突先整体隔离，再独立复查。分页与覆盖报告区分物理记录、有效区间、待核验和争议。安卓图表发现争议时清空旧图。
- 在第二阶段已有归档规则和迁移上加入单连接 WS 采集、REST 快照与断线重查、八周期 SQLite 归档、冲突事件、分页和只读接口。
- Android 保留直连模式，后端模式增加综合行情及本地图表。持仓量未核实单位，继续禁用。
- 增加断点、恢复、字段验证、网页图表内核和联网核对测试。[验收范围](docs/acceptance/PHASE_02.md) 区分真机与编译。

## v0.1.0 · 2026-12-19 · 已验收

- 新增 Expo Android 工程、六项中文导航、只读 BTC-USDT 成交价、时间与连接提示。未开放模块不显示模拟结果。
- 新增 FastAPI 健康、就绪与报价端点，SQLite/Alembic 状态迁移、REST 限流和数据校验。
- 新增八周期分页及历史窗口探测、公共 WebSocket 心跳和断线演练、离线自动化测试、CI 和 EAS APK 配置。
- 将 Expo 传递依赖 minimatch 限定为通过本轮审计的版本。更新依赖时复核覆盖项。
- [阶段验收](docs/acceptance/PHASE_01.md) 已通过，见 PR #3。没有部署服务器、发布安装包、生成策略或访问交易账户。

## v0.5.0 · 第五阶段实现与开发者自检 · 2026-12-21

- 增加只读冻结历史、预热和跨周期对照，复用指标、六类策略、持续条件与风险计算。历史重建和实时发布分别准入。
- 增加分钟回放、模拟订单与分批退出、保证金、手续费、滑点、资金费对账、绩效、基准、分组、留出、滚动、单参数敏感性、压力和重采样。
- 迁移 0007、独立工作进程和私有 API 支持排队、取消、恢复、分页、对比与导出。安卓回测页支持配置、进度、图表、交易和本地文件保存。
- 修复可立即成交限价的价格保护和压力滑点一致性。历史缺失结算单独记录。修正安卓设备判空，统一旧图表测试的 SQLite 与读取时钟。原断言和覆盖门槛保留。
- [验收记录与限制](docs/acceptance/PHASE_05.md)区分真实历史、人工测试、构建验证和真机状态。

- Phase 8: the repeat strict soak (52633078229) again failed on a natural same-socket 1m cumulative volume decrease (0.8931 to 0.8929, 315 ms) after approximately 62 seconds of admission. Preserve all eight application records with digest. Added a separate public trade witness diagnosis comparing deduplicated trade-derived closed 1m OHLCV against two exact REST reads; no strategy or admission, no runtime changes, no relaxation of strict acceptance. Diagnostic match does not prove live readiness.

- Phase 8: actual trade witness obtained 642 distinct trades across two closed minutes. Both official REST pairs agreed; trade-only aggregation matched all fields in only one of two (other open differed), so never use it as authoritative OHLCV. Added isolated rolling closed-authority research with exact paired confirmed closed REST, overlap continuity, original historical analysis and six detectors, separately timestamped trade freshness. Original strict live admission, risk gates, and publication unchanged and still not accepted; no APK or strategy ticket released.

- Phase 8 alternative closed-authority short real research (cfa7dd4, 52635657158) completed four independently verified closed observations and 1,251 distinct trade ticks; original weekly extreme-volatility gate withheld all strategies. Archive all 20 original records. Added a separate 120-minute no-publication research soak requiring every newer minute, every changed period, 1s fresh quote evidence, independent replay of exact REST bodies and timing, without altering the original nine-channel strict test, risk parameters or publication.

- Phase 8 alternative closed-observation strict soak (135c38d, 52638486345) failed after initial eight confirmed pairs and 26 valid quote samples on an undifferentiated connection/quote ambiguity denial. Archive the exact artifact and SHA256. Added a separate bounded trade-vs-lastPrice timestamp/order diagnosis; no inference of missing trade order from last-price update E, no admission or publication changes, no blind strict soak rerun.

- Phase 8: archived the actual five-minute two-channel diagnostic (0e26aff8, run 52650215800): 299 samples, ten same-T distinct-price trade events and one ambiguous sample with independently fresh lastPrice; no transport failure in that session. Sample audit and job-event JSONL retained. Historical failed sample remains unresolved; no change to admission, publication or strict long-test outcome. Runtime-lab artifact is not an upgrade APK.


- Phase 8: isolate public raw-frame quote recovery research. Two receive clocks, exact application payloads, all frame/idle decisions, session boundaries, hashes and independent replay; same-T differing trade prices deny the witness until a strictly newer fresh trade, source E remains separate, duplicate/older/future-at-receipt ticks cannot refresh it, transport/identity/clock faults latch until a new session. Five minutes live capture followed by a controlled close and independent 60-second session. No original runtime/strict acceptance/risk changes, no publication. Synthetic regression is not live acceptance.

- Phase 8 backend: preserve an independent monotonic WS trade-time witness inside the collector. Same-time conflicting prices explicitly revoke quote/strategy readiness (no receipt-order tie-break, no REST resolution); a strictly newer trade can restore quote evidence only, never clear volume/closed-window/connection gates. Equal-time duplicate quotes do not refresh receipts; equal-time REST cannot replace current WS. Preserve exact string trade IDs, reject conflicting duplicate records, and synchronize whole trade batches with readers. The previous strict live failure remains unaccepted; no strategy release or APK claimed.

- Phase 8 Android: package the exact quote-order witness with extracted live collector methods and initialize its session state and reentrant lock in the native analysis worker. Preserve original nine-channel/eight-pair gates; add synthetic same-time denial and strictly-later recovery tests; no publication. Extracted-core local checks and replay regressions pass; real device/online acceptance pending.

- Phase 8 actual raw-frame quote recovery research (52663926245) passed with 4553 records: 32 frame-visible conflict intervals, all recovered at strictly later trade T (maximum observed 268 ms); controlled new session independently had fresh witnesses after 5654 ms. All raw application frames and clock receipts independently replayed and hashes verified; archive the exact original ZIP. No inference of exchange execution order, no full eight-period live admission or production release. Fix lint/format detected on the intermediate backend integration commit; exact latest CI still required.

- Phase 8: replay the exact archived actual trade frames through the newly extracted Android collector implementation. All 4553 records/2501 trade frames match 32 blocked intervals and 32 clean strictly-later recoveries; no nine-channel or strategy admission because missing candle data remains missing. Include the immutable archive replay in Android verification CI, not as an APK asset.

- Phase 8: repeat the original separate actual natural-volume-recovery test against the exact quote-order-integrated collector. Add only a coherent witness diagnostic (ambiguous implies stale); retain all prior timeouts, five-minute quarantine, exact closed reads, eight-period, six-family and subsequent same-session requirements. Not the strict two-hour soak, no production deployment or device QA.

- Phase 8: exact renewed strict-path natural recovery run 52665686889 failed before initial readiness on a real same-WS 30m cumulative volume regression; the original 300-second initial budget expired before the affected 30m close. Archive original evidence. Add a separate diagnostic forming-shadow/confirmed-closed authority experiment for all eight periods and strict independent quote witness. No clamping, no ignored affected coordinate, no original gate or timeout change, no publication. Actual raw frames and double-read bodies must replay; a natural rollback is required for the diagnostic to be conclusive.

