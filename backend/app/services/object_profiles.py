"""Version 1 manual object profile templates. Values are never inferred."""
PROFILE_TEMPLATES = {
    "PERSON": [("identityReference", "身份参考编号"), ("roleDescription", "现场角色说明"), ("appearance", "外观特征")],
    "VEHICLE": [("registrationNumber", "车辆标识／号牌"), ("brandModel", "品牌型号"), ("color", "颜色")],
    "ITEM": [("itemCategory", "物品类别"), ("appearance", "外观特征"), ("condition", "状态描述")],
    "EQUIPMENT": [("equipmentType", "设备类别"), ("brandModel", "品牌型号"), ("serialNumber", "设备编号"), ("condition", "状态描述")],
    "STRUCTURE": [("structureType", "构件类别"), ("locationDescription", "位置说明"), ("condition", "状态描述")],
    "REGION": [("regionPurpose", "区域用途"), ("locationDescription", "位置说明"), ("environment", "环境特征")],
    "OTHER": [("category", "分类说明"), ("referenceNumber", "参考编号"), ("condition", "状态描述")],
}
PROFILE_KEYS = sorted({key for fields in PROFILE_TEMPLATES.values() for key, _ in fields})


def validate_profile(object_type: str, profile: dict) -> dict:
    allowed = {key for key, _ in PROFILE_TEMPLATES[object_type]}
    if set(profile) - allowed:
        raise ValueError("档案字段不适用于当前对象类型，请确认并清理不适用字段后保存")
    if any(not isinstance(value, str) or len(value) > 500 for value in profile.values()):
        raise ValueError("档案字段仅接受最多 500 字的文本")
    return {key: value.strip() for key, value in profile.items()}


def normalize_tags(tags: list) -> list[str]:
    if len(tags) > 10 or any(not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 32 for tag in tags):
        raise ValueError("最多 10 个标签，每个标签为 1–32 字的文本")
    return list(dict.fromkeys(tag.strip() for tag in tags))
