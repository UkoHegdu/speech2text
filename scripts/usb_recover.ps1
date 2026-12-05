# Restarts the Root Hub feeding the webcam mic (Logitech Brio 100) through the
# Dell monitor's built-in hub chain. Restarting the Genesys hub one level down
# isn't enough: a dead Root Hub can't be woken by restarting its own child, so
# this targets the Root Hub directly (briefly disconnects/reconnects every USB
# device on that controller, not just the webcam). Run elevated — installed as
# a scheduled task (Speech2Text_USBRecover) so the app can trigger it without a
# UAC prompt each time. See memory: project_usb_mic_hub_chain.
pnputil /restart-device "USB\ROOT_HUB30\5&2de1419a&0&0"
