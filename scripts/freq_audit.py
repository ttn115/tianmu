# -*- coding: utf-8 -*-
r"""字頻宣稱的守衛：把「某字 N 次」拿去數一遍。

為什麼需要（而這是 `claim_audit.py` 結構上抓不到的那一類）
--------------------------------------------------------
`claim_audit.py` 只做一件事：**找出「某個檔提到某個層，而旁邊的數字不是那個層的
登錄值」**。所以它看得見「層有幾個漢字」，看不見**層裡某個字出現幾次**。

2026-12-02 拿新的可用性檢定（候選名單規矩 56）把全庫的用字宣稱過了一遍，
**四筆數字對不上，而四筆 `claim_audit.py` 全都抓不到**：

| 檔 | 原寫 | 實測 | 差 |
|---|--:|--:|---|
| `wang-chongyang` | 氣 **154** 次 | 155 | 1 |
| `qiu-chuji` | 丘 **8** 次 | **3** | 5，而 8 在任何計法下都重現不出來 |
| `qiu-chuji` | 無 **234** 次 | 237 | 3 |
| `liu-huayang` | 炁 **599** 個 | **683** | 84，**而它與同一檔自己的密度表矛盾**（106.1/萬 × 63,857 ＝ 677.5） |

⭐⭐ 第四筆最值得記：**那個檔裡的兩個數字互相矛盾，而兩個都是我寫的。**
→ 本庫既有規矩「同一個量有兩個測法就一定要讓它們對上」，
**而字頻宣稱一直沒有第二個測法可以對。這支腳本就是那第二個測法。**

判準（刻意保守，寧可漏報不要誤報）
----------------------------------
只認**明確引號**的宣稱形式，因為那是本庫寫字頻時的習慣：

- `「X」N 次`／`「X」N 處`／`「X」N 個`
- `X／Y（N／M）` 這種異體字對的寫法

然後分三級：

- ✅ **本角色自己引的語料層**裡恰好 N 次 → 過。
  （「自己引的」＝ SKILL.md 裡用反引號寫出、而能在 `tianmu/` 解析到的語料檔。）
- ◐ 自己的層不符，**但全庫某一層恰好 N 次** → 很可能是在引別人的數字
  （例：`liu-chuxuan` 寫「譚處端 51」）。**只提示，不報錯。**
- ❌ **全庫沒有任何一層是 N 次** → 報錯，那個數字無處可來。

⚠️ 它抓不到的：N 剛好與另一個層吻合的錯（上表第一筆「氣 154」就屬於這類——
全庫若有別的層恰好 154 次就會被降級成 ◐）。**所以它是網不是證明。**

用法
----
    python scripts/freq_audit.py              # 掃 nuwa-skill/examples 全部 SKILL.md
    python scripts/freq_audit.py mayu         # 只掃名字含 mayu 的角色
"""
import glob
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
TIANMU = os.path.dirname(HERE)
NUWA = os.path.dirname(TIANMU)
sys.path.insert(0, HERE)
import corpus_loader as cl  # noqa: E402

#: 1–4 個漢字，後接數字與量詞。`(?<!\d)` 擋掉「第 12 次」那種。
CLAIM = re.compile(
    r'[「『]([一-鿿]{1,4})[」』]\s*(?:共|計|全書|全檔|全層)?\s*'
    r'(?<!\d)(\d{1,5})\s*(?:次|處|個)')
#: 異體字對：「炁／氣（2／73）」或「炁/氣 2:73」
PAIR = re.compile(
    r'[「『]?([一-鿿]{1,3})[」』]?\s*[／/]\s*[「『]?([一-鿿]{1,3})[」』]?'
    r'\s*[（(]\s*(\d{1,5})\s*[／/]\s*(\d{1,5})\s*[）)]')

#: 已標成歷史紀錄的行不報（本庫刻意保留的更正痕跡）。
HIST = re.compile(r'更正|作廢|原寫|原記|已撤回|舊版|先前|原本|原列|誤|錯了')

#: ⚠️⚠️ 範圍在登錄層之外或只是層的一部分 —— 本腳本**原理上**驗不了，降級不報錯。
#:    2026-12-02 首跑剩下的 5 筆 ❌ 全部是這一類，而它們都不是錯：
#:    「王弼本附錄〈音義〉提到『河上』59 處」（〈音義〉不是登錄層）、
#:    「履歷中『佛曲』32 次」（他的履歷，不是語料）、
#:    「他在火候經裡引『張紫陽』3 次」（火候經是層的一部分）。
#:    ⭐ 留著五個永久假警報的守衛會被忽略，所以這一級必須有。
SCOPED = re.compile(r'附錄|音義|履歷|年譜|全集|外部|序跋|〈[^〉]{2,20}〉|[上中下卷]卷|第[一二三四五六七八九十]+[卷篇章]')


def all_layers():
    """{(檔名, id): 正文}，用載入器自己的 span 邏輯。"""
    out = {}
    for p in cl._walk():
        try:
            sp = cl._spans(p)
        except SystemExit:
            continue
        for (aid, exp, kq, raw, unit, att, der) in sp:
            if unit != 'han':
                continue
            out[(os.path.basename(p), aid)] = raw
    return out


def cited_corpus(skill_path, content):
    """SKILL.md 用反引號寫出、而能在 tianmu/ 解析到的語料檔名。"""
    names = set()
    for tok in re.findall(r'`([^`\n]{2,160}?)`', content):
        t = re.sub(r':\d+(?:-\d+)?$', '', tok.strip())
        if not t or t.startswith('http'):
            continue
        base = os.path.basename(t)
        if not base.endswith('.md'):
            continue
        for pat in (base, os.path.join('*', base)):
            for hit in glob.glob(os.path.join(TIANMU, pat)):
                names.add(os.path.basename(hit))
    return names


def _attainable(counts, n):
    """n 是不是這些層的任一個、或任一子集的和？

    ⚠️⚠️ 第一版只接受「單層相符」或「全部層總和」，於是把
    `mayu` 的「氣 196 次」報成錯——而 196 ＝ 145＋51，
    **是他兩個自筆層的和**（第三層是門人筆錄的 10，本來就不該加進去）。
    ⭐ 角色檔裡「他自己寫了 N 次」這種宣稱**本來就常常是某幾層的和**，
    所以子集和必須算對。層數少（全庫最多個位數），窮舉得起。
    """
    if n in counts:
        return True
    reach = {0}
    for c in counts[:16]:
        reach |= {r + c for r in reach}
        if n in reach:
            return True
    return n in reach


def main():
    want = sys.argv[1] if len(sys.argv) > 1 else None
    LAY = all_layers()
    files = sorted(glob.glob(os.path.join(NUWA, 'nuwa-skill', 'examples',
                                          '*', 'SKILL.md')))
    bad = soft = scoped = checked = 0
    for sp in files:
        role = os.path.basename(os.path.dirname(sp))
        if want and want not in role:
            continue
        content = io.open(sp, encoding='utf-8', errors='replace').read()
        own_files = cited_corpus(sp, content)
        if not own_files:
            continue
        own = {k: v for k, v in LAY.items() if k[0] in own_files}
        if not own:
            continue

        hits = []
        for ln, line in enumerate(content.split('\n'), 1):
            if HIST.search(line):
                continue
            #: ⚠️ 行文也要存進來。第一版只存 (行號, 字, 數)，於是下面
            #:    `SCOPED.search(line)` 檢查的是**迴圈結束後殘留的最後一行**，
            #:    範圍降級因此一次都沒生效（跑出來「0 筆範圍在層外」才看出來）。
            for m in CLAIM.finditer(line):
                hits.append((ln, m.group(1), int(m.group(2)), line))
            for m in PAIR.finditer(line):
                hits.append((ln, m.group(1), int(m.group(3)), line))
                hits.append((ln, m.group(2), int(m.group(4)), line))

        msgs = []
        for ln, w, n, line in hits:
            checked += 1
            counts = [t.count(w) for t in own.values()]
            if _attainable(counts, n):
                continue
            where = [k for k, t in LAY.items() if t.count(w) == n]
            mine = sorted({t.count(w) for t in own.values()})
            if not where and SCOPED.search(line):
                scoped += 1
                msgs.append('  ⚠️ 第 %d 行「%s」%d 次：**範圍在登錄層之外或只是層的一部分**'
                            '，本腳本驗不了（本角色的層是 %s）' % (ln, w, n, mine))
                continue
            if where:
                soft += 1
                msgs.append('  ◐ 第 %d 行「%s」%d 次：本角色的層是 %s，'
                            '而 %s 恰好是 %d —— 可能在引別人的數字'
                            % (ln, w, n, mine, where[0][1], n))
            else:
                bad += 1
                msgs.append('  ❌ 第 %d 行「%s」%d 次：**全庫沒有任何層是這個數**'
                            '（本角色的層是 %s）' % (ln, w, n, mine))
        if msgs:
            print('== %s' % role)
            for m in msgs:
                print(m)
            print()

    print('檢查了 %d 筆字頻宣稱：❌ %d 筆無處可來、◐ %d 筆可能是引用別人的、'
          '⚠️ %d 筆範圍在層外（驗不了）。' % (checked, bad, soft, scoped))
    if bad:
        print('⚠️ ❌ 那些要逐筆看——本庫 2026-12-02 抓到的四筆都是這一類。')


if __name__ == '__main__':
    main()
