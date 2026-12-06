"""Just enough CSS for the print HTML: simple selectors, inline styles, inheritance, lengths, colours."""
import re

COMMENT = re.compile(r"/\*.*?\*/", re.S)
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
# tag, .class, tag.class, .a.b, joined by descendant or child combinators ("td table", ".Normal > span");
# sibling combinators and pseudo-classes are ignored.
SIMPLE = re.compile(r"([a-zA-Z][\w-]*)?((?:\.[\w-]+)*)")
PAGE = re.compile(r"@page\s*\{([^}]*)\}")
LENGTH = re.compile(r"(-?(?:\d+\.?\d*|\.\d+))(mm|cm|in|pt|px)?")
RELATIVE = re.compile(r"(-?(?:\d+\.?\d*|\.\d+))?\s*(em|%)")
PT_PER = {"pt": 1.0, "px": 0.75, "mm": 72 / 25.4, "cm": 72 / 2.54, "in": 72.0}
HEX6 = re.compile(r"#[0-9a-fA-F]{6}")
HEX3 = re.compile(r"#[0-9a-fA-F]{3}")
NAMED = {"black": "000000", "white": "FFFFFF", "red": "FF0000", "blue": "0000FF", "green": "008000",
         "gray": "808080", "grey": "808080"}
INHERITED = ("font-size", "font-weight", "font-style", "color", "text-decoration", "text-align", "white-space",
             "line-height")
SHORTHANDS = ("margin", "padding")
DEFAULT_FONT_PT = 10.0
IMPORTANT = "!important"


def declarations(text):
    normal, important = split_declarations(text)
    return {**normal, **important}


def split_declarations(text):
    """(normal, important) declarations of one style block, in source order."""
    normal, important = {}, {}
    for item in COMMENT.sub("", text or "").split(";"):
        name, sep, value = item.partition(":")
        if sep and name.strip():
            target = important if IMPORTANT in value else normal
            target[name.strip().lower()] = value.replace(IMPORTANT, "").strip()
    return normal, important


def merge(out, decl):
    """Apply decl over out; a margin or padding shorthand resets the longhands set before it."""
    for name, value in decl.items():
        if name in SHORTHANDS:
            for side in ("top", "right", "bottom", "left"):
                out.pop(f"{name}-{side}", None)
        out[name] = value


def compound(text):
    """(tag or None, classes) for one simple selector, or None."""
    match = SIMPLE.fullmatch(text)
    if not match or not (match.group(1) or match.group(2)):
        return None
    return match.group(1) and match.group(1).lower(), frozenset(c for c in match.group(2).split(".") if c)


def selector_parts(selector):
    """[(compound, is_child_of_previous)] from the outermost ancestor to the element, or None."""
    parts, child = [], False
    for token in selector.replace(">", " > ").split():
        if token == ">":
            if not parts or child:
                return None
            child = True
            continue
        part = compound(token)
        if part is None:
            return None
        parts.append((part, child))
        child = False
    return parts if parts and not child else None


def parse_rules(css):
    """[(specificity, order, parts, normal, important)] for selectors built from simple parts."""
    rules = []
    for selectors, body in RULE.findall(COMMENT.sub("", css)):
        normal, important = split_declarations(body)
        for selector in selectors.split(","):
            parts = None if selector.strip().startswith("@") else selector_parts(selector)
            if not parts:
                continue
            specificity = (sum(len(c) for (_, c), _ in parts), sum(bool(t) for (t, _), _ in parts))
            rules.append((specificity, len(rules), parts, normal, important))
    return sorted(rules, key=lambda r: (r[0], r[1]))


def matches_one(el, part):
    tag, need = part
    return (tag is None or tag == el.tag) and need <= set((el.get("class") or "").split())


def matches(el, parts):
    """The last part matches el; each earlier one its parent (after >) or some ancestor further out."""
    (part, child), rest = parts[-1], parts[:-1]
    if not matches_one(el, part):
        return False
    if not rest:
        return True
    if child:
        parent = el.getparent()
        return parent is not None and matches(parent, rest)
    return any(matches(a, rest) for a in el.iterancestors())


class StyleSheet:
    def __init__(self, css):
        self.rules = parse_rules(css)
        self.cache = {}

    def own(self, el):
        """Matching rules in cascade order, the inline style, then !important rules and inline !important."""
        key = id(el)
        if key not in self.cache:
            found = [rule for rule in self.rules if matches(el, rule[2])]
            inline, inline_important = split_declarations(el.get("style"))
            out = {}
            for decl in [r[3] for r in found] + [inline] + [r[4] for r in found] + [inline_important]:
                merge(out, decl)
            self.cache[key] = (el, out)
        return self.cache[key][1]

    def computed(self, el, parent_style):
        """Own declarations plus the inherited text properties, font-size resolved to points."""
        own = self.own(el)
        style = {k: v for k, v in parent_style.items() if k in INHERITED}
        style.update(own)
        parent_pt = font_pt(parent_style)
        style["font-size"] = str(resolve_size(own.get("font-size"), parent_pt)) + "pt"
        return style


def font_pt(style):
    return to_pt(style.get("font-size")) or DEFAULT_FONT_PT


def resolve_size(value, parent_pt):
    """Font size in points; Chrome ignores a negative or unreadable size, and so does this."""
    value = (value or "").strip()
    relative = RELATIVE.fullmatch(value)
    if relative:
        number = float(relative.group(1) or (100 if relative.group(2) == "%" else 1))
        size = parent_pt * (number / 100 if relative.group(2) == "%" else number)
    else:
        size = to_pt(value) or parent_pt
    return size if size > 0 else parent_pt


def to_pt(value):
    """A CSS length in points, or None when it is not a plain absolute length."""
    match = LENGTH.fullmatch((value or "").strip())
    if not match:
        return None
    return float(match.group(1)) * PT_PER[match.group(2) or "px"]


def to_mm(value):
    pt = to_pt(value)
    return None if pt is None else pt * 25.4 / 72


def hex_color(value):
    """RRGGBB, or None for transparent, unknown or anything that is not a plain colour."""
    value = (value or "").strip()
    if HEX6.fullmatch(value):
        return value[1:].upper()
    if HEX3.fullmatch(value):
        return "".join(c * 2 for c in value[1:]).upper()
    return NAMED.get(value.lower())


def box(value):
    """CSS 1-4 value shorthand to (top, right, bottom, left) strings."""
    parts = (value or "").split()
    if not parts:
        return None
    if len(parts) == 1:
        parts *= 4
    elif len(parts) == 2:
        parts *= 2
    elif len(parts) == 3:
        parts.append(parts[1])
    return tuple(parts[:4])


def page_setup(css):
    """(landscape, (top, right, bottom, left) mm) from the first @page rule, or None."""
    match = PAGE.search(COMMENT.sub("", css))
    if not match:
        return None
    decl = declarations(match.group(1))
    sides = box(decl.get("margin", "")) or ("20mm",) * 4
    return "landscape" in decl.get("size", ""), tuple(to_mm(s) or 0.0 for s in sides)
