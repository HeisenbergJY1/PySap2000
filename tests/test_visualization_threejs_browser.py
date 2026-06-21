# -*- coding: utf-8 -*-

from __future__ import annotations

import http.server
import socket
import socketserver
import tempfile
import threading
from pathlib import Path

import pytest

from PySap2000.visualization import get_backend
from PySap2000.visualization.scene import Scene3D, SceneArea, SceneFrame, SceneMetadata, SceneNode, SceneRestraint


sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
Image = pytest.importorskip("PIL.Image")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _scene() -> Scene3D:
    return Scene3D(
        metadata=SceneMetadata(model_name="Browser Smoke", units="N-m-C", source="pytest"),
        nodes=(
            SceneNode(name="A", x=0.0, y=0.0, z=0.0),
            SceneNode(name="B", x=4.0, y=0.0, z=0.0),
            SceneNode(name="C", x=4.0, y=3.0, z=0.0),
            SceneNode(name="D", x=0.0, y=3.0, z=2.0),
        ),
        frames=(
            SceneFrame(
                name="F1",
                start_node="A",
                end_node="B",
                section_name="R1",
                section_type="RECT",
                section_parameters={"width": 0.25, "height": 0.45},
            ),
            SceneFrame(
                name="F2",
                start_node="B",
                end_node="D",
                section_name="R2",
                section_type="Circle",
                section_parameters={"diameter": 0.18},
            ),
        ),
        areas=(SceneArea(name="A1", points=("A", "B", "C"), section_name="Slab"),),
        restraints=(SceneRestraint(node="A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True),),
    )


def test_threejs_static_viewer_renders_and_interacts_in_browser():
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        get_backend("threejs").export(_scene(), output_dir=output_dir, solid=True, title="Browser Smoke")

        handler = lambda *args, **kwargs: http.server.SimpleHTTPRequestHandler(  # noqa: E731
            *args,
            directory=str(output_dir),
            **kwargs,
        )
        port = _free_port()
        server = socketserver.TCPServer(("127.0.0.1", port), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            console_errors: list[str] = []
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1100, "height": 760})
                page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
                page.goto(f"http://127.0.0.1:{port}/index.html")
                page.wait_for_load_state("networkidle")
                page.locator("canvas").wait_for()

                page.get_by_role("button", name="Wire").click()
                assert page.get_by_role("button", name="Wire").get_attribute("aria-pressed") == "true"

                page.locator("canvas").click(position={"x": 550, "y": 380})
                assert page.locator(".ps2k-panel h2").text_content()

                screenshot = output_dir / "browser-smoke.png"
                page.screenshot(path=str(screenshot), full_page=False)
                browser.close()

            image = Image.open(screenshot).convert("RGB")
            region = image.crop((120, 100, image.width - 310, image.height - 80))
            assert len(region.getcolors(maxcolors=10_000_000) or []) > 32
            assert console_errors == []
        finally:
            server.shutdown()
            server.server_close()
