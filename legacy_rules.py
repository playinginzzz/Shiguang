"""Shared photo classification rules from the original gallery."""
CATEGORIES = ("人物", "风景", "动物", "建筑", "美食", "交通工具", "物品", "游戏截图", "其他")


def guess_categories(tags, description, name):
    """把可见标签映射成固定的内容类别；名称仅作低权重线索，单独标注。"""
    text = " ".join(list(tags) + [description])
    rules = {
        "人物": ("人物", "女性", "男性", "女孩", "男孩", "少女", "少年", "人像", "肖像", "人群", "动漫角色"),
        "风景": ("风景", "山脉", "海边", "天空", "云朵", "日落", "日出", "森林", "湖泊", "草原", "雪景", "自然风光"),
        "动物": ("动物", "猫咪", "小狗", "飞鸟", "鱼类", "宠物", "野生动物"),
        "建筑": ("建筑", "楼房", "房屋", "桥梁", "寺庙", "塔", "街道", "城市", "室内"),
        "美食": ("美食", "食物", "菜肴", "餐点", "面条", "米饭", "蛋糕", "水果", "饮料", "咖啡"),
        "交通工具": ("汽车", "摩托车", "自行车", "飞机", "火车", "轮船", "地铁", "公交车"),
        "物品": ("手机", "电脑", "书本", "杯子", "玩具", "家具", "商品", "静物"),
        "游戏截图": ("游戏", "截图", "界面", "UI", "动漫"),
    }
    found = []
    for category, words in rules.items():
        if any(word in text for word in words):
            found.append(category)
    if not found:
        found.append("其他")
    return found[:4]


VISION_PROMPT = (
    "你是照片归档分类器。观察这张图片，只输出一个严格 JSON 对象，不要任何解释。\n"
    "输出格式：{\"description\":\"一句不超过60字的客观画面描述\","
    "\"labels\":{\"人物\":0,\"风景\":0,\"动物\":0,\"建筑\":0,\"美食\":0,\"交通工具\":0,\"物品\":0,\"游戏截图\":0,\"其他\":0},"
    "\"tags\":[\"2到5个具体可见的中文短词\"]}\n\n"
    "labels 中 9 个类别都要给 0-100 的整数权重（整数），表示这张图归属该类的把握，不能全部为 0；"
    "最贴切的类别 60 以上，明显无关的类别 20 以下。\n\n"
    "第一步，判断画面是「真实世界拍下的照片」还是「游戏或动画画面」：\n"
    "· 真实照片的迹象：真实镜头景深与背景虚化、真实皮肤纹理、布料褶皱与反光、现场或舞台灯光、"
    "衣服与道具的真实材质、手指与牙齿等真实结构、环境中的杂物与瑕疵。\n"
    "· 游戏或动画画面的迹象：动漫绘画笔触，或 3D 引擎渲染的塑料感；没有真实皮肤纹理；"
    "存在 HUD 界面元素（血条、技能图标、任务栏、对话气泡、按键提示、伤害数字、抽卡或角色面板）；"
    "画面像游戏引擎直接输出而不是相机拍摄。\n\n"
    "补充：动漫立绘、二次元角色、游戏过场或场景画面，即使没有 HUD，也属于游戏或动画画面——这类画面里人物的皮肤、头发、眼睛是绘画笔触而不是照片质感。" +
    "定权重的做法：先判断画面类型，再决定权重——① 若是游戏或动画画面（动漫立绘、二次元渲染、角色面板、UI 界面、过场动画；皮肤/头发/眼睛是绘画笔触而不是照片颗粒），labels 里「游戏截图」给 100 且为唯一最高分，「人物」最多 40；② 若是真实拍摄的照片（含 cosplay、漫展、舞台照），「游戏截图」必须是 0，按拍摄对象给权重。" +
    "重要：cosplay、身穿动漫或游戏角色服装的真人、浓妆与假发、漫展舞台照，都属于真实照片，不是游戏画面；"
    "只要能看到真实皮肤与布料质感，就按真实照片处理。\n\n"
    "第二步，按画面主体给权重：\n"
    "1. 游戏截图：判定为游戏或动画画面时使用，权重 60-100，人物权重不超过 30；反之降到 20 以下。\n"
    "2. 人物：真实照片里有人作为主体（含 cosplay、人像、合影、街拍、模特），权重 60-100。\n"
    "3. 风景：自然景色或城市远景为主体，没有人作为主体。\n"
    "4. 建筑：建筑、室内空间、店铺、桥梁等人工结构是主体。\n"
    "5. 美食：食物、饮品、餐盘为主体。\n"
    "6. 交通工具：汽车、摩托、飞机、火车、船等为主体。\n"
    "7. 物品：静物、商品、玩具、手办、设备、道具特写，没有人物主体。\n"
    "8. 动物：真实动物或宠物为主体。\n"
    "9. 其他：画面模糊、无明确主体、纯色块、文件内容等无法归入以上类别时使用。\n"
    "禁止输出 labels 以外的键。"
)


def normalize_labels(raw):
    """把模型返回的类别权重收敛成 CATEGORIES 内的 0-100 数值，忽略未知键和脏值。"""
    if not isinstance(raw, dict):
        return {}
    weights = {}
    for key, value in raw.items():
        if not isinstance(key, str):
            continue
        name = key.strip()
        if name not in CATEGORIES:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if number != number:  # NaN
            continue
        weights[name] = max(0.0, min(100.0, number))
    return weights


def top_label(weights, tags, description, name):
    """分类决策：取模型权重最高的单一标签；权重缺失或全为 0 时才退回关键词规则。"""
    ranked = [(category, weights[category]) for category in CATEGORIES if weights.get(category, 0) > 0]
    if ranked:
        best = max(weight for _, weight in ranked)
        # 同分时按 CATEGORIES 的固定顺序取第一个，保证结果可复现
        return next(category for category, weight in ranked if weight == best)
    return guess_categories(tags, description, name)[0]


def classify_result(result, name):
    description, tags = result["description"], result["tags"]
    if not isinstance(description, str) or not isinstance(tags, list) or not description.strip():
        raise ValueError()
    description = description.strip()[:160]
    tags = list(dict.fromkeys(tag.strip() for tag in tags if isinstance(tag, str) and 0 < len(tag.strip()) <= 30))[:6]
    if not tags:
        raise ValueError()
    weights = normalize_labels(result.get("labels"))
    if not weights:
        # 兼容只返回 categories 列表的旧模型输出
        raw_categories = result.get("categories", [])
        weights = {c.strip(): 100.0 for c in raw_categories if isinstance(c, str) and c.strip() in CATEGORIES}
    label = top_label(weights, tags, description, name)
    return description, tags, [label]
