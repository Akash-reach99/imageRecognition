# Phone preview on the same Wi-Fi

[All connections](README.md) · **Optional Windows preview**

The phone opens a page served by the laptop. Both devices need the same trusted Wi-Fi. Closing the laptop server ends access.

1. Confirm [local startup](local.md) works. Stop it with **Ctrl+C**. In PowerShell, inspect the adapter.

```powershell
Get-NetIPAddress -InterfaceAlias "Wi-Fi" -AddressFamily IPv4 | Select-Object IPAddress, PrefixLength
```

2. Set `WIFI_PREVIEW_NETWORK` in `.env` to the **network** in CIDR format. For example, an address of `192.168.1.42` with prefix `24` gives `192.168.1.0/24`. For another prefix, use the actual network boundary. Keep `FLASK_DEBUG=0`.
3. Run `.\venv\Scripts\python.exe app.py`. Open the printed **Phone** URL on the phone. The **Laptop** URL only works on the computer serving the app.
4. Check that the login page loads. Press **Ctrl+C** and refresh to verify that the preview stops. Clear `WIFI_PREVIEW_NETWORK` before joining an untrusted network.

If the phone link is missing, check that the adapter is named `Wi-Fi`, that the network matches and that the terminal is running. Guest networks may block device-to-device traffic. Avoid public port forwarding. The preview uses HTTP and other devices on that subnet can reach it.

[Preview server](../../app/dev_server.py)
