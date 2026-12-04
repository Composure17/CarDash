# hondaplay 0.3.4

The 0.3.3 vehicle report establishes USB CarLife protocol 2 handshaking and
VIDEO_START requests, but no same-device CarPlay control TCP connection and zero
video frames. The 1920x720 dimensions are reported by the HU's CarLife encoder
request; they are not an independent measurement of the physical panel.

0.3.4 restores the upstream same-device CarPlay Wi-Fi descriptor. Earlier USB
integration cleared SSID/password and removed parameter group 1 in iAP2 0x4301,
even when the user had configured their network. Wired starts now use and
validate those saved credentials exactly as the working wireless-source path
does. The output transport remains EA USB; no CarLife Wi-Fi discovery is started.
This is a source-startup hypothesis requiring vehicle verification, not a proven
fix for iOS private-framework behavior.

At the user's request, wired video defaults to 1920x1080 H.264 at 30 FPS. The
wired tab also offers 1920x720 and 1280x720; stop before changing. The override is
applied at display planning so the advertised CarPlay frame and CarLife encoder
response agree, and stored HU screen data cannot silently override this test.

Audio remains on the iPhone's system output, not a USB CarLife audio forwarder.
The wired page now displays the current route and provides Apple's audio route
picker. USB audio may take the route when the cable is inserted. Users must pair
the vehicle, select it in the output picker, and select Bluetooth music on the
head unit if that combination is supported. No programmatic forced Bluetooth
selection or confirmed Bluetooth playback is claimed. Keep Wi-Fi/Bluetooth on;
the obsolete suggestion to disable both has been removed.

Source timeouts reset the wired Start button instead of leaving stale running
state. Five tests execute the actual generated requestSession body and check
protected/open/invalid network descriptors, wireless behavior, credential-free
logging, and all three video sizes. Existing 43 session, 165 USB, 20 auto-connect
checks and independent MeshHun protocol-2/4 handshake tests remain required.
