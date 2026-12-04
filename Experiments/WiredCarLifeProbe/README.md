# hondaplay 0.3.3

0.3.3 已将独立 MeshHun 车机模拟器验证过的确认顺序修正合入正式构建。准备打包的源码通过协议 2/4 握手、43 项会话回放、165 项 USB 和 20 项 Wi-Fi 检查；iPhone 与实车画面仍待验证。

0.3.2 增加独立 USB 协议 2 适配，并优先尝试实际网卡地址启动本机 CarPlay。
详见 [HONDA-V2.md](HONDA-V2.md)。29 项实际会话代码回放、165 项 USB 和 20 项 Wi-Fi 检查通过；尚未验证雅阁接受或显示画面。

0.3.1 修复有线启动按钮与同一列表行的通道探测按钮可能同时触发的问题。
两个入口分行，探测收进高级诊断并使用独立按钮样式；投屏已请求时，探测方法也会拒绝执行，
重复启动不会重置现有会话。用户 0.3.0 报告保留下来的 28 次启动均在 0～1 秒内
被 `switch_to_probe` 停止，没有进入 USB 帧或分辨率协商，不能据此判断车机兼容性。

iPhone 直接连接本田车机的实验应用，Bundle ID 为 `local.lok.hondaplay`。桌面及应用内使用白底黑色本田 H 图标。

## 三个入口

- **无线 CarPlay**：复用固定版本 CarWithin 的本机 CarPlay 接收、Wi-Fi CarLife 输出、声音路由和后台保持。只提供 CarLife 输出选项。车机与 iPhone 接入同一 Wi-Fi，车机打开 CarLife。声音沿用 iPhone 蓝牙连接车机。
- **有线 CarPlay（实验）**：将已验证可打开的 EA 配件通道接入 CarWithin 的 CarLife 握手、认证、H.264 和触摸引擎。本机 CarPlay 优先尝试实际 IPv4 地址，回环作为后备，车机数据通过 USB 传输；无需填写车机 Wi-Fi。尚未确认实车画面，请按 [USB-VALIDATION.md](USB-VALIDATION.md) 测试和导出报告。进入此页会停止无线会话，离开此页会停止有线会话。
- **自动连接**：首次手动连接成功后，记住当前车机 Wi-Fi。App 在前台再次检测到记住的网络时自动启动 CarPlay。手动停止后，本次网络连接不立即重启；断开重连或重新开启开关后可再次尝试。单次网络连接只自动尝试一次，防止启动失败后反复弹窗。

## 无线模式首次使用

1. 在 iOS 设置中连接车机 Wi-Fi。
2. 打开“无线 CarPlay”，在其 Wi-Fi 设置中填同一网络的名称、密码和频段；可在 CarLife 设置中填写车机 IP，留空则自动发现。
3. 打开车机 CarLife，手动启动 CarPlay；出现 iOS CarPlay 连接弹窗时确认。
4. 手动连接成功后，到“自动连接”记住当前网络并开启开关，再回无线页面。

iOS 能提供 SSID 时按名称匹配；系统不提供名称时使用显式记住的 Wi-Fi IPv4 网段，使用相同网段的其他 Wi-Fi 可能被误认，可关闭自动连接后手动启动。App 未运行或被强制退出时，不能保证后台唤醒。已经运行的会话复用 CarWithin 的后台保持。

## 有线探测的边界

用户已确认：2022 款雅阁、iPhone 14 Pro、iOS 27.0，官方百度 CarLife 插线正常。hondaplay 0.2.0 实测已打开 DISPLAY AUDIO / CV-FH1BC0AD 的双向 EASession，并收到 60 字节；未保存消息内容，尚不能判断 CarLife 版本。随后断开是否为手动拔线不明。

声明的 `com.baidu.CarLifeVehicleProtocol` 最初参考公开的其他车机配置，现已在用户的雅阁报告中确认可见：
https://github.com/alexis-cnstntnpls/BR551-mmi-firmware/blob/main/spsdk_fs/etc/accessory/iap2_car_life_config.xml

原文件使用 EANativeTransport 并关闭普通 EASession，因此配件不可见或 EASession 失败都不能直接判定有线不可行。EA API 也不区分 USB/蓝牙，需要插拔线对照。报告不包含原始通信载荷、序列号或账号。

## 构建与认证资源

`prepare_integrated.py` 只修改隔离副本，不修改 Vendor/CarWithin。`HondaPolicySmoke.swift` 验证 20 个网络匹配、首次启动、防重复、手动停止和重连场景。

云端生成的 `hondaplay-0.3.3-build-only.ipa` 不含配件认证资源。`finish_local.py` 在本机从 SHA-256 固定、此前已验证的完整 CarDash IPA 复制上游公开认证资源，验证归档和可执行文件不变，再输出完整未签名安装包。这些资源不会写入临时传输日志。

最终 IPA 仍需自行签名。编译、归档和策略检查不能代替真实 iPhone、Apple 认证或车机兼容性验证。

保留 CarWithin、OpenXPlay 及上游代码的版权和许可证。界面保留 `Powered by OpenXPlay.` 与源项目链接；这是非本田、非 Apple 官方应用。
