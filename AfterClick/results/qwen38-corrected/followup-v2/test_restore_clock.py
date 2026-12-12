"""Clock regression tests. Run from AfterClick/ with PYTHONPATH=."""
import unittest
from unittest.mock import Mock
from playwright.sync_api import sync_playwright, Error
from restore_preflight import Clock, ReplayClock

class ReplayClockTests(unittest.TestCase):
    def test_both_clocks_advance_by_same_elapsed_time(self):
        p=Mock(); backend=Clock(); replay=ReplayClock(p,backend)
        replay.set(99.4); replay.set(103.2); replay.set(103.1); replay.set(106.16)
        self.assertEqual(backend(),106.16)
        self.assertEqual(replay.ms,106160)
        self.assertEqual([c.args[0] for c in p.clock.fast_forward.call_args_list],[99400,3800,2960])

    def test_countdown_tracks_replay_through_navigation(self):
        with sync_playwright() as pw:
            try:
                browser=pw.chromium.launch(headless=True)
            except Error as exc:
                self.skipTest(f"Chromium unavailable: {exc}")
            try:
                page=browser.new_page(); backend=Clock(); replay=ReplayClock(page,backend)
                html='<span id="t"></span><script>const end=performance.now()+332000;const tick=()=>document.querySelector("#t").textContent=Math.ceil((end-performance.now())/1000)+"s";tick();setInterval(tick,200)</script><input aria-label="Recipient"><button onclick="this.dataset.clicked=1">Save</button>'
                import urllib.parse
                replay.set(99.4); page.goto('data:text/html,'+urllib.parse.quote(html))
                page.get_by_label('Recipient').fill('test@example.test')
                replay.set(106.16)
                self.assertEqual(page.locator('#t').inner_text(),'326s')
                page.get_by_role('button',name='Save').click(timeout=1500)
                self.assertEqual(page.get_by_role('button',name='Save').get_attribute('data-clicked'),'1')
                page.reload()
                self.assertEqual(page.locator('#t').inner_text(),'332s')
                replay.set(109.16)
                self.assertEqual(page.locator('#t').inner_text(),'329s')
            finally:
                browser.close()

if __name__=='__main__':unittest.main()
