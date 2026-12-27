"""Sterowanie oknem przez WebKitWebDriver (protokół WebDriver), bez dodatkowych bibliotek."""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable

ELEMENT = "element-6066-11e4-a52e-4f735466cecf"
PORT = 4455


class Window:
    def __init__(self, binary: str):
        env = os.environ | {"TAURI_WEBVIEW_AUTOMATION": "true"}         # bez tego okno nie przyjmuje poleceń
        self._driver = subprocess.Popen(["WebKitWebDriver", f"--port={PORT}"], env=env)
        options = {"webkitgtk:browserOptions": {"binary": binary, "args": []}}
        self._session = wait(lambda: self._call("POST", "/session", {"capabilities": {"alwaysMatch": options}}),
                             errors=(urllib.error.URLError,))["sessionId"]

    def __enter__(self) -> Window:
        return self

    def __exit__(self, *_) -> None:
        try:
            self._call("DELETE", f"/session/{self._session}")
            wait(lambda: not self._program())               # sterownik zamyka okno dopiero po odpowiedzi
        finally:
            self._driver.terminate()
            self._driver.wait(10)

    def _program(self) -> str:
        return subprocess.run(["pgrep", "-P", str(self._driver.pid)], capture_output=True, text=True).stdout

    def _call(self, method: str, path: str, body: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data, {"Content-Type": "application/json"},
                                         method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)["value"]
        except urllib.error.HTTPError as e:
            raise AssertionError(json.load(e)["value"]["message"]) from None

    def _post(self, path: str, body: dict):
        return self._call("POST", f"/session/{self._session}{path}", body)

    def js(self, code: str, *args):
        return self._post("/execute/sync", {"script": code, "args": list(args)})

    def element(self, xpath: str) -> dict:
        """Czeka na element; wynik można podać do `js`."""
        return wait(lambda: self._post("/element", {"using": "xpath", "value": xpath}), errors=(AssertionError,))

    def text(self, xpath: str) -> str:
        return self.js("return arguments[0].textContent", self.element(xpath))

    def click(self, xpath: str) -> None:
        self._post(f"/element/{self.element(xpath)[ELEMENT]}/click", {})

    def resize(self, width: int, height: int) -> None:
        self._post("/window/rect", {"width": width, "height": height})

    def button(self, name: str) -> None:
        """Klika przycisk, gdy jest już aktywny."""
        self.click(f"//button[(normalize-space()='{name}' or @aria-label='{name}') and not(@disabled)]")

    def type(self, label: str, text: str) -> None:
        field = self.element(f"//input[@aria-label='{label}']")
        self._post(f"/element/{field[ELEMENT]}/value", {"text": text})


def wait(ready: Callable, timeout: float = 20, errors: tuple = ()):
    """Pierwsza prawdziwa odpowiedź; przekroczony czas pokazuje ostatni błąd."""
    end = time.monotonic() + timeout
    while True:
        error = None
        try:
            if value := ready():
                return value
        except errors as e:
            error = e
        if time.monotonic() > end:
            raise AssertionError(f"Nie doczekałem się: {error or ready}")
        time.sleep(0.1)
