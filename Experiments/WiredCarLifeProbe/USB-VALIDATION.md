# hondaplay 0.3.1 有线实车验证

0.3.1 将投屏和探测入口分行，并禁止探测打断投屏。0.3.0 报告的 28 次启动
都在 0～1 秒内被 `switch_to_probe` 关闭，USB 收发和车机分辨率尚未得到验证。

0.2.0 雅阁报告已确认：DISPLAY AUDIO / CV-FH1BC0AD 提供
`com.baidu.CarLifeVehicleProtocol`，普通 EASession 两个流均打开，收到 60 字节。
旧报告未保留内容，不能判断其 CarLife 消息类型；随后断开是否为手动拔线不明。

0.3.0 将这个配件通道接入固定版本 CarWithin 的 CarLife 引擎，复用协议协商、
认证、H.264 视频、触摸与按键处理。USB 外层遵循 OpenXPlay-Stream 的
`CarlifeFraming.kt`：8 字节大端 channel + innerLength，随后为原 CarLife 帧。
尚未在该雅阁上验证封装、协议版本、认证和画面，不能将“已打开通道”当成投屏成功。

## 操作

1. 停车测试，退出官方 CarLife 和其他投屏 App。
2. 打开 hondaplay 的“有线 CarPlay”，插入原来官方 CarLife 可用的数据线，打开车机 CarLife。
3. 看到 DISPLAY AUDIO 后点击“开始有线 CarPlay（实验）”，保持在当前页面。
   “高级诊断（不投屏）”仅供停止投屏后检查通道使用。
4. 无需填写或连接车机 Wi-Fi。本机 CarPlay 实验使用 127.0.0.1，不发送 Wi-Fi 入网信息。
   这个回环路径能否被当前 iOS 接受，仍需真机验证。可先保留手机原有网络设置。
5. 保持页面在前台观察约 30 秒；声音暂由手机或车载蓝牙处理。
6. 无论成功或失败，导出连接报告；若有画面，说明触摸、导航和声音各自是否可用。
   若要重试，先停止，再拔线重插，重新开始。切换到其他标签会停止有线会话。

## 日志判读

- `USB EA streams open`：仅配件双向流已打开。
- `USB RX frame channel=... id=98305`：收到可解析的 CarLife 版本消息。
- `USB protocol error`：封装不匹配或长度检查失败。仅记录 8 字节外层头，不记录认证或媒体内容。
- CarLife 自己的协议版本、认证和视频状态：由复用引擎给出，与本机 CarPlay 认证分别判断。
- 本机 CarPlay 已收到 H.264：仅表明画面源建立；还须车机 CarLife 接受视频且屏幕实际显示。
- `usb_accessory_disconnected`：只表示 iOS 通知配件消失，不能单凭此消息确定手动拔线或车机重连。

USB 写入使用有上限的顺序队列，处理部分写入和流阻塞；每个 USB 生命周期独立，
关闭时失败所有未完成写入，不跨重连复用数据。Wi-Fi 自动连接在有线标签暂停。
单元检查覆盖大端黄金帧、全部 7 个通道、任意切分、粘包、非法长度、队列上限、
部分写入和重置；这些检查与编译不替代 iPhone 和车机实测。

上游参考：
https://github.com/OpenXPlay/OpenXPlay-Stream/blob/main/kotlin/carlife/src/main/kotlin/org/openxplay/stream/carlife/CarlifeFraming.kt
