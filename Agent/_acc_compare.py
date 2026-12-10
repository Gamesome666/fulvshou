# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asr_engine as a

gt = {
    "gen_zh_1": "我有点头晕怎么办",
    "gen_zh_2": "血压高要注意什么",
    "gen_zh_3": "晚上睡不着觉",
    "gen_zh_4": "心口痛是不是心脏病",
    "gen_zh_5": "糖尿病能吃什么水果",
}
print(f"{'样本':<12}{'标准答案':<14}{'识别结果':<16}{'准确率':<8}{'置信度'}")
print("-" * 70)
total_acc = 0
n = 0
for name, ref in gt.items():
    f = f"tmp_asr/{name}.wav"
    if not os.path.exists(f):
        print(f"{name:<12}缺失"); continue
    r = a.transcribe(f)
    hyp = r.get("text", "") or ""
    ev = a.evaluate(ref, hyp)
    acc = ev["accuracy_percent"]
    total_acc += acc; n += 1
    print(f"{name:<12}{ref:<14}{hyp or '(空)':<16}{str(acc)+'%':<8}{r.get('confidence')}")
print("-" * 70)
print(f"本地 Vosk 平均字准确率: {round(total_acc/max(n,1),1)}%  ({n} 样本)")
print(f"当前 ASR 引擎: {a.status().get('active')}  (cloud={a.status().get('cloud')})")