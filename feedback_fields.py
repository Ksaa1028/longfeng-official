import re

CATEGORIES = dict(fashion='服饰与零售', food='餐饮与饮品', family='亲子与娱乐',
                  service='生活服务', other='其他')
DIRECTIONS = dict(brand='品牌入驻', space='场地合作', other='其他合作')


def submission(data, leasing):
    def field(key, limit, required=True):
        value = data.get(key, '')
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            raise ValueError
        return value.strip()

    brand = field('brand', 80)
    category = field('category', 12, False)
    choices = DIRECTIONS if leasing else CATEGORIES
    if category and category not in choices:
        raise ValueError
    if leasing:
        phone = field('phone', 30)
        if not re.fullmatch(r'[+0-9() -]{5,30}', phone) or not re.search('[0-9]', phone):
            raise ValueError
        return {'品牌或公司': brand, '联系人': field('name', 40), '联系电话': phone,
                       '合作方向': choices.get(category, ''), '合作需求': field('details', 1000)}
    return {'品牌或店铺': brand, '官网显示': ['隐藏'], '业态': choices.get(category, ''),
                  '期待原因': field('reason', 500, False), '点赞数': 0}
