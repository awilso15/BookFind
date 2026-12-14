"""Portable string-only Pattern/TextBlob sentiment scorer.
Adapted from TextBlob _text.py (Pattern, BSD; University of Antwerp, 2010).
Lexicon: Tom De Smedt and Walter Daelemans, PDDL. See model_assets/NOTICES.txt.
"""
import re, json
from pathlib import Path
from functools import lru_cache
PUNCTUATION = '.,;:!?()[]{}`\'\'"@#$^&*+-|=~_'
ABBREVIATIONS = {'w/', 'pl.', 'ref.', 'Med.', 'orig.', 'p.m.', 'fig.', 'n.', 'm.', 'ed.', 'etc.', 'esp.', 'l.', 'Mr.', 'e.g.', 'n.q.', 'c.', 'id.', 'f.', 'ex.', 'adj.', 'v.', 'al.', 'vs.', 'comp.', 'a.', 'Mil.', 'int.', 'gen.', 'def.', 'pres.', 'a.m.', 'pred.', 'i.e.', 'cf.', 'adv.', 'conf.'}
replacements = {"'d": " 'd", "'m": " 'm", "'s": " 's", "'ll": " 'll", "'re": " 're", "'ve": " 've", "n't": " n't"}
EOS = 'END-OF-SENTENCE'
IRONY = 'irony'
MOOD = 'mood'
EMOTICONS = {('love', 1.0): {'♥', '<3'}, ('grin', 1.0): {'8-D', '=-D', 'X-D', ':D', ':-D', '>:D', 'x-D', '=D', 'xD', 'XD'}, ('taunt', 0.75): {':p', ':-P', ':b', '>:P', ':-p', ':P', ':o)', ':-b', ':^)', ':c)'}, ('smile', 0.5): {':]', ':>', '=)', '8-)', '=]', '>:)', ':)', ':3', '8)', ':}', ':-)'}, ('wink', 0.25): {';-)', '*-)', '*)', '>;]', ';]', ';-]', ';)', ';^)', ';D'}, ('gasp', 0.05): {':-O', ':-o', '>:o', '°O°', ':o', '°o°', 'o_O', ':O', 'o.O'}, ('worry', -0.25): {':-s', ':s', '>.>', ':S', ':-/', '>:/', '>:\\', ':/', ':-.', ':-S', ':\\'}, ('frown', -0.75): {'=(', ':[', ':{', ':-<', ':(', ':-[', '=/', ':-(', ':c', ':-c', '>:['}, ('cry', -1.0): {":'''(", ";'(", ":'("}}
TOKEN = re.compile('(\\S+)\\s', 32)
RE_ABBR1 = re.compile('^[A-Za-z]\\.$', 32)
RE_ABBR2 = re.compile('^([A-Za-z]\\.)+$', 32)
RE_ABBR3 = re.compile('^[A-Z][b|c|d|f|g|h|j|k|l|m|n|p|q|r|s|t|v|w|x|z]+.$', 32)
RE_SARCASM = re.compile('\\( ?\\! ?\\)', 32)
RE_EMOTICONS = re.compile("(♥|< ?3|8 ?\\- ?D|= ?\\- ?D|X ?\\- ?D|: ?D|: ?\\- ?D|> ?: ?D|x ?\\- ?D|= ?D|x ?D|X ?D|: ?p|: ?\\- ?P|: ?b|> ?: ?P|: ?\\- ?p|: ?P|: ?o ?\\)|: ?\\- ?b|: ?\\^ ?\\)|: ?c ?\\)|: ?\\]|: ?>|= ?\\)|8 ?\\- ?\\)|= ?\\]|> ?: ?\\)|: ?\\)|: ?3|8 ?\\)|: ?\\}|: ?\\- ?\\)|; ?\\- ?\\)|\\* ?\\- ?\\)|\\* ?\\)|> ?; ?\\]|; ?\\]|; ?\\- ?\\]|; ?\\)|; ?\\^ ?\\)|; ?D|: ?\\- ?O|: ?\\- ?o|> ?: ?o|° ?O ?°|: ?o|° ?o ?°|o ?_ ?O|: ?O|o ?\\. ?O|: ?\\- ?s|: ?s|> ?\\. ?>|: ?S|: ?\\- ?/|> ?: ?/|> ?: ?\\\\|: ?/|: ?\\- ?\\.|: ?\\- ?S|: ?\\\\|= ?\\(|: ?\\[|: ?\\{|: ?\\- ?<|: ?\\(|: ?\\- ?\\[|= ?/|: ?\\- ?\\(|: ?c|: ?\\- ?c|> ?: ?\\[|: ?' ?' ?' ?\\(|; ?' ?\\(|: ?' ?\\()($|\\s)", 32)

def find_tokens(
    string,
    punctuation=PUNCTUATION,
    abbreviations=ABBREVIATIONS,
    replace=replacements,
    linebreak=r"\n{2,}",
):
    """Returns a list of sentences. Each sentence is a space-separated string of tokens (words).
    Handles common cases of abbreviations (e.g., etc., ...).
    Punctuation marks are split from other words. Periods (or ?!) mark the end of a sentence.
    Headings without an ending period are inferred by line breaks.
    """
    # Handle periods separately.
    punctuation = tuple(punctuation.replace(".", ""))
    # Handle replacements (contractions).
    for a, b in list(replace.items()):
        string = re.sub(a, b, string)
    # Handle Unicode quotes.
    if isinstance(string, str):
        string = (
            str(string)
            .replace("“", " “ ")
            .replace("”", " ” ")
            .replace("‘", " ‘ ")
            .replace("’", " ’ ")
            .replace("'", " ' ")
            .replace('"', ' " ')
        )
    # Collapse whitespace.
    string = re.sub("\r\n", "\n", string)
    string = re.sub(linebreak, " %s " % EOS, string)
    string = re.sub(r"\s+", " ", string)
    tokens = []
    for t in TOKEN.findall(string + " "):
        if len(t) > 0:
            tail = []
            while t.startswith(punctuation) and t not in replace:
                # Split leading punctuation.
                if t.startswith(punctuation):
                    tokens.append(t[0])
                    t = t[1:]
            while t.endswith(punctuation + (".",)) and t not in replace:
                # Split trailing punctuation.
                if t.endswith(punctuation):
                    tail.append(t[-1])
                    t = t[:-1]
                # Split ellipsis (...) before splitting period.
                if t.endswith("..."):
                    tail.append("...")
                    t = t[:-3].rstrip(".")
                # Split period (if not an abbreviation).
                if t.endswith("."):
                    if (
                        t in abbreviations
                        or RE_ABBR1.match(t) is not None
                        or RE_ABBR2.match(t) is not None
                        or RE_ABBR3.match(t) is not None
                    ):
                        break
                    else:
                        tail.append(t[-1])
                        t = t[:-1]
            if t != "":
                tokens.append(t)
            tokens.extend(reversed(tail))
    sentences, i, j = [[]], 0, 0
    while j < len(tokens):
        if tokens[j] in ("...", ".", "!", "?", EOS):
            # Handle citations, trailing parenthesis, repeated punctuation (!?).
            while j < len(tokens) and tokens[j] in (
                "'",
                '"',
                "”",
                "’",
                "...",
                ".",
                "!",
                "?",
                ")",
                EOS,
            ):
                if tokens[j] in ("'", '"') and sentences[-1].count(tokens[j]) % 2 == 0:
                    break  # Balanced quotes.
                j += 1
            sentences[-1].extend(t for t in tokens[i:j] if t != EOS)
            sentences.append([])
            i = j
        j += 1
    sentences[-1].extend(tokens[i:j])
    sentences = (" ".join(s) for s in sentences if len(s) > 0)
    sentences = (RE_SARCASM.sub("(!)", s) for s in sentences)
    sentences = [
        RE_EMOTICONS.sub(lambda m: m.group(1).replace(" ", "") + m.group(2), s)
        for s in sentences
    ]
    return sentences

class Sentiment(dict):
    negations = ("no", "not", "n't", "never")
    modifiers = ("RB",)
    modifier = staticmethod(lambda w: w.endswith("ly"))
    def __init__(self):
        with (Path(__file__).parent / "model_assets" / "textblob_lexicon.json").open(encoding="utf8") as f:
            data = json.load(f)
        super().__init__((w, {None: vals[0], **({"RB": vals[0]} if vals[1] else {})}) for w, vals in data["lexicon"].items())
        self.labeler = data["labels"]
    def assessments(self, words=None, negation=True):
        """Returns a list of (chunk, polarity, subjectivity, label)-tuples for the given list of words:
        where chunk is a list of successive words: a known word optionally
        preceded by a modifier ("very good") or a negation ("not good").
        """
        if words is None:
            words = []
        a = []
        m = None  # Preceding modifier (i.e., adverb or adjective).
        n = None  # Preceding negation (e.g., "not beautiful").
        for w, pos in words:
            # Only assess known words, preferably by part-of-speech tag.
            # Including unknown words (polarity 0.0 and subjectivity 0.0) lowers the average.
            if w is None:
                continue
            if w in self and pos in self[w]:
                p, s, i = self[w][pos]
                # Known word not preceded by a modifier ("good").
                if m is None:
                    a.append(dict(w=[w], p=p, s=s, i=i, n=1, x=self.labeler.get(w)))
                # Known word preceded by a modifier ("really good").
                if m is not None:
                    a[-1]["w"].append(w)
                    a[-1]["p"] = max(-1.0, min(p * a[-1]["i"], +1.0))
                    a[-1]["s"] = max(-1.0, min(s * a[-1]["i"], +1.0))
                    a[-1]["i"] = i
                    a[-1]["x"] = self.labeler.get(w)
                # Known word preceded by a negation ("not really good").
                if n is not None:
                    a[-1]["w"].insert(0, n)
                    a[-1]["i"] = 1.0 / a[-1]["i"]
                    a[-1]["n"] = -1
                # Known word may be a negation.
                # Known word may be modifying the next word (i.e., it is a known adverb).
                m = None
                n = None
                if (
                    pos
                    and pos in self.modifiers
                    or any(map(self[w].__contains__, self.modifiers))
                ):
                    m = (w, pos)
                if negation and w in self.negations:
                    n = w
            else:
                # Unknown word may be a negation ("not good").
                if negation and w in self.negations:
                    n = w
                # Unknown word. Retain negation across small words ("not a good").
                elif n and len(w.strip("'")) > 1:
                    n = None
                # Unknown word may be a negation preceded by a modifier ("really not good").
                if (
                    n is not None
                    and m is not None
                    and (pos in self.modifiers or self.modifier(m[0]))
                ):
                    a[-1]["w"].append(n)
                    a[-1]["n"] = -1
                    n = None
                # Unknown word. Retain modifier across small words ("really is a good").
                elif m and len(w) > 2:
                    m = None
                # Exclamation marks boost previous word.
                if w == "!" and len(a) > 0:
                    a[-1]["w"].append("!")
                    a[-1]["p"] = max(-1.0, min(a[-1]["p"] * 1.25, +1.0))
                # Exclamation marks in parentheses indicate sarcasm.
                if w == "(!)":
                    a.append(dict(w=[w], p=0.0, s=1.0, i=1.0, n=1, x=IRONY))
                # EMOTICONS: {("grin", +1.0): set((":-D", ":D"))}
                if (
                    w.isalpha() is False and len(w) <= 5 and w not in PUNCTUATION
                ):  # speedup
                    for (_type, p), e in EMOTICONS.items():
                        if w in map(lambda e: e.lower(), e):
                            a.append(dict(w=[w], p=p, s=1.0, i=1.0, n=1, x=MOOD))
                            break
        for i in range(len(a)):
            w = a[i]["w"]
            p = a[i]["p"]
            s = a[i]["s"]
            n = a[i]["n"]
            x = a[i]["x"]
            # "not good" = slightly bad, "not bad" = slightly good.
            a[i] = (w, p * -0.5 if n < 0 else p, s, x)
        return a

    def polarity(self, text):
        a = self.assessments(((w.lower(), None) for w in " ".join(find_tokens(text)).split()))
        total = 0.0
        for x in a:
            total += x[1]
        return total / float(len(a) or 1)

@lru_cache(maxsize=1)
def analyzer():
    return Sentiment()
