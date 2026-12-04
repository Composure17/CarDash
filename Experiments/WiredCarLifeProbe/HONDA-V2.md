# hondaplay 0.3.2 协议 2 实验适配

用户的 0.3.1 报告已解析出 USB channel=1 / message=98305，major=2；
当前引擎只接受 1、3、4，因此主动以 version_mismatch 关闭了车机通道。
同一报告的本机 CarPlay 请求 127.0.0.1 后没有控制连接，属于另一处尚未解决的阻塞。

本版为 USB 增加独立 v2 profile：

- MATCH 的单字段状态、主动 MD_INFO 和启动顺序。
- STATISTIC_INFO 发送 MD_AUTHEN_RESULT，报告空闲模块；不将其误称为手机挑战验证成功。
- 2.0;nonce 校验取第二段，按 JNI modified UTF-8 和 MD5 处理，身份与实际 MD_INFO 一致。
- HU 明确拒绝时失败；挑战已回复却尚未被接受时禁止开始视频。
- 无待处理挑战时允许 HU 视频协商；重复版本和统计消息不重置会话。
- H.264 参数集随关键帧发送，处理视频 RESET 和帧率变更。

画面源优先尝试手机 Wi-Fi IPv4，其次其他本机 IPv4，最后回退 127.0.0.1；
数据到车机仍走 USB，不发起加入车机 Wi-Fi。实际地址会写入日志。
这只是针对已观察到的回环连接失败的实验调整，尚不能证明 iOS 会接受这些启动条件。
有线源超时提示与 USB 状态分开，不再将失败直接归因于 Wi-Fi 密码。

默认仍为 1280×720 / 30 FPS。没有车机上报宽高之前，不推断 10.25 英寸的像素分辨率。
旧版未知 RSA 手机挑战仍明确拒绝；本版不声称所有协议 2 车机都已兼容。

`test_v2_session.py` 编译实际生成源码中的 Session、Link、Framing 和 Crypto，
仅将视频/触摸外设类型替换为测试边界；回放合成 v2、统计、挑战、视频流和拒绝流程。
独立校验向量覆盖 ASCII 与 JNI NUL/代理对。没有硬件时不能验证车机接受或画面显示。

协议依据（作者自己的实现与测试，Apache-2.0；未复制其 Android 后端）：
https://github.com/SadykovIV/Carlife_on_box/blob/main/tools/boot_native/md/src/org/carlife/hulab/NativeSessionProtocol.java
https://github.com/SadykovIV/Carlife_on_box/blob/main/tools/boot_native/md/src/org/carlife/hulab/NativePhoneVerification.java
https://github.com/SadykovIV/Carlife_on_box/blob/main/tools/boot_native/md/tests/org/carlife/hulab/NativeCompatibilityTest.java

原 CarWithin/OpenXPlay AGPL-3.0 来源声明继续保留。
