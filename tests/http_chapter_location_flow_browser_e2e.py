"""Real Chromium author-workflow gate for Chapter Location Flow.

Uses Chrome DevTools Protocol directly so the test has no Selenium dependency.
The target server must point at an isolated copied project.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen


def http_json(url: str, *, method: str = "GET", payload=None, timeout=60):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class Cdp:
    def __init__(self, ws_url: str):
        host_port, path = ws_url.removeprefix("ws://").split("/", 1)
        host, port = host_port.split(":", 1)
        self.sock = socket.create_connection((host, int(port)), timeout=30)
        key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        request = (
            f"GET /{path} HTTP/1.1\r\nHost: {host_port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(request.encode("ascii"))
        response = b""
        while b"\r\n\r\n" not in response:
            response += self.sock.recv(4096)
        if b" 101 " not in response.split(b"\r\n", 1)[0]:
            raise RuntimeError(response.decode("utf-8", errors="replace"))
        self.next_id = 1

    def close(self):
        self.sock.close()

    def _send_frame(self, payload: bytes, *, opcode: int = 0x1):
        mask = secrets.token_bytes(4)
        header = bytearray([0x80 | opcode])
        size = len(payload)
        if size < 126:
            header.append(0x80 | size)
        elif size < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", size))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", size))
        header.extend(mask)
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _recv_frame(self) -> bytes:
        first, second = self._read_exact(2)
        opcode = first & 0x0F
        size = second & 0x7F
        if size == 126:
            size = struct.unpack("!H", self._read_exact(2))[0]
        elif size == 127:
            size = struct.unpack("!Q", self._read_exact(8))[0]
        masked = bool(second & 0x80)
        mask = self._read_exact(4) if masked else b""
        payload = self._read_exact(size)
        if masked:
            payload = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        if opcode == 0x9:
            self._send_frame(payload, opcode=0xA)
            return self._recv_frame()
        if opcode == 0xA:
            return self._recv_frame()
        if opcode == 0x8:
            raise RuntimeError("Chrome closed the DevTools connection")
        return payload

    def _read_exact(self, size: int) -> bytes:
        chunks = bytearray()
        while len(chunks) < size:
            chunk = self.sock.recv(size - len(chunks))
            if not chunk:
                raise RuntimeError("Unexpected end of DevTools stream")
            chunks.extend(chunk)
        return bytes(chunks)

    def call(self, method: str, params=None):
        message_id = self.next_id
        self.next_id += 1
        self._send_frame(json.dumps({"id": message_id, "method": method, "params": params or {}}).encode("utf-8"))
        while True:
            response = json.loads(self._recv_frame().decode("utf-8"))
            if response.get("id") == message_id:
                if "error" in response:
                    raise RuntimeError(response["error"])
                return response.get("result") or {}

    def evaluate(self, expression: str):
        result = self.call("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True})
        value = (result.get("result") or {}).get("value")
        exception = result.get("exceptionDetails")
        if exception:
            raise RuntimeError(exception)
        return value


def wait_until(cdp: Cdp, expression: str, *, timeout=60):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = cdp.evaluate(expression)
        if last:
            return last
        time.sleep(0.25)
    raise TimeoutError(f"Browser condition did not become true: {expression}; last={last!r}")


def trace(message: str) -> None:
    print(f"BROWSER GATE: {message}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chrome", required=True)
    parser.add_argument("--debug-port", type=int, default=9227)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    project = "italus-saga"
    plan_url = f"{base}/api/project/{project}/chapter-plan/1/4"

    # Create an intentionally ambiguous two-location plan through the same HTTP contract.
    chapter = http_json(plan_url)["chapter"]
    scope = http_json(f"{base}/api/project/{project}/book-scope/1/chapter-snapshot?chapter_number=4")["book"]
    market_road = next(item for item in scope["selections"] if item.get("record_id") == "loc_ab596cbfd3a446229f4f15c4e3751684")
    fields = (
        "chapter_title", "chapter_decorator", "selected_canon_refs", "assigned_event_refs",
        "event_placements", "generation_kickoff", "pov", "pov_type", "pov_omniscient_style",
        "chapter_objective", "restrictions", "story_control_refs", "advanced_sequence",
        "chapter_development", "chapter_direction", "optional_beats", "include_approved_beats",
    )
    payload = {field: chapter.get(field) for field in fields}
    payload["selected_canon_refs"] = [
        *[item for item in payload["selected_canon_refs"] if item.get("record_id") != market_road["record_id"]],
        market_road,
    ]
    origin_location = next(
        item for item in payload["selected_canon_refs"]
        if item.get("record_type") == "location"
        and item.get("record_id") != market_road["record_id"]
    )
    payload["location_flow"] = {}
    http_json(plan_url, method="PUT", payload=payload)
    trace("isolated Chapter 4 prepared with an intentionally ambiguous second location")

    with tempfile.TemporaryDirectory(prefix="italus-chrome-profile-") as profile:
        url = f"{base}/workspace?project_id={project}"
        chrome = subprocess.Popen(
            [
                args.chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                "--no-default-browser-check", f"--user-data-dir={profile}",
                "--remote-allow-origins=*",
                f"--remote-debugging-port={args.debug_port}", url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cdp = None
        try:
            deadline = time.time() + 30
            page = None
            while time.time() < deadline:
                try:
                    pages = http_json(f"http://127.0.0.1:{args.debug_port}/json/list", timeout=2)
                    page = next((item for item in pages if item.get("type") == "page" and "workspace" in item.get("url", "")), None)
                    if page:
                        break
                except Exception:
                    pass
                time.sleep(0.25)
            if not page:
                raise RuntimeError("Chrome DevTools page was not available")
            trace("Chrome workspace page connected through DevTools")
            cdp = Cdp(page["webSocketDebuggerUrl"])
            wait_until(cdp, "document.readyState === 'complete'")
            trace("workspace document completed")
            wait_until(cdp, "document.getElementById('runtime-log')?.innerText.startsWith('Project workspace ready')", timeout=120)
            trace("workspace bootstrap and sidebar binding completed")
            wait_until(cdp, "document.querySelector('[data-workspace-section=\"chapter_planner\"]')?.dataset.workspaceEnabled === 'true'", timeout=120)
            trace("Chapter Planner navigation is enabled")
            click_state = cdp.evaluate("""(() => {
              const button=document.querySelector('[data-workspace-section="chapter_planner"]');
              button.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,view:window}));
              return {label:button.innerText, enabled:button.dataset.workspaceEnabled, ariaDisabled:button.getAttribute('aria-disabled'), inExplorer:Boolean(button.closest('.project-explorer'))};
            })()""")
            trace(f"Chapter Planner click dispatched: {click_state}")
            wait_until(cdp, "document.getElementById('chapter-location-use') !== null && !document.getElementById('chapter-plan-refresh').disabled", timeout=120)
            trace("Chapter Planner rendered the Location Flow consistency card")

            order = cdp.evaluate("""(() => {
              const ids=['chapter-selected-section','chapter-available-canon-section','chapter-pov-settings-section','chapter-available-events-section','chapter-event-sequence-section','chapter-story-controls-section','chapter-generation-kickoff-section','chapter-development-section','chapter-location-use','chapter-optional-beats-section','chapter-related-directions-section','chapter-find-more-canon-section','chapter-plan-save-actions','chapter-knowledge-pack-section'];
              return ids.map(id => ({id, top: document.getElementById(id)?.getBoundingClientRect().top ?? -1}));
            })()""")
            tops = [item["top"] for item in order]
            assert all(value >= 0 for value in tops), order
            assert tops == sorted(tops), order
            consistency_text = cdp.evaluate("document.getElementById('chapter-location-use').innerText")
            assert "cannot determine how this chapter uses them" in consistency_text, consistency_text
            trace("author-facing section order and ambiguous-flow Review state verified")

            cdp.evaluate("""(() => {
              const mode=document.getElementById('chapter-location-mode'); mode.value='ordered_travel'; mode.dispatchEvent(new Event('change',{bubbles:true})); return true;
            })()""")
            wait_until(cdp, "document.querySelector('[data-chapter-location-path]') !== null")
            cdp.evaluate("document.querySelector('[data-chapter-location-stage-add]').click(); true")
            wait_until(cdp, "document.querySelectorAll('[data-chapter-location-stage]').length === 1")
            cdp.evaluate(f"""(() => {{
              const stage=document.querySelector('[data-chapter-location-stage]');
              const place=stage.querySelector('[data-chapter-location-stage-place]');
              place.value={json.dumps(origin_location['record_id'])}; place.dispatchEvent(new Event('change',{{bubbles:true}}));
              const role=stage.querySelector('[data-chapter-location-stage-role]'); role.value='depart_from'; role.dispatchEvent(new Event('change',{{bubbles:true}}));
              return true;
            }})()""")
            cdp.evaluate("document.querySelector('[data-chapter-location-stage-add]').click(); true")
            wait_until(cdp, "document.querySelectorAll('[data-chapter-location-stage]').length === 2")
            cdp.evaluate("""(() => {
              const stage=document.querySelectorAll('[data-chapter-location-stage]')[1];
              const place=stage.querySelector('[data-chapter-location-stage-place]');
              place.value='loc_ab596cbfd3a446229f4f15c4e3751684'; place.dispatchEvent(new Event('change',{bubbles:true}));
              const role=stage.querySelector('[data-chapter-location-stage-role]'); role.value='end_here'; role.dispatchEvent(new Event('change',{bubbles:true}));
              const confirm=document.getElementById('chapter-location-confirmed'); confirm.checked=true; confirm.dispatchEvent(new Event('change',{bubbles:true}));
              return true;
            })()""")
            cdp.evaluate("document.getElementById('chapter-plan-save').click(); true")
            wait_until(cdp, "document.getElementById('chapter-plan-save')?.innerText === 'Save Chapter Plan' && document.querySelector('.chapter-save-confirmation') !== null", timeout=120)
            trace("ordered travel saved through the author-facing Save Chapter Plan button")

            saved = http_json(plan_url)["chapter"]
            assert saved["location_flow"]["mode"] == "ordered_travel", saved["location_flow"]
            assert saved["location_flow"]["author_confirmed"] is True
            assert [stage["role"] for stage in saved["location_flow"]["paths"][0]["stages"]] == ["depart_from", "end_here"]
            knowledge = http_json(f"{base}/api/project/{project}/chapter-knowledge-pack/1/4/status")
            assert knowledge["compiler_ready"] is True
            assert knowledge["pack"]["current"] is False
            print("REAL CHROMIUM CHAPTER PLANNER WORKFLOW PASS")
            print(json.dumps({"section_order": [item["id"] for item in order], "location_flow": saved["location_flow"], "knowledge_status": knowledge["status"]}, indent=2))
        finally:
            if cdp:
                cdp.close()
            chrome.terminate()
            try:
                chrome.wait(timeout=10)
            except subprocess.TimeoutExpired:
                chrome.kill()


if __name__ == "__main__":
    main()
