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
) -> RegexHelpExample:
    selected, not_selected = _EXAMPLE_VALUES.get(
        expression,
        (("matching example",), ("non-matching example",)),
    )
    return RegexHelpExample(
        expression,
        purpose_zh,
        purpose_en,
        matches_zh,
        matches_en,
        selected_values=selected,
        not_selected_values=not_selected,
    )


# Small, synthetic teaching values used only by the expandable documentation
# rows. Tests independently evaluate their selected/not-selected labels through
# the existing V1 matcher.
_EXAMPLE_VALUES: Final[dict[str, tuple[tuple[str, ...], tuple[str, ...]]]] = {
    "AETERM RE 'pain'": (("Chest pain", "painful"), ("Headache", "Dizziness")),
    "AETERM RE '(?i)headache'": (("headache", "Headache"), ("migraine", "Pain")),
    "AETERM RE '(?i)^head'": (
        ("headache", "Head injury"),
        ("my headache", "my head"),
    ),
    r"VALUE RE '\d+'": (("A12B", "123"), ("ABC", "")),
    r"VALUE RE '^\d+$'": (("123", "2024"), ("A12", "12A")),
    r"VALUE RE '^\d{4}$'": (("2024",), ("24", "20240")),
    r"VALUE RE '^[0-9]{3}-[0-9]{4}$'": (("123-4567",), ("12-3456", "1234567")),
    r"VALUE RE '^[A-Z0-9]+$'": (("AB12", "123"), ("Ab12", "AB-12")),
    r"VALUE RE '^\w+$'": (("A_123", "ABC"), ("A-123", "A B")),
    r"VALUE RE '^\d+\.\d+$'": (("12.34", "0.5"), ("12", "12.")),
    "TEXT RE '^A{2,4}$'": (("AA", "AAA", "AAAA"), ("A", "AAAAA")),
    "TEXT RE '(?i)abnormal$'": (
        ("abnormal", "severe ABNORMAL"),
        ("normal", "abnormal value"),
    ),
    "TEXT RE '.'": (("A", "1"), ("",)),
    "TEXT RE '^ABC'": (("ABC", "ABC123"), ("XABC", "ZABC")),
    "TEXT RE 'ABC$'": (("ABC", "XABC"), ("ABCX", "XABCX")),
    "TEXT RE 'A|B'": (("A", "B", "CAB"), ("C", "")),
    "TEXT RE '(ALT|AST)'": (("ALT", "AST", "ALT1"), ("ALP", "")),
    "TEXT RE 'A+'": (("A", "AAA"), ("B", "")),
    r"TEXT RE '\d{4}'": (("2024", "A2024B"), ("24", "20A4")),
    r"TEXT RE '^\d{4}$'": (("2024", "0000"), ("24", "20240")),
    r"TEXT RE 'A{2,}'": (("AA", "AAAA"), ("AB", "BA")),
    r"TEXT RE '\D+'": (("ABC", "A-1"), ("123", "")),
    r"TEXT RE '\d+'": (("A12B", "123"), ("ABC", "")),
    r"TEXT RE '\w+'": (("ABC_123", "A"), ("-", " ")),
    r"TEXT RE '\W+'": (("A-B", "A B"), ("ABC", "A_1")),
    r"TEXT RE '\S+'": (("ABC", "A B"), ("", "\t")),
    r"TEXT RE '\bpain\b'": (("pain", "chest pain"), ("painful", "backpain")),
    "TEXT RE '(?im)^headache'": (
        ("headache", "INFO\nHEADACHE"),
        ("my headache", "INFO\nXheadache"),
    ),
    "AETERM NOT RE '(?i)headache'": (("pain", "Dizziness"), ("Headache",)),
    "AETERM RE '(?i)headache|migraine|dizziness'": (
        ("Severe headache", "MIGRAINE", "Dizziness on standing"),
        ("Nausea", "Chest pain"),
    ),
    "AETERM NOT RE '(?i)headache|migraine'": (
        ("Dizziness", "Chest pain"),
        ("Headache", "Severe migraine"),
    ),
    r"AETERM RE '(?i)\bpain\b'": (
        ("Chest pain", "Pain in leg", "pain-related"),
        ("Painful", "backpain", "pain_score"),
    ),
    "AETERM RE '(?i)pain$'": (("Chest pain", "severe PAIN"), ("Pain in leg", "pain ")),
    "PARAMCD RE '^ALT$'": (("ALT",), ("ALT1", "XALT", "ALT ")),
    r"TEXT RE '\s+'": (("A B", "A\tB", "A\nB"), ("AB", "")),
    r"TEXT RE ' {2,}'": (("A  B", "A   B"), ("A B", "A\tB")),
    r"TEXT RE '\s{2,}'": (("A  B", "A \tB"), ("A B", "A\tB")),
    "TEXT RE 'colou?r'": (("color", "colour"), ("colouur", "colr")),
    "TEXT RE '[A-Z]'": (("A", "aB1"), ("abc", "123", "-")),
    r"TEXT RE '[^0-9]'": (("A12", "A", " "), ("123", "")),
    "PARAMCD RE '^(ALT|AST|ALP)$'": (
        ("ALT", "AST", "ALP"),
        ("ALT1", "XAST", "ALP_HIGH", "alt"),
    ),
    r"VISIT RE '^Week \d+$'": (
        ("Week 1", "Week 24"),
        ("Screening 1", "Week 1 Unscheduled"),
    ),
    r"TEXT RE '\(\d+\)'": (("Grade (2)", "(12)"), ("Grade 2", "(A)", "(1.2)")),
    "TEXT RE '[ABC]'": (("A", "XBX", "ABC"), ("D", "abc")),
    "TEXT RE 'A*'": (("ABC", "XYZ", ""), ()),
    "TEXT RE 'A?'": (("ABC", "XYZ", ""), ()),
    r"TEXT RE '\Bpain'": (("backpain", "xpain"), ("pain", "chest pain", "-pain")),
    r"TEXT RE '\.'": (("12.3", "A.B"), ("123", "AB")),
    r"TEXT RE '\\'": ((r"A\B",), ("A/B", "AB")),
    r"TEXT RE '\t'": (("A\tB",), ("A B", r"A\tB")),
    r"TEXT RE '\n'": (("A\nB",), ("AB", r"A\nB")),
    r"TEXT RE '\r'": (("A\rB", "A\r\nB"), ("A\nB", "AB")),
    r"TEXT RE '\x20'": (("A B",), ("A\tB", "AB")),
    "TEXT RE '(?m)^ERROR'": (
        ("ERROR: failed", "INFO\nERROR: failed"),
        ("INFO ERROR", "INFO\nXERROR: failed"),
    ),
    "TEXT RE '(?s)start.*end'": (
        ("start end", "start\nend", "startend"),
        ("start\nmiddle", "end\nstart"),
    ),
}


QUICK_START_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "AETERM RE 'pain'",
        "包含文本",
        "Contains text",
        "匹配包含 pain 的值",
        "Matches values containing pain",
    ),
    _example(
        "AETERM RE '(?i)headache'",
        "忽略大小写",
        "Ignore case",
        "匹配 headache、Headache 等",
        "Matches headache, Headache, and similar case variants",
    ),
    _example(
        "AETERM RE '(?i)headache|migraine|dizziness'",
        "多个关键词任选一个",
        "One of several keywords",
        "匹配三个关键词中的任意一个",
        "Matches any of the three keywords",
    ),
    _example(
        "AETERM NOT RE '(?i)headache|migraine'",
        "排除匹配",
        "Exclude matches",
        "排除包含 headache 或 migraine 的值",
        "Excludes values containing headache or migraine",
    ),
    _example(
        r"AETERM RE '(?i)\bpain\b'",
        "完整单词",
        "Complete word",
        "匹配完整单词 pain，不匹配 painful",
        "Matches the complete word pain, not painful",
    ),
)


COMMON_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "AETERM RE 'pain'",
        "包含某个词",
        "Contains a word",
        "例如 abdominal pain",
        "For example, abdominal pain",
    ),
    _example(
        "AETERM RE '(?i)headache|migraine|dizziness'",
        "包含多个关键词之一",
        "One of several keywords",
        "忽略大小写，匹配任意一个关键词",
        "Case-insensitive match for any keyword",
    ),
    _example(
        "AETERM RE '(?i)headache'",
        "忽略大小写",
        "Ignore case",
        "匹配 headache 和 Headache",
        "Matches headache and Headache",
    ),
    _example(
        "AETERM RE '(?i)^head'",
        "以指定文本开头",
        "Starts with text",
        "以 head 开头的值",
        "Values beginning with head",
    ),
    _example(
        "AETERM RE '(?i)pain$'",
        "以指定文本结尾",
        "Ends with text",
        "以 pain 结尾的值",
        "Values ending with pain",
    ),
    _example(
        "PARAMCD RE '^ALT$'",
        "整个值完全匹配",
        "Exact whole value",
        "值必须恰好为 ALT",
        "The value must be exactly ALT",
    ),
    _example(
        r"AETERM RE '(?i)\bpain\b'",
        "匹配完整单词",
        "Complete word",
        "匹配 pain，不匹配 painful",
        "Matches pain, not painful",
    ),
    _example(
        r"VALUE RE '\d+'",
        "包含数字",
        "Contains digits",
        "包含一个或多个数字",
        "Contains one or more digits",
    ),
    _example(
        r"VALUE RE '^\d+$'",
        "只包含数字",
        "Digits only",
        "整个值只由数字组成",
        "The entire value contains digits only",
    ),
    _example(
        r"VALUE RE '^\d{4}$'",
        "固定 4 位数字",
        "Exactly four digits",
        "恰好四位数字，例如 2024",
        "Exactly four digits, such as 2024",
    ),
    _example(
        r"VALUE RE '^[0-9]{3}-[0-9]{4}$'",
        "三位数字-四位数字",
        "Three digits-dash-four digits",
        "例如 123-4567",
        "For example, 123-4567",
    ),
    _example(
        r"VALUE RE '^[A-Z0-9]+$'",
        "只包含大写字母和数字",
        "Uppercase letters and digits only",
        "例如 AB12",
        "For example, AB12",
    ),
    _example(
        r"VALUE RE '^\w+$'",
        "字母 / 数字 / 下划线",
        "Letters, digits, or underscore",
        "例如 A_123",
        "For example, A_123",
    ),
    _example(
        r"TEXT RE '\s+'",
        "包含空白",
        "Contains whitespace",
        "包含至少一个空白字符",
        "Contains at least one whitespace character",
    ),
    _example(
        r"TEXT RE ' {2,}'",
        "连续两个以上普通空格",
        "Two or more ordinary spaces",
        "匹配连续普通空格",
        "Matches consecutive ordinary spaces",
    ),
    _example(
        r"TEXT RE '\s{2,}'",
        "连续两个以上 whitespace",
        "Two or more whitespace characters",
        "匹配连续 whitespace 字符",
        "Matches consecutive whitespace characters",
    ),
    _example(
        r"VALUE RE '^\d+\.\d+$'",
        "小数形式",
        "Decimal form",
        "例如 12.34",
        "For example, 12.34",
    ),
    _example(
        "TEXT RE 'colou?r'",
        "可选字符",
        "Optional character",
        "匹配 color 或 colour",
        "Matches color or colour",
    ),
    _example(
        "TEXT RE '^A{2,4}$'",
        "重复次数",
        "Repetition count",
        "匹配连续 2 到 4 个 A",
        "Matches 2 to 4 consecutive A characters",
    ),
    _example(
        "TEXT RE '[A-Z]'",
        "字符范围",
        "Character range",
        "匹配一个大写字母",
        "Matches one uppercase letter",
    ),
    _example(
        r"TEXT RE '[^0-9]'",
        "排除数字字符",
        "Exclude digits",
        "匹配一个非数字字符",
        "Matches one non-digit character",
    ),
    _example(
        "PARAMCD RE '^(ALT|AST|ALP)$'",
        "多个完整候选值",
        "Complete candidate values",
        "值必须为 ALT、AST 或 ALP",
        "The value must be ALT, AST, or ALP",
    ),
    _example(
        r"VISIT RE '^Week \d+$'",
        "前缀模式",
        "Visit prefix",
        "例如 Week 24",
        "For example, Week 24",
    ),
    _example(
        r"TEXT RE '(?i)abnormal$'",
        "后缀模式",
        "Text suffix",
        "忽略大小写并以 abnormal 结尾",
        "Case-insensitive values ending in abnormal",
    ),
    _example(
        r"TEXT RE '\(\d+\)'",
        "包含括号中的数字",
        "Digits in parentheses",
        "例如 (12)",
        "For example, (12)",
    ),
)


SYNTAX_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "TEXT RE '.'", "任意单个字符 .", "Any character .", "一个字符", "One character"
    ),
    _example(
        "TEXT RE '^ABC'", "开头 ^", "Start anchor ^", "以 ABC 开头", "Starts with ABC"
    ),
    _example(
        "TEXT RE 'ABC$'", "结尾 $", "End anchor $", "以 ABC 结尾", "Ends with ABC"
    ),
    _example("TEXT RE 'A|B'", "或 |", "Alternation |", "匹配 A 或 B", "Matches A or B"),
    _example(
        "TEXT RE '(ALT|AST)'",
        "分组 ()",
        "Grouping ()",
        "分组两个候选值",
        "Groups two alternatives",
    ),
    _example(
        "TEXT RE '[ABC]'",
        "字符集合 []",
        "Character set []",
        "值中出现 A、B 或 C",
        "Matches an A, B, or C anywhere in the value",
    ),
    _example(
        "TEXT RE '[A-Z]'",
        "字符范围",
        "Character range",
        "值中出现一个大写字母",
        "Matches an uppercase letter anywhere in the value",
    ),
    _example(
        r"TEXT RE '[^0-9]'",
        "排除集合",
        "Negated set",
        "值中出现一个非数字字符",
        "Matches a non-digit character anywhere in the value",
    ),
    _example(
        "TEXT RE 'A*'",
        "0 次或多次 *",
        "Zero or more *",
        "未锚定时允许 0 次匹配，因此即使是 XYZ 或空值也会成功",
        "Because the pattern is unanchored, a zero-length match can succeed even for XYZ or an empty value",
    ),
    _example(
        "TEXT RE 'A+'",
        "1 次或多次 +",
        "One or more +",
        "值中出现连续一个或多个 A",
        "Matches one or more consecutive A characters in the value",
    ),
    _example(
        "TEXT RE 'A?'",
        "0 次或 1 次 ?",
        "Zero or one ?",
        "未锚定时允许 0 次匹配，因此即使是 XYZ 或空值也会成功",
        "Because the pattern is unanchored, a zero-length match can succeed even for XYZ or an empty value",
    ),
    _example(
        r"TEXT RE '^\d{4}$'",
        "恰好 n 次 {n}",
        "Exactly n times {n}",
        "四位数字",
        "Four digits",
    ),
    _example(
        "TEXT RE '^A{2,4}$'",
        "n 到 m 次 {n,m}",
        "n to m times {n,m}",
        "2 到 4 个 A",
        "2 to 4 A characters",
    ),
    _example(
        "TEXT RE 'A{2,}'",
        "至少 n 次 {n,}",
        "At least n times {n,}",
        "值中出现连续至少两个 A",
        "Matches at least two consecutive A characters in the value",
    ),
    _example(
        r"TEXT RE '\d+'",
        "数字 \\d",
        "Digit \\d",
        "值中出现一个或多个数字",
        "Matches one or more digits in the value",
    ),
    _example(
        r"TEXT RE '\D+'",
        "非数字 \\D",
        "Non-digit \\D",
        "值中出现一个或多个连续非数字",
        "Matches one or more consecutive non-digits in the value",
    ),
    _example(
        r"TEXT RE '\w+'",
        "word 字符 \\w",
        "Word character \\w",
        "未锚定时，值中出现一个或多个字母、数字或下划线",
        "Unanchored: matches one or more letters, digits, or underscores in the value",
    ),
    _example(
        r"TEXT RE '\W+'",
        "非 word 字符 \\W",
        "Non-word \\W",
        "值中出现一个或多个连续非 word 字符",
        "Matches one or more consecutive non-word characters in the value",
    ),
    _example(
        r"TEXT RE '\s+'",
        "空白 \\s",
        "Whitespace \\s",
        "值中出现一个或多个连续空白字符",
        "Matches one or more consecutive whitespace characters in the value",
    ),
    _example(
        r"TEXT RE '\S+'",
        "非空白 \\S",
        "Non-whitespace \\S",
        "值中出现一个或多个连续非空白字符",
        "Matches one or more consecutive non-whitespace characters in the value",
    ),
    _example(
        r"TEXT RE '\bpain\b'",
        "单词边界 \\b",
        "Word boundary \\b",
        "完整单词 pain",
        "The complete word pain",
    ),
    _example(
        r"TEXT RE '\Bpain'",
        "非单词边界 \\B",
        "Non-word boundary \\B",
        "非边界位置的 pain",
        "pain not at a word boundary",
    ),
    _example(
        r"TEXT RE '\.'",
        "普通点号 \\.",
        "Literal dot \\.",
        "普通句点",
        "A literal period",
    ),
    _example(
        r"TEXT RE '\\'",
        "普通反斜杠 \\",
        "Literal backslash \\",
        "反斜杠",
        "A literal backslash",
    ),
    _example(r"TEXT RE '\t'", "Tab \\t", "Tab \\t", "Tab 字符", "A tab character"),
    _example(
        r"TEXT RE '\n'", "换行 \\n", "Newline \\n", "换行字符", "A newline character"
    ),
    _example(
        r"TEXT RE '\r'",
        "回车 \\r",
        "Carriage return \\r",
        "回车字符",
        "A carriage return",
    ),
    _example(
        r"TEXT RE '\x20'",
        "十六进制字符 \\xNN",
        "Hex character \\xNN",
        "十六进制空格",
        "A hexadecimal space",
    ),
)


MODIFIER_EXAMPLES: Final[tuple[RegexHelpExample, ...]] = (
    _example(
        "AETERM RE '(?i)headache'",
        "i：忽略大小写",
        "i: ignore case",
        "匹配不同大小写",
        "Matches case variants",
    ),
    _example(
        "TEXT RE '(?m)^ERROR'",
        "m：多行模式",
        "m: multiline",
        "每行开头的 ERROR",
        "ERROR at the start of a line",
    ),
    _example(
        "TEXT RE '(?s)start.*end'",
        "s：点号匹配换行",
        "s: dot matches newline",
        "start 与 end 之间即使换行也能匹配；负例分别缺少 end 或顺序相反",
        "start and end can be separated by a newline; negatives either lack end or reverse the order",
    ),
    _example(
        "TEXT RE '(?im)^headache'",
        "组合修饰符 i、m",
        "Combined i and m modifiers",
        "多行且忽略大小写",
        "Multiline and case-insensitive",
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
                "Viewer 的 RE / NOT RE 与 SAS PRXMATCH 使用相同的 Regex V1 匹配/不匹配语义。RE：AETERM RE '(?i)headache' → PRXMATCH('/headache/i', AETERM) > 0；NOT RE：AETERM NOT RE '(?i)headache' → PRXMATCH('/headache/i', AETERM) = 0。在 WHERE 框中直接写 RE 或 NOT RE；Copy SAS WHERE 会自动转换为 SAS 语句。Copy 只复制到剪贴板，不会修改 WHERE、Apply 或执行查询。",
                "Viewer RE / NOT RE and SAS PRXMATCH use the same Regex V1 match/no-match semantics. RE: AETERM RE '(?i)headache' → PRXMATCH('/headache/i', AETERM) > 0; NOT RE: AETERM NOT RE '(?i)headache' → PRXMATCH('/headache/i', AETERM) = 0. Write RE or NOT RE directly in the WHERE editor; Copy SAS WHERE automatically converts it to SAS syntax. Copy only writes the clipboard; it never edits WHERE, applies, or executes a query.",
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
                "每一行都是完整 Viewer expression。",
                "Every row is a complete Viewer expression.",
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
                "只列出当前 V1 profile 中经过验证的语法。",
                "Only syntax validated by the current V1 profile is listed.",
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
                "当前只支持 i、m、s。修饰符会 canonicalize；unknown 或 duplicate modifier 会被拒绝。",
                "The current profile supports i, m, and s only. Modifiers are canonicalized; unknown or duplicate modifiers are rejected.",
                MODIFIER_EXAMPLES,
            ),
        ),
    ),
    RegexHelpTab(
        "sas_prxmatch",
        "SAS PRXMATCH",
        "SAS PRXMATCH",
        (
            RegexHelpSection(
                "Viewer 与 SAS",
                "Viewer and SAS",
                "匹配成功时 PRXMATCH 返回第一个匹配位置；未匹配返回 0。RE、NOT RE 和 literal PRXMATCH 使用同一个 V1 compatibility engine。当前帮助主要说明 Boolean match/no-match 语义，不扩大 UTF-8 或非 ASCII position 结论。",
                "PRXMATCH returns the first match position on success and 0 on no match. RE, NOT RE, and literal PRXMATCH use the same V1 compatibility engine. This help focuses on Boolean match/no-match semantics and does not broaden UTF-8 or non-ASCII position claims.",
                (
                    _example(
                        "AETERM RE '(?i)headache'",
                        "匹配成功",
                        "Match",
                        "PRXMATCH('/headache/i', AETERM) > 0",
                        "PRXMATCH('/headache/i', AETERM) > 0",
                    ),
                    _example(
                        "AETERM NOT RE '(?i)headache'",
                        "排除匹配",
                        "Exclude match",
                        "PRXMATCH('/headache/i', AETERM) = 0",
                        "PRXMATCH('/headache/i', AETERM) = 0",
                    ),
                ),
            ),
        ),
    ),
    RegexHelpTab(
        "unsupported",
        "暂不支持",
        "Unsupported",
        (
            RegexHelpSection(
                "V1 whitelist",
                "V1 whitelist",
                "这不是完整 Python Regex。除非属于经过 SAS compatibility validation 的 V1 子集，否则底层库支持的语法也会被 Viewer 拒绝。",
                "This is not a complete Python Regex reference. Syntax supported by the underlying library is still rejected unless it belongs to the SAS-validated V1 subset.",
            ),
            RegexHelpSection(
                "明确拒绝",
                "Explicitly rejected",
                "(?:...)、(?=...)、(?!...)、(?<=...)、(?<!...)、\\1/\\2 backreference、(?P<name>...)、\\p{...}、\\P{...}、\\X、\\G；dynamic PRX pattern、Perl code execution、/g、/e、/c、unsupported local modifiers 和未经验证的 Unicode-specific constructs。",
                "(?:...), (?=...), (?!...), (?<=...), (?<!...), \\1/\\2 backreferences, (?P<name>...), \\p{...}, \\P{...}, \\X, \\G; dynamic PRX patterns, Perl code execution, /g, /e, /c, unsupported local modifiers, and unverified Unicode-specific constructs.",
            ),
        ),
    ),
    RegexHelpTab(
        "tips",
        "使用技巧",
        "Tips",
        (
            RegexHelpSection(
                "实用提示",
                "Practical tips",
                ". 代表任意字符；真正的点号使用 \\.。^ 和 $ 表示开头和结尾；完整值可用 ^ABC$。推荐使用 ^(ALT|AST)$，避免 ^ALT|AST$ 的优先级歧义。完整单词使用 \\bpain\\b，忽略大小写使用 (?i)。不要无意义堆叠 .*；单次 match 有时间保护，整个 Regex query 还有 deadline/cancellation，复杂表达式可能被终止。",
                ". means any character; use \\. for a literal period. ^ and $ anchor the beginning and end; use ^ABC$ for an exact value. Prefer ^(ALT|AST)$ over the ambiguous ^ALT|AST$. Use \\bpain\\b for a complete word and (?i) for case-insensitivity. Keep .* purposeful; matches are bounded and the whole Regex query has a deadline/cancellation boundary, so unnecessary complexity may be terminated.",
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
