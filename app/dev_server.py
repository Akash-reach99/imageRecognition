"""Local development server with an optional, subnet-limited phone preview."""

import socket
from contextlib import ExitStack
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from threading import Thread

import psutil
from werkzeug.serving import WSGIRequestHandler, make_server


class PreviewHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        # Keep page requests and asset errors visible in narrow terminals.
        if str(code) in {"200", "304"} and getattr(self, "path", "").startswith("/static/"):
            return
        super().log_request(code, size)


def wifi_address(network):
    """Only use the configured Wi-Fi subnet, never a VPN or wildcard address."""
    try:
        allowed = IPv4Network(network)
        if not allowed.is_private or allowed.prefixlen < 24:
            return None
        for address in psutil.net_if_addrs().get("Wi-Fi", []):
            if address.family != socket.AF_INET or not address.netmask:
                continue
            wifi = IPv4Interface(f"{address.address}/{address.netmask}")
            if wifi.network == allowed and not (wifi.ip.is_loopback or wifi.ip.is_link_local):
                return wifi
    except (ValueError, OSError, psutil.Error):
        return None
    return None


def local_clients_only(app, network):
    def preview(environ, start_response):
        if IPv4Address(environ["REMOTE_ADDR"]) not in network:
            start_response("403 Forbidden", [("Content-Length", "0")])
            return [b""]
        return app(environ, start_response)

    return preview


def run_preview(app, network, port=5000):
    wifi = wifi_address(network) if network else None
    options = {"threaded": True, "request_handler": PreviewHandler}
    app.config.update(DEBUG=False, TRUSTED_HOSTS=["127.0.0.1", "localhost"])
    with ExitStack() as stack:
        desktop = stack.enter_context(make_server("127.0.0.1", port, app, **options))
        port = desktop.server_port
        phone = "Off (Wi-Fi preview disabled)"
        if network and not wifi:
            phone = "Offline (connect to the configured Wi-Fi and restart)"
        if wifi:
            try:
                mobile = make_server(
                    str(wifi.ip), port, local_clients_only(app, wifi.network), **options
                )
            except (OSError, SystemExit):
                # Werkzeug exits on a bind error. Keep the laptop server usable.
                phone = "Offline (Wi-Fi address or port unavailable)"
            else:
                stack.enter_context(mobile)
                app.config["TRUSTED_HOSTS"].append(str(wifi.ip))
                Thread(target=mobile.serve_forever, daemon=True).start()
                stack.callback(mobile.shutdown)
                phone = f"http://{wifi.ip}:{port}/  (same Wi-Fi)"

        print(
            f"\n  AI Image Suite\n"
            f"  Laptop   http://127.0.0.1:{port}/\n"
            f"  Phone    {phone}\n"
            "  Press Ctrl+C to stop.\n",
            flush=True,
        )
        desktop.serve_forever()
