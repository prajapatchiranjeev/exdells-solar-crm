import re

def normalize_indian_phone(value: str | None) -> str | None:
    if not value:
        return None

    candidates = re.split(r"[,;/|]", str(value))
    for candidate in candidates:
        digits = re.sub(r"\D", "", candidate)

        if digits.startswith("0091"):
            digits = digits[4:]
        elif digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]

        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]

        if len(digits) == 10 and digits[0] in "6789":
            return "+91" + digits

    return None


def extract_public_phone(tags: dict) -> str | None:
    for key in ("phone", "contact:phone", "mobile", "contact:mobile"):
        number = normalize_indian_phone(tags.get(key))
        if number:
            return number
    return None


def category_for_tags(tags: dict, categories: dict) -> str | None:
    name = str(tags.get("name", "")).casefold()

    for category, mapping in categories.items():
        for key, values in mapping.items():
            tag_value = str(tags.get(key, "")).casefold()

            if key == "name":
                if any(value.casefold() in name for value in values):
                    if category == "CSC centres" and name.strip() == "csc":
                        return category
                    if category == "CSC centres" and "csc" in name.split():
                        return category
                    if category != "CSC centres":
                        return category
                    if any(x in name for x in ("common service centre", "common service center", "जन सेवा केंद्र")):
                        return category
            elif tag_value in {v.casefold() for v in values}:
                return category

    return None
