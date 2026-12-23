"""Bilingual, validated documentation content for the Regex Help panel."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha1
from typing import Final


@dataclass(frozen=True, slots=True)
class RegexHelpExample:
    """A copyable complete Viewer expression and its bilingual explanation."""

    expression: str
    purpose_zh: str
    purpose_en: str
    matches_zh: str
    matches_en: str
    row_id: str = ""
    selected_values: tuple[str, ...] = ()
    not_selected_values: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # The ID is stable across language refreshes and is not derived from a
        # translated display label or the current list index.
        if not self.row_id:
            object.__setattr__(
                self,
                "row_id",
                sha1(self.expression.encode("utf-8")).hexdigest()[:16],
            )


@dataclass(frozen=True, slots=True)
class RegexHelpSection:
    """A documentation section rendered inside one help tab."""

    title_zh: str
    title_en: str
    body_zh: str = ""
    body_en: str = ""
    examples: tuple[RegexHelpExample, ...] = ()


@dataclass(frozen=True, slots=True)
class RegexHelpTab:
    """One bilingual tab in the fixed Regex Help catalog."""

    key: str
    title_zh: str
    title_en: str
    sections: tuple[RegexHelpSection, ...]


def _example(
    expression: str,
    purpose_zh: str,
    purpose_en: str,
    matches_zh: str,
    matches_en: str,
    *,
    selected_values: tuple[str, ...] | None = None,
    not_selected_values: tuple[str, ...] | None = None,
) -> RegexHelpExample:
    if selected_values is None or not_selected_values is None:
        selected_values, not_selected_values = _EXAMPLE_VALUES.get(
            expression,
            (("matching example",), ("non-matching example",)),
        )
    return RegexHelpExample(
        expression,
        purpose_zh,
        purpose_en,
        matches_zh,
        matches_en,
        selected_values=selected_values,
        not_selected_values=not_selected_values,
    )


# Small, synthetic teaching values used only by the expandable documentation
# rows. Tests independently evaluate their selected/not-selected labels through
# the existing V1 matcher.
_EXAMPLE_VALUES: Final[dict[str, tuple[tuple[str, ...], tuple[str, ...]]]] = {
    "VARIABLE RE 'pain'": (("Chest pain", "painful"), ("CHEST PAIN", "Painful")),
    "VARIABLE RE '(?i)headache'": (("headache", "Headache"), ("migraine", "Pain")),
    "VARIABLE RE '^head'": (
        ("headache", "head injury"),
        ("my headache", "my head"),
    ),
    r"VARIABLE RE '\d+'": (("A12B", "123"), ("ABC", "")),
    r"VARIABLE RE '^\d+$'": (("123", "2024", "123\n"), ("A12", "12A")),
    r"VARIABLE RE '^\d{4}$'": (("2024",), ("24", "20240")),
    r"VARIABLE RE '^[0-9]{3}-[0-9]{4}$'": (("123-4567",), ("12-3456", "1234567")),
    r"VARIABLE RE '^[A-Z0-9]+$'": (("AB12", "123"), ("Ab12", "AB-12")),
    r"VARIABLE RE '^\w+$'": (("A_123", "ABC"), ("A-123", "A B")),
    r"VARIABLE RE '^\d+\.\d+$'": (
        ("12.34", "0.5"),
        ("12", "12.", "-12.34", ".5"),
    ),
    "VARIABLE RE '^A{2,4}$'": (
        ("AA", "AAA", "AAAA", "AAA\n"),
        ("A", "AAAAA", "SAA", "AAAB"),
    ),
    "VARIABLE RE 'abnormal$'": (
        ("abnormal", "severe abnormal"),
        ("normal", "abnormal value"),
    ),
    "VARIABLE RE '.'": (("A", "1", "AB"), ("", "\n")),
    "VARIABLE RE '^ABC'": (("ABC", "ABC123"), ("XABC", "ZABC")),
    "VARIABLE RE 'ABC$'": (("ABC", "XABC", "ABC\n"), ("ABCX", "XABCX")),
    "VARIABLE RE 'A|B'": (("A", "B", "CAB"), ("C", "")),
    "VARIABLE RE '(ALT|AST)'": (("ALT", "AST", "ALT1"), ("ALP", "")),
    "VARIABLE RE 'A+'": (("A", "AAA"), ("B", "")),
    r"VARIABLE RE '\d{4}'": (("2024", "A2024B"), ("24", "20A4")),
    r"VARIABLE RE 'A{2,}'": (("AA", "AAAA"), ("AB", "BA")),
    r"VARIABLE RE '\D+'": (("ABC", "A-1"), ("123", "")),
    r"VARIABLE RE '\w+'": (("ABC_123", "A"), ("-", " ")),
    r"VARIABLE RE '\W+'": (("A-B", "A B"), ("ABC", "A_1")),
    r"VARIABLE RE '\S+'": (("ABC", "A B"), ("", "\t")),
    "VARIABLE RE '(?im)^headache'": (
        ("headache", "INFO\nHEADACHE"),
        ("MY HEADACHE", "INFO\nXheadache"),
    ),
    "VARIABLE NOT RE 'headache'": (("pain", "Dizziness"), ("Headache",)),
    "VARIABLE RE 'headache|migraine|dizziness'": (
        ("Severe headache", "migraine", "dizziness on standing"),
        ("Nausea", "Chest pain"),
    ),
    "VARIABLE NOT RE 'headache|migraine'": (
        ("Dizziness", "Chest pain"),
        ("headache", "Severe migraine"),
    ),
    r"VARIABLE RE '\bpain\b'": (
        ("Chest pain", "pain in leg", "pain-related"),
        ("painful", "backpain", "pain_score"),
    ),
    "VARIABLE RE 'pain$'": (("Chest pain", "severe pain"), ("pain in leg", "pain ")),
    "VARIABLE RE '^ALT$'": (("ALT", "ALT\n"), ("ALT1", "XALT", "ALT ")),
    r"VARIABLE RE '\s+'": (("A B", "A\tB", "A\nB"), ("AB", "")),
    r"VARIABLE RE ' {2,}'": (("A  B", "A   B"), ("A B", "A\tB")),
    r"VARIABLE RE '\s{2,}'": (("A  B", "A \tB"), ("A B", "A\tB")),
    "VARIABLE RE 'colou?r'": (("color", "colour"), ("colouur", "colr")),
    "VARIABLE RE '[A-Z]'": (("A", "aB1"), ("abc", "123", "-")),
    r"VARIABLE RE '[^0-9]'": (("A12", "A", " "), ("123", "")),
    "VARIABLE RE '^(ALT|AST|ALP)$'": (
        ("ALT", "AST", "ALP"),
        ("ALT1", "XAST", "ALP_HIGH", "alt"),
    ),
    r"VARIABLE RE '^Week \d+$'": (
        ("Week 1", "Week 24"),
        ("Week24", "Week 24 Unscheduled"),
    ),
    r"VARIABLE RE '\(\d+\)'": (("Grade (2)", "(12)"), ("Grade 2", "(A)", "(1.2)")),
    "VARIABLE RE '[ABC]'": (("A", "XBX", "ABC"), ("D", "abc")),
    "VARIABLE RE 'A*'": (("ABC", "XYZ", ""), ()),
    "VARIABLE RE 'A?'": (("ABC", "XYZ", ""), ()),
    r"VARIABLE RE '\Bpain'": (
        ("backpain", "xpain", "xpainful"),
        ("pain", "chest pain", "-pain"),
    ),
    r"VARIABLE RE '\.'": (("12.3", "A.B"), ("123", "AB")),
    r"VARIABLE RE '\\'": ((r"A\B",), ("A/B", "AB")),
    r"VARIABLE RE '\t'": (("A\tB",), ("A B", r"A\tB")),
    r"VARIABLE RE '\n'": (("A\nB",), ("AB", r"A\nB")),
    r"VARIABLE RE '\r'": (("A\rB", "A\r\nB"), ("A\nB", "AB")),
    r"VARIABLE RE '\x20'": (("A B",), ("A\tB", "AB")),
    "VARIABLE RE '(?m)^ERROR'": (
        ("ERROR: failed", "INFO\nERROR: failed"),
        ("INFO ERROR", "INFO\nXERROR: failed"),
    ),
    "VARIABLE RE '(?s)start.*end'": (
        ("start end", "start\nend", "startend"),
        ("start\nmiddle", "end\nstart"),
    ),
}


QUICK_START_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "VARIABLE RE 'pain'",
        "包含文本",
        "Contains text",
        "匹配包含 pain 的值",
        "Matches values containing pain",
    ),
    _example(
        "VARIABLE RE '(?i)headache'",
        "忽略大小写",
        "Ignore case",
        "匹配 headache、Headache 等",
        "Matches headache, Headache, and similar case variants",
    ),
    _example(
        "VARIABLE RE 'headache|migraine|dizziness'",
        "多个关键词任选一个",
        "One of several keywords",
        "匹配三个关键词中的任意一个",
        "Matches any of the three keywords",
    ),
    _example(
        "VARIABLE NOT RE 'headache|migraine'",
        "排除匹配",
        "Exclude matches",
        "排除包含 headache 或 migraine 的值",
        "Excludes values containing headache or migraine",
    ),
    _example(
        r"VARIABLE RE '\bpain\b'",
        "完整单词",
        "Complete word",
        "匹配完整单词 pain，不匹配 painful\npain_score 中的下划线属于单词字符，因此 pain 后没有 \\b 所需的单词边界。",
        "Matches the complete word pain, not painful\nThe underscore in pain_score is a word character, so there is no \\b word boundary after pain.",
    ),
)


COMMON_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "VARIABLE RE 'pain'",
        "包含文本",
        "Contains text",
        "匹配包含 pain 的文本；pain 可以是较长单词的一部分，例如 painful。\\bpain\\b 才要求单词边界。",
        "Matches text containing pain, including part of a longer word such as painful. Use \\bpain\\b for word boundaries.",
    ),
    _example(
        "VARIABLE RE 'headache|migraine|dizziness'",
        "包含多个关键词之一",
        "One of several keywords",
        "匹配任意一个关键词",
        "Matches any one of the keywords",
    ),
    _example(
        "VARIABLE RE '(?i)headache'",
        "忽略大小写",
        "Ignore case",
        "匹配 headache 和 Headache",
        "Matches headache and Headache",
    ),
    _example(
        "VARIABLE RE '^head'",
        "以指定文本开头",
        "Starts with text",
        "以 head 开头的值",
        "Values beginning with head",
    ),
    _example(
        "VARIABLE RE 'pain$'",
        "以指定文本结尾",
        "Ends with text",
        "匹配结尾的 pain；$ 也可匹配末尾换行之前的位置。普通尾部空格不会被忽略。",
        "Matches pain at the end; $ can also match before a final newline. Ordinary trailing spaces are not ignored.",
    ),
    _example(
        "VARIABLE RE '^ALT$'",
        "整个值完全匹配",
        "Exact whole value",
        "匹配 ALT；$ 也可匹配末尾换行之前的位置，因此 ALT\\n 同样被选中。ALT 后的普通空格不会被忽略。",
        "Matches ALT. $ can also match before a final newline, so ALT\\n is selected too. An ordinary trailing space is not ignored.",
    ),
    _example(
        r"VARIABLE RE '\bpain\b'",
        "匹配完整单词",
        "Complete word",
        "匹配 pain，不匹配 painful\npain_score 中的下划线属于单词字符，因此 pain 后没有 \\b 所需的单词边界。",
        "Matches pain, not painful\nThe underscore in pain_score is a word character, so there is no \\b word boundary after pain.",
    ),
    _example(
        r"VARIABLE RE '\d+'",
        "包含数字",
        "Contains digits",
        "包含一个或多个数字",
        "Contains one or more digits",
    ),
    _example(
        r"VARIABLE RE '^\d+$'",
        "只包含数字",
        "Digits only",
        "匹配一个或多个数字；$ 也可匹配末尾换行之前的位置，因此 123\\n 同样被选中。",
        "Matches one or more digits. $ can also match before a final newline, so 123\\n is selected too.",
    ),
    _example(
        r"VARIABLE RE '^\d{4}$'",
        "固定 4 位数字",
        "Exactly four digits",
        "匹配四位数字，例如 2024；$ 也可匹配末尾换行之前的位置。",
        "Matches four digits, such as 2024; $ can also match before a final newline.",
    ),
    _example(
        r"VARIABLE RE '^[0-9]{3}-[0-9]{4}$'",
        "三位数字-四位数字",
        "Three digits-dash-four digits",
        "例如 123-4567；$ 也可匹配末尾换行之前的位置。",
        "For example, 123-4567; $ can also match before a final newline.",
    ),
    _example(
        r"VARIABLE RE '^[A-Z0-9]+$'",
        "只包含大写字母和数字",
        "Uppercase letters and digits only",
        "例如 AB12；$ 也可匹配末尾换行之前的位置。",
        "For example, AB12; $ can also match before a final newline.",
    ),
    _example(
        r"VARIABLE RE '^\w+$'",
        "字母 / 数字 / 下划线",
        "Letters, digits, or underscore",
        "例如 A_123；$ 也可匹配末尾换行之前的位置。",
        "For example, A_123; $ can also match before a final newline.",
    ),
    _example(
        r"VARIABLE RE '\s+'",
        "包含空白",
        "Contains whitespace",
        "包含至少一个空白字符",
        "Contains at least one whitespace character",
    ),
    _example(
        r"VARIABLE RE ' {2,}'",
        "连续两个以上普通空格",
        "Two or more ordinary spaces",
        "匹配连续普通空格",
        "Matches consecutive ordinary spaces",
    ),
    _example(
        r"VARIABLE RE '\s{2,}'",
        "连续两个以上 whitespace",
        "Two or more whitespace characters",
        "匹配连续 whitespace 字符",
        "Matches consecutive whitespace characters",
    ),
    _example(
        r"VARIABLE RE '^\d+\.\d+$'",
        "无符号小数",
        "Unsigned decimal form",
        "小数点两侧均须至少一位数字，例如 12.34。-12.34 含负号，.5 缺少整数部分，12. 缺少小数部分，因此不匹配。$ 也可匹配末尾换行之前的位置。",
        "Requires at least one digit on each side of the decimal point, such as 12.34. -12.34 has a minus sign, .5 lacks the integer part, and 12. lacks the fractional part. $ can also match before a final newline.",
    ),
    _example(
        "VARIABLE RE 'colou?r'",
        "可选字符",
        "Optional character",
        "匹配 color 或 colour。? 表示前面的字符可出现 0 次或 1 次。",
        "Matches color or colour. ? makes the preceding character optional: it may appear zero or one time.",
    ),
    _example(
        "VARIABLE RE '^A{2,4}$'",
        "重复次数",
        "Repetition count",
        "匹配连续 2 到 4 个 A。^ 表示从值的开头开始；$ 匹配值的结尾，也可匹配末尾换行之前的位置，因此 AAA\\n 也能匹配。SAA 和 AAAB 分别因开头、结尾多出字符而被排除。",
        "Matches 2 to 4 consecutive A characters. ^ anchors the match at the start; $ matches at the end or before a final newline, so AAA\\n also matches. SAA and AAAB are excluded by their extra leading and trailing characters, respectively.",
    ),
    _example(
        "VARIABLE RE '[A-Z]'",
        "字符范围",
        "Character range",
        "匹配一个大写字母",
        "Matches one uppercase letter",
    ),
    _example(
        r"VARIABLE RE '[^0-9]'",
        "匹配非数字字符",
        "Match a non-digit character",
        "匹配值中任意位置的一个非数字字符；这不表示整个值不能包含数字。",
        "Matches one non-digit character anywhere in the value; it does not mean the entire value contains no digits.",
    ),
    _example(
        "VARIABLE RE '^(ALT|AST|ALP)$'",
        "多个完整候选值",
        "Complete candidate values",
        "匹配 ALT、AST 或 ALP；$ 也可匹配末尾换行之前的位置。",
        "Matches ALT, AST, or ALP; $ can also match before a final newline.",
    ),
    _example(
        r"VARIABLE RE '^Week \d+$'",
        "Week + 数字格式",
        "Week + digits format",
        "例如 Week 24。Week24 缺少空格；Week 24 Unscheduled 在数字后多出文本。该模式不只是检查前缀；$ 也可匹配末尾换行之前的位置。",
        "For example, Week 24. Week24 lacks the space; Week 24 Unscheduled has extra text after the digits. This is not just a prefix check; $ can also match before a final newline.",
    ),
    _example(
        r"VARIABLE RE 'abnormal$'",
        "后缀模式",
        "Text suffix",
        "匹配结尾的 abnormal；$ 也可匹配末尾换行之前的位置。",
        "Matches abnormal at the end; $ can also match before a final newline.",
    ),
    _example(
        r"VARIABLE RE '\(\d+\)'",
        "包含括号中的数字",
        "Digits in parentheses",
        "例如 (12)",
        "For example, (12)",
    ),
)


SYNTAX_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "VARIABLE RE '.'",
        "任意单个字符（默认不含换行）.",
        "Any character except newline by default .",
        "查找任意一个非换行字符，不要求整个值只有一个字符，因此 AB 也被选中。空字符串没有字符；仅有换行的值默认不匹配。",
        "Finds a non-newline character, without requiring a one-character value, so AB is selected too. An empty string has no character, and a newline alone does not match by default.",
    ),
    _example(
        "VARIABLE RE '^ABC'",
        "开头 ^",
        "Start anchor ^",
        "以 ABC 开头",
        "Starts with ABC",
    ),
    _example(
        "VARIABLE RE 'ABC$'",
        "结尾 $",
        "End anchor $",
        "匹配结尾的 ABC；$ 也可匹配末尾换行之前的位置，所以 ABC\\n 同样被选中。普通尾部空格不会被忽略。",
        "Matches ABC at the end. $ can also match before a final newline, so ABC\\n is selected too. Ordinary trailing spaces are not ignored.",
    ),
    _example(
        "VARIABLE RE 'A|B'", "或 |", "Alternation |", "匹配 A 或 B", "Matches A or B"
    ),
    _example(
        "VARIABLE RE '(ALT|AST)'",
        "分组 ()",
        "Grouping ()",
        "分组两个候选值",
        "Groups two alternatives",
    ),
    _example(
        "VARIABLE RE '[ABC]'",
        "字符集合 []",
        "Character set []",
        "值中出现 A、B 或 C",
        "Matches an A, B, or C anywhere in the value",
    ),
    _example(
        "VARIABLE RE '[A-Z]'",
        "字符范围",
        "Character range",
        "值中出现一个大写字母",
        "Matches an uppercase letter anywhere in the value",
    ),
    _example(
        r"VARIABLE RE '[^0-9]'",
        "排除集合",
        "Negated set",
        "值中出现一个非数字字符。注意：^ 在 [] 外表示从值开头匹配；在 [] 的第一个位置表示排除集合中的字符。因此 [^0-9] 不是‘以数字开头’，而是一个非数字字符；^[^0-9] 才表示以非数字字符开头。",
        "Matches a non-digit character anywhere in the value. Note: ^ outside [] anchors the match at the start; at the first position inside [], it negates the character set. Therefore [^0-9] does not mean ‘starts with a digit’; it matches one non-digit character, while ^[^0-9] means starts with a non-digit character.",
    ),
    _example(
        "VARIABLE RE 'A*'",
        "0 次或多次 *",
        "Zero or more *",
        "未锚定时允许 0 次匹配，因此即使是 XYZ 或空值也会成功",
        "Because the pattern is unanchored, a zero-length match can succeed even for XYZ or an empty value",
    ),
    _example(
        "VARIABLE RE 'A+'",
        "1 次或多次 +",
        "One or more +",
        "值中出现连续一个或多个 A",
        "Matches one or more consecutive A characters in the value",
    ),
    _example(
        "VARIABLE RE 'A?'",
        "0 次或 1 次 ?",
        "Zero or one ?",
        "未锚定时允许 0 次匹配，因此即使是 XYZ 或空值也会成功",
        "Because the pattern is unanchored, a zero-length match can succeed even for XYZ or an empty value",
    ),
    _example(
        r"VARIABLE RE '^\d{4}$'",
        "恰好 n 次 {n}",
        "Exactly n times {n}",
        "匹配四位数字；$ 也可匹配末尾换行之前的位置。",
        "Matches four digits; $ can also match before a final newline.",
        selected_values=("2024", "0000"),
        not_selected_values=("24", "20240"),
    ),
    _example(
        "VARIABLE RE '^A{2,4}$'",
        "n 到 m 次 {n,m}",
        "n to m times {n,m}",
        "匹配 2 到 4 个 A；$ 也可匹配末尾换行之前的位置。",
        "Matches 2 to 4 A characters; $ can also match before a final newline.",
    ),
    _example(
        "VARIABLE RE 'A{2,}'",
        "至少 n 次 {n,}",
        "At least n times {n,}",
        "值中出现连续至少两个 A",
        "Matches at least two consecutive A characters in the value",
    ),
    _example(
        r"VARIABLE RE '\d+'",
        "数字 \\d",
        "Digit \\d",
        "值中出现一个或多个数字",
        "Matches one or more digits in the value",
    ),
    _example(
        r"VARIABLE RE '\D+'",
        "非数字 \\D",
        "Non-digit \\D",
        "值中出现一个或多个连续非数字",
        "Matches one or more consecutive non-digits in the value",
    ),
    _example(
        r"VARIABLE RE '\w+'",
        "word 字符 \\w",
        "Word character \\w",
        "未锚定时，值中出现一个或多个字母、数字或下划线",
        "Unanchored: matches one or more letters, digits, or underscores in the value",
    ),
    _example(
        r"VARIABLE RE '\W+'",
        "非 word 字符 \\W",
        "Non-word \\W",
        "值中出现一个或多个连续非 word 字符",
        "Matches one or more consecutive non-word characters in the value",
    ),
    _example(
        r"VARIABLE RE '\s+'",
        "空白 \\s",
        "Whitespace \\s",
        "值中出现一个或多个连续空白字符",
        "Matches one or more consecutive whitespace characters in the value",
    ),
    _example(
        r"VARIABLE RE '\S+'",
        "非空白 \\S",
        "Non-whitespace \\S",
        "值中出现一个或多个连续非空白字符",
        "Matches one or more consecutive non-whitespace characters in the value",
    ),
    _example(
        r"VARIABLE RE '\bpain\b'",
        "单词边界 \\b",
        "Word boundary \\b",
        "完整单词 pain",
        "The complete word pain",
        selected_values=("pain", "chest pain"),
        not_selected_values=("painful", "backpain"),
    ),
    _example(
        r"VARIABLE RE '\Bpain'",
        "非单词边界 \\B",
        "Non-word boundary \\B",
        "匹配前面不是单词边界的 pain；只约束 pain 前面的位置，不要求后面是单词边界，因此 xpainful 也被选中。",
        "Matches pain with no word boundary before it. Only the position before pain is constrained; no boundary is required after it, so xpainful is selected too.",
    ),
    _example(
        r"VARIABLE RE '\.'",
        "普通点号 \\.",
        "Literal dot \\.",
        "普通句点",
        "A literal period",
    ),
    _example(
        r"VARIABLE RE '\\'",
        "普通反斜杠 \\",
        "Literal backslash \\",
        "反斜杠",
        "A literal backslash",
    ),
    _example(r"VARIABLE RE '\t'", "Tab \\t", "Tab \\t", "Tab 字符", "A tab character"),
    _example(
        r"VARIABLE RE '\n'",
        "换行 \\n",
        "Newline \\n",
        "换行字符",
        "A newline character",
    ),
    _example(
        r"VARIABLE RE '\r'",
        "回车 \\r",
        "Carriage return \\r",
        "回车字符",
        "A carriage return",
    ),
    _example(
        r"VARIABLE RE '\x20'",
        "十六进制字符 \\xNN",
        "Hex character \\xNN",
        "十六进制空格",
        "A hexadecimal space",
    ),
)


MODIFIER_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "VARIABLE RE '(?i)headache'",
        "i：忽略大小写",
        "i: ignore case",
        "匹配不同大小写",
        "Matches case variants",
    ),
    _example(
        "VARIABLE RE '(?m)^ERROR'",
        "m：多行模式",
        "m: multiline",
        "启用 m 后，^ERROR 可以匹配任意一行的行首。INFO\\nERROR: failed 的第二行以 ERROR 开头。",
        "With m, ^ERROR can match at the start of any line. The second line of INFO\\nERROR: failed starts with ERROR.",
    ),
    _example(
        "VARIABLE RE '(?s)start.*end'",
        "s：点号匹配换行",
        "s: dot matches newline",
        "start 与 end 之间即使换行也能匹配；负例分别缺少 end 或顺序相反",
        "start and end can be separated by a newline; negatives either lack end or reverse the order",
    ),
    _example(
        "VARIABLE RE '(?im)^headache'",
        "组合修饰符 i、m",
        "Combined i and m modifiers",
        "i 忽略大小写，m 让 ^ 匹配每一行的行首。MY HEADACHE 的行首是 MY，因此未被选中。",
        "i ignores case and m lets ^ match at the start of each line. MY HEADACHE starts with MY, so it is excluded.",
    ),
)


TABS: Final[tuple[RegexHelpTab, ...]] = (
    RegexHelpTab(
        "quick_start",
        "快速开始",
        "Quick Start",
        (
            RegexHelpSection(
                "Regex WHERE",
                "Regex WHERE",
                "Viewer 的 RE / NOT RE 与 SAS PRXMATCH 使用相同的 Regex V1 匹配语义。\n    VARIABLE RE 'headache' → PRXMATCH('/headache/', VARIABLE) > 0\n    VARIABLE NOT RE 'headache' → PRXMATCH('/headache/', VARIABLE) = 0\n点击 Copy 会将当前 WHERE 语句转换为适用于 SAS 的查询语句并复制到剪贴板。",
                "Viewer RE / NOT RE and SAS PRXMATCH use the same Regex V1 matching semantics.\n    VARIABLE RE 'headache' → PRXMATCH('/headache/', VARIABLE) > 0\n    VARIABLE NOT RE 'headache' → PRXMATCH('/headache/', VARIABLE) = 0\nClick Copy to convert the current WHERE statement into a SAS-compatible query statement and copy it to the clipboard.",
                QUICK_START_EXAMPLES,
            ),
        ),
    ),
    RegexHelpTab(
        "common_examples",
        "常用示例",
        "Common Examples",
        (
            RegexHelpSection(
                "可直接复制到 WHERE",
                "Copyable WHERE examples",
                "",
                "",
                COMMON_EXAMPLES,
            ),
        ),
    ),
    RegexHelpTab(
        "syntax",
        "语法速查",
        "Syntax",
        (
            RegexHelpSection(
                "Regex syntax",
                "Regex syntax",
                "",
                "",
                SYNTAX_EXAMPLES,
            ),
        ),
    ),
    RegexHelpTab(
        "modifiers",
        "修饰符",
        "Modifiers",
        (
            RegexHelpSection(
                "V1 modifiers",
                "V1 modifiers",
                "当前只支持 i、m、s。修饰符会被规范化。未知或重复的修饰符会被拒绝。",
                "The current profile supports i, m, and s only. Modifiers are canonicalized; unknown or duplicate modifiers are rejected.",
                MODIFIER_EXAMPLES,
            ),
        ),
    ),
)


def all_copyable_examples() -> tuple[RegexHelpExample, ...]:
    """Return every catalog example that has a copy payload."""

    return tuple(
        example
        for tab in TABS
        for section in tab.sections
        for example in section.examples
    )


__all__ = [
    "COMMON_EXAMPLES",
    "MODIFIER_EXAMPLES",
    "QUICK_START_EXAMPLES",
    "SYNTAX_EXAMPLES",
    "TABS",
    "RegexHelpExample",
    "RegexHelpSection",
    "RegexHelpTab",
    "all_copyable_examples",
]
