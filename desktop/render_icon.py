"""Rasterize the canonical vector app icon locally for native packaging.

Developer-only: requires Playwright and Chrome; the packaged app uses the PNG.
"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright


async def main():
    brand = Path(__file__).resolve().parents[1] / 'prototipo/static/brand'
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel='chrome')
        page = await browser.new_page(viewport={'width':1024, 'height':1024}, device_scale_factor=1)
        await page.set_content('<style>html,body{margin:0;background:transparent}</style>' +
                               (brand / 'anonim-icon.svg').read_text())
        await page.locator('svg').screenshot(path=str(brand / 'anonim-icon.png'), omit_background=True)
        await browser.close()


if __name__ == '__main__':
    asyncio.run(main())
