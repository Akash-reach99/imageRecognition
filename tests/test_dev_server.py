"""Check which preview links are offered without opening any network ports."""

import io
import socket
import unittest
from contextlib import redirect_stdout
from ipaddress import IPv4Network
from types import SimpleNamespace
from unittest.mock import Mock, patch

from flask import Flask
from werkzeug.test import Client

from app.dev_server import local_clients_only, run_preview, wifi_address


class PreviewTests(unittest.TestCase):
    def test_only_matching_wifi_subnet_is_used(self):
        addr = SimpleNamespace(
            family=socket.AF_INET, address="192.168.1.12", netmask="255.255.255.0"
        )
        with patch("app.dev_server.psutil.net_if_addrs", return_value={"Wi-Fi": [addr]}):
            self.assertEqual(str(wifi_address("192.168.1.0/24").ip), addr.address)
            for network in ("", "192.168.0.0/24", "0.0.0.0/0", "invalid"):
                self.assertIsNone(wifi_address(network))
        with patch("app.dev_server.psutil.net_if_addrs", return_value={"Ethernet": [addr]}):
            self.assertIsNone(wifi_address("192.168.1.0/24"))

    def test_clients_outside_subnet_are_blocked(self):
        app = Flask(__name__)
        app.add_url_rule("/", view_func=lambda: "ok")
        client = Client(local_clients_only(app, IPv4Network("192.168.1.0/24")))
        for ip, status in (("192.168.1.30", 200), ("192.168.2.30", 403)):
            self.assertEqual(client.get("/", environ_base={"REMOTE_ADDR": ip}).status_code, status)

    @patch("app.dev_server.make_server")
    def test_wifi_bind_failure_keeps_laptop_available(self, make_server):
        desktop = make_server.return_value.__enter__.return_value
        desktop.server_port = 5000
        make_server.side_effect = [make_server.return_value, SystemExit(1)]
        output = io.StringIO()
        with patch("app.dev_server.wifi_address", return_value=Mock(ip="192.168.1.12")):
            with redirect_stdout(output):
                run_preview(Flask(__name__), "192.168.1.0/24")
        self.assertIn("http://127.0.0.1:5000/", output.getvalue())
        self.assertNotIn("http://192.168", output.getvalue())
        desktop.serve_forever.assert_called_once()
