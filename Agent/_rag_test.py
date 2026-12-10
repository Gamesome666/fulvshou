# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rag, embedding, config
kb = rag.KnowledgeBase()
print("RAG_MODE config:", config.RAG_MODE)
print("embedding backend:", embedding.active_backend(), "| cloud:", embedding.cloud_available())
print("kb collections:", kb.stats())
print("backend_info:", kb.backend_info())
# 无 key 时 hybrid 应自动降为 bm25
for q in ["我有点头晕", "血压低", "睡不着"]:
    hits = kb.search("health_qa", q, 3)
    print(f"\nQ: {q}")
    for h in hits:
        print("   ", h["id"], h["score"], (h.get("question") or h["text"])[:30])