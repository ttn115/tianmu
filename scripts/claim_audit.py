# -*- coding: utf-8 -*-
r"""把文件裡「N 漢字」那類宣稱，拿去跟載入器的登錄值對帳。

為什麼需要
----------
2026-11-25 到 11-30 連抓到**三筆「自己記帳錯」**，而三筆都不是語料的問題：

1. `mayu` 「差 1,174 未解」——其實是 355−1441−88，詩題行與斜體注記
   被載入器刻意排除，而 2026-11-03 的手工計數把詩題算進了正文。
2. `zhuangzi` 「差 23 未解」——其實是本庫自己兩份筆記寫了不同數字
   （一處 65,954、一處 65,931），而「差 23」這句本身就算錯了（實際 −368）。
3. `老子河上公章句-河上公.md` 注意事項第 4 條寫「王弼本 **5,763** 字，
   差 477 字、**9%**」——王弼檔自己早把 5,763 改成 5,297，
   **而這條交叉引用從未跟著改**。實測兩本差 234 字 = 4.42%。

⭐ **三筆的共同點：靠人讀是看不出來的。**
一個檔改了數字，另一個檔裡引用它的那句話不會自己跟著改；
而「未解差額」只要掛著 ⚠️ 就會一直掛著。

所以這支腳本做一件很窄的事：
**找出「某個檔提到某個層，而旁邊的數字不是那個層的登錄值」。**

判準
----
- 數字必須與 id 在**同一行**。
  ⚠️ 第一版用了「鄰近兩行」，結果 232 筆裡絕大多數是**相鄰的兩個標記行
  互相比對**（`id=A expect=NA` 的下一行是 `id=B expect=NB`，於是
  NA 被拿去跟 B 的登錄值比）。那是噪音，不是發現。
- 一行若本身是 `id=X ... expect=N` 的標記，**只檢查這一組配對**
  （而那本來就由載入器自檢，所以等於跳過）。
- 只看與登錄值**相近**（差距在 ±8% 內）的數字——那才可能是在講同一件事；
  差得遠的是別的東西（條數、頁數、年份），不報。
- 已經明文標成「更正」「作廢」「原寫」「舊」的行**不報**
  （那是刻意留下的歷史紀錄）。

用法
----
    python scripts/claim_audit.py            # 掃 tianmu 與 nuwa-skill
    python scripts/claim_audit.py --all      # 連相近度篩選也關掉（噪音多）
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
TIANMU = os.path.dirname(HERE)
NUWA = os.path.dirname(TIANMU)
sys.path.insert(0, HERE)
from corpus_loader import NOTE, REGISTERED  # noqa: E402

#: ⭐ 載入器的 `NOTE` 本來就是「合法的另一種計法」的登記簿——
#:    `sun-buer` 的 756（不含詩題行）、`qiu-chuji` 的 24,344（不含篇名）
#:    都寫在那裡。那些數字出現在文件裡**不是錯**，所以不報。
ALT = {}
for _aid, _txt in NOTE.items():
    ALT[_aid] = {int(x.replace(',', ''))
                 for x in re.findall(r'\d[\d,]{2,}', _txt)}

#: 這些詞出現在同一行時不報——那是刻意保留的歷史紀錄
EXCUSE = re.compile(r'更正|作廢|原寫|原本寫|舊|此前記|曾記|修正後|誤|已解|'
                    r'不是|錯的|過時|撤回|已修|改為|→|原記')
MARKER = re.compile(r'NUWA-CORPUS')
NUM = re.compile(r'(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d{3,7})(?![\d.,])')
TOL = 0.08


def files():
    for root, dirs, names in os.walk(TIANMU):
        if any(x in root for x in (".git", "sentinel", "__pycache__")):
            continue
        for n in names:
            if n.endswith(".md"):
                yield os.path.join(root, n)
    ex = os.path.join(NUWA, "nuwa-skill", "examples")
    if os.path.isdir(ex):
        for root, dirs, names in os.walk(ex):
            for n in names:
                if n.endswith(".md"):
                    yield os.path.join(root, n)
    for n in ("專案總覽.md", "ROSTER.md", "候選名單.md", "修行角色對口度.md"):
        p = os.path.join(NUWA, "nuwa-skill", n)
        if os.path.isfile(p):
            yield p


def main():
    loose = "--all" in sys.argv
    hits = []
    #: 預先編好每個 id 的邊界正規式——250 個 id × 數萬行，
    #: 每行重新編譯會慢到跑不完（第一版就是這樣）。
    IDPAT = [(aid, want, re.compile(r'(?<![\w-])' + re.escape(aid) + r'(?![\w-])'))
             for aid, want in REGISTERED.items()]
    for path in files():
        try:
            lines = io.open(path, encoding="utf-8").read().split("\n")
        except OSError:
            continue
        for i, line in enumerate(lines):
            if EXCUSE.search(line):
                continue
            #: 標記行自己就是一組配對，而載入器已經驗過它——跳過
            if MARKER.search(line):
                continue
            nums = [int(x.replace(",", "")) for x in NUM.findall(line)]
            if not nums:
                continue        #: 這一行沒有數字，直接跳過（擋掉絕大多數行）
            for aid, want, pat in IDPAT:
                #: ⚠️ 必須同一行，不能用鄰近行（見 docstring 的判準）
                #: ⚠️ 要邊界比對：`gaozi` 是 `gaozi-mz` 的子字串，
                #:    不加邊界會把後者那一行的數字判給前者。
                if not pat.search(line):
                    continue
                #: ⚠️ 同一行若已經出現了這個層自己的登錄值，就不報——
                #:    那是一行裡並列多個層的情形（各自的數字都對）。
                if want in nums:
                    continue
                #: NOTE 裡已說明的另一種計法，不報
                if any(g in ALT.get(aid, ()) for g in nums):
                    continue
                for got in nums:
                    if not loose and abs(got - want) > TOL * want:
                        continue
                    hits.append((os.path.relpath(path, NUWA), i + 1, aid,
                                 want, got, line.strip()[:110]))
    if not hits:
        print("✅ 沒有發現與登錄值不符的宣稱"
              "（容差 ±%d%%，已排除標了「更正／作廢／原寫」的行）" % int(TOL * 100))
        return 0
    print("⚠️ 發現 %d 處「提到某層、而旁邊的數字不是登錄值」：\n" % len(hits))
    for rel, ln, aid, want, got, txt in hits:
        print("%s:%d" % (rel, ln))
        print("    層 %s 登錄 %s，而此處寫 %s（差 %+d）"
              % (aid, "{:,}".format(want), "{:,}".format(got), got - want))
        print("    %s" % txt)
    print("\n⚠️ 這些不一定是錯——有的是條數、頁數或另一個傳本的數字。"
          "**但每一處都要人去看一眼。**")
    return 0


if __name__ == "__main__":
    sys.exit(main())
