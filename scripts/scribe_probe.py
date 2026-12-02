# -*- coding: utf-8 -*-
r"""同詞異寫當指紋：量「同一個詞的不同寫法」在層與層之間怎麼分裂。

為什麼需要
----------
`style_control.py` 的 `EQ` 把 氣/气/炁、無/无、真/眞 **合併**——算密度時必須合併，
否則會得到假零。**這支腳本是同一張表的反向用法：不合併，去量那個分裂。**

它之所以有用，是因為**說話人由結構固定**：
同一個人的同一句話，寫成「工夫」還是「功夫」、「氣」還是「炁」，
差異不可能來自他的思想，只能來自**記錄、抄寫、刊刻或錄入**。
所以這是本庫少數**不需要自筆對照組**就能用的工具。

2026-11-25《傳習錄》那份（`傳習錄-自筆與筆錄.md`）在結尾點名要做這件事：
「找一個同詞異寫當記錄者指紋（工夫／功夫、炁／氣、无／無）」。
2026-12-02 做了，而結果見 `同詞異寫-記錄者與傳抄.md`。

⚠️⚠️ 三種用途不要混在一起
---------------------------
同一張變體表有三種完全不同的讀法，**下結論前必須先說是哪一種**：

1. **記錄者／傳抄指紋**（`工夫/功夫`）——分裂若與**記錄者區塊邊界**對齊，
   而不與內容對齊，那是記錄或傳抄的痕跡。
2. **版本損壞偵測**（`於/于`、`後/后`）——某層「於」0 而「于」一片，
   多半是簡→繁回轉的受損文本（2026-12-02 用這組在《周易正義》
   抓到兩個隨卦頁裡受損的那一個）。**這組不要當指紋用。**
3. **斷代／法脈**（`炁/氣`）——本庫已建立的鏈：
   全真一・二代自筆 0.6% → 陳虛白（元）100% → 伍柳（明清）80% → 黃元吉（清）0%。
   **所以 `炁/氣` 的分裂先該讀成年代，不是記錄者。**

⚠️⚠️⚠️ 內建的警告：一組變體若在**同一個作者自己的兩本書之間**就裂開，
那組對那個作者是**版本雜訊**，不能當指紋。實例（2026-12-02 實測）：
馬鈺《洞玄金玉集》鍊 128／煉 0，而《漸悟集》鍊 0／煉 36——
同一個人、同為自筆、完全相反。**所以判準是：
兩個獨立的自筆層要先彼此一致，那個分裂才可能有意義。**

用法
----
    python scripts/scribe_probe.py              # 全庫掃一遍，列出有變異的組
    python scripts/scribe_probe.py 炁 氣        # 只看一組，逐層列出
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import corpus_loader as cl  # noqa: E402
from style_control import fisher  # noqa: E402

#: 候選變體組。每組是「同一個詞的兩種寫法」。
#: ⚠️ 加新組之前先問：這兩個寫法真的指同一件事嗎？
#:    「竅／穴」不是同詞異寫（竅是部位、穴是針灸穴位），已從早期草表移除。
PAIRS = [
    ("工夫", "功夫"),   # 用途1：《傳習錄》已驗證的記錄者指紋
    ("炁", "氣"),       # 用途3：斷代／法脈（本庫已有鏈）
    ("无", "無"),
    ("眞", "真"),
    ("鍊", "煉"),       # ⚠️ 馬鈺自己兩本就裂開 → 對他是版本雜訊
    ("裏", "裡"),
    ("虗", "虛"),
    ("迴", "回"),
    ("徧", "遍"),
    ("祇", "只"),
    ("甚麼", "什麼"),
    ("著", "着"),
    ("刦", "劫"),
    ("隂", "陰"),
    ("於", "于"),       # ⚠️ 用途2：版本損壞偵測，不是指紋
    ("後", "后"),       # ⚠️ 用途2：同上
]

#: 用途2 的組（不得當指紋報）
DAMAGE_ONLY = {("於", "于"), ("後", "后")}

#: ⭐ 已知答案對照（候選名單規矩 51：先用答案已知的題目驗儀器）。
#: 這組數字來自 2026-11-25 的《傳習錄》分析，與本腳本完全獨立算出。
CONTROL = ("wang-yangming-shu", "工夫", 29, "功夫", 3)


def layers():
    """回傳 [(檔名, id, attribution, 層漢字, 已剝好的正文)]。

    ⚠️ 用載入器自己的 `_spans`，不要自己寫解析器
    （候選名單規矩 54：量東西一律用載入器的尺）。
    """
    out = []
    for p in cl._walk():
        try:
            sp = cl._spans(p)
        except SystemExit:
            continue
        for (aid, exp, kq, raw, unit, att, der) in sp:
            if unit != 'han' or der:
                continue
            out.append((os.path.basename(p), aid, att, exp, raw))
    return out


def check_instrument(L):
    """儀器對照。不通過就 SystemExit——不要讓它印出任何數字。"""
    aid, wa, na, wb, nb = CONTROL
    hit = [(r[4].count(wa), r[4].count(wb)) for r in L if r[1] == aid]
    if not hit:
        raise SystemExit("儀器對照失敗：找不到層 %s" % aid)
    a, b = hit[0]
    if (a, b) != (na, nb):
        raise SystemExit(
            "儀器對照失敗：%s 應為 %s=%d %s=%d，實得 %d/%d。"
            "不要相信本腳本的任何輸出。" % (aid, wa, na, wb, nb, a, b))
    print("【儀器對照】%s %s=%d %s=%d ✅ 與 2026-11-25 獨立算出的值相同"
          % (aid, wa, a, wb, b))


def survey(L):
    """哪些組在本庫真的有變異（兩邊都出現過才可能當指紋）。"""
    print()
    print("%-12s %8s %8s  %s" % ("組", "A", "B", "判讀"))
    for x, y in PAIRS:
        a = sum(r[4].count(x) for r in L)
        b = sum(r[4].count(y) for r in L)
        if min(a, b) == 0:
            tag = "— 無變異"
        elif (x, y) in DAMAGE_ONLY:
            tag = "⚠️ 僅作版本損壞偵測"
        elif a >= 10 and b >= 10:
            tag = "✅ 可用"
        else:
            tag = "△ 量太少"
        print("%-12s %8d %8d  %s" % (x + "/" + y, a, b, tag))


def detail(L, x, y):
    """逐層列出一組變體，並對同一個 id 的不同檔做成對檢定。"""
    print()
    print("== %s / %s 逐層 ==" % (x, y))
    rows = []
    for f, aid, att, exp, raw in L:
        a, b = raw.count(x), raw.count(y)
        if a + b:
            rows.append((a, b, aid, att, exp, f))
    rows.sort(key=lambda r: -(r[0] / float(r[0] + r[1])))
    print("%6s %6s %7s  %-24s %-15s %8s  %s"
          % (x, y, x + "占比", "id", "attribution", "層漢字", "檔"))
    for a, b, aid, att, exp, f in rows:
        print("%6d %6d %6.0f%%  %-24s %-15s %8d  %s"
              % (a, b, 100.0 * a / (a + b), aid, att, exp, f[:40]))

    #: ⭐ 同一個 id 散在多個檔時，檔與檔之間的分裂最值得看——
    #:    那是「同一個人、不同來源」。
    byid = {}
    for a, b, aid, att, exp, f in rows:
        byid.setdefault(aid, []).append((a, b, f, att, exp))
    print()
    print("== 同一個 id 跨檔的分裂（成對 Fisher）==")
    any_hit = False
    for aid, items in sorted(byid.items()):
        if len(items) < 2:
            continue
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a1, b1, f1, t1, e1 = items[i]
                a2, b2, f2, t2, e2 = items[j]
                p = fisher(a1, b1, a2, b2)
                flag = "⚠️ 分裂" if p < 0.01 else ("△" if p < 0.05 else "一致")
                print("  %-20s %s(%d:%d,%s) vs %s(%d:%d,%s)  p=%.3g  %s"
                      % (aid, f1[:14], a1, b1, t1, f2[:14], a2, b2, t2, p, flag))
                any_hit = True
    if not any_hit:
        print("  （沒有跨檔的 id）")


def main():
    L = layers()
    check_instrument(L)
    if len(sys.argv) >= 3:
        detail(L, sys.argv[1], sys.argv[2])
    else:
        survey(L)
        print()
        print("要逐層看某一組：python scripts/scribe_probe.py 炁 氣")


if __name__ == "__main__":
    main()
