import unittest

from src.collect import Matcher, classify
from src.signals import signals


class Signals(unittest.TestCase):
    def test_components(self):
        cases = {
            'soc': 'Apple A20 2나노', 'foundry': 'Apple 파운드리', 'packaging': 'Apple WMCM',
            'modem_rf': '苹果 基带', 'image_sensor': '苹果 图像传感器', 'display_driver': '驱动芯片',
            'pmic': '電源管理', 'memory': 'LPDDR5X', 'oled_panel': 'iPad OLED',
            'camera_module': 'iPhone 카메라 모듈', 'battery': 'Apple battery cell',
            'ems': 'iPhone assembly', 'other_component': 'iPhone haptics',
        }
        for component, title in cases.items():
            with self.subTest(title=title):
                self.assertIn(component, signals(title, '')['components'])

    def test_axes(self):
        cases = {'strategy': ['Apple cuts iPhone prices', 'iPhone launch lifts sales', '苹果 发布 iPad'],
                 'market': ['Mac shipments rise', 'iPhone 할인 확대', 'Get $850 off MacBook Pro'],
                 'vendor': ['Foxconn adds assembly capacity for iPhone', 'TSMC announces fab expansion'],
                 'other': ['Sunday reading', 'Mac photography']}
        for axis, titles in cases.items():
            for title in titles:
                self.assertEqual(signals(title, '')['axis'], axis, title)
        self.assertEqual(signals('iPad 재고 증가', 'Apple unveils MacBook')['axis'], 'market')

    def test_specific_keywords(self):
        self.assertEqual(signals('Machine info', '')['product'], ['other'])
        self.assertIn('packaging', signals('TSMC InFO', '')['components'])

    def test_services(self):
        matcher = Matcher()
        for title in ('iCloud expands', 'App Store antitrust decision', 'Siri feature launches'):
            article = classify('sample', title, '', matcher)
            self.assertEqual(article['product'], ['services'])
            self.assertEqual(article['axis'], 'strategy')
        self.assertEqual(classify('sample', 'Apple TV+ trailer', 'production', matcher)['review'], 1)

    def test_component_context(self):
        for title in ('TSMC 2nm fab', 'Qualcomm earnings', 'Broadcom earnings', 'National Assembly session'):
            self.assertEqual(signals(title, '')['components'], [], title)
        for title in ('Border crossing', 'recorder issue', 'cramped office', 'resupply mission'):
            self.assertEqual(signals(title, '')['axis'], 'other', title)
        self.assertIn('soc', signals('TSMC 2nm fab', 'iPad chip')['components'])
        self.assertIn('modem_rf', signals('Broadcom earnings', 'baseband orders')['components'])
        self.assertIn('ems', signals('New assembly plant', '')['components'])
        self.assertEqual(signals('Supplier ramps orders', '')['axis'], 'vendor')
