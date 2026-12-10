"""README screenshots: Argo CD app, Grafana dashboard, `kubectl get hpa`, a green CI run.

Env: GRAFANA_PASSWORD, ARGOCD_PASSWORD, HPA_TEXT (file), CI_RUN_URL. Run with the
cluster up (`make up`, `make deploy`), ideally while `make load` is running.
    pip install playwright && python -m playwright install chromium
"""

import html
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path("docs/images")


def grafana(page):
    page.goto("http://grafana.localhost/login")
    page.fill("input[name=user]", "admin")
    page.fill("input[name=password]", os.environ["GRAFANA_PASSWORD"])
    page.keyboard.press("Enter")
    page.wait_for_timeout(3000)
    page.goto("http://grafana.localhost/d/model-api/model-api?orgId=1&from=now-15m&to=now&kiosk")
    page.wait_for_timeout(10000)
    page.screenshot(path=OUT / "grafana_dashboard.png")


def argocd(page):
    page.goto("http://argocd.localhost/login")
    page.wait_for_timeout(2000)
    inputs = page.locator("input")
    inputs.nth(0).fill("admin")
    inputs.nth(1).fill(os.environ["ARGOCD_PASSWORD"])
    page.keyboard.press("Enter")
    page.wait_for_timeout(3000)
    page.goto("http://argocd.localhost/applications/argocd/model-api?view=tree")
    page.wait_for_timeout(8000)
    page.screenshot(path=OUT / "argocd_app.png")


def hpa(page):
    text = html.escape(Path(os.environ["HPA_TEXT"]).read_text())
    page.set_content(f"""<body style="margin:0;background:#1e1e1e">
      <pre style="color:#e6e6e6;font:15px monospace;padding:24px;margin:0">{text}</pre></body>""")
    height = page.evaluate("document.body.scrollHeight")
    page.set_viewport_size({"width": 1100, "height": max(200, height)})
    page.screenshot(path=OUT / "kubectl_get_hpa.png")


def ci_run(page):
    page.goto(os.environ["CI_RUN_URL"])
    page.wait_for_timeout(5000)
    page.screenshot(path=OUT / "ci_green.png")


def main(which: list[str]):
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROME_PATH") or None)
        page = browser.new_page(viewport={"width": 1400, "height": 850})
        for name in which:
            {"grafana": grafana, "argocd": argocd, "hpa": hpa, "ci": ci_run}[name](page)
            print("saved", name)
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1:] or ["grafana", "argocd", "hpa", "ci"])
