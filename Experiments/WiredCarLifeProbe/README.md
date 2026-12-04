# iPhone ���� CarLife����һ�׶�ͨ��̽��

Ŀ�꣺iPhone �������� CarPlay����ԭ�� USB CarLife ͨ����ʾ�ͻش����ء����谲׿�м̡�

**��ǰ��ʵ�����ʶ��EA �Ự���Ժͱ��浼����δʵ�� CarLife ���ֻ� CarPlay Ͷ����**
ʹ�ö��� Bundle ID�����޸��ںϰ� CarDash��

## ��֪����

- ���Գ�����2022 ����Ÿ�ԭ������ CarLife��
- �û���ȷ�ϣ�iPhone 14 Pro��iOS 27.0���ٷ��ٶ� CarLife ����������
- OpenXPlay �Ŀ�Դ USB �������� Android UsbManager���� iPhone ��Ŀǰ��֧�� Wi-Fi��
- ��ʵ������֤�Լ��� App �ܷ�õ����õ� iOS ���ͨ�����ٷ� App ���ò�������������� App ���ܷ��ʡ�

## Э����Դ������

��װ������ `com.baidu.CarLifeVehicleProtocol`����ԴΪ�����������������ã�
https://github.com/alexis-cnstntnpls/BR551-mmi-firmware/blob/main/spsdk_fs/etc/accessory/iap2_car_life_config.xml

�ⲻ�Ǳ������ã�Ҳ���Ǿ���������֤��Э������ԭ�ļ�ʹ�� **EANativeTransport** ���ر���ͨ EASession��
��˱�ʵ��� EASession ʧ�ܲ���֤�� iPhone ���߲����С�����������Ҫ�����о�ԭ������ӿڡ�Э��������
�����֤�� App ƥ�����ơ�û��ƾ����д����Э�飬Ҳδ�ƹ������Ȩ��

Apple �ӿ�˵����
- https://developer.apple.com/documentation/externalaccessory
- https://developer.apple.com/documentation/externalaccessory/eaaccessory/protocolstrings
- https://developer.apple.com/documentation/externalaccessory/easession

## ʵ������

1. ͣ������ͬһ��������ȷ�Ϲٷ� CarLife ����������˳��ٷ� App �����ߡ�
2. �򿪱�̽�� App����ǡ���δ���ߡ���
3. Ϊ���� USB ���������������ϵͳ��������ʱ�ر������� Wi-Fi���� App ����Ҫ���硣
4. ���복�����ݿڣ���ԭ�� CarLife����ǡ��Ѳ��߲��򿪳��� CarLife�����ȴ�Լ 15 �롣
5. ������Э�飬���Դ���������Э��ͨ�����³��ֵ�δ������Э����Ҫ���¹�������������ʱд�� Info.plist��
6. �������档�����ٹ۲�Ͽ���¼���԰�������ԭ�� USB �����������

���治�������кš�Apple ID������ƾ֤��ͨ��ԭʼ�غɡ�����ͺź͹̼��汾���¼���ڡ�

**û�������û��Э�顢�Ựʧ�ܶ����ǡ��˳���֧�֡��Ķ��ۡ�** EA ���ֻ���浱ǰ App �ɼ��������
Ҳ����ָ֤�� USB/�����ӿڡ�ģ����ֻ����֤ UI ��������������֤ USB��

## ����

macOS + Xcode���޵�����������

```sh
python3 Experiments/WiredCarLifeProbe/build.py --output build/wired-probe
python3 Experiments/WiredCarLifeProbe/build.py --output build/wired-probe --simulator
```

��� IPA δǩ������Ҫ�û�����ǩ������ʵ�������淵�غ��پ����ܷ�������� CarWithin �� CarPlay ��Ƶ�ʹ��ء�
���߳ɹ��Բ���֤�����ߺ�ԭ���Ὺ������ CarLife�����߽׶���Ҫ������֤��
