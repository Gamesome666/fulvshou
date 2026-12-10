"""把附件《老年人养生知识问答手册》转成 RAG 知识库 health_qa.jsonl。

用法：python build_health_qa.py
输入：Agent/_manual_raw.json（由 docx 抽取的段落数组，UTF-8）
输出：Agent/knowledge/health_qa.jsonl
每行：{"id","text","question","answer","section","tags","meta"}
"""

from __future__ import annotations

import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
RAW = BASE / "_manual_raw.json"
OUT = BASE / "knowledge" / "health_qa.jsonl"

SECTION_KEYWORDS = {
    "饮食与营养": ["饮食", "营养", "食物", "吃", "喝", "奶", "油", "盐", "糖", "水果", "蔬菜", "主食", "维生素", "蛋白"],
    "运动与体能": ["运动", "锻炼", "走", "散步", "太极", "力量", "拉伸", "平衡", "久坐", "卧床", "热身", "酸痛"],
    "睡眠与作息": ["睡眠", "睡", "失眠", "早醒", "午睡", "安眠", "褪黑素", "泡脚", "打呼噜", "起夜", "作息"],
    "慢病管理": ["血压", "高血压", "血糖", "糖尿病", "胰岛素", "二甲双胍", "慢病", "心率"],
    "用药安全": ["药", "用药", "服药", "副作用", "抗生素", "止痛", "中毒", "过期"],
    "骨骼、关节与防跌倒": ["骨", "关节", "跌倒", "腰", "膝", "颈椎", "骨质疏松", "摔"],
    "肠胃、牙齿与排泄": ["便秘", "腹泻", "胃", "肠", "牙", "口腔", "噎", "呛", "便血", "消化"],
    "四季起居与中医养生": ["春", "夏", "秋", "冬", "季", "节气", "艾灸", "拔罐", "保健", "起居", "保暖", "中暑"],
    "心情、社交与认知": ["抑郁", "孤独", "记性", "痴呆", "心情", "社交", "退休", "丧偶", "视力", "听力", "旅游", "情绪"],
    "体检、就医与日常安全": ["体检", "就医", "发烧", "疫苗", "120", "急救", "安全", "肿瘤", "挂号", "医院"],
}

SECTION_ORDER = list(SECTION_KEYWORDS.keys())


def infer_section(question: str, answer: str) -> str:
    text = question + answer
    best, best_score = "综合", 0
    for sec in SECTION_ORDER:
        score = sum(text.count(kw) for kw in SECTION_KEYWORDS[sec])
        if score > best_score:
            best, best_score = sec, score
    return best


def main() -> None:
    paras = json.loads(RAW.read_text(encoding="utf-8"))
    qa_re = re.compile(r"^(\d+)\.\s*(.+)$")
    items = []
    i = 0
    n = len(paras)
    while i < n:
        m = qa_re.match(paras[i])
        if m and i + 1 < n:
            num = int(m.group(1))
            question = m.group(2).strip()
            answer = paras[i + 1].strip()
            # 跳过明显的正文（下一段也是问题）
            if not qa_re.match(answer):
                section = infer_section(question, answer)
                items.append({
                    "id": f"QA-{num:03d}",
                    "text": f"{section}｜{question} {answer}",
                    "question": question,
                    "answer": answer,
                    "section": section,
                    "tags": [section, "养生", "老年人"],
                    "meta": {"intent": "养生问答", "number": num},
                })
                i += 2
                continue
        i += 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for it in items:
            fh.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(f"写入 {len(items)} 条问答到 {OUT}")
    from collections import Counter
    print(dict(Counter(it["section"] for it in items)))


if __name__ == "__main__":
    main()