package com.gesturemouse.usb

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.hardware.usb.UsbManager
import android.util.Log

/**
 * USB 连接状态广播接收器。
 *
 * 当 USB 数据线连接/断开时, 通过 [OnUsbConnectionListener] 通知外部 (MainActivity),
 * 由外部决定是否探测 PC 端 KeypointServer 并自动启动推流界面。
 */
class UsbConnectionReceiver : BroadcastReceiver() {

    interface OnUsbConnectionListener {
        fun onUsbConnected()
        fun onUsbDisconnected()
    }

    companion object {
        private const val TAG = "GestureMouse"
        const val ACTION_USB_STATE = "android.hardware.usb.action.USB_STATE"
        const val EXTRA_USB_CONNECTED = "connected"
        var listener: OnUsbConnectionListener? = null
    }

    override fun onReceive(context: Context, intent: Intent) {
        when (val act = intent.action) {
            ACTION_USB_STATE -> {
                val extras = intent.extras
                // UsbManager.USB_CONNECTED 是 hide API, 用字符串键名保底
                val keyA = EXTRA_USB_CONNECTED
                val keyB = "connected"
                val connected =
                    extras?.let {
                        when {
                            it.containsKey(keyA) -> it.getBoolean(keyA, false)
                            it.containsKey(keyB) -> it.getBoolean(keyB, false)
                            else -> false
                        }
                    } == true
                Log.d(TAG, "[USB] USB_STATE connected=$connected keys=${extras?.keySet()?.toList()}")
                if (connected) listener?.onUsbConnected() else listener?.onUsbDisconnected()
            }
            UsbManager.ACTION_USB_DEVICE_ATTACHED,
            Intent.ACTION_MEDIA_MOUNTED -> {
                Log.d(TAG, "[USB] attach: $act")
                listener?.onUsbConnected()
            }
            UsbManager.ACTION_USB_DEVICE_DETACHED -> {
                listener?.onUsbDisconnected()
            }
        }
    }
}
