# CarDash

CarDash 是 CarWithin 与 NinebotDash 的非官方 iOS 融合版本，一个应用内提供 CarPlay 和仪表导航两种模式。使用统一的车辆配对入口；两个模式读取同一份已确认的蓝牙凭证，切换前等待旧连接释放。

本轮适配目标：[CarWithin v1.0.10](https://github.com/xmz28/CarWithin/releases/tag/v1.0.10) + [NinebotDash v1.6.7](https://github.com/zyfzsi/NinebotDash/releases/tag/v1.6.7)（源码适配已修复，完整 IPA 编译待手动执行）。构建是否完成以 [Actions](https://github.com/Composure17/CarDash/actions) 和 [Releases](https://github.com/Composure17/CarDash/releases) 为准。手动构建产物是**未签名测试版**，需要自行签名安装；构建通过不代表已通过实车或 Apple 认证测试。

## 自动更新

- 每 12 小时只检查两边正式 iOS 发布版，北京时间每天 **08:17、20:17** 触发，GitHub 可能延迟调度。
- **自动融合编译已暂停**：NinebotDash 1.6.6 改变凭证加载代码，导致旧补丁失配；现已人工修复并验证至 1.6.7，完整 IPA 尚待手动编译验证。定时和代码推送都不会运行 macOS 编译、打包或发布；检查成功的绿色状态不表示有新 IPA。
- 手动确认上游兼容后，在 Actions 的 Run workflow 中明确勾选 `build_fusion` 才允许构建；仅勾选 `retry_failed` 不会启动编译。新版本也不会自动尝试构建。
- 手动构建时先在 Linux 检查全部源码适配补丁，兼容检查通过后才申请 macOS 编译机；匹配失败时不会继续编译。
- 排除草稿、预发布和仅 Android 更新，固定上游提交、IPA SHA-256 和融合代码版本。无变化时跳过编译。
- 经手动允许后，使用 GitHub 标准 macOS runner 运行融合、测试、iPhoneOS arm64 编译与 IPA 校验，成功后发布 prerelease，保留此前成功版本。
- 上游结构变化导致补丁或测试失败时停止本次发布并保留日志，需要修复融合适配。同一个失败候选默认跳过；可在 Actions 手动勾选 `retry_failed` 重试。
- 发布网络中断可恢复，自动重试最多 3 次。长期无仓库活动时 GitHub 可能暂停定时任务，届时在 Actions 恢复。

无需向云端提供个人 Apple ID、签名证书或车辆密钥。

## 使用

1. 在“连接车辆”页扫描并配对自己的车辆，按提示在车辆上按 P 键确认，验证成功后设为当前车辆。
2. 在 iOS 设置中连接仪表 Wi-Fi。
3. 选择 CarPlay 或仪表导航模式，切换时等待旧连接释放。
4. 高德 Web 服务 Key 在导航设置中填写，不要提交到本仓库。

默认九号 4.3 寸、480×272 JPEG、最高 10 FPS、目标 `192.168.169.1`。MZ130 实际效果仍需用户签名安装后随车测试。

CarPlay 模式保留 CarWithin 自 1.0.9 起的仪表 Wi-Fi 自动启动，以及 1.0.10 的持续会话和断线重连能力。融合层区分页面切换与用户主动停止，避免切换页后错误留下手动停止标记；原生会话仍在恢复时不强制拆除。新用户默认开启仪表自动启动，已明确关闭该设置的用户仍保留原设置。NinebotDash 上游也有“检测到仪表 Wi-Fi 自动连蓝牙并投屏”，默认关闭，受配对状态和 iOS 后台运行条件限制。自动连接不承诺 iOS 强制退出应用后还能自行启动应用。

也可在 iOS 快捷指令的个人自动化中，以连接仪表 Wi-Fi 为触发条件，选择本应用的 **启动 CarDash 投屏** 动作。该动作会请求打开应用；冷启动时保存请求，界面准备好后执行。URL 入口为 `cardash://start` 和 `cardash://stop`。锁屏时是否需要解锁由 iOS 决定，尚未完成 MZ130 实车离车回车测试。

Bundle ID 保持为 `local.lok.ridescreen.fusion`，图标沿用原融合版本。更新时保持签名账号与 Bundle ID 一致以保留本应用数据。不同应用沙盒无法直接共享凭证，首次使用融合应用需要配对；两个模式只读取设备本地的 `confirmedKey`。

## 构建

macOS + Xcode：

```bash
git submodule update --init --recursive
bash Tools/build_fusion.sh
```

输出 `build/artifacts/CarDash-build-only.ipa` 不包含公开认证资源。自动流水线从 SHA-256 固定的 CarWithin 官方公开 IPA 恢复所需资源，验证证书与密钥匹配、归档完整性、真实 iOS arm64 可执行文件、未签名状态及 Bundle ID，再生成完整 `CarDash-unsigned.ipa`。

发布文件包括 IPA、对应源码 `CarDash-source.tar.gz`、candidate.json、verification.json、SHA256SUMS 和 manifest.json；源码包内的 SOURCE-LOCK.json 记录准确版本。日志位于 `build/logs`。自动化回归：`python -m unittest discover -s Tests -p 'test_*.py' -v`。

## 授权与来源

保留 [CarWithin](https://github.com/xmz28/CarWithin)（xmz28）和 [NinebotDash](https://github.com/zyfzsi/NinebotDash)（Fancy / zyfzsi）的版权、许可证与 NOTICE。融合修改按 AGPL-3.0-only 提供；NinebotDash 包含 GPL-3.0-only 及其 Section 7 补充条款，原文见子模块。应用关于页保留来源和许可信息。

本项目与两位原作者、九号、Segway、高德或 Apple 无隶属或背书关系。

Release 标签用于记录发布时的 main；实际编译提交和上游版本以 candidate.json、源码包内 SOURCE-LOCK.json 及发布说明为准。编译在 macOS 完成，完整打包和独立复核在 Linux 完成，保留全部认证资源校验。

## 1.4.0 最新融合版

[CarDash 1.4.0 build1209](https://github.com/Composure17/CarDash/releases/tag/cardash-auto-6ab9c2893deb29bb) 已融合 CarWithin 1.0.10 + NinebotDash 1.6.5，保留上游 Scene 生命周期、仪表 Wi-Fi 自动启动、持续连接和活动组件。新增投屏启动/停止快捷指令及冷启动请求暂存，修复切换模式误标记手动停止，并保留上游进行中的后台恢复。

[构建 47358707506](https://github.com/Composure17/CarDash/actions/runs/47358707506) 全部成功：34 项 Python 回归、172 项 CarWithin/融合测试（2 项跳过）、124 项 NinebotDash 测试、协议冒烟测试、iPhoneOS arm64 编译、完整 IPA 认证资源校验及独立发布复核。安装包 SHA-256：`f929cd159364907633ab003eeaff7f922aaaaa2af09d07e50aa68499834a1a74`。实际编译提交 `39a3c75676b003b8da88f0e68edf940c53b71484`；未签名，MZ130 实车效果待验证。

## 1.3.1 重连修复版

[CarDash 1.3.1 build1101](https://github.com/Composure17/CarDash/releases/tag/cardash-auto-019a2c6eeae27b84) 保持 CarWithin 1.0.9 + NinebotDash 1.6.4，修复后台错过 Wi-Fi 断连后，回到同一地址仍保留旧停止状态的路径。启用“仪表自动启动”后，确认断网并重新连接时会重建旧会话；同一次连续 Wi-Fi 连接中的手动停止仍然有效。编译及回归通过，MZ130 实车恢复效果待复测。新版上游 1.0.10 / 1.6.5 尚未包含在这份修复版内。
