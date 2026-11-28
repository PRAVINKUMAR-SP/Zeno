import unittest
from unittest.mock import patch, MagicMock

class TestSingleTabBrowser(unittest.TestCase):
    @patch("actions.browser_control.find_open_browser_window", return_value=None)
    @patch("actions.browser_control._open_native")
    def test_navigate_active_tab_fallback_when_no_browser(self, mock_open_native, mock_find_window):
        from actions.browser_control import navigate_active_tab
        res = navigate_active_tab("https://www.youtube.com")
        self.assertTrue(res)
        mock_open_native.assert_called_once()

    @patch("actions.browser_control.navigate_active_tab", return_value=True)
    def test_youtube_open_url_reuses_active_tab(self, mock_navigate):
        from actions.youtube_video import _open_url
        _open_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        mock_navigate.assert_called_once_with("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    @patch("actions.browser_control.find_open_browser_window", return_value=12345)
    @patch("win32gui.IsIconic", return_value=False)
    @patch("win32gui.ShowWindow")
    @patch("win32gui.SetForegroundWindow")
    @patch("actions.browser_control.pyperclip.copy")
    def test_navigate_active_tab_reuses_open_window(self, mock_clip_copy, mock_fg, mock_show, mock_iconic, mock_find_window):
        from actions.browser_control import navigate_active_tab
        res = navigate_active_tab("https://www.youtube.com")
        self.assertTrue(res)
        mock_clip_copy.assert_called_once_with("https://www.youtube.com")

if __name__ == "__main__":
    unittest.main()
