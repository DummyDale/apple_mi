"""Bounded labels from public titles and transient feed metadata."""
import re

PRODUCTS = {
    'iphone': r'iphone|아이폰|アイフォーン|蘋果手機|苹果手机',
    'services': r'app\s?store|apple\s?(?:tv\+?|music|pay|card|arcade|fitness\+?|one|intelligence|care)|icloud|\bsiri\b|\b(?:ios|ipados|macos)\b|앱\s?스토어|애플\s?(?:뮤직|페이|인텔리전스)|苹果支付|蘋果支付|アップルペイ|(?<!\w)fitness\+|\bDMA\b',
    'mac': r'\bmac(?:s|books?|os|intosh)?\b|\bimac|맥북|맥\s?(?:미니|스튜디오)|マックブック',
    'ipad': r'ipad|아이패드|アイパッド',
    'wearables': r'apple watch|airpods|vision pro|애플워치',
    'home': r'homepod|homekit|homeview|apple tv 4k|홈팟',
}
COMPONENTS = {
    'soc': r'\b(?:A(?:1[0-9]|2[0-9])|M[1-9]|N2|SoC)\b|apple silicon|chip design|2\s?nm|2\s?(나노|纳米|奈米|ナノ)|칩 설계',
    'foundry': r'foundry|foundries|tsmc|선단\s?공정|파운드리|台積電|台积电|晶圆代工|ファウンドリ',
    'packaging': r'\b(?:CoWoS|(?-i:InFO)|WMCM|FC.BGA)\b|advanced packaging|chip packaging|substrate|기판|패키징|封装|先端パッケージ',
    'modem_rf': r'\b(?:modems?|C[12]|N1|UWB|RF|Skyworks|Qorvo)\b|baseband|wi.fi|bluetooth|모뎀|基[帶带]|モデム',
    'image_sensor': r'image sensors?|\bCIS\b|camera sensors?|lidar|(?:proximity|(?<!\w)IR|infrared) (?:sensor|camera)|이미지\s?센서|근접\s?센서|图像传感器|影像感測器|画像センサ',
    'display_driver': r'\b(?:DDI|TCON|DDIC)\b|display driver|구동\s?칩|驱动芯片|驅動晶片|ドライバIC',
    'pmic': r'\bPMIC\b|power.management|전력\s?관리|电源管理|電源管理',
    'memory': r'\b(?:[LH]?P?DDR\w*|DRAM|NAND|HBM\w*)\b|memory contract price|메모리|記憶體|存储芯片|メモリ',
    'oled_panel': r'\b(?:OLED|LCD|BOE)\b|display panel|디스플레이 패널|京东方|京東方|液晶パネル',
    'camera_module': r'camera modules?|lens(?:es)?\b|actuator|카메라\s?모듈|렌즈|액추에이터|摄像头模组|カメラモジュール',
    'battery': r'batter(?:y|ies)|배터리|电池|電池|バッテリー',
    'ems': r'\b(?:EMS|JDM|assembler)\b|조립|组装|組裝|組み立て',
    'other_component': r'\b(?:components?|haptics?|connectors?|microphones?)\b|부품|零部件|部品',
}
APPLE = re.compile(r'\bapple\b|애플|苹果|蘋果|アップル', re.I)
STRATEGY = re.compile(r'launch|unveil|announc|introduc|releases? (?:an? |new )?(?:iOS|iPadOS|macOS|iPhone|iPad|Mac|HomeView)|cuts? .{0,18}prices?|discontinu|roadmap|line.?up|roll.?out|price (?:cut|hik|increas|reduc)|rais\w* .{0,12}price|pricing|build plan|production target|cuts? production|trade.in|financing|opens? .{0,12}store|antitrust|lawsuit|\bDMA\b|feature|expands?|출시|공개|단종|로드맵|가격.{0,4}(인상|인하)|감산|반독점|수수료|发布|發表|上市|値上げ|発売', re.I)
MARKET = re.compile(r'sales|sell.through|shipments?|market share|\bASP\b|revenue|subscribers?|delivery|wait times?|in.stock|inventory|reviews?|complaint|defect|recall|discount|promotion|\$[\d,]+ off|retail deals?|overheat|battery drain|demand|판매|점유율|출하|가입자|매출|재고|할인|결함|销量|銷量|出荷|販売', re.I)
VENDOR = re.compile(r'\b(?:factor(?:y|ies)|capacit(?:y|ies)|fabs?|orders?|ordered|ordering|suppl(?:y|ies|iers?|ied|ying)|production|outages?|ramp(?:s|ed|ing)?|contract prices?)\b|수주|증설|가동|공장|부품가|생산|공급|停工|工場|订单|訂單|量産', re.I)
SUPPLIER_SUBJECT = re.compile(r'^(?:TSMC|Qualcomm|Broadcom|Sony|Foxconn|Samsung|LG Display|台積電|台积电|삼성디스플레이)\b', re.I)
PROMO = re.compile(r'trailer|teaser|season premiere|wins? .{0,24}award|emmy|oscars?|예고편|수상|予告|预告', re.I)


def matches(patterns, text):
    return [key for key, pattern in patterns.items() if re.search(pattern, text, re.I)]


def component_matches(text, context, apple_named):
    result = matches(COMPONENTS, text)
    if not apple_named:
        result = [label for label in result if label not in ('soc', 'foundry')]
    if 'modem_rf' not in result and re.search(r'\b(?:Qualcomm|Broadcom)\b|퀄컴|브로드컴', text, re.I):
        if apple_named or re.search(COMPONENTS['modem_rf'], context, re.I):
            result.append('modem_rf')
    if 'ems' not in result and re.search(r'\bassembly\b', text, re.I):
        if re.search(r'\bassembly (?:plant|line|factory|site|capacity|workers?)\b|\b(?:iPhone|iPad|MacBook|final|electronics|device|contract) assembly\b|\b(?:Foxconn|Pegatron|Luxshare)\b', context, re.I):
            result.append('ems')
    return result


def signals(title, description, official=False):
    product = matches(PRODUCTS, title) or matches(PRODUCTS, description)
    context = title + ' ' + description
    # DMA also occurs in non-Apple contexts; it is not a product name.
    named_context = re.sub(r'\bDMA\b', '', context, flags=re.I)
    apple_named = bool(APPLE.search(context) or matches(PRODUCTS, named_context))
    components = component_matches(title, context, apple_named) or component_matches(description, context, apple_named)
    apple = bool(product or official or APPLE.search(title + ' ' + description))
    axis = 'other'
    for text in (title, description):
        vendor_subject = SUPPLIER_SUBJECT.search(text)
        if apple and STRATEGY.search(text) and not vendor_subject:
            axis = 'strategy'
        elif apple and MARKET.search(text) and not vendor_subject:
            axis = 'market'
        elif VENDOR.search(text) or (vendor_subject and (components or MARKET.search(text))):
            axis = 'vendor'
        else:
            continue
        break
    return dict(axis=axis, product=product or ['other'], components=components)
