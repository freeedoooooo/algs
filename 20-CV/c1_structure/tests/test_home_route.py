import unittest
from unittest import mock

from fastapi.testclient import TestClient

from c1_structure import app as app_mod


class PageRouteTests(unittest.TestCase):
    """首页＝智能助理 chat；工作台迁至 /workbench；/chat 保留别名。"""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app_mod.app)

    def test_root_serves_chat_page(self):
        resp = self.client.get('/')
        self.assertEqual(200, resp.status_code)
        body = resp.text
        self.assertIn('chat-layout', body)
        self.assertIn('智能文档助理', body)
        self.assertNotIn('快速开始', body)  # 工作台特征不能出现在首页

    def test_chat_alias_serves_same_page_as_root(self):
        self.assertEqual(self.client.get('/').text, self.client.get('/chat').text)

    def test_workbench_serves_home_page(self):
        resp = self.client.get('/workbench')
        self.assertEqual(200, resp.status_code)
        body = resp.text
        self.assertIn('快速开始', body)
        self.assertIn('<h1>工作台</h1>', body)
        self.assertNotIn('chat-layout', body)

    def test_parse_report_empty_state_points_to_workbench(self):
        # 无解析报告时空态页的「返回工作台」必须指向非根路径。
        with mock.patch.object(
                app_mod._load('store.artifact'),
                'latest_file_with', return_value=None):
            resp = self.client.get('/parse-report')
        self.assertEqual(200, resp.status_code)
        self.assertIn('href="/workbench"', resp.text)
        self.assertNotIn('href="/"', resp.text)


class NavContractTests(unittest.TestCase):
    """导航栏：智能助理指向 /（首页），工作台指向 /workbench。"""

    def test_top_nav_contract(self):
        import os
        nav_path = os.path.join(os.path.dirname(app_mod.__file__),
                                'web', 'shell.js')
        with open(nav_path, encoding='utf-8') as f:
            src = f.read()
        self.assertIn("{href:'/',label:'智能文档助理',match:['/','/chat']}", src)
        self.assertIn("{href:'/workbench',label:'工作台',match:['/workbench']}", src)
        self.assertNotIn("{href:'/chat',label:'智能文档助理'", src)


if __name__ == '__main__':
    unittest.main()
