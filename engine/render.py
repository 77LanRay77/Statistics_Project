"""Turn the data files' mixed Chinese + bare-LaTeX strings into Markdown with $…$ math."""
import re

# Runs of CJK characters and full-width punctuation are prose; everything else may be math.
_CJK = r"[　-〿一-鿿＀-￯]+"
# Only real LaTeX needs KaTeX; Unicode math (≤ → √ ² …) already reads fine as plain text.
_MATHY = re.compile(r"[\\^_{}]")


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
    parts = re.split(f"({_CJK})", text)
    out = []
    for part in parts:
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
