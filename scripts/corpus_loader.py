# -*- coding: utf-8 -*-
"""tianmu 共用語料載入器 —— 只讀被標記為正文的那一段，並自我對帳。

為什麼需要這個檔
----------------
本 repo 的語料 .md 同時裝著三種文字：
  (a) 本庫自己的研究評註，以及寫在檔首的 `>` 來源註記；
  (b) 本庫加的 `###` 分節標題；
  (c) 真正的原典正文。
在這個檔出現之前，每次做詞頻都要重新用手找邊界，而**手找錯過兩次**：
  2026-11-04 「女功 33 次」是在本庫自己的註解上數的（原典只有 4 次）；
  2026-11-17 載入器把本庫寫在檔首的 `>` 註記算進了四份語料的分母
            （譚處端 +116／劉處玄 +99／王處一 +58／郝大通 +122 漢字）。

所以正文邊界現在寫在語料檔裡，machine-readable，而且**標記自帶預期字數**：

    <!-- NUWA-CORPUS BEGIN id=tan-chuduan layer=L1 expect=14711 -->
    ...原典正文...
    <!-- NUWA-CORPUS END id=tan-chuduan -->

`keep_quoted=1` 只給孫不二那一檔：**她的原詩本身是用 `>` 引的**，
所以一個會丟掉 `>` 行的載入器會把她的語料刪光。其餘各檔的 `>` 行都是本庫自述。

用法
----
    from corpus_loader import load, load_all
    text = load("tan-chuduan")          # 一個人的正文（已剝去本庫的字）
    for aid, text in load_all(): ...

自我檢查（會比對標記裡的 expect，以及下面 REGISTERED 的登錄值）：
    python scripts/corpus_loader.py
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAN = re.compile(r'[一-鿿]')
#: 标记的键值对不限顺序——只要求有 id 与 expect。
#: ⚠️ 原本的正规式写死了 id→layer→expect→flags 的顺序，
#:    于是把 `id=… layer=… select=… expect=…` 全部解析失败（2026-11-18）。
BEGIN = re.compile(r'<!--\s*NUWA-CORPUS\s+BEGIN\s+(?P<kv>[^>]*?)\s*-->')
END = re.compile(r'<!--\s*NUWA-CORPUS\s+END(?:\s+id=(?P<id>[\w-]+))?\s*-->')


def _kv(s):
    """把标记里的 key=value 串解析成 dict。"""
    out = {}
    for tok in s.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out

#: 各角色的登錄字數。⚠️ 這些是「本庫對外宣稱」的數字，載入器會與實測對帳。
#: 不符者下面 NOTE 說明原因——**不要為了讓它過而改登錄值**。
REGISTERED = {
    "wang-chongyang": 55912,
    "mayu":           66872,
    "tan-chuduan":    14711,
    "liu-chuxuan":    22116,
    "qiu-chuji":      26023,
    "wang-chuyi":     30537,
    "hao-datong":      8420,
    "sun-buer":          814,
    "li-daochun":     35995,
    "li-daochun-ddhy": 17602,

    #: ⭐⭐ 2026-12-02：《全真龍門基礎丹功講義》十檔第一次有自檢邊界（13 span／10 層）。
    #: 這組檔 2026-09-08 就在 repo 裡，而兩個 9/9 角色（`lai-jing`／`lai-xianzong`）
    #: 一直靠「檔名:行號」定位，**不在本載入器的對帳範圍內**。
    #:
    #: ⚠️⚠️ 而登錄它迫使面對一件事：**`lai-jing`（來靜）沒有自己的層。**
    #: 原頁自己寫著「**來靜師父傳授　賴賢宗重整**」，07 檔更寫明
    #: 「下列答問初稿由交通大學金丹社**輯來靜師日常所教**，賴賢宗再加重整」
    #: ——**二道轉手**，而全檔沒有一處是他的直接引語
    #: （「來靜師父常常強調我…」一律是第三人稱敘述）。
    #: → 所以本體登成 `longmen-jiangyi` 而 `attribution=recorded`，**不掛他的名字**。
    #: ⭐ 這正是 `attribution=` 要揭開的那種事：9/9 ≠ 有他的話。
    "lai-xianzong-xu":       784,   # 自序（賴賢宗自己的字）
    "lai-xianzong-cidi":     529,   # 02「復宗 (賴賢宗) 寫」
    "lai-xianzong-longtu":   840,   # 03「復宗 (賴賢宗)」
    "lai-xianzong-beizong": 5262,   # 09《北宗氣功》新版序「賴賢宗著」
    "longmen-jiangyi":     46769,   # 05+06+07+08 四檔：來靜之教、賴賢宗之筆
    #: ⭐⭐⭐ 04-壹「祖師言行錄」根本不是講義作者的字，是**五篇他人文本**。
    #: 而其中《立教十五論》正是 `nuwa-skill/候選名單.md` 補件欄列為**高優先**、
    #: 註明「Wikisource 404 —— 他最直接的教法文本」的那一篇。
    #: ✅ 核實：`重陽全真集-王重陽.md` 裡「立教十五論」0 次、五個論題名也 0 次
    #:    ——**本庫既有語料真的沒有它，而它躺在這裡三個月**。
    #: ⚠️ 底本是這份 2004 講義的轉錄，**不是道藏見證**；
    #:    且原頁第十三論漏了「第」字（作「十三：論超三界」，存檔照原樣保留）。
    #:    → 故另立 id，**不併入 `wang-chongyang` 的 55,912**。
    "wang-chongyang-shiwulun":    1476,  # 《立教十五論》十五論全
    "wang-chongyang-huayuanbang":  870,  # 〈三州五會化緣榜〉「王重陽著」
    "wang-chongyang-nianpu":      1589,  # 年譜「蕭進銘編」——現代學者的編年，非其手筆
    "qiu-chuji-yulu":             1441,  # 丘長春祖師語錄
    "lu-dongbin-baizibei":         210,  # 呂祖《百字碑》——與《太乙金華宗旨》同屬託名

    #: ⭐ 2026-12-02：《樂育堂語錄別集》（「西江月輯」）——**後人的主題彙編**，
    #: 29 個主題各自標明來源【卷一】～【卷五】，體例「乐育堂语录曰：…又曰：…」。
    #: 它的字**就是 `huang-yuanji` 那 126,574 的一部分，換成簡體重排**，
    #: 所以標了 `derived=huang-yuanji`：**邊界受檢，而合計不重複計數**。
    #: ⚠️ 本庫未能逐條驗證它與五卷的逐字重複（簡繁轉換需專用對應表，本庫沒有），
    #:    但它自標來源卷數，故一律排除於詞頻。
    "leyutang-biejie":     6406,
    #: 《六祖壇經》2026-11-24 分說話人（24 層）。
    #: 2 2 huineng 19,904 -> 13,986，此前壇經字頻偏低約 30%。
    #: 行由品是慧能自述，弘忍／神秀的話在他的引號內，留慧能層但另計轉述。
    #: tanjing-zhong（眾）與 tanjing-kongzhongsheng（空中聲）不是個人。
    "huineng":                 13986,
    "tanjing-recorder":        4195,
    "fahai":                   195,
    "zhichang":                193,
    "zhidao":                  193,
    "xuance":                  183,
    "fada":                    144,
    "xuejian":                 126,
    "weiqu":                   121,
    "zhicheng":                111,
    "xingchang":               108,
    "shenxiu":                 78,
    "xuanjue":                 72,
    "tanjing-zhong":           53,
    "shenhui":                 41,
    "zhihuang":                25,
    "huairang":                19,
    "xingsi":                  15,
    "lizhong-qide":            10,
    "wujinzang-ni":            8,
    "zhitong":                 8,
    "fangbian":                8,
    "tanjing-kongzhongsheng":  7,
    "tanjing-seng":            5,
    #: 《楞嚴經》2026-11-24 分說話人（32 層）。
    #: lengyan 69,940 -> lengyan-fo 40,570（只有 58.0% 是佛在說）。
    #: 二十五圓通實得 24 位；lengyan-dazhong 與 lengyan-cbeta-note 不是個人。
    "lengyan-fo":                40570,
    "lengyan-recorder":          16296,
    "ananda":                    5077,
    "guanshiyin":                2149,
    "lengyan-dazhong":           1398,
    "prasenajit":                453,
    "purna-maitrayaniputra":     352,
    "yueguang-tongzi":           320,
    "chidi":                     280,
    "dashizhi":                  217,
    "purna":                     215,
    "liuliguang":                200,
    "kaundinya":                 186,
    "maitreya":                  171,
    "xukongzang":                148,
    "mahakasyapa":               140,
    "yaowang-yaoshang":          132,
    "puxian":                    126,
    "sundarananda":              124,
    "ucchusma":                  123,
    "upali":                     120,
    "pilindavatsa":              116,
    "manjusri":                  114,
    "maudgalyayana":             112,
    "gavampati":                 108,
    "ksudrapanthaka":            104,
    "subhuti":                   104,
    "xiangyan-tongzi":           100,
    "sariputra":                 100,
    "bhadrapala":                84,
    "aniruddha":                 84,
    "upanisad":                  76,
    "lengyan-cbeta-note":        41,
    "lengyan-xu":       1045,
    #: 《金剛經》2026-11-24 分說話人（3 層）。
    #: jingang 5,183 -> jingang-fo 3,630（70.0%）+ subhuti 1,138 + 記錄者 415。
    #: 招牌句式「即非…是名」佛 22／須菩提 21，而密度須菩提是佛的 3.0 倍
    #: （p=0.00041）——那不是佛獨有的句式。
    #: 《論語》2026-11-24 收入並分說話人（42 層、15,827 漢字、506 章）。
    #: confucius 8,338（52.7%）——本庫 confucius 角色終於有一手語料。
    #: 已剔除：章號行 2,057（11.2%，編者編號）、序說 1,274（朱熹）、
    #: 知道第二十二 27（非通行篇）、維基有聲文獻樣板。
    #: lunyu-undetermined 302 是機械判不出的（不硬塞給孔子）。
    #: 《孟子》2026-11-25 收入並分說話人（39 層、35,383 漢字、778 段）。
    #: mencius 25,977（73.4%）——本庫 mencius 角色的一手語料。
    #: ✅ 與論語不同，本書無章號行。⚠️ 交替占 35%（對話逐段交替而只寫「曰」），
    #: partner 須在卷內跨段保持（逐段重算會讓 28.5% 落到未定）。
    #: ✅ 內部檢驗：寡人 孟子 0.8/萬 vs 諸王 118.2/萬（分離 148 倍）。
    "mencius":               25927,
    "mengzi-recorder":       3226,
    "qi-xuanwang":           1450,
    "wanzhang":              803,
    "gongsun-chou":          755,
    "gongduzi":              664,
    "chenxiang":             362,
    "mengzi-undetermined":   242,
    "gaozi":                 159,
    "teng-wengong":          158,
    "gaozi-mz":              158,
    "chunyu-kun":            140,
    "liang-huiwang":         139,
    "chenzhen":              118,
    "xianqiu-meng":          114,
    "yuezhengzi":            92,
    "lu-pinggong":           80,
    "wuluzi":                74,
    "kuangzhang":            66,
    "mengzi-huo":            64,
    "xuxing":                61,
    "penggeng":              57,
    "zisi":                  57,
    "chongyu":               53,
    "caojiao":               51,
    "zhouxiao":              50,
    "songkeng":              43,
    "zengzi-mz":             34,
    "yizi":                  28,
    "taoying":               28,
    "jingchun":              24,
    "baigui":                24,
    "dai-yingzhi":           23,
    "xuzi":                  19,
    "chenjia":               15,
    "shenzi":                8,
    "song-goujian":          8,
    "gongming-yi":           5,
    "shentong":              4,
    "confucius":             8338,
    "lunyu-recorder":        4000,
    "zigong":                671,
    "zilu":                  424,
    "zixia":                 381,
    "lunyu-undetermined":    302,
    "zizhang":               283,
    "zengzi":                227,
    "ziyou":                 124,
    "yanyuan":               120,
    "youzi":                 70,
    "ranyou":                67,
    "lunyu-huo":             66,
    "jikangzi":              59,
    "zaiwo":                 57,
    "lu-aigong":             55,
    "meng-jingzi":           55,
    "fanchi":                47,
    "zhonggong":             47,
    "shegong":               42,
    "gongxihua":             39,
    "qi-jinggong":           31,
    "yanghuo":               30,
    "ziqin":                 29,
    "simaniu":               29,
    "min-ziqian":            27,
    "lu-dinggong":           25,
    "lunyu-yimin":           24,
    "nangong-kuo":           20,
    "meng-wubo":             19,
    "zifu-jingbo":           18,
    "linfang":               17,
    "guanzhong":             17,
    "yi-fengren":            13,
    "weisheng-mu":           13,
    "ji-zicheng":            10,
    "qu-boyu":               10,
    "lunyu-季氏":              9,
    "zixi":                  4,
    "yuansi":                3,
    "jieni":                 3,
    "meng-yizi":             2,
    "jingang-fo":          3630,
    "subhuti-jingang":     1138,
    "jingang-recorder":    415,
    "taiyi":             6368,
    "wumingshi":       102249,
    "chen-xubai":        5477,
    "wu-shouyang-zhenglun": 10227,
    "wu-shouyang-zizhu":   28259,
    #: 《仙佛合宗語錄》2026-11-22 收入。⚠️ 這本書推翻了本庫據《直論增註》
    #:    寫下的三處結論（天心／任督／玉枕「伍守陽 0 次」）——那是
    #:    **只有他一本書**造成的假缺口。問答體，提問者三人各自一層。
    "wu-shouyang-hezong":  48656,
    "zhu-taihe":            3291,
    "wu-taiyi":             3292,
    "wu-taichu":             169,
    "liu-huayang":      63857,
    "huang-yuanji":    126574,
    "heshanggong":      15197,
    "laozi-jing-heshang": 5284,
    "wangbi":           11797,
    "laozi-jing-wangbi":  5297,
    #: 2026-11-30 補登兩份《道德經》經文見證，湊成四個傳本：
    #:    河上公本 5,284／王弼本 5,297／通行本 5,279／李道純校定本 5,261。
    #:    四本字數落在 36 字（0.68%）之內。
    "laozi-jing-tongxing": 5279,
    #: 2026-11-30 收《傷寒論》宋本（來源：李宇銘博士校對的 PDF 文字層）。
    #: ⚠️ zhang-zhongjing 是「張仲景述、王叔和撰次」的文本，不是親筆；
    #:    與 taiyi（託名呂洞賓）同類的歸屬問題。
    #: ⭐ lin-yi 是本庫第一次把宋代校正者的話從醫經正文裡分出來。
    "zhang-zhongjing":    24663,
    #: 2026-11-30 收〈炼气纪要〉（王德槐逐日練功日記，PDF 文字層）。
    #: ⚠️ 只是《中国仙道之究竟》第一集的附錄，**不是全六集、也不是他的教法**。
    #: ⚠️⚠️ 全簡體本（繁→簡會丟資訊）；全文「曰」54 次**沒有一次是對的**
    #:    （都是「日」的 OCR 誤讀，證據是「曰：」0 次）；
    #:    其中 42 個在已改為 ### 的日期標題行上，不計入本層。
    "wang-dehuai":        18711,

    #: ⭐⭐ 2026-11-30：梵文語料第一次有自檢邊界（unit=chars，
    #:    因為梵文沒有漢字，expect 只能是 0 ——那不是忘了登錄，
    #:    是載入器的設計把它排除在外）。
    #: ⚠️ 只標了本體區「可機械定位且剝乾淨後漢字為 0」的 6 個檔；
    #:    另 9 個梵文檔的理由見 nuwa-skill/專案總覽.md 缺口 1。
    "abhinavagupta-tantraloka":       577246,
    "yogaraja-paramarthasaravivrti":  118474,
    "abhinavagupta-tantrasara":        96960,
    "ksemaraja-spandanirnaya":         71737,
    "spandakarika":                     4791,
    "abhinavagupta-bodhapancadasika":   1424,
    #: ⭐ 2026-11-30（二）又標 4 個。原本以為「本體區夾著中文註、不能標」，
    #:    實際那些註自成一節（`## 誠實邊界`）——**是我的 span 止於檔尾才錯**，
    #:    改成止於 `## 誠實邊界` 就乾淨了，一個字都不必搬。
    "ksemaraja-pratyabhijnahrdaya":     29905,
    "vijnanabhairava":                 14767,
    "abhinavagupta-paramarthasara":    10533,
    "sivasutra":                        2360,
    #: ⭐⭐ 2026-11-30（三）再標 3 個。我原本把它們列為「梵文與分析交錯、
    #:    沒有可機械定位的邊界」——**那也是錯的**：資料掃出來，三個檔各有
    #:    一個占 98–100% 的連續純梵文區，而邊界就是現成的標題
    #:    （濕婆經疏甚至有一個叫「正文」的標題）。
    #: ⚠️ abhinavagupta-ipvimarsini 不含開場六偈（Ipkv_1–6）：
    #:    那一節的梵文與本庫的中譯同段交錯。
    "abhinavagupta-ipvimarsini":      247852,
    "utpaladeva-sivastotravali":       44840,
    "bhaskara-sivasutravarttika":      36728,
    #: ⭐⭐ 2026-11-30（四）最後 2 個，15/15 完成。
    #:    它們的排法是「頌文在 `>` 行、自註的漢字標籤與梵文同一行」，
    #:    所以要 keep_quoted=1 ＋ 新增的 plain=1 兩件一起做才標得了。
    "utpaladeva-ipkarika":             46258,
    "utpaladeva-ajadapramatrsiddhi":    8297,
    "lin-yi":               998,
    "laozi-jing-lidaochun": 5261,
    "guo-xiang":        56558,
    "cheng-xuanying":  160399,
    #: ⚠️ 2026-11-24：34 行卷末題署（「南華真經註疏卷之二」一類）一直
    #: 算在經文層裡，345 漢字（0.52%）。已另立 nanhua-colophon。
    #: ✅ 題署裡「性」0 次「道」0 次，故「內七篇性 0 次」結論不受影響。
    "zhuangzi":          65586,
    "nanhua-colophon":     345,
    #: ---- 《周易正義》（2026-12-02 收，212,501 漢字／98 子頁）----
    #: ⭐⭐ 收這一檔是為了回答「疏比註長是文體還是人」：同一本書內
    #:    「註 vs 疏」而兩位作者都換掉（王弼／孔穎達），對照南華的
    #:    郭象／成玄英。結果見 周易正義-疏與註.md。
    #: ⚠️ 底本慣例因卷而異（四套）：卷七–八的「裸文」是註，
    #:    而卷一–六、卷九–十一的「裸文」是經——意思相反，不可套單一規則。
    #: ⚠️ wangbi-yi 與既有的 wangbi（《老子注》11,797）是同一個人、兩本書。
    "wangbi-yi":         30702,
    "han-kangbo":         5761,
    "kong-yingda":      153037,
    "zhouyi":            22469,
    "zhouyi-juanti":       532,
    #: ---- 《傳習錄》（2026-11-25 收，65,032 漢字／342 條／56 層）----
    #: ⚠️ wang-yangming 是〔先生〕＋〔先生書〕的聯集；
    #:    -yulu（門人筆錄）與 -shu（他自己執筆）分開登錄才能對讀。
    "wang-yangming":             48113,
    "wang-yangming-yulu":        28062,
    "wang-yangming-shu":         20051,
    "wang-yangming-zhuanshu":    2297,
    "cxl-wenzhe":                1800,
    "lu-yuanjing":               1601,
    "xu-ai":                     1228,
    "cxl-rec-huangshengzeng":    1048,
    "cxl-rec-huangyifang":       947,
    "qian-dehong":               940,
    "gu-dongqiao":               842,
    "zhou-daotong":              783,
    "cxl-rec-chenjiuchuan":      768,
    "ouyang-chongyi":            555,
    "cxl-陳九川":                   520,
    "cxl-rec-xuekan":            481,
    "cxl-rec-luchen":            440,
    "cxl-youren":                342,
    "cxl-王嘉秀":                   255,
    "cxl-薛侃":                    229,
    "cxl-陸澄":                    209,
    "cxl-rec-xuai":              201,
    "cxl-黃以方":                   182,
    "cxl-汝中":                    135,
    "cxl-梁日孚":                   127,
    "cxl-rec-huangxiuyi":        98,
    "cxl-蕭惠":                    92,
    "cxl-士德":                    87,
    "cxl-鄒謙之":                   76,
    "cxl-蔡希淵":                   74,
    "cxl-馬子莘":                   52,
    "cxl-鄭朝朔":                   49,
    "cxl-德章":                    46,
    "cxl-正之":                    45,
    "cxl-守衡":                    44,
    "cxl-敷英":                    28,
    "cxl-于中":                    26,
    "cxl-黃誠甫":                   22,
    "cxl-子仁":                    22,
    "cxl-朱本思":                   20,
    "cxl-黃勉叔":                   20,
    "cxl-伯生":                    19,
    "cxl-洪":                     18,
    "cxl-黃勉之":                   16,
    "cxl-范兆期":                   16,
    "cxl-志道":                    15,
    "cxl-國英":                    15,
    "cxl-唐詡":                    14,
    "cxl-侯璧":                    13,
    "cxl-甘泉":                    13,
    "cxl-尚謙":                    12,
    "cxl-柴鳴治":                   10,
    "cxl-孟源":                    10,
    "cxl-惟乾":                    8,
    "cxl-劉觀時":                   7,
    "cxl-黃省曾":                   2,

    #: 《抱朴子》（葛洪自筆，2026-11-25 收）。
    #: ⭐ `baopuzi-huowen` 是葛洪**自己設的**反對者——
    #:    本庫唯一一組「同一隻手寫的兩個說話人」空對照。
    "ge-hong":                 128801,
    "ge-hong-waipian":          64578,
    "ge-hong-neipian":          64223,
    "ge-hong-zixu":              4470,
    "baopuzi-fulu":             12452,
    "bpz-taren":                 4235,
    "baopuzi-huowen":            5272,
    "baopuzi-yinshu":            3708,
    "bpz-yimin":                 2803,
    "zheng-yin":                 2338,
    "bao-jingyan":               1060,
    "bpz-qianju":                 735,
    "bpz-juling":                 659,
    "bpz-ousu":                   558,
    "bpz-letian":                 539,
    "bpz-fushi":                  385,
    "bpz-xuanbo":                 342,
    "bpz-huaibing":               278,
    "bpz-menren":                 209,
    "bpz-shiren":                 206,
    "bpz-jisheng":                 69,
}
NOTE = {
    "kong-yingda": "載入器的 HAN 是 [一-鿿]（U+4E00–U+9FFF），不含 CJK 擴充 A 區；井卦疏引子夏《傳》「井中蝦䗫」的 䗫（U+45EB）因此沒被算到，故本層逐字實數為 153,038 而登錄 153,037。⭐ 這是正當的罕用字，不是損壞（已對照私用區普查）；全庫一律用同一把尺，故不改尺。",
    "zhouyi": "底本有兩個隨卦頁（02隨／03隨，漢字數都是 2,439），而目錄指向的 03隨 是簡→繁回轉的受損版（於 0／于 41、後 0／后 2、苟 0／茍 1）。本檔取 02隨、棄 03隨，故不依目錄。若兩頁都收，疏 +1,688、王弼註 +536、經 +195，合計 +2,419 漢字。",
    "wangbi-yi": "與 wangbi（《老子注》11,797 漢字／405 條）同一個人、兩本書：註《易》39.6 字/條、註《老子》29.1 字/條。⚠️ 條的切分是各底本自己的，跨書比字/條要當心。",
    "leyutang-biejie": "衍生層（derived=huang-yuanji）：後人主題彙編，與五卷重複，不計入合計；"
                       "全檔 6,631 − 標頭 225（本庫自己的字，含第 9 行那條 57 字的告示）= 6,406 ✅",
    #: ⭐ 講義十檔殘差 **1,106 漢字**，算式閉合：
    #:    目錄 375（全書目錄與頁碼，非語料）
    #:  ＋ 04 檔的書眉與六個標題 165
    #:  ＋ 九檔各自的出處說明標頭 566（`#` 篇名與三行 `>` 來源，**本庫自己加的字**）
    #:    ＝ 1,106。十檔全部 60,876 − 登錄 59,770 = 1,106。✅
    #: ⚠️ 而對外流傳的「62,744 字」含 README 的 1,868（本庫自己寫的），
    #:    原頁 README 自己的字數欄（合計「約 77,900」）則是**把標點與英數一起數**
    #:    ——與 `sun-buer` 那筆（756 原寫 896）同一類錯。
    "qiu-chuji": "對外曾記 24,344；差 1,679 ＝ 他的 293 行粗體篇名（本載入器保留篇名）",
    "sun-buer":  "對外曾記 756；差 58 ＝ 詩題行（本載入器保留篇名）",
    #: ✅ 2026-11-25 解開（算式剛好閉合）：
    #:    68,046（11-03 手工計數，含詩題）＋355（7aab0d7 正文更正）
    #:    −1,441（詩題行，載入器以 # 行排除）−88（斜體注記行）＝ 66,872。
    "mayu":      "對外曾記 68,046；差 1,174 ✅ 已解＝ 355−1441−88（詩題 1,441＋斜體 88 為載入器刻意排除，正文更正 +355）",
    #: ✅ 2026-11-25 解開：那「差 23」不是語料問題，
    #:    是本庫自己兩份筆記的數字不一致（65,954 vs 65,931）。
    #:    正確的更正前數字是 65,931，減去 34 行卷末題署 345 漢字
    #:    （已另立 nanhua-colophon）＝ 65,586，**剛好閉合**。
    "zhuangzi":  "更正前 65,931 −345 卷末題署（另立 nanhua-colophon）＝ 65,586 ✅ 閉合；舊註記的 65,954 是本庫自己筆記的筆誤",
}


def han(s):
    """漢字數（不含標點與拉丁字）。"""
    return len(HAN.findall(s))


#: ⭐ 2026-11-30 新增：第二種計量單位。
#:
#: 為什麼需要
#: ----------
#: 本庫有 15 個梵文檔（約 1.58 MB）**一個都沒有自檢標記**，
#: 而根本原因不是忘了登錄——是 `expect` 寫死成「漢字數」，
#: **梵文沒有漢字，所以 expect 只能是 0，自檢等於沒有。**
#:
#: ⚠️ 不要把這件事和 2026-11-04 那個坑混在一起。那次的教訓是
#: 「跨檔比較『每詞』指標會被 GRETIL 各檔的轉寫慣例汙染」，講的是
#: **跨檔比較**。而邊界自檢只需要一個**穩定的計數**，不需要可跨檔比較
#: ——所以字元數就夠用，而且不受轉寫慣例影響。
#:
#: 用法：標記寫 `unit=chars`，expect 就是**非空白字元數**。
#: ⭐ 梵文本體區若剝乾淨應該**一個漢字都沒有**，所以同一段再嵌一個
#:    `expect=0` 的漢字層，就是第二道自檢
#:    （「我的中文註解有沒有漏在本體區裡」）。
UNIT = {}
_WS = re.compile(r'\s+')


#: ⭐⭐⭐ 2026-12-02：`attribution=` —— 回答「**這一層的字真的出自這個人嗎**」。
#:
#: 為什麼需要：檢查器第 9 項只驗「路徑存在、有規模數字」，**不驗作者歸屬**。
#: 於是 `lu-dongbin` 是 9/9，而那 6,368 漢字的《太乙金華宗旨》是清康熙年間的
#: 扶乩之作、託名唐代呂洞賓——語料自己就證明了（第一章回顧全真道
#: 「盛者盛其徒眾，衰者衰於心傳，以至今日，氾濫極矣」並奉淨明道許祖為當下權威，
#: **唐代人寫不出這兩句**）。9/9 的正確讀法是「**有可離線核對的文本**」，
#: 不是「**有本人的話**」。這個欄位把那兩件事分開。
#:
#: ⚠️⚠️ 為什麼寫在標記裡而不是像 REGISTERED 那樣開一張中央表：
#:    **歸屬是 span 的性質，不是 id 的性質。** `mayu` 這一個 id 橫跨三個檔——
#:    《丹陽真人語錄》（**輯者王頤中**，文中自稱「僕」）是他人記錄，
#:    而《洞玄金玉集》（自署「崑崙無為清淨丹陽馬真人**述**」）與《漸悟集》是他自己的詞集。
#:    一張 id→歸屬的表**寫不出這件事**。
#:
#: 七個值，每一個都有客觀判準：
#:   `self`       本人手筆：他自己寫的書、詩、詞、註、書信、筆記
#:                （底本如此署而本庫無反證；**註者的註是註者自己的字**）
#:   `recorded`   本人之言、他人之筆：語錄體、「某某曰」、對話錄裡被記下的話
#:   `compiled`   本人著作，但傳世本經他人撰次／編次／刪定，原貌不可知
#:   `attributed` 託名：署其名，而**本庫有可指認的反證**
#:   `fictional`  作者虛構或寓名的人物之言
#:   `anonymous`  這一層**不對應可考的個人**：記錄者層、「或曰」、題署、引書
#:   `uncertain`  本庫判不出——**這是正當答案，不是待辦**，但要能說出不確定在哪
#:
#: ⚠️ `attributed` 與 `uncertain` 的分界：有反證才叫託名。
#:    河上公是 `attributed`（該檔自己寫「身分與年代皆不可考的託名人物」）；
#:    《振動頌》是 `uncertain`（該檔自己寫「學界至今未定」）。
#: ⭐ 一個 span 真的橫跨兩類時用 `+` 併寫（例：`recorded+self`）——
#:    `wang-yangming` 那一層同時含語錄與書信，而那是事實，不是含糊。
ATTRIBUTIONS = ("self", "recorded", "compiled", "attributed",
                "fictional", "anonymous", "uncertain")

#: {id: {值}} —— load_all() 會填。一個 id 有多個值＝它的 span 跨了類（見 mayu）。
ATTRIB = {}

#: ⭐⭐ 2026-12-02：`derived=<來源 id>` —— 這一層的內容**與另一層重複**。
#:
#: 為什麼需要：《樂育堂語錄別集》（「西江月輯」）是**後人的主題彙編**
#: ——29 個主題各自標明來源【卷一】～【卷五】，體例是「乐育堂语录曰：…又曰：…」，
#: 所以它的 6,406 漢字**就是 `huang-yuanji` 那 126,574 的一部分，換成簡體重排**。
#: 本庫因此一直把它排除在詞頻之外，**而排除的代價是它沒有自檢邊界**
#: （邊界漂移不會被發現）。
#: ⭐ 這個欄位讓兩件事同時成立：**邊界受檢，而合計不重複計數。**
#: ⚠️ 不要用它標「引別人的書」——`baopuzi-yinshu`（葛洪引仙經）不是 derived，
#:    那些被引的書不在本庫裡。derived 專指**本庫已有的另一層**。
DERIVED = {}


def _check_attrib(val, path, line):
    """驗 `attribution=` 的值，順手擋拼錯——打錯的值比沒填更糟。"""
    parts = [x for x in val.split("+") if x]
    if not parts:
        raise SystemExit("attribution= 是空的：%s 第 %d 行" % (path, line))
    for x in parts:
        if x not in ATTRIBUTIONS:
            raise SystemExit("attribution=%s 不是認得的值（%s）：%s 第 %d 行"
                             % (x, "／".join(ATTRIBUTIONS), path, line))
    return set(parts)


def measure(s, unit="han"):
    """按單位計量。unit: "han"（漢字）或 "chars"（非空白字元）。"""
    if unit == "chars":
        return len(_WS.sub("", s))
    return han(s)


def _strip(lines, keep_quoted=False, drop_bracketed=False, select=None,
           exclude=None, plain=False):
    r"""剥掉本库自己的字，留下原典。

    `select` 用于「经＋注」体的语料：那种底本把两（三）层写在同一段里，
    靠行的样式区分，所以一个 span 要能只取其中一层。
      select="bold"            只取 `**…**` 行（＝被注的经文层）
      select="quoted:郭象注"    只取 `> 〔郭象注〕…` 行（＝该注者那一层）
    本库有四份这种语料：河上公・王弼・南华（郭象＋成玄英两层）。
    ⚠️ 《道德會元》不同——它的经文夹在注文「之内」用【】标，所以用 drop_bracketed。

    `drop_bracketed=1`：被注的经文夹在注文之间、用 `【】` 标出（例《道德會元》：
    「【道可道，非常道】開口即錯。」）。那段经文不是注者的字，但也不能搬走
    （搬走注文就失去被注的对象），故以旗标处理。
    """
    if select == "bold" or (select or "").startswith("bold:"):
        # ⚠️ bold 行可以帶說話人標籤 `**〔X〕…**`（莊子那一層用）。
        #    `bold` 取全部並剝標籤（規模不變）；`bold:X` 只取 X 的。
        want = select.split(":", 1)[1] if ":" in (select or "") else None
        keep = []
        for l in lines:
            t = l.strip()
            if not re.fullmatch(r'\*\*.+\*\*', t):
                continue
            t = t.strip("*")
            m = re.match(r'〔([^〕]*)〕', t)
            if want is not None:
                if not m or m.group(1) != want:
                    continue
            # ⚠️ exclude：`select=bold` 時排除帶該標籤的行
            #    （《南華》的 34 行卷末題署一直算在經文層裡，345 漢字）
            elif exclude and m and m.group(1) == exclude:
                continue
            if m:
                t = t[m.end():]
            keep.append(t)
        return "\n".join(keep)
    if select and select.startswith("quoted:"):
        #: ⚠️ `quoted:A|B` 取**多個標籤的聯集**。
        #:    《傳習錄》需要它：王陽明在卷上下是〔先生〕（門人筆錄）、
        #:    在卷中是〔先生書〕（他自己執筆），而 `wang-yangming` 要兩者都算。
        #:    兩個標籤分開登錄（`-yulu`／`-shu`）才能對讀，聯集才是他的全部。
        tags = [t for t in select.split(":", 1)[1].split("|") if t]
        pre = tuple("〔" + t + "〕" for t in tags)
        keep = []
        for l in lines:
            t = l.strip()
            if t.lstrip(">").strip().startswith(pre):
                keep.append(re.sub(r'^>*\s*〔[^〕]*〕', '', t))
        return "\n".join(keep)

    keep = []
    for line in lines:
        t = line.lstrip()
        if t.startswith("<!--"):
            continue
        if t.startswith("#") or t.rstrip() == "---":
            continue
        if t.startswith(">"):
            # 其余各档的 `>` 行是本库自述；孙不二那一档的 `>` 行是她的诗。
            if not keep_quoted:
                continue
            t = t.lstrip(">").strip()
            if t:
                keep.append(t)
            continue
        if re.match(r'^\*[^*].*\*$', t):
            continue            # 本库自己的斜体注记行
        keep.append(line)
    out = "\n".join(keep)
    if drop_bracketed:
        out = re.sub(r'【[^】]*】', '', out)
    if plain:
        #: ⭐ 2026-11-30：`plain=1` 剝「行首的 `**〔標籤〕**`」與 Markdown 強調號。
        #:
        #: 為什麼需要：《自在認出頌》《非無情能知者之證成》兩檔的排法是
        #:   `### 1.1.4`              ← 標題（本來就剝）
        #:   `> **梵文頌…**`           ← 頌文在 `>` 行（要 keep_quoted=1 收回）
        #:   `**〔自註 1.1.4〕** 梵文…` ← 自註，而**標籤的漢字與梵文同一行**
        #: 所以光靠 keep_quoted 會丟掉自註的標籤問題，光剝標籤會丟掉頌文。
        #: ⚠️ 兩檔合計 428 行頌文在 `>` 行、232 行自註標籤含 526 漢字
        #:    ——這就是它們一直標不了的確切原因。
        out = re.sub(r'(?m)^\s*\*\*〔[^〕]*〕\*\*\s*', '', out)
        out = out.replace("**", "")
    return out

def _spans(path):
    r"""回传这个档里的 (id, expect, keep_quoted, 正文) 清单。

    ⚠️ 允许**嵌套**：「经＋注」体的语料里，经文与注文占同一批行
    （经文是 `**…**` 行，注是 `> 〔X注〕` 行），所以同一段要能同时属于两层：

        <!-- NUWA-CORPUS BEGIN id=heshanggong   select=quoted:河上公注 expect=… -->
        <!-- NUWA-CORPUS BEGIN id=laozi-heshang select=bold           expect=… -->
        …正文…
        <!-- NUWA-CORPUS END id=laozi-heshang -->
        <!-- NUWA-CORPUS END id=heshanggong -->

    外层的内容会含内层的标记行，而 `_strip` 会丢掉 `<!--` 行，所以无妨。
    END 关最近的未关 BEGIN（后进先出）；带 id 的 END 必须与之相符。
    ⚠️ 键值对不限顺序（只要求 id 与 expect）。
    """
    lines = io.open(path, encoding='utf-8').read().split("\n")
    out, stack = [], []
    for k, line in enumerate(lines):
        m = BEGIN.search(line)
        if m:
            f = _kv(m.group("kv"))
            if "id" not in f or "expect" not in f:
                raise SystemExit("BEGIN 缺 id 或 expect：%s 第 %d 行" % (path, k + 1))
            if "attribution" in f:
                _check_attrib(f["attribution"], path, k + 1)
            stack.append((k, f))
            continue
        m = END.search(line)
        if m:
            if not stack:
                raise SystemExit("多餘的 END：%s 第 %d 行" % (path, k + 1))
            i, f = stack.pop()
            if m.group("id") and m.group("id") != f["id"]:
                raise SystemExit("END 的 id 與 BEGIN 不符：%s 第 %d 行（%s ≠ %s）"
                                 % (path, k + 1, m.group("id"), f["id"]))
            out.append((f["id"], int(f["expect"]),
                        f.get("keep_quoted") == "1",
                        _strip(lines[i + 1:k],
                               f.get("keep_quoted") == "1",
                               f.get("drop_bracketed") == "1",
                               f.get("select"),
                               f.get("exclude"),
                               f.get("plain") == "1"),
                        f.get("unit", "han"),
                        f.get("attribution"),
                        f.get("derived")))
    if stack:
        raise SystemExit("BEGIN 沒有收尾：%s 第 %d 行" % (path, stack[-1][0] + 1))
    return out

def _walk():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames
                       if d not in (".git", "sentinel", "scripts", "人格庫")]
        for fn in sorted(filenames):
            if fn.endswith(".md"):
                yield os.path.join(dirpath, fn)


def load_all(check=True):
    """{id: 正文} —— 同一個 id 的多個片段會依檔名順序接起來。"""
    parts, bad, noattrib = {}, [], []
    for path in _walk():
        head = io.open(path, encoding='utf-8').read(4096)
        if "NUWA-CORPUS BEGIN" not in head and "NUWA-CORPUS BEGIN" not in \
                io.open(path, encoding='utf-8').read():
            continue
        for aid, expect, _kq, text, unit, attrib, derived in _spans(path):
            UNIT[aid] = unit
            #: ⚠️ 沒申報歸屬的 span 一律記下來。2026-12-02 起 272 個 span 全有，
            #:    所以「沒有」只會是新加的層忘了寫——那要擋，不要默默放過。
            if attrib:
                ATTRIB.setdefault(aid, set()).update(attrib.split("+"))
            else:
                noattrib.append((os.path.relpath(path, ROOT), aid))
            if derived:
                DERIVED[aid] = derived
            got = measure(text, unit)
            if got != expect:
                bad.append((os.path.relpath(path, ROOT), aid, expect, got))
            parts.setdefault(aid, []).append(text)
    if check and noattrib:
        for rel, aid in noattrib:
            print("❌ 這個 span 沒有 attribution=：%s [%s]" % (rel, aid),
                  file=sys.stderr)
        raise SystemExit("新層必須申報歸屬（七個值見 ATTRIBUTIONS）。")
    if check and bad:
        for rel, aid, expect, got in bad:
            print("❌ 標記對不上：%s [%s] expect=%d got=%d (%+d)"
                  % (rel, aid, expect, got, got - expect), file=sys.stderr)
        raise SystemExit("語料邊界漂移了——先查分層，不要改 expect。")
    #: ⚠️ `derived=` 指的來源層必須真的存在，否則那個宣稱是空的。
    for aid, src in DERIVED.items():
        if src not in parts:
            raise SystemExit("derived=%s 指的來源層不存在（%s 宣稱衍生自它）"
                             % (src, aid))
    return {aid: "\n".join(v) for aid, v in parts.items()}


def load(author_id, check=True):
    d = load_all(check=check)
    if author_id not in d:
        raise SystemExit("找不到 id=%s；現有：%s" % (author_id, sorted(d)))
    return d[author_id]


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    print("tianmu 語料載入器 · 自我對帳")
    print("=" * 62)
    corp = load_all(check=False)
    ok = True
    for aid in sorted(corp, key=lambda a: -measure(corp[a], UNIT.get(a, "han"))):
        got = measure(corp[aid], UNIT.get(aid, "han"))
        reg = REGISTERED.get(aid)
        if reg is None:
            verdict = "（未登錄）"
        elif got == reg:
            verdict = "✅ 與登錄值相符"
        else:
            verdict = "⚠️ 差 %+d" % (got - reg)
            if aid not in NOTE:
                ok = False
        u = " 字元" if UNIT.get(aid) == "chars" else ""
        print("  %-16s %8d%-3s %s" % (aid, got, u, verdict))
        if aid in NOTE:
            print("  %-16s          ↳ %s" % ("", NOTE[aid]))
    print("=" * 62)
    #: ⚠️ derived 層的字與別層重複，**不計入合計**（否則同一批字數兩次）。
    base = [a for a in corp if a not in DERIVED]
    tot = sum(han(corp[a]) for a in base if UNIT.get(a) != "chars")
    print("  合計 %d 漢字，%d 個角色" % (tot, len(base)))
    if DERIVED:
        print("  ＋ 衍生層 %d 個、%d 漢字（**與來源層重複，已不計入合計**）："
              % (len(DERIVED),
                 sum(han(corp[a]) for a in DERIVED if UNIT.get(a) != "chars")))
        for a in sorted(DERIVED):
            print("     %-20s 衍生自 %s" % (a, DERIVED[a]))
    sk = [a for a in corp if UNIT.get(a) == "chars"]
    if sk:
        print("  ＋ 非漢語語料 %d 層、%d 非空白字元（另計，見 unit=chars）"
              % (len(sk), sum(measure(corp[a], "chars") for a in sk)))
    print("  全部相符（或已附說明）" if ok else "  ⚠️⚠️ 有未說明的不符，請查分層")

    #: ⭐⭐⭐ 歸屬分佈：回答「這些層的字真的出自這些人嗎」。見 ATTRIBUTIONS。
    print()
    print("作者歸屬（attribution=）")
    print("-" * 62)
    size = {a: measure(corp[a], UNIT.get(a, "han")) for a in corp}
    for v in ATTRIBUTIONS:
        ids = [a for a in corp if ATTRIB.get(a) == {v}]
        if not ids:
            continue
        han_n = sum(size[a] for a in ids if UNIT.get(a) != "chars")
        ch_n = sum(size[a] for a in ids if UNIT.get(a) == "chars")
        tail = ("，%d 非空白字元" % ch_n) if ch_n else ""
        print("  %-11s %3d 層　%9d 漢字%s" % (v, len(ids), han_n, tail))
    mixed = sorted(a for a in corp if len(ATTRIB.get(a, ())) > 1)
    if mixed:
        print()
        print("  ⭐ 跨類的 id（它的 span 不只一種歸屬——**歸屬是 span 的性質**）：")
        for a in mixed:
            print("     %-16s %s" % (a, "＋".join(sorted(ATTRIB[a]))))
    miss = sorted(a for a in corp if a not in ATTRIB)
    if miss:
        print("  ⚠️⚠️ %d 層未申報歸屬：%s" % (len(miss), "、".join(miss)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
