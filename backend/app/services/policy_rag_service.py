"""安徽省官方招生政策文档轻量级混合检索服务（BM25 + 中文二元切片 + 领域词加权）。

零外部向量库依赖，启动即用，支持为 AI 助手与独立政策检索接口提供带原文件出处的政策依据。
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from app.config import BACKEND_DIR

KB_PATH = BACKEND_DIR / "data" / "anhui_policy_kb.json"

DOMAIN_TERMS = (
    "公安", "军队", "军校", "军检", "政审", "面试", "体能", "体检", "视力", "身高", "色盲", "色弱",
    "免费医学", "订单定向", "农村订单", "定向医学生", "服务协议", "违约",
    "优师专项", "国家优师", "地方优师", "乡村教师", "公费师范",
    "国家专项", "地方专项", "高校专项", "三个专项", "农村户籍",
    "强基计划", "破格入围", "校测",
    "飞行员", "空军", "招飞",
    "港澳", "香港", "澳门",
    "分类考试", "对口升学", "艺术", "体育", "运动训练", "武术",
)


def _tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", " ", (text or "").lower()).strip()
    if not cleaned:
        return []
    tokens: list[str] = []
    # 1. 命中领域词显式加权注入
    for term in DOMAIN_TERMS:
        if term in cleaned:
            tokens.append(term)
            tokens.append(term)
    # 2. 英文/数字词 + 中文字符 2-gram
    for part in cleaned.split():
        if re.fullmatch(r"[a-z0-9]+", part):
            tokens.append(part)
        else:
            if len(part) == 1:
                tokens.append(part)
            else:
                for i in range(len(part) - 1):
                    tokens.append(part[i : i + 2])
    return tokens


class _PolicyIndex:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.doc_tokens: list[Counter[str]] = []
        self.doc_lens: list[int] = []
        self.df: Counter[str] = Counter()

        for ch in chunks:
            full_txt = f"{ch.get('category', '')} {ch.get('title', '')} {ch.get('content', '')}"
            toks = _tokenize(full_txt)
            tf = Counter(toks)
            self.doc_tokens.append(tf)
            self.doc_lens.append(len(toks))
            for tok in tf:
                self.df[tok] += 1

        self.n_docs = len(chunks)
        self.avgdl = (sum(self.doc_lens) / self.n_docs) if self.n_docs else 1.0

    def search(self, query: str, top_k: int = 3, min_score: float = 1.2) -> list[dict]:
        q_toks = _tokenize(query)
        if not q_toks or not self.n_docs:
            return []
        q_unique = list(dict.fromkeys(q_toks))
        k1 = 1.5
        b = 0.75

        scored: list[tuple[float, int]] = []
        for idx in range(self.n_docs):
            tf_map = self.doc_tokens[idx]
            dl = self.doc_lens[idx]
            score = 0.0
            for tok in q_unique:
                tf = tf_map.get(tok, 0)
                if tf == 0:
                    continue
                df = self.df.get(tok, 0)
                idf = math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = tf + k1 * (1.0 - b + b * dl / self.avgdl)
                score += idf * (tf * (k1 + 1.0) / denom)
            if score >= min_score:
                scored.append((score, idx))

        scored.sort(key=lambda x: -x[0])
        results: list[dict] = []
        seen_titles: Counter[str] = Counter()
        for score, idx in scored:
            ch = self.chunks[idx]
            title = ch.get("title", "")
            # 同一份政策文件最多返回 2 段，保证结果多样性
            if seen_titles[title] >= 2:
                continue
            seen_titles[title] += 1
            results.append(
                {
                    "chunk_id": ch["chunk_id"],
                    "category": ch.get("category", ""),
                    "title": title,
                    "source_file": ch.get("source_file", ""),
                    "content": ch.get("content", ""),
                    "score": round(score, 2),
                }
            )
            if len(results) >= top_k:
                break
        return results


@lru_cache(maxsize=1)
def _load_index() -> _PolicyIndex:
    if not KB_PATH.exists():
        return _PolicyIndex([])
    chunks = json.loads(KB_PATH.read_text(encoding="utf-8"))
    return _PolicyIndex(chunks)


def retrieve(query: str, top_k: int = 3, min_score: float = 1.2) -> list[dict]:
    return _load_index().search(query, top_k=top_k, min_score=min_score)


def kb_stats() -> dict[str, int]:
    idx = _load_index()
    docs = {ch.get("source_file") for ch in idx.chunks}
    return {"doc_count": len(docs), "chunk_count": idx.n_docs}
