"""Turn the data files' mixed Chinese + bare-LaTeX strings into Markdown with $…$ math."""
import re

# Runs of CJK characters and full-width punctuation are prose; everything else may be math.
_CJK = r"[　-〿一-鿿＀-￯]+"
_CJK_CHAR = re.compile(r"[　-〿一-鿿＀-￯]")
# Only real LaTeX needs KaTeX; Unicode math (≤ → √ ² …) already reads fine as plain text.
_MATHY = re.compile(r"[\\^_{}]")


def _split_prose(text):
    """Split `text` at runs of CJK, like re.split(f"({_CJK})", text), except that CJK inside
    braces stays with the math around it: in x^2 \\text{ 或 } y^2 the 或 is part of the formula.
    Escaped braces (\\{ \\}, as in \\left\\{) are not counted."""
    parts, buf, depth, prose = [], "", 0, False
    for i, ch in enumerate(text):
        is_prose = depth == 0 and bool(_CJK_CHAR.match(ch))
        if is_prose != prose:
            parts.append(buf)
            buf, prose = "", is_prose
        buf += ch
        if not is_prose and (i == 0 or text[i - 1] != "\\"):
            depth = depth + 1 if ch == "{" else max(depth - 1, 0) if ch == "}" else depth
    parts.append(buf)
    if depth:  # unbalanced braces (a typo): fall back to splitting at every CJK run
        return re.split(f"({_CJK})", text)
    return parts


_MD_PREFIX = re.compile(r"^(#{1,6}\s+|\d+\.\s+|[-*]\s+|\*\*[^*]+\*\*\s*)")


def to_markdown(text):
    """Wrap the LaTeX-looking pieces of `text` in $…$ so Streamlit renders them.
    A leading Markdown marker (heading, list number, bold label) is kept outside the math."""
    text = str(text).strip()
    if "\n" in text:  # math never spans lines in our data: convert line by line
        return "\n".join(to_markdown(line) for line in text.split("\n"))
    prefix = _MD_PREFIX.match(text)
    if prefix:
        return prefix.group(0) + to_markdown(text[prefix.end():])
    if text.startswith("$"):
        return text
    out = []
    for part in _split_prose(text):
        if not part or re.fullmatch(_CJK, part) or not _MATHY.search(part):
            out.append(part)
            continue
        lead = len(part) - len(part.lstrip())
        trail = len(part) - len(part.rstrip())
        core = part.strip()
        bold = core.startswith("**") and core.endswith("**") and len(core) > 4
        if bold:
            core = core[2:-2]
        math = f"**${core}$**" if bold else f"${core}$"
        out.append(part[:lead] + math + (part[len(part) - trail:] if trail else ""))
    return "".join(out)
